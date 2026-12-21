"""Recovery watchdog records, diagnosis, handover and CLI commands."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from typing import Callable, Iterator

from . import policy
from .watch_detect import Failure, classify, decide, usable_at

ORDER: tuple[tuple[str, str, str], ...] = (
    ("acp-antigravity", "gemini-helium", "medium"),
    ("codex", "gpt-6.2-sol", "low"),
    ("claude-code", "claude-sonnet-5-6", "medium"),
)
GEMINI = "acp-antigravity"

HANDOVER_LIMIT = 3
HANDOVER_WINDOW = timedelta(hours=24)
SWEEP_WINDOW = timedelta(hours=24)
PENDING_TIMEOUT = timedelta(minutes=10)
LOCK_STALE = timedelta(minutes=15)
LOCK_WAIT_SECONDS = 60.0
RETRY_UNKNOWN = timedelta(minutes=30)
SLOW_CALL_TIMEOUT = 120
PAGE_SIZE = 200
HISTORY = 50
BUSY = ("active", "starting")
CALL_ERRORS = (RuntimeError, ValueError, OSError, subprocess.SubprocessError)
RESUME_MESSAGE = (
    "The provider limit has reset. Run `python -B -m orchestrator watch check`, "
    "then continue from where you stopped."
)


class LockBusyError(RuntimeError):
    """Another command holds the watchdog lock."""


class TickError(RuntimeError):
    """A tick finished its records, but some calls failed."""

    def __init__(self, message: str, lines: list[str]):
        super().__init__(message)
        self.lines = lines


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_iso(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else None


def _default_bb(*args: str, prompt: str | None = None, timeout: int = 30):
    return policy.command(*args, prompt=prompt, timeout=timeout, exe=os.environ.get("BB_CLI"))


def _git(cwd: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf8", timeout=15
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


def main_checkout(cwd: Path | None = None) -> Path:
    """Return the main checkout, so that all worktrees share one state folder."""
    base = cwd or Path.cwd()
    common = _git(base, "rev-parse", "--git-common-dir")
    if common is None:
        return Path(__file__).resolve().parents[1]
    return (base / common).resolve().parent


def default_state_dir(cwd: Path | None = None) -> Path:
    override = os.environ.get("EB_WATCHDOG_STATE", "").strip()
    return Path(override) if override else main_checkout(cwd) / ".runtime" / "watchdog"


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _read_dict(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _new_record(**values: object) -> dict:
    return {
        "work": "",
        "project": "",
        "thread": "",
        "issues": [],
        "superseded": [],  # {"thread", "at"} plus "token" and "provider" for the notification
        "handovers": [],  # ISO times
        "episode": {"key": None, "resumed_at": None},
        "pending": None,  # {"token", "from", "at", "reason", "provider"}
        "stopped": False,
        "closed": False,
        **values,
    }


class Store:
    """JSON state with atomic writes and one stale-aware lock file."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.records_dir = self.root / "records"
        self.providers_path = self.root / "providers.json"
        self.meta_path = self.root / "meta.json"
        self.lock_path = self.root / "watchdog.lock"

    def _lock_is_stale(self, now: datetime) -> bool:
        at = _parse_iso(_read_dict(self.lock_path).get("at"))
        if at is None:
            try:
                at = datetime.fromtimestamp(self.lock_path.stat().st_mtime, tz=timezone.utc)
            except OSError:
                return True
        return now - at >= LOCK_STALE

    @contextmanager
    def lock(self, now: datetime | None = None, wait: float = 0) -> Iterator[None]:
        current = now or _utc_now()
        self.root.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + wait
        while True:
            try:
                handle = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                break
            except FileExistsError:
                if self._lock_is_stale(current):
                    self.lock_path.unlink(missing_ok=True)
                elif time.monotonic() >= deadline:
                    raise LockBusyError("Watchdog state lock is busy") from None
                else:
                    time.sleep(0.5)
        try:
            os.write(handle, json.dumps({"at": _iso(current)}).encode("utf8"))
        finally:
            os.close(handle)
        try:
            yield
        finally:
            self.lock_path.unlink(missing_ok=True)

    def load_records(self) -> list[dict]:
        records = []
        for path in sorted(self.records_dir.glob("*.json")):
            data = _read_dict(path)
            if not data.get("work"):
                # Guessing here could give one Issue two owners.
                raise RuntimeError(f"Unreadable watchdog record {path.name}")
            records.append(_new_record(**data))
        return records

    def save_record(self, record: dict) -> None:
        _write_json(self.records_dir / f"{record['work']}.json", record)

    def load_providers(self) -> dict:
        return {"gemini_until": None, "outage_notified": False, **_read_dict(self.providers_path)}

    def save_providers(self, providers: dict) -> None:
        _write_json(self.providers_path, providers)

    def load_meta(self) -> dict:
        return {"seen": {}, "notified": [], "actions": [], **_read_dict(self.meta_path)}

    def save_meta(self, meta: dict) -> None:
        meta["notified"] = meta["notified"][-HISTORY * 4 :]
        meta["actions"] = meta["actions"][-HISTORY:]
        _write_json(self.meta_path, meta)

    def log_action(self, now: datetime, action: str, work: str, thread: str) -> None:
        meta = self.load_meta()
        meta["actions"].append({"at": _iso(now), "action": action, "work": work, "thread": thread})
        self.save_meta(meta)


