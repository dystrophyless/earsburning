"""Recovery watchdog records, diagnosis, handover and CLI commands."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from typing import Callable, Iterator

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from . import policy
from .watch_detect import Failure, classify, decide, feature_slug, usable_at

ORDER: tuple[tuple[str, str, str], ...] = (
    ("acp-antigravity", "gemini-helium", "medium"),
    ("codex", "gpt-6.2-sol", "low"),
    ("claude-code", "claude-sonnet-5-6", "medium"),
)
GEMINI = "acp-antigravity"

WAIT_ROLE = re.compile(r"[a-z][a-z-]*")
WAIT_KEY = re.compile(r"[a-z0-9][a-z0-9._:/-]{0,63}")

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
EPOCH = datetime.fromtimestamp(0, tz=timezone.utc)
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
        "superseded": [],  # {"thread", "at"} plus "token" and "provider"
        "handovers": [],  # ISO times
        "episode": {"key": None, "resumed_at": None, "retry_at": None},
        "pending": None,  # {"token", "from", "at", "reason", "provider", "tried"}
        "stopped": False,
        "closed": False,
        "waits": [],  # {"id", "kind": "issue" or "providers", ...}
        "pending_retry_cancels": [],  # thread IDs whose done-cleanup cancel must be retried
        "pending_issue_cancels": [],  # closed Issue numbers whose descendant retry discovery must be retried
        **values,
    }


def _unlink(path: Path) -> None:
    """Delete a file, waiting out a Windows reader that briefly holds it open."""
    for attempt in range(50):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.1)


@contextmanager
def _exclusive(path: Path, *, wait: float = 30.0) -> Iterator[None]:
    """An operating system lock, which a crashed process releases by itself."""
    handle = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        deadline = time.monotonic() + wait
        while True:
            try:
                if os.name == "nt":
                    msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockBusyError("Watchdog state lock is busy") from None
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == "nt":
                msvcrt.locking(handle, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(handle)


class Store:
    """JSON state with atomic writes and one stale-aware lock file."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.records_dir = self.root / "records"
        self.providers_path = self.root / "providers.json"
        self.meta_path = self.root / "meta.json"
        self.lock_path = self.root / "watchdog.lock"
        # Never deleted. Held while the lock file is judged, created or deleted.
        self.guard_path = self.root / "watchdog.guard"

    def _lock_is_stale(self, now: datetime) -> bool:
        at = _parse_iso(_read_dict(self.lock_path).get("at"))
        if at is None:
            try:
                at = datetime.fromtimestamp(self.lock_path.stat().st_mtime, tz=timezone.utc)
            except OSError:
                return False  # a missing lock is free to create, never to delete
        return now - at >= LOCK_STALE

    @contextmanager
    def lock(self, now: datetime | None = None, wait: float = 0) -> Iterator[None]:
        current = now or _utc_now()
        owner = secrets.token_hex(8)
        self.root.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + wait
        while not self._acquire(current, owner):
            if time.monotonic() >= deadline:
                raise LockBusyError("Watchdog state lock is busy")
            time.sleep(0.5)
        try:
            yield
        finally:
            self._release(owner)

    def _acquire(self, now: datetime, owner: str) -> bool:
        with _exclusive(self.guard_path):
            if self._lock_is_stale(now):
                _unlink(self.lock_path)
            try:
                handle = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except (FileExistsError, PermissionError):
                # Windows reports a file that is being deleted as a permission error.
                return False
            try:
                os.write(handle, json.dumps({"at": _iso(now), "owner": owner}).encode("utf8"))
            finally:
                os.close(handle)
            return True

    def _release(self, owner: str) -> None:
        """Delete the lock only if nobody has taken it over."""
        with _exclusive(self.guard_path):
            if _read_dict(self.lock_path).get("owner") == owner:
                _unlink(self.lock_path)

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
        return {
            "gemini_until": None,
            "gemini_guess": False,  # the warning gave no reset time
            "outage_notified": False,
            "outage_at": None,
            **_read_dict(self.providers_path),
        }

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
    providers.update(gemini_until=_iso(until), gemini_guess=failure.reset_hint is None)
    return True


def _pool(bb: Callable) -> object:
    """Pool status, or None so that Codex and Claude count as unknown."""
    try:
        return bb("pool", "status")
    except CALL_ERRORS:
        return None


def _modes(bb: Callable) -> dict[str, list]:
    rows = _try(bb, "provider", "list")
    return {
        row["id"]: (row.get("capabilities") or {}).get("permissionModes")
        or row.get("permissionModes")
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict) and row.get("id")
    }


def _unsafe_reason(bb: Callable, show: dict) -> str | None:
    modes = _modes(bb)
    if not modes:
        raise RuntimeError("bb provider list failed")
    provider = (show.get("thread") or {}).get("providerId")
    supported = modes.get(provider)
    if not isinstance(supported, list) or "auto" not in supported:
        return (
            f"refused: provider {provider or 'unknown'} does not offer the automatic check "
            "(auto); choose a model that has it and switch to auto"
        )
    mode = (show.get("executionOptions") or {}).get("permissionMode")
    if mode != "auto":
        shown = mode if isinstance(mode, str) and mode else "none"
        return f"refused: permission mode is {shown}; switch to the automatic check (auto)"
    return None


