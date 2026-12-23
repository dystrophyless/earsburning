"""Thin wrappers around the bb and GitHub command lines.

A failed call or an unexpected answer raises one of ``watchdog.CALL_ERRORS``, so
that a caller never mistakes "cannot tell" for "no". The exceptions are
``session_spec`` and ``authenticated``, which answer None and False, and
``stop_threads``, whose caller verifies the result with ``state``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .. import watch_detect, watchdog

GUARD_PLUGIN = "eb-bridge-guard"
REPOSITORY = "dystrophyless/earsburning"
REPOSITORY_URL = f"https://github.com/{REPOSITORY}"
PR_LIMIT = 200
GH_TIMEOUT = 60
_PASSED = ("SUCCESS", "NEUTRAL", "SKIPPED")
_PENDING = ("", "PENDING", "EXPECTED")
_PR_RANK = {"open": 2, "merged": 1, "closed": 0}


@dataclass(frozen=True)
class ThreadState:
    status: str
    archived: bool  # also true for a deleted thread
    manually_stopped: bool = False
    retry_queued: bool = False
    queued: int = 0


@dataclass(frozen=True)
class Pr:
    number: int
    state: str  # open | merged | closed
    head_sha: str
    checks: str  # pending | passed | failed
    ended_at: int  # epoch seconds of the merge or close, else 0


def _require(condition: object, what: str) -> None:
    if not condition:
        raise RuntimeError(f"{what} returned an unexpected shape")


def _rows(value: object, what: str) -> list[dict]:
    _require(isinstance(value, list) and all(isinstance(row, dict) for row in value), what)
    return value


def _is_manual_stop(events: list[dict]) -> bool:
    """True if the latest turn start or interruption is a manual stop."""
    kinds = ("turn/started", "system/thread/interrupted")
    last = next((e for e in reversed(events) if e.get("type") in kinds), {})
    data = last.get("data") or {}
    return last.get("type") == kinds[1] and data.get("reason") == "manual-stop"


class Bb:
    def __init__(self, call: Callable | None = None):
        self.call = call or watchdog._default_bb

    def plugin_running(self) -> bool:
        data = self.call("plugin", "list")
        _require(isinstance(data, dict), "bb plugin list")
        return any(
            row.get("id") == GUARD_PLUGIN and row.get("status") == "running"
            for row in _rows(data.get("plugins"), "bb plugin list")
        )

    def guard(self, method: str, payload: dict) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text(json.dumps(payload), encoding="utf8")
            result = self.call(
                "plugin", "rpc", "call", GUARD_PLUGIN, method, "--input-file", str(path)
            )
        _require(isinstance(result, dict), "bb plugin rpc call")
        return result

    def spawn_session(
        self, project: str, checkout: Path, spec: tuple, title: str, prompt: str
    ) -> str:
        provider, model, reasoning = spec
        result = self.call(
            "thread", "spawn",
            "--project", project,
            "--environment", str(checkout),
            "--provider", provider,
            "--model", model,
            "--reasoning-level", reasoning,
            "--title", title,
            "--permission-mode", "auto",
            "--prompt-file", "-",
            prompt=prompt,
            timeout=watchdog.SLOW_CALL_TIMEOUT,
        )
        _require(isinstance(result, dict) and result.get("id"), "bb thread spawn")
        return result["id"]

    def find_by_title(self, project: str, token: str) -> str | None:
        rows = watchdog._list_threads(
            self.call, "--project", project, "--include-archived", "--include-hidden"
        )
        tag = f"[eb-bridge-{token}]"
        return next((row["id"] for row in rows if tag in (row.get("title") or "")), None)

    def tell(self, thread: str, text: str) -> None:
        self.call(
            "thread", "tell", thread, "--message-file", "-",
            prompt=text, timeout=watchdog.SLOW_CALL_TIMEOUT,
        )

    def _deleted(self, thread: str) -> bool:
        return self.call(
            "thread", "list", "--thread", thread, "--include-archived", "--include-hidden"
        ) == []

    def state(self, thread: str) -> ThreadState:
        try:
            row = watchdog._show(self.call, thread)[1]
        except watchdog.CALL_ERRORS:
            if self._deleted(thread):
                return ThreadState("deleted", archived=True)
            raise
        status, queued = row.get("status"), row.get("queuedMessageCount")
        _require(isinstance(status, str) and isinstance(queued, int), "bb thread show")
        archived = bool(row.get("archivedAt") or row.get("deletedAt"))
        stopped = (
            status == "idle"
            and not archived
            and _is_manual_stop(watchdog._log(self.call, thread))
        )
        retry = bool((row.get("failedTurn") or {}).get("retryQueued"))
        return ThreadState(status, archived, stopped, retry, queued)

    def tree(self, thread: str) -> list[str]:
        """Every descendant of the thread, without the thread itself."""
        found = [thread]
        for parent in found:  # grows while it is read
            children = watchdog._list_threads(
                self.call, "--parent-thread", parent, "--include-archived", "--include-hidden"
            )
            found += [row["id"] for row in children if row.get("id") not in (None, *found)]
        return found[1:]

    def pending(self, thread: str) -> list[tuple[str, str]]:
        data = self.call("thread", "interactions", "list", thread)
        return [
            (row.get("id"), (row.get("payload") or {}).get("kind"))
            for row in _rows(data, "bb thread interactions list")
            if row.get("status") == "pending"
        ]

    def stop_threads(self, ids: Iterable[str]) -> None:
        """Cancel retries, stop and unqueue. Each step is safe to repeat."""
        for thread in ids:
            watchdog._try(self.call, "provider-retry", "cancel", thread)
            watchdog._try(self.call, "thread", "stop", thread)
            queued = watchdog._try(self.call, "thread", "queue", "list", thread)
            for row in queued if isinstance(queued, list) else []:
                if row.get("id"):
                    watchdog._try(self.call, "thread", "queue", "delete", thread, row["id"])

    def archive(self, thread: str) -> None:
        self.call("thread", "archive", thread)

    def transcribe(self, path: Path) -> str:
        """The transcript exactly as the service returned it."""
        data = self.call(
            "voice", "transcribe", str(path), "--type", "audio/ogg",
            timeout=watchdog.SLOW_CALL_TIMEOUT,
        )
        _require(isinstance(data, dict) and isinstance(data.get("text"), str), "bb voice")
        return data["text"]

    def session_spec(self) -> tuple[str, str, str] | None:
        """The first provider with automatic review and usable quota, or None."""
        modes = watchdog._modes(self.call)
        pool = watchdog._pool(self.call)
        now = watchdog._utc_now()
        for spec in watchdog.ORDER:
            if "auto" not in (modes.get(spec[0]) or []):
                continue
            at = watch_detect.usable_at(pool, spec[0], now)
            if at is not None and at <= now:
                return spec
        return None


def _default_gh(*args: str) -> object:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("EB_")}
    proc = subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=GH_TIMEOUT,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed")
    return json.loads(proc.stdout)


def _check_result(row: dict) -> str:
    """The outcome of one check run or commit status."""
    if "state" in row:
        value = (row.get("state") or "").upper()
    elif (row.get("status") or "").upper() == "COMPLETED":
        value = (row.get("conclusion") or "").upper()
    else:
        value = ""
    if value in _PENDING:
        return "pending"
    return "passed" if value in _PASSED else "failed"


def _checks(rollup: list[dict]) -> str:
    results = {_check_result(row) for row in rollup}
    if not results or "pending" in results:
        return "pending"
    return "failed" if "failed" in results else "passed"


def _epoch(value: object) -> int:
    parsed = watchdog._parse_iso(value)
    return int(parsed.timestamp()) if parsed else 0


class Gh:
    """Read-only GitHub access."""

    def __init__(self, call: Callable | None = None):
        self.call = call or _default_gh

    def authenticated(self) -> bool:
        try:
            data = self.call("repo", "view", REPOSITORY, "--json", "name")
        except watchdog.CALL_ERRORS:
            return False
        return isinstance(data, dict) and bool(data.get("name"))

    def _matches(self, issue: int) -> list[dict]:
        data = self.call(
            "pr", "list", "--repo", REPOSITORY, "--state", "all", "--base", "main",
            "--limit", str(PR_LIMIT), "--json",
            "number,state,headRefName,baseRefName,isCrossRepository,mergedAt,closedAt",
        )
        return [
            row for row in _rows(data, "gh pr list")
            if str(row.get("headRefName")).startswith(f"issue-{issue}/")
            and row.get("baseRefName") == "main"
            and not row.get("isCrossRepository")  # a fork's branch name proves nothing
        ]

    def find_pr(self, issue: int) -> Pr | None:
        """The open PR of the Issue, else the merged one, else the latest closed one."""
        rows = self._matches(issue)
        if not rows:
            return None
        for row in rows:
            _require(
                str(row.get("state")).lower() in _PR_RANK and isinstance(row.get("number"), int),
                "gh pr list",
            )
        row = max(rows, key=lambda r: (_PR_RANK[r["state"].lower()], r["number"]))
        number = row["number"]
        detail = self.call(
            "pr", "view", str(number), "--repo", REPOSITORY,
            "--json", "headRefOid,statusCheckRollup",
        )
        _require(isinstance(detail, dict) and detail.get("headRefOid"), "gh pr view")
        return Pr(
            number,
            row["state"].lower(),
            detail["headRefOid"],
            _checks(_rows(detail.get("statusCheckRollup") or [], "gh pr view")),
            _epoch(row.get("mergedAt") or row.get("closedAt")),
        )