# --- bb reads --------------------------------------------------------------


def _try(bb: Callable, *args: str) -> object:
    """Call bb where a failure is harmless, such as cancelling an absent retry."""
    try:
        return bb(*args)
    except CALL_ERRORS:
        return None


def _show(bb: Callable, thread_id: str) -> tuple[dict, dict]:
    data = bb("thread", "show", thread_id)
    if not isinstance(data, dict) or not isinstance(data.get("thread"), dict):
        raise RuntimeError("bb thread show returned an unexpected shape")
    return data, data["thread"]


def _log(bb: Callable, thread_id: str) -> list[dict]:
    events = bb("thread", "log", thread_id, "--all", timeout=SLOW_CALL_TIMEOUT)
    if not isinstance(events, list):
        raise RuntimeError("bb thread log returned an unexpected shape")
    return events


def _list_threads(bb: Callable, *args: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = bb("thread", "list", *args, "--limit", str(PAGE_SIZE), "--offset", str(len(rows)))
        if not isinstance(page, list):
            raise RuntimeError("bb thread list returned an unexpected shape")
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows


def _is_deleted(bb: Callable, record: dict) -> bool:
    rows = bb(
        "thread", "list", "--project", record["project"], "--thread", record["thread"],
        "--include-archived", "--include-hidden",
    )
    return rows == []


# --- providers, outage and notifications -----------------------------------


def _note_gemini(providers: dict, failure: Failure | None) -> bool:
    """Keep the latest known Gemini reset. Return True when it changed."""
    if failure is None or failure.kind != "limit" or failure.provider != GEMINI:
        return False
    until = failure.reset_hint or failure.since + RETRY_UNKNOWN
    known = _parse_iso(providers.get("gemini_until"))
    if known is not None and known >= until:
        return False
    providers["gemini_until"] = _iso(until)
    return True


def _available(pool: object, providers: dict, now: datetime) -> dict[str, datetime | None]:
    until = _parse_iso(providers.get("gemini_until"))
    result: dict[str, datetime | None] = {GEMINI: until if until and until > now else now}
    for provider in ("codex", "claude-code"):
        result[provider] = usable_at(pool, provider, now) if isinstance(pool, dict) else None
    return result


def _usable(available: dict, now: datetime) -> list[tuple[str, str, str]]:
    return [spec for spec in ORDER if available[spec[0]] is not None and available[spec[0]] <= now]


def _next_try(available: dict, now: datetime) -> datetime:
    known = [at for at in available.values() if at is not None and at > now]
    return min(known) if known else now + RETRY_UNKNOWN


def _notify(bb: Callable, title: str, body: str, thread_id: str | None = None) -> None:
    args = ["push-notifications", "send", "--title", title, "--body", body]
    _try(bb, *args, *(["--thread", thread_id] if thread_id else []))


def _outage(
    bb: Callable,
    store: Store,
    providers: dict,
    available: dict,
    now: datetime,
    thread_id: str | None = None,
) -> bool:
    """Set or clear the outage flag. Return True if this call notified."""
    if _usable(available, now):
        if providers["outage_notified"]:
            providers["outage_notified"] = False
            store.save_providers(providers)
        return False
    if providers["outage_notified"]:
        return False
    providers["outage_notified"] = True
    store.save_providers(providers)
    _notify(
        bb,
        "All providers unavailable",
        f"Next check at {_iso(_next_try(available, now))}.",
        thread_id,
    )
    return True


# --- tick ------------------------------------------------------------------


def _label(record: dict) -> str:
    return f"#{record['issues'][0]}" if record["issues"] else record["work"]


def _succeeded_since(thread: dict, events: list[dict], since: datetime) -> bool:
    """True if a turn without errors completed after `since`."""
    errored = False
    for index, event in enumerate(events):
        kind = event.get("type")
        if kind == "turn/started":
            errored = False
        elif kind in ("provider/error", "system/error"):
            errored = True
        elif kind == "turn/completed":
            data = event.get("data") or {}
            at = event.get("createdAt")
            if (
                not errored
                and data.get("status") == "completed"
                and isinstance(at, (int, float))
                and at / 1000 > since.timestamp()
                # For Gemini a completed turn may itself be only a quota warning.
                and classify({**thread, "status": "idle"}, events[: index + 1]) is None
            ):
                return True
    return False


def _replacement_message(record: dict, reason: str) -> str:
    old = [entry["thread"] for entry in record["superseded"]]
    old.append(record["pending"]["from"])
    old = list(dict.fromkeys(old))
    issues = ", ".join(f"#{n}" for n in record["issues"]) or "none"
    return "\n".join([
        f"You are the replacement orchestrator for work {record['work']} (reason: {reason}).",
        f"Issues: {issues}",
        f"Previous chats: {', '.join(old)}",
        "",
        "Before making any change:",
        "1. Run `python -B -m orchestrator watch check` and follow its result.",
        "2. Read the previous chats' logs with `bb thread log <id> --all`.",
        "3. Reuse results from children that already finished. Wait for running children "
        "instead of starting them twice.",
        "4. Check the Issue worktree and current GitHub state before any remote write.",
        "5. Never repeat an uncertain remote write or create a second Issue, branch or PR "
        "for the same work.",
        "6. Count only approvals in messages the owner actually sent. Keep waiting for any "
        "pending approval or merge.",
        "7. Continue from the next unfinished step.",
    ])


class _Run:
    """One watchdog check."""

    def __init__(self, bb: Callable, store: Store, now: datetime, dry_run: bool):
        self.bb, self.store, self.now, self.dry_run = bb, store, now, dry_run
        self.providers = store.load_providers()
        self.lines: list[str] = []
        self.errors: list[str] = []
        self._pool: object = None

    def available(self) -> dict[str, datetime | None]:
        if self._pool is None:
            self._pool = self.bb("pool", "status")
        return _available(self._pool, self.providers, self.now)

    def close(self, record: dict) -> None:
        self.lines.append(f"{record['work']}: closed {record['thread']}")
        if self.dry_run:
            return
        record.update(closed=True, pending=None)
        self.store.save_record(record)
        self.store.log_action(self.now, "close", record["work"], record["thread"])

    def sweep(self, record: dict) -> None:
        """Finish and repeat the clean-up of superseded chats for 24 hours."""
        owner = record["thread"]
        for entry in record["superseded"]:
            at = _parse_iso(entry.get("at"))
            old = entry["thread"]
            if self.dry_run or old == owner or at is None or self.now - at >= SWEEP_WINDOW:
                continue
            _try(self.bb, "provider-retry", "cancel", old)
            self.move_children(record, old, owner)
            token = entry.get("token")
            meta = self.store.load_meta()
            if token and token not in meta["notified"]:
                meta["notified"].append(token)
                self.store.save_meta(meta)
                _notify(
                    self.bb,
                    f"Replaced chat for {_label(record)}",
                    f"New: {owner} ({entry.get('provider')}). Old: {old}.",
                    owner,
                )

    def move_children(self, record: dict, old: str, new: str) -> None:
        try:
            children = _list_threads(self.bb, "--parent-thread", old, "--include-hidden")
        except CALL_ERRORS:
            self.errors.append(f"{record['work']}: could not list children of {old}")
            return
        for child in children:
            child_id = child.get("id")
            if child.get("archivedAt") or not child_id or child_id == new:
                continue
            try:
                self.bb("thread", "update", child_id, "--parent-thread", new)
            except CALL_ERRORS:
                self.errors.append(f"{record['work']}: could not move child {child_id}")
                continue
            self.lines.append(f"{record['work']}: moved child {child_id} to {new}")

    def adopt(self, record: dict, old_thread: dict, rows: list[dict]) -> None:
        """Make the started replacement the owner."""
        pending = record["pending"]
        old, new = pending["from"], rows[0]["id"]
        action = f"switch {old} -> {new} ({rows[0].get('providerId')})"
        if self.dry_run:
            self.lines.append(f"{record['work']}: would {action}")
            return
        at = _iso(self.now)
        record["superseded"].append(
            {"thread": old, "at": at, "token": pending["token"],
             "provider": rows[0].get("providerId")}
        )
        # A late first start and its retry can both appear. Only one may act.
        for extra in rows[1:]:
            _try(self.bb, "thread", "stop", extra["id"])
            record["superseded"].append({"thread": extra["id"], "at": at})
        record["handovers"].append(at)
        record.update(thread=new, pending=None, episode={"key": None, "resumed_at": None})
        self.store.save_record(record)

        title = old_thread.get("title") or record["work"]
        if not title.startswith("[replaced]"):
            _try(self.bb, "thread", "update", old, "--title", f"[replaced] {title}")
        self.store.log_action(self.now, "switch", record["work"], new)
        self.lines.append(f"{record['work']}: {action}")
        self.sweep(record)

    def handover(self, record: dict, show: dict, reason: str, failed: str) -> None:
        work, old = record["work"], record["thread"]
        recent = [
            at for at in map(_parse_iso, record["handovers"])
            if at is not None and self.now - at < HANDOVER_WINDOW
        ]
        if len(recent) >= HANDOVER_LIMIT:
            self.stop_at_cap(record)
            return

        available = self.available()
        usable = _usable(available, self.now)
        if not usable:
            next_try = _iso(_next_try(available, self.now))
            line = f"{work}: outage, next try {next_try}"
            if self.dry_run:
                self.lines.append(line)
            elif _outage(self.bb, self.store, self.providers, available, self.now, old):
                self.store.log_action(self.now, "outage", work, old)
                self.lines.append(line)
            return
        if reason != "limit":
            usable.sort(key=lambda spec: spec[0] == failed)  # stable: keeps ORDER otherwise
        provider, model, reasoning = usable[0]
        if self.dry_run:
            self.lines.append(f"{work}: would switch {old} -> {provider}/{model} ({reasoning})")
            return

        # A retried start keeps the token, so a late first thread is still recognized.
        token = (record["pending"] or {}).get("token") or f"eb-{work}-{secrets.token_hex(4)}"
        record["pending"] = {
            "token": token, "from": old, "at": _iso(self.now),
            "reason": reason, "provider": failed,
        }
        self.store.save_record(record)

        _try(self.bb, "provider-retry", "cancel", old)
        _try(self.bb, "thread", "stop", old)
        queued = _try(self.bb, "thread", "queue", "list", old)
        for row in queued if isinstance(queued, list) else []:
            if row.get("id"):
                _try(self.bb, "thread", "queue", "delete", old, row["id"])

        thread = show["thread"]
        args = [
            "thread", "spawn",
            "--project", record["project"],
            "--provider", provider,
            "--model", model,
            "--reasoning-level", reasoning,
            "--title", f"{_label(record)} orchestrator [{token}]",
            "--prompt-file", "-",
        ]
        if thread.get("environmentId"):
            args += ["--environment", thread["environmentId"]]
        permission = (show.get("executionOptions") or {}).get("permissionMode")
        if permission:
            args += ["--permission-mode", permission]
        spawned = self.bb(
            *args, prompt=_replacement_message(record, reason), timeout=SLOW_CALL_TIMEOUT
        )
        if not isinstance(spawned, dict) or not spawned.get("id"):
            raise RuntimeError("bb thread spawn returned no id")
        self.adopt(record, thread, [{"id": spawned["id"], "providerId": provider}])

    def stop_at_cap(self, record: dict) -> None:
        work, old = record["work"], record["thread"]
        self.lines.append(f"{work}: stopped {old} (handover cap)")
        if self.dry_run:
            return
        record.update(stopped=True, pending=None)
        self.store.save_record(record)
        # Keyed on the last handover, so marking again does not notify twice.
        key = f"cap:{work}:{record['handovers'][-1]}"
        meta = self.store.load_meta()
        if key not in meta["notified"]:
            meta["notified"].append(key)
            self.store.save_meta(meta)
            _notify(
                self.bb,
                f"Handover cap reached for {_label(record)}",
                f"Automatic handover stopped for {old}.",
                old,
            )
        self.store.log_action(self.now, "stopped", work, old)

    def resume(self, record: dict, thread: dict, failure: Failure) -> None:
        work, thread_id = record["work"], record["thread"]
        self.lines.append(f"{work}: resume {thread_id} ({failure.provider})")
        if self.dry_run:
            return
        record["episode"] = {"key": failure.key, "resumed_at": _iso(self.now)}
        self.store.save_record(record)
        self.store.log_action(self.now, "resume", work, thread_id)
        failed_turn = thread.get("failedTurn")
        if failed_turn and failed_turn.get("retryQueued"):
            self.bb("provider-retry", "retry", thread_id)
        elif failed_turn:
            self.bb("thread", "retry", thread_id)
        else:
            self.bb("thread", "tell", thread_id, "--message-file", "-", prompt=RESUME_MESSAGE)

    def set_episode(self, record: dict, key: str | None, resumed_at: str | None) -> None:
        episode = {"key": key, "resumed_at": resumed_at}
        if record["episode"] != episode:
            record["episode"] = episode
            if not self.dry_run:
                self.store.save_record(record)

    def check(self, record: dict, treat_as_failed: bool) -> None:
        self.sweep(record)
        if record["stopped"]:
            return
        thread_id = record["thread"]
        try:
            show, thread = _show(self.bb, thread_id)
        except RuntimeError:
            if not _is_deleted(self.bb, record):
                raise
            show, thread = {}, {"deletedAt": True}

        pending = record["pending"]
        if pending:
            rows = [
                row for row in _list_threads(
                    self.bb, "--project", record["project"], "--include-hidden"
                )
                if row.get("id") != pending["from"] and pending["token"] in (row.get("title") or "")
            ]
            if rows:
                self.adopt(record, thread, rows)
                return
        if thread.get("archivedAt") or thread.get("deletedAt"):
            self.close(record)
            return
        if pending:
            # The old chat was stopped by us, so its log no longer says why it failed.
            at = _parse_iso(pending.get("at"))
            if at is None or self.now - at >= PENDING_TIMEOUT:
                self.handover(record, show, pending["reason"], pending["provider"])
            return

        status = thread.get("status")
        resumed_at = _parse_iso(record["episode"].get("resumed_at"))
        events: list[dict] = []
        meta = self.store.load_meta()
        if treat_as_failed:
            if status in BUSY:  # a replacement that has just started is not failed
                return
            failure: Failure | None = Failure(
                "error", thread.get("providerId") or "", "treat-as-failed",
                self.now - timedelta(minutes=15),
            )
        else:
            if status == "error" or (
                status == "idle"
                and thread.get("providerId") == GEMINI
                and (
                    record["episode"]["key"] is not None
                    or meta["seen"].get(thread_id) != thread.get("updatedAt")
                )
            ):
                events = _log(self.bb, thread_id)
            failure = classify(thread, events)

        if failure is None:
            if resumed_at is not None and status in BUSY:
                return
            self.set_episode(record, None, None)
            # Only healthy states are remembered; a failing chat is read every time.
            if not self.dry_run and meta["seen"].get(thread_id) != thread.get("updatedAt"):
                meta["seen"][thread_id] = thread.get("updatedAt")
                self.store.save_meta(meta)
            return

        if resumed_at is not None and _succeeded_since(thread, events, resumed_at):
            resumed_at = None
        self.set_episode(record, failure.key, _iso(resumed_at) if resumed_at else None)
        if _note_gemini(self.providers, failure) and not self.dry_run:
            self.store.save_providers(self.providers)

        decision = decide(failure, self.available(), resumed_at, self.now)
        if decision.action == "resume":
            self.resume(record, thread, failure)
        elif decision.action == "switch":
            reason = failure.kind
            if reason == "limit" and resumed_at is not None:
                reason = "resume-failed"
            self.handover(record, show, reason, failure.provider)


def tick(
    bb: Callable,
    store: Store,
    now: datetime,
    *,
    only: str | None = None,
    treat_as_failed: bool = False,
    dry_run: bool = False,
) -> list[str]:
    """Run one check over the open records and return what was done."""
    if treat_as_failed and not only:
        raise ValueError("--treat-as-failed requires --work")
    if dry_run:
        return _tick(bb, store, now, only, treat_as_failed, True)
    with store.lock(now):
        return _tick(bb, store, now, only, treat_as_failed, False)


def _tick(
    bb: Callable,
    store: Store,
    now: datetime,
    only: str | None,
    treat_as_failed: bool,
    dry_run: bool,
) -> list[str]:
    run = _Run(bb, store, now, dry_run)
    for record in store.load_records():
        if record["closed"] or (only is not None and record["work"] != only):
            continue
        try:
            run.check(record, treat_as_failed)
        except CALL_ERRORS as err:
            # One broken record must not leave the others unwatched.
            detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
            run.errors.append(f"{record['work']}: {detail}")
    if run.providers["outage_notified"] and not dry_run:
        available = run.available()
        if _usable(available, now):
            _outage(bb, store, run.providers, available, now)
    if run.errors:
        raise TickError("; ".join(run.errors), run.lines)
    return run.lines


# --- commands --------------------------------------------------------------


def _env_thread() -> str:
    return os.environ.get("BB_THREAD_ID", "").strip()


def _superseded(record: dict, thread_id: str) -> bool:
    return any(entry["thread"] == thread_id for entry in record["superseded"])


def _own_record(bb: Callable, records: list[dict], thread_id: str) -> dict | None:
    """The open record this chat owns, including a replacement not yet adopted."""
    open_records = [r for r in records if not r["closed"]]
    for record in open_records:
        if record["thread"] == thread_id:
            return record
    waiting = [r for r in open_records if r["pending"]]
    if waiting:
        title = _show(bb, thread_id)[1].get("title") or ""
        for record in waiting:
            if record["pending"]["token"] in title:
                return record
    return None


def _cmd_mark(bb: Callable, store: Store, args: argparse.Namespace) -> int:
    thread_id = _env_thread()
    project_id = os.environ.get("BB_PROJECT_ID", "").strip()
    if not thread_id or not project_id:
        print("mark requires BB_THREAD_ID and BB_PROJECT_ID", file=sys.stderr)
        return 5
    if _show(bb, thread_id)[1].get("parentThreadId"):
        print("refused: thread has a parent", file=sys.stderr)
        return 5

    now = _utc_now()
    with store.lock(now, LOCK_WAIT_SECONDS):
        records = store.load_records()
        for other in records:
            replaced = other["pending"] and other["pending"]["from"] == thread_id
            if not other["closed"] and (replaced or _superseded(other, thread_id)):
                print("refused: thread is superseded", file=sys.stderr)
                return 5
        record = _own_record(bb, records, thread_id)
        if args.issue is not None:
            for other in records:
                held = not other["closed"] and args.issue in other["issues"]
                if held and (record is None or other["work"] != record["work"]):
                    print(f"refused: issue #{args.issue} held by {other['work']}", file=sys.stderr)
                    return 5
        if record is None:
            record = _new_record(
                work=f"w-{secrets.token_hex(4)}", project=project_id, thread=thread_id
            )
        if args.issue is not None:
            record["issues"] = sorted({*record["issues"], args.issue})
        record["stopped"] = False
        store.save_record(record)
        store.log_action(now, "mark", record["work"], thread_id)
    print(record["work"])
    return 0


def _replaced(thread_id: str) -> int:
    print(f"replaced by {thread_id} @thread:{thread_id}")
    return 3


def _cmd_check(bb: Callable, store: Store) -> int:
    thread_id = _env_thread()
    if not thread_id:
        return 4
    records = sorted(store.load_records(), key=lambda r: r["closed"])
    for record in records:
        if not record["closed"] and record["thread"] == thread_id:
            if record["pending"]:
                print("replaced: the replacement chat is still starting; make no change")
                return 3
            return 0
    for record in records:
        if _superseded(record, thread_id):
            return _replaced(record["thread"])
    if not records:
        return 4
    title = _show(bb, thread_id)[1].get("title") or ""
    for record in records:
        if record["pending"] and record["pending"]["token"] in title:
            return 0
    for record in records:
        # A start that appeared after another one had already been adopted.
        if record["thread"] != thread_id and f"[eb-{record['work']}-" in title:
            return _replaced(record["thread"])
    return 4


def _cmd_done(bb: Callable, store: Store, args: argparse.Namespace) -> int:
    thread_id = _env_thread()
    if not thread_id:
        print("done requires BB_THREAD_ID", file=sys.stderr)
        return 1
    now = _utc_now()
    with store.lock(now, LOCK_WAIT_SECONDS):
        record = _own_record(bb, store.load_records(), thread_id)
        if record is None:
            return 0
        if record["pending"] and record["thread"] == thread_id:
            print("refused: this chat is being replaced", file=sys.stderr)
            return 3
        if args.issue is not None:
            record["issues"] = [n for n in record["issues"] if n != args.issue]
        else:
            if record["thread"] != thread_id:
                record["superseded"].append({"thread": record["thread"], "at": _iso(now)})
                record["thread"] = thread_id
            record.update(closed=True, pending=None)
        store.save_record(record)
        store.log_action(now, "done", record["work"], thread_id)
    return 0


def _cmd_diagnose(bb: Callable, store: Store, args: argparse.Namespace) -> int:
    now = _utc_now()
    resumed_at = _parse_iso(args.resumed_at)
    if args.resumed_at is not None and resumed_at is None:
        print("invalid --resumed-at timestamp", file=sys.stderr)
        return 1

    thread = _show(bb, args.thread)[1]
    events = _log(bb, args.thread) if thread.get("status") in ("error", "idle") else []
    failure = classify(thread, events)
    providers = store.load_providers()
    if _note_gemini(providers, failure):
        with store.lock(now, LOCK_WAIT_SECONDS):
            providers = store.load_providers()
            if _note_gemini(providers, failure):
                store.save_providers(providers)
    available = _available(bb("pool", "status"), providers, now)

    output = {
        "state": "ok",
        "kind": None,
        "provider": thread.get("providerId"),
        "action": "none",
        "until": None,
        "providers": {
            name: "unknown" if at is None else "usable" if at <= now else _iso(at)
            for name, at in available.items()
        },
    }
    if failure is None:
        kinds = [
            "stop" if (e.get("data") or {}).get("reason") == "manual-stop" else e.get("type")
            for e in events
            if e.get("type") in ("turn/started", "system/thread/interrupted")
        ]
        # An error status without a failure means a deliberate stop.
        if thread.get("status") == "error" or (kinds and kinds[-1] == "stop"):
            output["state"] = "stopped"
    else:
        if resumed_at is not None and _succeeded_since(thread, events, resumed_at):
            resumed_at = None
        decision = decide(failure, available, resumed_at, now)
        action, until = decision.action, decision.until
        if action == "switch" and not _usable(available, now):
            action, until = "outage", _next_try(available, now)
        output.update(
            state="failed",
            kind=failure.kind,
            provider=failure.provider,
            action=action,
            until=_iso(until) if until else None,
        )
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


def _cmd_outage(bb: Callable, store: Store) -> int:
    now = _utc_now()
    pool = bb("pool", "status")
    with store.lock(now, LOCK_WAIT_SECONDS):
        providers = store.load_providers()
        available = _available(pool, providers, now)
        _outage(bb, store, providers, available, now)
    usable = _usable(available, now)
    if usable:
        print(f"usable: {', '.join(spec[0] for spec in usable)}")
    else:
        print(_iso(_next_try(available, now)))
    return 0


def _cmd_status(store: Store) -> int:
    checkout = main_checkout()
    commit = _git(checkout, "rev-parse", "HEAD")
    origin = _git(checkout, "rev-parse", "origin/main")
    differs = "unknown" if not (commit and origin) else "yes" if commit != origin else "no"
    providers = store.load_providers()
    records = store.load_records()
    lines = [
        f"checkout: {(commit or 'unknown')[:9]} (differs from origin/main: {differs})",
        f"providers: gemini_until={providers['gemini_until'] or 'none'} "
        f"outage_notified={providers['outage_notified']}",
        f"records: {len(records)}",
    ]
    for record in records:
        state = "closed" if record["closed"] else "stopped" if record["stopped"] else "open"
        issues = ",".join(map(str, record["issues"])) or "-"
        pending = record["pending"]["token"] if record["pending"] else "-"
        lines.append(
            f"  {record['work']} [{state}] thread={record['thread']} issues={issues} "
            f"handovers={len(record['handovers'])} pending={pending}"
        )
    actions = store.load_meta()["actions"][-10:]
    if actions:
        lines.append("recent actions:")
        lines.extend(
            f"  {a.get('at')} {a.get('action')} work={a.get('work')} thread={a.get('thread')}"
            for a in actions
        )
    print("\n".join(lines))
    return 0


def _cmd_tick(bb: Callable, store: Store, args: argparse.Namespace) -> int:
    if args.treat_as_failed and not args.work:
        print("--treat-as-failed requires --work", file=sys.stderr)
        return 1
    try:
        lines = tick(
            bb, store, _utc_now(), only=args.work,
            treat_as_failed=args.treat_as_failed, dry_run=args.dry_run,
        )
    except LockBusyError:
        return 0  # an overlapping check is already doing the work
    except TickError as err:
        if err.lines:
            print("\n".join(err.lines))
        raise
    if lines:
        print("\n".join(lines))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m orchestrator watch", description=__doc__)
    sub = parser.add_subparsers(dest="subcommand", required=True)
    mark = sub.add_parser("mark", help="Mark the current main chat or attach an Issue")
    mark.add_argument("--issue", type=int)
    sub.add_parser("check", help="Check whether this chat may act")
    done = sub.add_parser("done", help="Remove an Issue or close the record")
    done.add_argument("--issue", type=int)
    diagnose = sub.add_parser("diagnose", help="Print the recovery decision for a thread")
    diagnose.add_argument("thread")
    diagnose.add_argument("--resumed-at")
    sub.add_parser("outage", help="Notify once when all three providers are unavailable")
    sub.add_parser("status", help="Show records, actions and checkout status")
    check = sub.add_parser("tick", help="Run one watchdog check")
    check.add_argument("--work")
    check.add_argument("--treat-as-failed", action="store_true")
    check.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str]) -> int:
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    store = Store(default_state_dir())
    bb = _default_bb
    handlers = {
        "mark": lambda: _cmd_mark(bb, store, args),
        "check": lambda: _cmd_check(bb, store),
        "done": lambda: _cmd_done(bb, store, args),
        "diagnose": lambda: _cmd_diagnose(bb, store, args),
        "outage": lambda: _cmd_outage(bb, store),
        "status": lambda: _cmd_status(store),
        "tick": lambda: _cmd_tick(bb, store, args),
    }
    try:
        return handlers[args.subcommand]()
    except CALL_ERRORS as err:
        # Other exception texts can hold local paths or raw output.
        detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
        print(f"watch error: {detail}", file=sys.stderr)
        return 1