def unsafe_chat(bb: Callable, thread: str) -> str | None:
    """Return what must change if the chat is unsafe as a receiving or feature chat."""
    show, _ = _show(bb, thread)
    return _unsafe_reason(bb, show)


def _available(pool: object, providers: dict, now: datetime) -> dict[str, datetime | None]:
    until = _parse_iso(providers.get("gemini_until"))
    result: dict[str, datetime | None] = {GEMINI: until if until and until > now else now}
    for provider in ("codex", "claude-code"):
        result[provider] = usable_at(pool, provider, now) if isinstance(pool, dict) else None
    return result


def _usable(available: dict, now: datetime) -> list[tuple[str, str, str]]:
    return [
        spec for spec in ORDER
        if available.get(spec[0]) is not None and available[spec[0]] <= now
    ]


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
    """Flag an outage once. Return True if this call flagged it."""
    if providers["outage_notified"]:
        return False
    providers.update(outage_notified=True, outage_at=_iso(now))
    store.save_providers(providers)
    return True


def _confirmed_usable(providers: dict, available: dict, now: datetime) -> bool:
    """A usable provider that is more than an expired Gemini guess."""
    return any(
        spec[0] != GEMINI or not providers["gemini_guess"] for spec in _usable(available, now)
    )


def _clear_outage(store: Store, providers: dict) -> None:
    providers.update(outage_notified=False, outage_at=None)
    store.save_providers(providers)


# --- tick ------------------------------------------------------------------


def _label(record: dict) -> str:
    return f"#{record['issues'][0]}" if record["issues"] else record["work"]


