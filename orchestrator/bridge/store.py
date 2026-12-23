"""SQLite state of the phone bridge: updates, the request, the outbox and pending voice."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from pathlib import Path
import sqlite3

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS updates ("
    "update_id INTEGER PRIMARY KEY, status TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS requests ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL, day TEXT NOT NULL, "
    "status TEXT NOT NULL, work TEXT NOT NULL, thread TEXT NOT NULL, issue INTEGER, "
    "pr INTEGER, worktree TEXT, awaiting TEXT NOT NULL, artifact TEXT, "
    "end_reason TEXT NOT NULL, stop INTEGER NOT NULL, ended_at INTEGER NOT NULL, "
    "ending_since INTEGER NOT NULL)",
    # At most one request that is not ended.
    "CREATE UNIQUE INDEX IF NOT EXISTS one_open_request "
    "ON requests ((status <> 'ended')) WHERE status <> 'ended'",
    "CREATE TABLE IF NOT EXISTS outbox ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, path TEXT, grp TEXT, "
    "status TEXT NOT NULL DEFAULT 'queued', message_id INTEGER)",
    "CREATE TABLE IF NOT EXISTS once_keys (key TEXT PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS voice ("
    "slot INTEGER PRIMARY KEY CHECK (slot = 1), message_id INTEGER NOT NULL, "
    "text TEXT NOT NULL, prompt_group TEXT NOT NULL, context TEXT NOT NULL)",
)


class ActiveRequest(RuntimeError):
    """A request that is not ended already exists."""


@dataclass
class Request:
    id: int
    token: str
    day: str
    status: str  # starting | active | ending | ended
    work: str = ""
    thread: str = ""
    issue: int | None = None
    pr: int | None = None
    worktree: str | None = None
    awaiting: str = "none"  # none | questions | spec | design | question
    artifact: str | None = None  # outbox group of the latest version (the report id)
    end_reason: str = ""
    stop: bool = False
    ended_at: int = 0
    ending_since: int = 0


@dataclass
class Row:
    text: str
    path: str | None = None
    group: str | None = None


@dataclass
class Outbound:
    id: int
    text: str
    path: str | None
    group: str | None


@dataclass
class PendingVoice:
    message_id: int
    text: str
    prompt_group: str
    context: str


_SAVED = tuple(field.name for field in fields(Request) if field.name != "id")


def _request(row: sqlite3.Row | None) -> Request | None:
    if row is None:
        return None
    values = dict(row)
    values["stop"] = bool(values["stop"])
    return Request(**values)


class Store:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Autocommit: each single statement is durable before the call returns.
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        with self._transaction():
            for statement in _SCHEMA:
                self._db.execute(statement)

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _value(self, sql: str, *params):
        row = self._db.execute(sql, params).fetchone()
        return None if row is None else row[0]

    # --- updates -----------------------------------------------------------

    def claim_update(self, update_id: int) -> bool:
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO updates (update_id, status) VALUES (?, 'claimed')",
            (update_id,),
        )
        return cursor.rowcount == 1

    def finish_update(self, update_id: int, outcome: str) -> None:
        self._db.execute(
            "UPDATE updates SET status = 'done', outcome = ? WHERE update_id = ?",
            (outcome, update_id),
        )

    def next_offset(self) -> int | None:
        last = self._value("SELECT MAX(update_id) FROM updates")
        return None if last is None else last + 1

    # --- requests ----------------------------------------------------------

    def _one_request(self, where: str, *params) -> Request | None:
        sql = f"SELECT * FROM requests {where}"
        return _request(self._db.execute(sql, params).fetchone())

    def active_request(self) -> Request | None:
        return self._one_request("WHERE status <> 'ended'")

    def last_ended(self) -> Request | None:
        return self._one_request("WHERE status = 'ended' ORDER BY id DESC LIMIT 1")

    def create_request(self, token: str, day: str) -> Request:
        request = Request(0, token, day, "starting")
        values = asdict(request)
        columns = ", ".join(_SAVED)
        marks = ", ".join("?" * len(_SAVED))
        try:
            cursor = self._db.execute(
                f"INSERT INTO requests ({columns}) VALUES ({marks})",
                [values[name] for name in _SAVED],
            )
        except sqlite3.IntegrityError:
            raise ActiveRequest("A request is already active") from None
        request.id = cursor.lastrowid
        return request

    def save_request(self, req: Request) -> None:
        """Save a request. An ended request is final and is never changed."""
        values = asdict(req)
        columns = ", ".join(f"{name} = ?" for name in _SAVED)
        self._db.execute(
            f"UPDATE requests SET {columns} WHERE id = ? AND status <> 'ended'",
            [*(values[name] for name in _SAVED), req.id],
        )

    def end_request(self, id: int, reason: str, rows: Iterable[Row] = ()) -> None:
        """End the request and queue its reply together; a repeat changes nothing."""
        with self._transaction():
            cursor = self._db.execute(
                "UPDATE requests SET status = 'ended', end_reason = ? "
                "WHERE id = ? AND status <> 'ended'",
                (reason, id),
            )
            if cursor.rowcount:
                self._insert_rows(rows)

    def requests_on(self, day: str) -> int:
        return self._value("SELECT COUNT(*) FROM requests WHERE day = ?", day)

    def last_request_id(self) -> int:
        return self._value("SELECT MAX(id) FROM requests") or 0

    # --- outbox ------------------------------------------------------------

    def _insert_row(self, row: Row) -> int:
        cursor = self._db.execute(
            "INSERT INTO outbox (text, path, grp) VALUES (?, ?, ?)",
            (row.text, row.path, row.group),
        )
        return cursor.lastrowid

    def _insert_rows(self, rows: Iterable[Row]) -> None:
        for row in rows:
            self._insert_row(row)

    def queue(self, text: str, *, path: str | None = None, group: str | None = None) -> int:
        return self._insert_row(Row(text, path, group))

    def _claim_key(self, table: str, column: str, value: str) -> bool:
        sql = f"INSERT OR IGNORE INTO {table} ({column}) VALUES (?)"
        return self._db.execute(sql, (value,)).rowcount == 1

    def once(self, key: str) -> bool:
        return self._claim_key("once_keys", "key", key)

    def queue_once(self, key: str, rows: Iterable[Row]) -> bool:
        with self._transaction():
            new = self.once(key)
            if new:
                self._insert_rows(rows)
        return new

    def consume_report(
        self, report_id: str, rows: Iterable[Row], request: Request | None = None
    ) -> bool:
        """Record the report, its rows and the request change together, once."""
        with self._transaction():
            new = self._claim_key("reports", "id", report_id)
            if new:
                if request is not None:
                    self.save_request(request)
                self._insert_rows(rows)
        return new

    def consumed(self, report_id: str) -> bool:
        return self._value("SELECT 1 FROM reports WHERE id = ?", report_id) is not None

    def next_outbound(self) -> Outbound | None:
        """Take the oldest queued row and mark it as being sent."""
        with self._transaction():
            row = self._db.execute(
                "SELECT id, text, path, grp FROM outbox WHERE status = 'queued' "
                "ORDER BY id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            self._db.execute("UPDATE outbox SET status = 'sending' WHERE id = ?", (row["id"],))
        return Outbound(*row)

    def mark_sent(self, id: int, message_id: int) -> None:
        self._db.execute(
            "UPDATE outbox SET status = 'sent', message_id = ? WHERE id = ?", (message_id, id)
        )

    def mark_uncertain(self, id: int) -> None:
        self._db.execute("UPDATE outbox SET status = 'uncertain' WHERE id = ?", (id,))

    def delivered(self, group: str) -> int | None:
        """The last message id of the group, only when every row in it was sent."""
        row = self._db.execute(
            "SELECT COUNT(*), SUM(status = 'sent'), MAX(message_id) FROM outbox WHERE grp = ?",
            (group,),
        ).fetchone()
        total, sent, last = row
        return last if total and sent == total else None

    # --- voice -------------------------------------------------------------

    def set_voice(self, pending: PendingVoice) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO voice (slot, message_id, text, prompt_group, context) "
            "VALUES (1, ?, ?, ?, ?)",
            (pending.message_id, pending.text, pending.prompt_group, pending.context),
        )

    def get_voice(self) -> PendingVoice | None:
        row = self._db.execute(
            "SELECT message_id, text, prompt_group, context FROM voice"
        ).fetchone()
        return None if row is None else PendingVoice(*row)

    def drop_voice(self) -> None:
        self._db.execute("DELETE FROM voice")

    # --- restart -----------------------------------------------------------

    def recover(self) -> int:
        """Mark interrupted work as uncertain, so that it is never replayed."""
        with self._transaction():
            claims = self._db.execute(
                "UPDATE updates SET status = 'uncertain' WHERE status = 'claimed'"
            ).rowcount
            sends = self._db.execute(
                "UPDATE outbox SET status = 'uncertain' WHERE status = 'sending'"
            ).rowcount
        return claims + sends
