"""Watch the helpers of managed work and wake only the chat that has to act.

The pass reads bb and sends `thread tell`. It never stops, retries, replaces or
deletes anything. The caller holds the watchdog store lock.
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable

from .watch_detect import (
    FAILED,
    Failure,
    _parse_ms,
    classify,
    failed_key,
    feature_slug,
    hung_key,
    log_digest,
    manually_stopped,
    queue_state,
    report_at,
    stall_key,
    tell_outcome,
    token,
    unhandled_items,
)
from .watchdog import (
    BUSY,
    CALL_ERRORS,
    GEMINI,
    SLOW_CALL_TIMEOUT,
    _confirmed_usable,
    _iso,
    _list_threads,
    _note_gemini,
    _parse_iso,
    _read_dict,
    _show,
    _usable,
    _write_json,
)

_PREFIX = "[watchdog]"
_SETTLED = ("resolved", "interrupted")


# --- bb reads --------------------------------------------------------------


def _read_log(bb: Callable, thread_id: str, after: int = -1) -> list[dict]:
    args = ["thread", "log", thread_id, "--all"]
    if after >= 0:
        args += ["--after-seq", str(after)]
    events = bb(*args, timeout=SLOW_CALL_TIMEOUT)
    if not isinstance(events, list):
        raise RuntimeError("bb thread log returned an unexpected shape")
    return events


def _queue(bb: Callable, thread_id: str) -> list:
    rows = bb("thread", "queue", "list", thread_id)
    if not isinstance(rows, list):
        raise RuntimeError("bb thread queue list returned an unexpected shape")
    return rows


def _asking(bb: Callable, thread_id: str) -> bool:
    """True unless every interaction of the thread is settled."""
    rows = bb("thread", "interactions", "list", thread_id)
    return not isinstance(rows, list) or not all(
        isinstance(row, dict) and row.get("status") in _SETTLED for row in rows
    )


def _text(row: dict) -> str:
    content = row.get("content")
    return "\n".join(
        part["text"]
        for part in (content if isinstance(content, list) else [])
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )


def _gone(row: dict | None) -> bool:
    return row is None or bool(row.get("archivedAt") or row.get("deletedAt"))


def _detail(err: Exception) -> str:
    return str(err) if isinstance(err, RuntimeError) else type(err).__name__


def _chats(record: dict) -> set:
    return {record["thread"], *(entry.get("thread") for entry in record["superseded"])}


def verify_hung(
    bb: Callable, caller: str, project: str, thread: str, now: datetime
) -> str | None:
    """Return why the thread is not hung now, or None when it is."""
    rows = bb(
        "thread", "list", "--project", project, "--thread", thread,
        "--include-hidden", "--include-archived",
    )
    if not isinstance(rows, list):
        raise RuntimeError("bb thread list returned an unexpected shape")
    row = next((r for r in rows if isinstance(r, dict) and r.get("id") == thread), None)
    if row is None or row.get("parentThreadId") != caller:
        return "not yours"
    if _gone(row):
        return "archived"
    if row.get("status") not in BUSY:
        return "not in a turn"
    if row.get("hasPendingInteraction") or _asking(bb, thread):
        return "waiting for the owner"
    digest = log_digest(None, _read_log(bb, thread))
    if manually_stopped(digest):
        return "stopped"
    return None if hung_key(row, digest, now) else "recent progress"


# --- the pass --------------------------------------------------------------


class _Pass:
    def __init__(self, run, records: list[dict], only: str | None):
        self.run, self.bb, self.store, self.now = run, run.bb, run.store, run.now
        self.records = records
        self.only = only
        self.path = run.store.root / "helpers.json"
        state = _read_dict(self.path)
        # threads: digest and failure; items: report times; sent: dispatched tokens.
        self.state = {
            name: state[name] if isinstance(state.get(name), dict) else {}
            for name in ("threads", "items", "sent")
        }
        self.rows: dict[str, dict] = {}
        self.orchestrators: set[str] = set()
        self.helpers: set[str] = set()
        self.due: dict[str, list[dict]] = {}

    def save(self) -> None:
        if not self.run.dry_run:
            _write_json(self.path, self.state)

    def error(self, where: str, err: Exception) -> None:
        self.run.errors.append(f"{where}: {_detail(err)}")

    def digest(self, thread_id: str) -> dict:
        """Read what the log added and remember the new digest."""
        entry = self.state["threads"].get(thread_id) or {}
        previous = entry.get("digest")
        cursor = previous["cursor"] if previous else -1
        digest = log_digest(previous, _read_log(self.bb, thread_id, cursor))
        self.state["threads"][thread_id] = {**entry, "digest": digest}
        return digest

    def add(
        self, record: dict, target: str, reason: str, subject: str, key: str,
        text: str, wait: str | None = None,
    ) -> None:
        self.due.setdefault(target, []).append(
            {
                "record": record, "reason": reason, "text": text, "wait": wait,
                "token": token(record["work"], subject, reason, key),
            }
        )

    def work_start(self, record: dict) -> float:
        """When an earlier work of the same chats was last closed, in milliseconds.

        A closed record is never written again, so its file time is the close time.
        Threads created before it belong to that work.
        """
        chats = _chats(record)
        start = 0.0
        for other in self.records:
            if other["closed"] and chats & _chats(other):
                try:
                    path = self.store.records_dir / f"{other['work']}.json"
                    start = max(start, path.stat().st_mtime * 1000)
                except OSError:
                    continue
        return start

    def run_all(self) -> None:
        scope = [
            record for record in self.records
            if not record["closed"] and not record["stopped"] and not record["pending"]
            and (self.only is None or record["work"] == self.only)
        ]
        complete = True
        for project in dict.fromkeys(record["project"] for record in scope):
            try:
                self.project(project, [r for r in scope if r["project"] == project])
            except CALL_ERRORS as err:
                complete = False
                self.error(f"project {project}", err)
        for target, entries in self.due.items():
            try:
                self.deliver(target, entries)
            except CALL_ERRORS as err:
                self.error(f"{entries[0]['record']['work']}: {target}", err)
        if complete and self.only is None:
            self.prune()
        self.save()

    def prune(self) -> None:
        live = {r["work"] for r in self.records if not r["closed"]}
        chats = {r["thread"] for r in self.records if not r["closed"]}
        state = self.state
        state["threads"] = {
            k: v for k, v in state["threads"].items() if k in self.helpers | chats
        }
        state["items"] = {k: v for k, v in state["items"].items() if v.get("work") in live}
        state["sent"] = {k: v for k, v in state["sent"].items() if v in live}

    # --- finding what is due -------------------------------------------

    def project(self, project: str, records: list[dict]) -> None:
        listed = _list_threads(
            self.bb, "--project", project, "--include-hidden", "--include-archived"
        )
        rows: dict[str, dict] = {}
        for row in listed:
            if (
                isinstance(row, dict)
                and isinstance(row.get("id"), str) and row["id"]
                and isinstance(row.get("status"), str)
            ):
                rows[row["id"]] = row
            else:
                self.run.errors.append(f"project {project}: skipped an unreadable thread row")
        self.rows.update(rows)
        excluded = {r["thread"] for r in self.records}
        excluded.update(e["thread"] for r in self.records for e in r["superseded"])

        def helpers_of(parent: str, start: float) -> list[dict]:
            return [
                row for thread_id, row in rows.items()
                if row.get("parentThreadId") == parent
                and thread_id not in excluded and not _gone(row)
                # Without a readable creation time the thread stays watched.
                and not (
                    isinstance(row.get("createdAt"), (int, float))
                    and row["createdAt"] < start
                )
            ]

        for record in records:
            start = self.work_start(record)
            found: list[tuple[dict, str | None]] = []
            for row in helpers_of(record["thread"], start):
                slug = feature_slug(row.get("title"))
                found.append((row, slug))
                if slug:
                    self.orchestrators.add(row["id"])
                    found.extend((child, None) for child in helpers_of(row["id"], start))
            self.helpers.update(row["id"] for row, _ in found)
            for row, slug in found:
                try:
                    self.helper(record, row, slug, rows)
                except CALL_ERRORS as err:
                    self.error(f"{record['work']}: {row['id']}", err)
            for wait in list(record.get("waits", [])):
                try:
                    self.wait(record, wait, rows)
                except CALL_ERRORS as err:
                    self.error(f"{record['work']}: wait {wait.get('id')}", err)
            self.save()

    def helper(self, record: dict, row: dict, slug: str | None, rows: dict) -> None:
        thread_id, status = row["id"], row["status"]
        gemini = status == "idle" and row.get("providerId") == GEMINI
        if status not in (*BUSY, "error") and not (status == "idle" and (slug or gemini)):
            return
        before = self.state["threads"].get(thread_id)
        try:
            digest = self.digest(thread_id)
            failure = self.failure(thread_id, status, digest) if (
                status == "error" or gemini
            ) else None
        except CALL_ERRORS:
            # A failed read must not move the cursor.
            if before is None:
                self.state["threads"].pop(thread_id, None)
            else:
                self.state["threads"][thread_id] = before
            raise

        parent = row["parentThreadId"]
        key = hung_key(row, digest, self.now)
        if key:
            self.add(record, parent, "hung", thread_id, key, thread_id)
        if failure is not None:
            self.failed(record, row, slug, parent, failure, digest)
        if slug and status == "idle" and not manually_stopped(digest):
            self.unhandled(record, row, slug, digest)
            if failure is None:
                self.stalled(record, row, slug, digest, rows)

    def failure(self, thread_id: str, status: str, digest: dict) -> Failure | None:
        entry = self.state["threads"][thread_id]
        seen = [status, digest["cursor"]]
        if entry.get("seen") == seen:
            cached = entry.get("failure")
            if not cached:
                return None
            return Failure(
                cached["kind"], cached["provider"], cached["key"],
                _parse_iso(cached["since"]), _parse_iso(cached["reset_hint"]),
            )
        thread = _show(self.bb, thread_id)[1]
        failure = classify(thread, _read_log(self.bb, thread_id))
        if _note_gemini(self.run.providers, failure) and not self.run.dry_run:
            self.store.save_providers(self.run.providers)
        entry["seen"] = seen
        entry["failure"] = None if failure is None else {
            "kind": failure.kind, "provider": failure.provider, "key": failure.key,
            "since": _iso(failure.since),
            "reset_hint": _iso(failure.reset_hint) if failure.reset_hint else None,
        }
        return failure

    def failed(
        self, record: dict, row: dict, slug: str | None, parent: str,
        failure: Failure, digest: dict,
    ) -> None:
        if self.now - failure.since < FAILED:
            return
        available = self.run.available()
        if slug:
            usable = bool(_usable(self.run.auto_only(available), self.now))
        else:
            usable = _confirmed_usable(self.run.providers, available, self.now)
        key = failed_key(failure, digest, usable, self.now)
        if not key:
            return
        for episode in self.episodes(row["id"], failure, key):
            self.add(record, parent, "failed", row["id"], episode, row["id"])

    def episodes(self, thread_id: str, failure: Failure, key: str) -> list[str]:
        """One key per terminal recovery row, else the failure's own key.

        A send can fail before adding anything to the log. Remember seen rows
        so a row removed externally does not bring back an older key.
        """
        entry = self.state["threads"][thread_id]
        entry["episode"] = key
        known = entry.get("exhausted")
        rows = known["rows"] if isinstance(known, dict) and known.get("episode") == key else []
        for queued in _queue(self.bb, thread_id):
            if queue_state(queued) != "terminal":
                continue
            row_id = queued.get("id")
            if not isinstance(row_id, str) or row_id in rows or _text(queued).startswith(_PREFIX):
                continue
            payload = queued.get("payload")
            if (
                isinstance(payload, dict)
                and (payload.get("kind") == "retry" or "retryOfTurnRequestId" in payload)
                and payload.get("retryOfTurnRequestId") != failure.key
            ):
                continue
            # Scheduled tells, including Gemini retries, carry no failed request ID.
            queued_at = _parse_ms(queued.get("sendAt")) or _parse_ms(queued.get("createdAt"))
            if queued_at is None or queued_at >= failure.since:
                rows = [*rows, row_id]
        if not rows:
            return [key]
        entry["exhausted"] = {"episode": key, "rows": rows}
        return [f"{key}|exhausted:{row_id}" for row_id in rows]

    def unhandled(self, record: dict, row: dict, slug: str, digest: dict) -> None:
        report = digest["report"]
        if not report or report["kind"] != "needs":
            return
        receiving = self.digest(record["thread"])
        heard = receiving["heard"].get(row["id"], [])
        subjects: dict[str, str] = {}
        times: dict[str, int] = {}
        for item in report["items"]:
            subject = row["id"] if item.startswith("t") else f"{record['work']}/{slug}"
            subjects[item] = subject
            stored = self.state["items"].setdefault(
                subject, {"work": record["work"], "times": {}}
            )["times"]
            if item not in stored and item in digest["spans"]:
                stored[item] = report_at(digest["spans"][item], heard)
            if item in stored:
                times[item] = stored[item]
        text = f"{row['id']} (feature {slug})"
        for item in unhandled_items(report, times, receiving["done_at"], self.now):
            self.add(record, record["thread"], "unhandled-report", subjects[item], item, text)

    def stalled(
        self, record: dict, row: dict, slug: str, digest: dict, rows: dict
    ) -> None:
        key = stall_key(digest["report"], digest, False, self.now)
        if not key:
            return
        if token(record["work"], row["id"], "stalled", key) in self.state["sent"]:
            return
        activity = row.get("activity")
        if row.get("hasPendingInteraction") or (
            isinstance(activity, dict) and any(activity.values())
        ):
            return
        if any(
            wait.get("thread") == row["id"]
            for other in self.records if not other["closed"]
            for wait in other.get("waits", [])
        ):
            return
        children = [
            child for child in rows.values()
            if child.get("parentThreadId") == row["id"] and not _gone(child)
        ]
        if any(c["status"] in BUSY or c.get("hasPendingInteraction") for c in children):
            return
        for thread_id in (row["id"], *(child["id"] for child in children)):
            queued = self.bb("thread", "queue", "list", thread_id)
            if not isinstance(queued, list) or any(queue_state(q) == "live" for q in queued):
                return
        self.add(
            record, record["thread"], "stalled", row["id"], key,
            f"{row['id']} (feature {slug})",
        )

    def confirmed_gone(self, project: str, thread_id: str) -> bool:
        """True only when bb says the thread is archived or deleted."""
        found = self.bb(
            "thread", "list", "--project", project, "--thread", thread_id,
            "--include-hidden", "--include-archived",
        )
        if not isinstance(found, list):
            raise RuntimeError("bb thread list returned an unexpected shape")
        return found == [] or any(
            isinstance(row, dict) and row.get("id") == thread_id and _gone(row)
            for row in found
        )

    def wait(self, record: dict, wait: dict, rows: dict) -> None:
        wait_id = wait.get("id")
        if wait.get("kind") == "issue":
            held = any(
                not other["closed"] and wait.get("issue") in other["issues"]
                for other in self.records
            )
            if not held:
                self.add(
                    record, record["thread"], "wait-finished", wait_id, wait_id,
                    f"#{wait.get('issue')}", wait=wait_id,
                )
            return
        if wait.get("kind") != "providers":
            return
        thread_id = wait.get("thread")
        # A row can be unreadable or slip between pages; the wait then stays.
        if thread_id and _gone(rows.get(thread_id)):
            if self.confirmed_gone(record["project"], thread_id) and not self.run.dry_run:
                self.drop_waits(record, {wait_id})
            return
        not_before = _parse_iso(wait.get("not_before"))
        if not_before is None or self.now < not_before:
            return
        usable = {spec[0] for spec in _usable(self.run.available(), self.now)}
        if self.run.providers["gemini_guess"]:
            usable.discard(GEMINI)
        if not usable.intersection(wait.get("providers") or []):
            return
        target = thread_id or record["thread"]
        suffix = f", for {wait['key']}" if wait.get("key") else ""
        self.add(
            record, target, "providers-back", wait_id, wait_id,
            f"{target} (role {wait.get('role')}{suffix})", wait=wait_id,
        )

    # --- delivery ------------------------------------------------------

    def drop_waits(self, record: dict, ids: set) -> None:
        kept = [wait for wait in record.get("waits", []) if wait.get("id") not in ids]
        if len(kept) != len(record.get("waits", [])):
            record["waits"] = kept
            self.store.save_record(record)

    def dispatched(self, target: str, entries: list[dict]) -> None:
        """Remember the tokens first, then forget their waits, then log."""
        if self.run.dry_run or not entries:
            return
        record = entries[0]["record"]
        for entry in entries:
            self.state["sent"][entry["token"]] = record["work"]
        self.save()
        self.drop_waits(record, {entry["wait"] for entry in entries if entry["wait"]})
        self.store.log_action(self.now, "wake", record["work"], target)

    def deliver(self, target: str, entries: list[dict]) -> None:
        record = entries[0]["record"]
        work = record["work"]
        fresh = []
        for entry in entries:
            if entry["token"] not in self.state["sent"]:
                fresh.append(entry)
            elif entry["wait"] and not self.run.dry_run:
                self.drop_waits(record, {entry["wait"]})
        row = self.rows.get(target)
        if (
            not fresh or _gone(row) or row["status"] != "idle"
            or row.get("hasPendingInteraction")
        ):
            return

        digest = self.digest(target)
        queued = _queue(self.bb, target)
        self.save()
        arrived = [e for e in fresh if e["token"] in digest["tokens"]]
        self.dispatched(target, arrived)
        fresh = [e for e in fresh if e not in arrived]
        if target in self.orchestrators and manually_stopped(digest):
            return
        # An unreadable row might be the queued wake-up itself.
        if not all(isinstance(q, dict) for q in queued):
            raise RuntimeError("bb thread queue list returned an unexpected shape")
        # Terminal rows stay: the token is simply sent again.
        waiting = "\n".join(_text(q) for q in queued if queue_state(q) == "live")
        fresh = [e for e in fresh if e["token"] not in waiting]
        if not fresh:
            return
        if _show(self.bb, target)[1].get("status") != "idle" or _asking(self.bb, target):
            return

        reasons = ", ".join(dict.fromkeys(e["reason"] for e in fresh))
        if self.run.dry_run:
            self.run.lines.append(f"{work}: would wake {target} ({reasons})")
            return
        try:
            reply = self.bb(
                "thread", "tell", target, "--message-file", "-",
                prompt=_message(work, fresh),
            )
        except CALL_ERRORS as err:
            self.error(f"{work}: wake {target}", err)
            return
        outcome = tell_outcome(reply)
        if outcome == "dispatched":
            self.dispatched(target, fresh)
            self.run.lines.append(f"{work}: woke {target} ({reasons})")
        elif outcome == "pending":
            self.run.lines.append(f"{work}: queued {target} ({reasons})")
        else:
            self.run.errors.append(f"{work}: wake {target}: delivery not confirmed")


def _message(work: str, entries: list[dict]) -> str:
    lines: dict[tuple[str, str], str] = {}
    for entry in entries:
        key = (entry["reason"], entry["text"])
        line = lines.get(key) or f"- {entry['reason']}: {entry['text']}"
        lines[key] = f"{line} [{entry['token']}]"
    return "\n".join(
        [
            f"{_PREFIX} Work {work}. Automatic check, not a message from the owner.",
            "Run `python -B -m orchestrator watch check`, then follow "
            '"Watchdog wake-ups" in docs/agents/PROCESS.md.',
            *lines.values(),
        ]
    )


def run_helpers(run, records: list[dict], only: str | None = None) -> list[dict]:
    """Check the helpers of open marked chats; report to `run.lines` and `run.errors`."""
    passed = _Pass(run, records, only)
    passed.run_all()
    return list(passed.rows.values())