def _succeeded_since(
    thread: dict, events: list[dict], since: datetime, *, started: bool = False
) -> bool:
    """True if a turn without errors completed (or also started) after `since`."""
    errored = False
    began = 0
    for index, event in enumerate(events):
        kind = event.get("type")
        if kind == "turn/started":
            errored = False
            began = event.get("createdAt") or 0
        elif kind in ("provider/error", "system/error"):
            errored = True
        elif kind == "turn/completed":
            data = event.get("data") or {}
            at = event.get("createdAt")
            if (
                not errored
                and data.get("status") == "completed"
                and isinstance(at, (int, float))
                and (began if started else at) / 1000 > since.timestamp()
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
    lines = [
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
        "6. Count only approvals and owner decisions in messages the owner actually sent. "
        "Keep waiting for a pending owner decision. Merge when the merge rule in "
        "docs/agents/PROCESS.md passes.",
        '7. Run `bb push-notifications thread "$BB_THREAD_ID" --level input-only`.',
        "8. Continue from the next unfinished step.",
    ]
    return "\n".join(lines)


class _Run:
    """One watchdog check."""

    def __init__(self, bb: Callable, store: Store, now: datetime, dry_run: bool):
        self.bb, self.store, self.now, self.dry_run = bb, store, now, dry_run
        self.providers = store.load_providers()
        self.lines: list[str] = []
        self.errors: list[str] = []
        self._pool: object = None
        self._pool_read = False

    def available(self) -> dict[str, datetime | None]:
        if not self._pool_read:
            self._pool, self._pool_read = _pool(self.bb), True
            if self._pool is None:
                self.errors.append("bb pool status failed")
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
            if token:
                self.record_once(token)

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
        record.update(thread=new, pending=None, episode=_new_record()["episode"])
        self.store.save_record(record)

        title = old_thread.get("title") or record["work"]
        if not title.startswith("[replaced]"):
            _try(self.bb, "thread", "update", old, "--title", f"[replaced] {title}")
        self.store.log_action(self.now, "switch", record["work"], new)
        self.lines.append(f"{record['work']}: {action}")
        self.sweep(record)

    def auto_only(self, available: dict) -> dict:
        """Receiving chats may only run where bb offers automatic permission review."""
        modes = _modes(self.bb)
        if not modes:  # unknown is not the same as unsupported
            raise RuntimeError("bb provider list failed")
        return {name: at for name, at in available.items() if "auto" in (modes.get(name) or [])}

    def handover(self, record: dict, show: dict, reason: str, failed: str) -> None:
        work, old = record["work"], record["thread"]
        recent = [
            at for at in map(_parse_iso, record["handovers"])
            if at is not None and self.now - at < HANDOVER_WINDOW
        ]
        if len(recent) >= HANDOVER_LIMIT:
            self.stop_at_cap(record)
            return

        available = self.auto_only(self.available())
        usable = _usable(available, self.now)
        pending = record["pending"] or {}
        if not usable:
            self.wait_out_outage(record, show["thread"], available)
            return
        if reason != "limit":
            usable.sort(key=lambda spec: spec[0] == failed)  # stable: keeps ORDER otherwise

        tried = list(pending.get("tried") or [])
        fresh = [spec for spec in usable if spec[0] not in tried]
        exhausted = not fresh
        if exhausted:
            tried, fresh = [], usable
        provider, model, reasoning = fresh[0]
        if self.dry_run:
            self.lines.append(f"{work}: would switch {old} -> {provider}/{model} ({reasoning})")
            return

        # A retried start keeps the token, so a late first thread is still recognized.
        token = pending.get("token") or f"eb-{work}-{secrets.token_hex(4)}"
        record["pending"] = {
            "token": token, "from": old, "at": _iso(self.now),
            "reason": reason, "provider": failed, "tried": [*tried, provider],
        }
        self.store.save_record(record)
        if exhausted:
            self.record_once(f"tried:{token}")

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
            "--permission-mode", "auto",
            "--prompt-file", "-",
        ]
        if thread.get("environmentId"):
            args += ["--environment", thread["environmentId"]]
        try:
            spawned = self.bb(
                *args, prompt=_replacement_message(record, reason), timeout=SLOW_CALL_TIMEOUT
            )
        except CALL_ERRORS:
            raise RuntimeError(f"bb thread spawn failed for {provider}") from None
        if not isinstance(spawned, dict) or not spawned.get("id"):
            raise RuntimeError(f"bb thread spawn returned no id for {provider}")
        self.adopt(record, thread, [{"id": spawned["id"], "providerId": provider}])

    def wait_out_outage(self, record: dict, thread: dict, available: dict) -> None:
        """Flag the outage once, then retry the existing chat until a provider is usable."""
        work, thread_id = record["work"], record["thread"]
        next_try = _next_try(available, self.now)
        line = f"{work}: outage, next try {_iso(next_try)}"
        if self.dry_run:
            self.lines.append(line)
            return
        if self.flag_wait(record, available):
            self.store.log_action(self.now, "outage", work, thread_id)
            self.lines.append(line)
        if record["pending"]:
            return  # the old chat is already superseded; a later check starts its replacement
        retry_at = _parse_iso(record["episode"].get("retry_at"))
        if retry_at is not None and self.now < retry_at:
            return
        # A provider without a known reset may return at any time.
        if None in available.values():
            next_try = min(next_try, self.now + RETRY_UNKNOWN)
        record["episode"]["retry_at"] = _iso(next_try)
        self.store.save_record(record)
        if retry_at is None:
            return
        self.lines.append(f"{work}: retry {thread_id} during outage")
        self.store.log_action(self.now, "retry", work, thread_id)
        self.send_retry(thread, thread_id)

    def flag_wait(self, record: dict, available: dict) -> bool:
        """Flag once that the work waits. Return True if this call flagged it."""
        work, thread_id = record["work"], record["thread"]
        # A receiving chat can wait while a non-auto provider is still usable.
        if _usable(self.available(), self.now):
            return self.record_once(f"wait:{work}:{record['episode']['key']}")
        return _outage(self.bb, self.store, self.providers, available, self.now, thread_id)

    def record_once(self, key: str) -> bool:
        meta = self.store.load_meta()
        if key in meta["notified"]:
            return False
        meta["notified"].append(key)
        self.store.save_meta(meta)
        return True

    def notify_once(self, key: str, title: str, body: str, thread_id: str) -> bool:
        if not self.record_once(key):
            return False
        _notify(self.bb, title, body, thread_id)
        return True

    def send_retry(self, thread: dict, thread_id: str) -> None:
        failed_turn = thread.get("failedTurn")
        if failed_turn and failed_turn.get("retryQueued"):
            self.bb("provider-retry", "retry", thread_id)
        elif failed_turn:
            self.bb("thread", "retry", thread_id)
        else:
            self.bb("thread", "tell", thread_id, "--message-file", "-", prompt=RESUME_MESSAGE)

    def stop_at_cap(self, record: dict) -> None:
        work, old = record["work"], record["thread"]
        self.lines.append(f"{work}: stopped {old} (handover cap)")
        if self.dry_run:
            return
        record.update(stopped=True, pending=None)
        self.store.save_record(record)
        # Keyed on the last handover, so marking again does not notify twice.
        self.notify_once(
            f"cap:{work}:{record['handovers'][-1]}",
            f"Handover cap reached for {_label(record)}",
            "3 replacements in 24h still fail. Options: (1) wait 24h and retry: free, slower; "
            "(2) cancel: free, work stays unfinished. Recommended: 1. Reply in that chat.",
            old,
        )
        self.store.log_action(self.now, "stopped", work, old)

    def resume(self, record: dict, thread: dict, failure: Failure) -> None:
        work, thread_id = record["work"], record["thread"]
        self.lines.append(f"{work}: resume {thread_id} ({failure.provider})")
        if self.dry_run:
            return
        record["episode"] = {"key": failure.key, "resumed_at": _iso(self.now), "retry_at": None}
        self.store.save_record(record)
        self.store.log_action(self.now, "resume", work, thread_id)
        self.send_retry(thread, thread_id)

    def set_episode(self, record: dict, key: str | None, resumed_at: str | None) -> None:
        retry_at = record["episode"].get("retry_at") if key is not None else None
        episode = {"key": key, "resumed_at": resumed_at, "retry_at": retry_at}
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
            outage = self.providers["outage_notified"]
            if status == "error" or (status == "idle" and outage):
                events = _log(self.bb, thread_id)
            failure = classify(thread, events)
            # A turn begun after the outage was flagged shows that it is over.
            since = _parse_iso(self.providers["outage_at"]) or EPOCH
            if outage and not self.dry_run and _succeeded_since(
                thread, events, since, started=True
            ):
                _clear_outage(self.store, self.providers)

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


def _retry_entries(payload: object) -> dict[str, set[str]]:
    """Map thread_id -> set of retry IDs from bb provider-retry status --json output."""
    items = (
        payload.get("retries", [])
        if isinstance(payload, dict)
        else payload
        if isinstance(payload, list)
        else []
    )
    found: dict[str, set[str]] = {}
    for item in items:
        if isinstance(item, str) and item:
            found.setdefault(item, set()).add("")
        elif isinstance(item, dict):
            tid = item.get("threadId") or item.get("thread_id")
            if isinstance(tid, str) and tid:
                rid = item.get("id") if isinstance(item.get("id"), str) else ""
                found.setdefault(tid, set()).add(rid)
    return found


def _retry_thread_ids(payload: object) -> set[str]:
    """Extract thread IDs from bb provider-retry status --json output ({retries: [{id, threadId, sendAt}]})."""
    return set(_retry_entries(payload))


def _global_provider_retries(bb: Callable) -> tuple[bool, object]:
    """Query bb provider-retry status across all threads regardless of BB_THREAD_ID.

    Returns (True, payload) on a valid {retries: [...]} response, else (False, error_detail).
    """
    saved = os.environ.pop("BB_THREAD_ID", None)
    try:
        payload = bb("provider-retry", "status")
    except CALL_ERRORS as err:
        detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
        return False, detail
    finally:
        if saved is not None:
            os.environ["BB_THREAD_ID"] = saved
    if not isinstance(payload, dict) or not isinstance(payload.get("retries"), list):
        return False, "unexpected provider-retry status shape"
    return True, payload


def _parse_pending_cancels(raw: object) -> list[dict[str, str]]:
    """Normalize persisted pending_retry_cancels entries to [{'thread': tid, 'retry_id': rid}]."""
    out: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if isinstance(item, str) and item:
            out.append({"thread": item, "retry_id": ""})
        elif isinstance(item, dict) and isinstance(item.get("thread"), str) and item["thread"]:
            rid = item.get("retry_id") if isinstance(item.get("retry_id"), str) else ""
            out.append({"thread": item["thread"], "retry_id": rid})
    return out


def _descendants(rows: list[dict], roots: set[str]) -> set[str]:
    """Return all descendant thread IDs reachable from roots via parentThreadId."""
    children_by_parent: dict[str, list[str]] = {}
    for row in rows:
        parent = row.get("parentThreadId")
        tid = row.get("id")
        if isinstance(parent, str) and isinstance(tid, str):
            children_by_parent.setdefault(parent, []).append(tid)
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        cur = stack.pop()
        for child in children_by_parent.get(cur, ()):
            if child not in seen and child not in roots:
                seen.add(child)
                stack.append(child)
    return seen


def _has_retry_signal(row: dict) -> bool:
    ft = row.get("failedTurn")
    if isinstance(ft, dict) and ft.get("retryQueued"):
        return True
    runtime = row.get("runtime")
    return bool(
        row.get("status") == "error"
        or (isinstance(runtime, dict) and runtime.get("failure"))
    )


def _zombie_retry_candidates(
    records: list[dict],
    rows: list[dict],
    only: str | None,
    failed_projects: set[str] | None = None,
) -> tuple[dict[str, str], set[str], dict[str, tuple[str, set[str]]], dict[tuple[str, int], set[str]]]:
    """Return (zombie_candidates, live_open, explicit_map {tid: (work, retry_ids)}, issue_targets)."""
    failed = failed_projects or set()
    row_by_id = {r["id"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)}
    live_open: set[str] = set()
    for rec in records:
        if not rec["closed"] and rec.get("thread"):
            root_id = rec["thread"]
            root_row = row_by_id.get(root_id)
            if rec.get("project") in failed or (
                root_row is not None and not (root_row.get("archivedAt") or root_row.get("deletedAt"))
            ):
                live_open.add(root_id)
            sup = {
                e["thread"]
                for e in rec.get("superseded", [])
                if isinstance(e, dict) and e.get("thread")
            }
            for child in _descendants(rows, {root_id, *sup}):
                row = row_by_id.get(child)
                if row and not (row.get("archivedAt") or row.get("deletedAt")):
                    live_open.add(child)

    candidates: dict[str, str] = {}
    explicit_map: dict[str, tuple[str, set[str]]] = {}
    issue_targets: dict[tuple[str, int], set[str]] = {}
    for rec in records:
        if only is not None and rec["work"] != only:
            continue
        superseded = {
            e["thread"]
            for e in rec.get("superseded", [])
            if isinstance(e, dict) and e.get("thread")
        }
        for entry in _parse_pending_cancels(rec.get("pending_retry_cancels")):
            tid, rid = entry["thread"], entry["retry_id"]
            if rid or tid not in live_open:
                candidates[tid] = rec["work"]
                work_entry = explicit_map.setdefault(tid, (rec["work"], set()))
                work_entry[1].add(rid)
        rec_roots = {rec["thread"], *superseded}
        open_issues = set(rec.get("issues") or [])
        if not rec["closed"]:
            for closed_issue in rec.get("pending_issue_cancels") or []:
                if isinstance(closed_issue, int) and closed_issue not in open_issues:
                    found_desc = _issue_descendants(rows, rec_roots, row_by_id, closed_issue)
                    issue_targets[(rec["work"], closed_issue)] = found_desc
                    for tid in found_desc:
                        candidates[tid] = rec["work"]
                        work_entry = explicit_map.setdefault(tid, (rec["work"], set()))
                        work_entry[1].add("")
        if rec["closed"]:
            for tid in rec_roots | _descendants(rows, rec_roots):
                if tid not in live_open:
                    candidates[tid] = rec["work"]
        else:
            root_id = rec.get("thread")
            root_row = row_by_id.get(root_id) if root_id else None
            if (
                root_id
                and root_id not in live_open
                and root_row is not None
                and (root_row.get("archivedAt") or root_row.get("deletedAt"))
            ):
                candidates[root_id] = rec["work"]
            for tid in superseded:
                if tid not in live_open:
                    candidates[tid] = rec["work"]
            for child in _descendants(rows, rec_roots):
                row = row_by_id.get(child)
                if child not in live_open and (
                    row is None or row.get("archivedAt") or row.get("deletedAt")
                ):
                    candidates[child] = rec["work"]

    if only is None:
        for tid, row in row_by_id.items():
            if tid not in live_open and (row.get("archivedAt") or row.get("deletedAt")):
                candidates.setdefault(tid, "archived")
    return candidates, live_open, explicit_map, issue_targets


def _confirm_deleted_or_archived(bb: Callable, tid: str) -> str | None:
    """Confirm across all projects whether tid is deleted or archived; preserve unknown states."""
    try:
        found = _list_threads(bb, "--thread", tid, "--include-hidden", "--include-archived")
    except CALL_ERRORS:
        return None
    row = next((r for r in found if isinstance(r, dict) and r.get("id") == tid), None)
    if row is None:
        return "deleted"
    if row.get("deletedAt"):
        return "deleted"
    if row.get("archivedAt"):
        return "archived"
    return None


def _pending_retries_for(
    bb: Callable,
    candidates: dict[str, str],
    row_by_id: dict[str, dict],
    live_open: set[str],
    only: str | None,
    explicit_map: dict[str, tuple[str, set[str]]],
    scoped_roots: dict[str, str],
) -> tuple[dict[str, str], dict[str, set[str]] | None, str | None]:
    """Return ({tid: work} to cancel, confirmed {tid: {retry_ids}} or None on error, status_err)."""
    to_cancel: dict[str, str] = {}
    for tid, work in candidates.items():
        if tid in live_open:
            continue
        row = row_by_id.get(tid) or {}
        if isinstance(row.get("failedTurn"), dict) and row["failedTurn"].get("retryQueued"):
            to_cancel[tid] = work

    status_ok, payload = _global_provider_retries(bb)
    if not status_ok:
        return to_cancel, None, str(payload)

    pending_map = _retry_entries(payload)
    for tid, current_rids in pending_map.items():
        if tid in explicit_map:
            work, allowed_rids = explicit_map[tid]
            specific = {r for r in allowed_rids if r}
            if specific:
                if current_rids & specific:
                    to_cancel[tid] = work
            else:
                to_cancel[tid] = work
            continue
        if tid in live_open:
            continue
        if tid in candidates:
            to_cancel[tid] = candidates[tid]
        elif tid not in row_by_id and (only is None or tid in scoped_roots):
            kind = _confirm_deleted_or_archived(bb, tid)
            if kind:
                to_cancel[tid] = scoped_roots.get(tid, kind)
    return to_cancel, pending_map, None


def _persist_sweep_updates(
    run: _Run,
    records: list[dict],
    only: str | None,
    cancelled_tids: set[str],
    failed_cancels: set[str],
    issue_targets: dict[tuple[str, int], set[str]],
    failed_projects: set[str],
    pending_map: dict[str, set[str]] | None,
) -> None:
    """Persist cleared retry/issue cleanup markers after a non-dry-run zombie sweep."""
    for rec in records:
        if only is not None and rec["work"] != only:
            continue
        changed = False
        old_entries = _parse_pending_cancels(rec.get("pending_retry_cancels"))
        new_entries: list[dict[str, str]] = []
        for entry in old_entries:
            tid, rid = entry["thread"], entry["retry_id"]
            if tid in cancelled_tids:
                continue
            if pending_map is not None:
                cur_rids = pending_map.get(tid, set())
                if not cur_rids or (rid and rid not in cur_rids):
                    continue  # old retry is already gone or replaced by a newer retry
            new_entries.append(entry)
        if new_entries != rec.get("pending_retry_cancels", []):
            rec["pending_retry_cancels"] = new_entries
            changed = True

        old_issues = list(rec.get("pending_issue_cancels") or [])
        if old_issues and pending_map is not None and rec.get("project") not in failed_projects:
            for closed_issue in old_issues:
                still_failed = issue_targets.get((rec["work"], closed_issue), set()) & failed_cancels
                for tid in sorted(still_failed):
                    for rid in sorted(pending_map.get(tid) or {""}):
                        item = {"thread": tid, "retry_id": rid}
                        if item not in new_entries:
                            new_entries.append(item)
            rec["pending_retry_cancels"] = new_entries
            rec["pending_issue_cancels"] = []
            changed = True
        if changed:
            run.store.save_record(rec)


def _sweep_zombie_retries(
    run: _Run,
    records: list[dict],
    only: str | None,
    *,
    known_rows: list[dict] | None = None,
) -> None:
    """Cancel pending provider retries on archived, deleted, superseded, or closed-work threads."""
    if only is not None and not any(r["work"] == only for r in records):
        return
    rows: list[dict] = [r for r in (known_rows or []) if isinstance(r, dict)]
    seen_projects = {r.get("projectId") for r in rows if isinstance(r.get("projectId"), str)}
    failed_projects: set[str] = set()
    all_projects = sorted(
        {r["project"] for r in records if r.get("project") and (only is None or r["work"] == only)}
    )
    for project in all_projects:
        if project in seen_projects:
            continue
        try:
            listed = _list_threads(
                run.bb, "--project", project, "--include-hidden", "--include-archived"
            )
        except CALL_ERRORS:
            failed_projects.add(project)
            continue
        rows.extend(r for r in listed if isinstance(r, dict))

    candidates, live_open, explicit_map, issue_targets = _zombie_retry_candidates(
        records, rows, only, failed_projects
    )
    scoped_roots = {
        rec["thread"]: rec["work"]
        for rec in records
        if rec.get("thread") and (only is None or rec["work"] == only)
    }
    row_by_id = {r["id"]: r for r in rows if isinstance(r.get("id"), str)}
    pending, pending_map, status_err = _pending_retries_for(
        run.bb, candidates, row_by_id, live_open, only, explicit_map, scoped_roots
    )
    if status_err and (explicit_map or candidates):
        run.errors.append(f"zombie-retries: provider-retry status: {status_err}")

    cancelled_tids: set[str] = set()
    failed_cancels: set[str] = set()
    for tid in sorted(pending):
        work = pending[tid]
        if run.dry_run:
            run.lines.append(f"{work}: would cancel zombie retry {tid}")
            continue
        try:
            run.bb("provider-retry", "cancel", tid)
        except CALL_ERRORS as err:
            failed_cancels.add(tid)
            detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
            run.errors.append(f"{work}: cancel zombie retry {tid}: {detail}")
            continue
        cancelled_tids.add(tid)
        run.store.log_action(run.now, "cancel-zombie-retry", work, tid)
        run.lines.append(f"{work}: cancelled zombie retry {tid}")

    if not run.dry_run and records:
        _persist_sweep_updates(
            run,
            records,
            only,
            cancelled_tids,
            failed_cancels,
            issue_targets,
            failed_projects,
            pending_map,
        )


def _leading_issue_number(title: str) -> int | None:
    """Return the canonical Issue number from a leading '#N' title prefix, or None."""
    match = re.match(r"^\s*#(\d+)\b", title)
    return int(match.group(1)) if match else None


def _issue_descendants(
    rows: list[dict],
    roots: set[str],
    row_by_id: dict[str, dict],
    issue: int,
) -> set[str]:
    """Traverse top-down from record roots, collecting #issue subtrees and pruning competing Issues."""
    children_by_parent: dict[str, list[str]] = {}
    for row in rows:
        parent = row.get("parentThreadId")
        tid = row.get("id")
        if isinstance(parent, str) and isinstance(tid, str):
            children_by_parent.setdefault(parent, []).append(tid)

    selected: set[str] = set()
    visited: set[str] = set(roots)
    stack: list[tuple[str, int | None]] = [(root, None) for root in roots]
    while stack:
        cur, inherited = stack.pop()
        for child in children_by_parent.get(cur, ()):
            if child in visited:
                continue
            visited.add(child)
            title = str((row_by_id.get(child) or {}).get("title") or "")
            own = _leading_issue_number(title)
            owner = own if own is not None else inherited
            if owner == issue:
                selected.add(child)
            stack.append((child, owner))
    return selected


def _cancel_done_retries(
    bb: Callable, store: Store, record: dict, now: datetime, *, issue: int | None
) -> bool:
    """Cancel pending retries on descendants when work/Issue finishes; persist failures for tick.

    Returns True if discovery and all targeted cancellations succeeded, False otherwise.
    """
    project = record.get("project")
    if not project:
        return True
    try:
        listed = _list_threads(bb, "--project", project, "--include-hidden", "--include-archived")
    except CALL_ERRORS as err:
        detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
        print(f"warning: failed to list threads for retry cleanup: {detail}", file=sys.stderr)
        return False

    rows = [r for r in listed if isinstance(r, dict)]
    roots = {
        record["thread"],
        *(e["thread"] for e in record.get("superseded", []) if isinstance(e, dict) and e.get("thread")),
    }
    row_by_id = {r["id"]: r for r in rows if isinstance(r.get("id"), str)}
    if issue is not None:
        targets = _issue_descendants(rows, roots, row_by_id, issue)
    else:
        targets = _descendants(rows, roots)

    if not targets:
        if issue is not None and issue in (record.get("pending_issue_cancels") or []):
            record["pending_issue_cancels"] = [
                n for n in record["pending_issue_cancels"] if n != issue
            ]
            store.save_record(record)
        elif issue is None and (record.get("pending_issue_cancels") or []):
            record["pending_issue_cancels"] = []
            store.save_record(record)
        return True

    status_ok, payload = _global_provider_retries(bb)
    if not status_ok:
        print(f"warning: failed to query provider-retry status: {payload}", file=sys.stderr)
        return False

    pending_map = _retry_entries(payload)
    to_cancel: set[str] = set()
    for tid in targets:
        row = row_by_id.get(tid) or {}
        ft = row.get("failedTurn")
        if tid in pending_map or (isinstance(ft, dict) and ft.get("retryQueued")):
            to_cancel.add(tid)

    pending_cancels = _parse_pending_cancels(record.get("pending_retry_cancels"))
    ok = True
    for tid in sorted(to_cancel):
        try:
            bb("provider-retry", "cancel", tid)
        except CALL_ERRORS as err:
            ok = False
            for rid in sorted(pending_map.get(tid) or {""}):
                item = {"thread": tid, "retry_id": rid}
                if item not in pending_cancels:
                    pending_cancels.append(item)
            detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
            print(f"warning: failed to cancel retry for {tid}: {detail}", file=sys.stderr)
            continue
        pending_cancels = [e for e in pending_cancels if e["thread"] != tid]
        store.log_action(now, "cancel-zombie-retry", record["work"], tid)

    # Discovery succeeded; exact failed targets (if any) are now persisted in pending_retry_cancels.
    changed = pending_cancels != _parse_pending_cancels(record.get("pending_retry_cancels"))
    if changed:
        record["pending_retry_cancels"] = pending_cancels
    if issue is not None and issue in (record.get("pending_issue_cancels") or []):
        record["pending_issue_cancels"] = [
            n for n in record["pending_issue_cancels"] if n != issue
        ]
        changed = True
    elif issue is None and (record.get("pending_issue_cancels") or []):
        record["pending_issue_cancels"] = []
        changed = True
    if changed:
        store.save_record(record)
    return ok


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
    if not treat_as_failed:
        all_records = store.load_records()
        helper_rows: list[dict] = []
        try:
            from . import watch_helpers

            helper_rows = watch_helpers.run_helpers(run, all_records, only=only) or []
        except Exception as err:  # a fault here must not undo or hide recovery
            detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
            run.errors.append(f"helpers: {detail}")
        try:
            _sweep_zombie_retries(run, all_records, only=only, known_rows=helper_rows)
        except Exception as err:  # zombie cleanup must not break recovery
            detail = str(err) if isinstance(err, RuntimeError) else type(err).__name__
            run.errors.append(f"zombie-retries: {detail}")
    # With no open chat there is no turn to wait for.
    if (
        run.providers["outage_notified"]
        and not dry_run
        and all(record["closed"] for record in store.load_records())
        and _confirmed_usable(run.providers, run.available(), now)
    ):
        _clear_outage(store, run.providers)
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
    show, thread = _show(bb, thread_id)
    if thread.get("parentThreadId"):
        print("refused: thread has a parent", file=sys.stderr)
        return 5
    unsafe = _unsafe_reason(bb, show)
    if unsafe:
        print(unsafe, file=sys.stderr)
        return 6

    now = _utc_now()
    with store.lock(now, LOCK_WAIT_SECONDS):
        records = store.load_records()
        for other in records:
            replaced = other["pending"] and other["pending"]["from"] == thread_id
            if not other["closed"] and (replaced or _superseded(other, thread_id)):
                print("refused: thread is superseded", file=sys.stderr)
                return 5
        record = _own_record(bb, records, thread_id)
        title = thread.get("title") or ""
        for other in records:
            mine = record is not None and other["work"] == record["work"]
            if not other["closed"] and not mine and f"[eb-{other['work']}-" in title:
                print(f"refused: this chat was started for {other['work']}", file=sys.stderr)
                return 5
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
            if args.issue in (record.get("pending_issue_cancels") or []):
                record["pending_issue_cancels"] = [
                    n for n in record["pending_issue_cancels"] if n != args.issue
                ]
        record["stopped"] = False
        store.save_record(record)
        store.log_action(now, "mark", record["work"], thread_id)
    print(record["work"])
    return 0


def _replaced(thread_id: str) -> int:
    print(f"replaced by {thread_id} @thread:{thread_id}")
    return 3


def _check_safe(bb: Callable, thread_id: str, code: int, show: dict | None = None) -> int:
    reason = _unsafe_reason(bb, show) if show is not None else unsafe_chat(bb, thread_id)
    if reason:
        print(reason)
        return 6
    return code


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
            return _check_safe(bb, thread_id, 0)
    for record in records:
        if _superseded(record, thread_id):
            return _replaced(record["thread"])
    if not records:
        return _check_safe(bb, thread_id, 4)
    show, thread = _show(bb, thread_id)
    title = thread.get("title") or ""
    for record in records:
        if record["pending"] and record["pending"]["token"] in title:
            return _check_safe(bb, thread_id, 0, show)
    for record in records:
        # A start that appeared after another one had already been adopted.
        if record["thread"] != thread_id and f"[eb-{record['work']}-" in title:
            return _replaced(record["thread"])
    return _check_safe(bb, thread_id, 4, show)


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
            pending_issues = list(record.get("pending_issue_cancels") or [])
            if args.issue not in pending_issues:
                pending_issues.append(args.issue)
            record["pending_issue_cancels"] = pending_issues
        else:
            if record["thread"] != thread_id:
                record["superseded"].append({"thread": record["thread"], "at": _iso(now)})
                record["thread"] = thread_id
            record.update(closed=True, pending=None)
        store.save_record(record)
        store.log_action(now, "done", record["work"], thread_id)
        cleaned = _cancel_done_retries(bb, store, record, now, issue=args.issue)
    return 0 if cleaned else 1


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
    available = _available(_pool(bb), providers, now)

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
    pool = _pool(bb)
    with store.lock(now, LOCK_WAIT_SECONDS):
        providers = store.load_providers()
        available = _available(pool, providers, now)
        if not _usable(available, now):
            _outage(bb, store, providers, available, now)
        elif providers["outage_notified"] and _confirmed_usable(providers, available, now):
            _clear_outage(store, providers)
    usable = _usable(available, now)
    if usable:
        print(f"usable: {', '.join(spec[0] for spec in usable)}")
    else:
        print(_iso(_next_try(available, now)))
    return 0


def _wait_issue(bb: Callable, store: Store, thread_id: str, issue: int) -> int:
    now = _utc_now()
    with store.lock(now, LOCK_WAIT_SECONDS):
        records = store.load_records()
        record = _own_record(bb, records, thread_id)
        if record is None:
            print("refused: not a marked receiving chat", file=sys.stderr)
            return 5
        if record["pending"] and record["thread"] == thread_id:
            print("refused: this chat is being replaced", file=sys.stderr)
            return 5
        if issue in record["issues"]:
            print(f"refused: this chat holds #{issue}", file=sys.stderr)
            return 5
        if not any(not r["closed"] and issue in r["issues"] for r in records):
            print(f"#{issue} is not held; check it now")
            return 0
        if not any(w.get("kind") == "issue" and w.get("issue") == issue for w in record["waits"]):
            record["waits"].append({"id": secrets.token_hex(8), "kind": "issue", "issue": issue})
            store.save_record(record)
    print(f"waiting for #{issue}")
    return 0


def _wait_record(bb: Callable, records: list[dict], thread_id: str) -> tuple[dict | None, str]:
    """The record a provider wait belongs to, and its `thread` value."""
    record = _own_record(bb, records, thread_id)
    if record is not None:
        replaced = record["pending"] and record["thread"] == thread_id
        return (None if replaced else record), ""
    thread = _show(bb, thread_id)[1]
    if feature_slug(thread.get("title")):
        for record in records:
            if not record["closed"] and record["thread"] == thread.get("parentThreadId"):
                return record, thread_id
    return None, ""


def _cmd_wait(bb: Callable, store: Store, args: argparse.Namespace) -> int:
    given = (
        args.issue is not None, args.providers is not None, args.clear,
        args.role is not None, args.key is not None,
    )
    if given not in (
        (True, False, False, False, False),  # --issue
        (False, True, False, True, True),  # --providers
        (False, False, True, True, True),  # --clear
    ):
        print(
            "wait takes --issue, --providers with --role and --for, "
            "or --clear with --role and --for",
            file=sys.stderr,
        )
        return 1
    providers = [] if args.providers is None else list(dict.fromkeys(args.providers.split(",")))
    if args.issue is None:
        known = [spec[0] for spec in ORDER]
        if any(name not in known for name in providers):
            print(f"--providers takes a comma list of: {', '.join(known)}", file=sys.stderr)
            return 1
        if not WAIT_ROLE.fullmatch(args.role) or not WAIT_KEY.fullmatch(args.key):
            print("invalid --role or --for", file=sys.stderr)
            return 1
    thread_id = _env_thread()
    if not thread_id:
        print("wait requires BB_THREAD_ID", file=sys.stderr)
        return 5
    if args.issue is not None:
        return _wait_issue(bb, store, thread_id, args.issue)

    now = _utc_now()
    with store.lock(now, LOCK_WAIT_SECONDS):
        record, thread = _wait_record(bb, store.load_records(), thread_id)
        if record is None:
            print("refused: not a receiving chat or feature orchestrator", file=sys.stderr)
            return 5
        entry = (thread, args.role, args.key)
        kept = [
            w for w in record["waits"]
            if w.get("kind") != "providers"
            or (w.get("thread"), w.get("role"), w.get("key")) != entry
        ]
        if args.clear:
            found = len(kept) != len(record["waits"])
            if found:
                record["waits"] = kept
                store.save_record(record)
            print(f"cleared wait for {args.role} ({args.key})" if found else "no matching wait")
            return 0
        available = _available(_pool(bb), store.load_providers(), now)
        looks_usable = any(spec[0] in providers for spec in _usable(available, now))
        # A provider that looks usable just rejected a start; do not wake at once.
        not_before = now + RETRY_UNKNOWN if looks_usable else now
        kept.append(
            {
                "id": secrets.token_hex(8), "kind": "providers", "thread": thread,
                "role": args.role, "key": args.key, "providers": providers,
                "not_before": _iso(not_before),
            }
        )
        record["waits"] = kept
        store.save_record(record)
    print(f"waiting for providers: {','.join(providers)} (role {args.role}, for {args.key})")
    return 0


def _cmd_verify(bb: Callable, args: argparse.Namespace) -> int:
    from . import watch_helpers

    caller = _env_thread()
    project = os.environ.get("BB_PROJECT_ID", "").strip()
    if not caller or not project:
        print("verify requires BB_THREAD_ID and BB_PROJECT_ID", file=sys.stderr)
        return 1
    reason = watch_helpers.verify_hung(bb, caller, project, args.thread, _utc_now())
    if reason:
        print(f"not hung: {reason}")
        return 5
    print(f"hung {args.thread}")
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
    wait = sub.add_parser("wait", help="Ask to be woken for an Issue or a provider")
    wait.add_argument("--issue", type=int)
    wait.add_argument("--providers")
    wait.add_argument("--clear", action="store_true")
    wait.add_argument("--role")
    wait.add_argument("--for", dest="key")
    verify = sub.add_parser("verify", help="Confirm that a helper is still hung")
    verify.add_argument("thread")
    diagnose = sub.add_parser("diagnose", help="Print the recovery decision for a thread")
    diagnose.add_argument("thread")
    diagnose.add_argument("--resumed-at")
    sub.add_parser("outage", help="Flag when all three providers are unavailable and print next try time")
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
        "wait": lambda: _cmd_wait(bb, store, args),
        "verify": lambda: _cmd_verify(bb, args),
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
