"""SQLite state of the Telegram bridge in ``telegram.db``."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3

DB_NAME = "telegram.db"
Buttons = Sequence[Sequence[tuple[str, str]]]
_PREVIEW_LIMIT = 120

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS updates ("
    "update_id INTEGER PRIMARY KEY, status TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS outbox ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, path TEXT, "
    "buttons TEXT, chat TEXT, question_id TEXT, grp TEXT, "
    "status TEXT NOT NULL DEFAULT 'queued', message_id INTEGER)",
    "CREATE TABLE IF NOT EXISTS messages ("
    "message_id INTEGER PRIMARY KEY, chat TEXT, question_id TEXT, "
    "preview TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS questions ("
    "id TEXT PRIMARY KEY, chat TEXT NOT NULL, interaction_id TEXT, question_key TEXT, "
    "report_tag TEXT, design_id TEXT, shape TEXT NOT NULL, prompt TEXT NOT NULL, "
    "computer_only INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open', "
    "message_id INTEGER, data TEXT NOT NULL DEFAULT '{}', "
    "created_at INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS holds ("
    "id TEXT PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL, "
    "created_at INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS actions ("
    "id TEXT PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL, "
    "used INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS once_keys (key TEXT PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS queued ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, chat TEXT NOT NULL, "
    "summary TEXT NOT NULL DEFAULT '', notified INTEGER NOT NULL DEFAULT 0, "
    "created_at INTEGER NOT NULL DEFAULT 0)",
)


@dataclass(frozen=True)
class Row:
    text: str
    path: str | None = None
    buttons: Buttons | None = None
    chat: str | None = None
    question_id: str | None = None
    group: str | None = None


@dataclass(frozen=True)
class Outbound:
    id: int
    text: str
    path: str | None
    buttons: list[list[tuple[str, str]]] | None
    chat: str | None
    question_id: str | None
    group: str | None


@dataclass(frozen=True)
class MessageTarget:
    message_id: int
    chat: str | None
    question_id: str | None
    preview: str


@dataclass(frozen=True)
class QuestionRecord:
    id: str
    chat: str
    shape: str
    prompt: str
    interaction_id: str | None = None
    question_key: str | None = None
    report_tag: str | None = None
    design_id: str | None = None
    computer_only: bool = False
    status: str = "open"
    message_id: int | None = None
    data: dict | None = None
    created_at: int = 0


@dataclass(frozen=True)
class Hold:
    id: str
    kind: str
    data: dict
    created_at: int


@dataclass(frozen=True)
class Action:
    id: str
    kind: str
    data: dict
    used: bool
    created_at: int


@dataclass(frozen=True)
class QueuedMessage:
    id: int
    chat: str
    summary: str
    notified: bool
    created_at: int


def _dump_buttons(buttons: Buttons | None) -> str | None:
    if not buttons:
        return None
    return json.dumps([[[label, data] for label, data in row] for row in buttons])


def _load_buttons(raw: str | None) -> list[list[tuple[str, str]]] | None:
    if not raw:
        return None
    rows = json.loads(raw)
    return [[(str(pair[0]), str(pair[1])) for pair in row] for row in rows]


def _preview(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:_PREVIEW_LIMIT]
    return ""


def _question_from_row(row: sqlite3.Row) -> QuestionRecord:
    raw_data = json.loads(row["data"]) if row["data"] else {}
    return QuestionRecord(
        id=row["id"],
        chat=row["chat"],
        interaction_id=row["interaction_id"],
        question_key=row["question_key"],
        report_tag=row["report_tag"],
        design_id=row["design_id"],
        shape=row["shape"],
        prompt=row["prompt"],
        computer_only=bool(row["computer_only"]),
        status=row["status"],
        message_id=row["message_id"],
        data=raw_data if isinstance(raw_data, dict) else {},
        created_at=row["created_at"],
    )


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
    def transaction(self) -> Iterator[None]:
        if self._db.in_transaction:
            self._db.execute("SAVEPOINT nested_tx")
            try:
                yield
                self._db.execute("RELEASE SAVEPOINT nested_tx")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK TO SAVEPOINT nested_tx")
                    self._db.execute("RELEASE SAVEPOINT nested_tx")
                raise
            return
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    _transaction = transaction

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

    # --- once keys ---------------------------------------------------------

    def once(self, key: str) -> bool:
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO once_keys (key) VALUES (?)",
            (key,),
        )
        return cursor.rowcount == 1

    def has_once(self, key: str) -> bool:
        return self._value("SELECT 1 FROM once_keys WHERE key = ?", key) is not None

    # --- outbox ------------------------------------------------------------

    def _insert_row(self, row: Row) -> int:
        cursor = self._db.execute(
            "INSERT INTO outbox (text, path, buttons, chat, question_id, grp) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (row.text, row.path, _dump_buttons(row.buttons), row.chat, row.question_id, row.group),
        )
        return cursor.lastrowid

    def _insert_rows(self, rows: Iterable[Row]) -> None:
        for row in rows:
            self._insert_row(row)

    def queue(
        self,
        text: str,
        *,
        path: str | None = None,
        buttons: Buttons | None = None,
        chat: str | None = None,
        question_id: str | None = None,
        group: str | None = None,
    ) -> int:
        return self._insert_row(Row(text, path, buttons, chat, question_id, group))

    def queue_once(self, key: str, rows: Iterable[Row]) -> bool:
        with self._transaction():
            new = self.once(key)
            if new:
                self._insert_rows(rows)
        return new

    def next_outbound(self) -> Outbound | None:
        """Take the oldest sendable queued row and mark it as being sent."""
        with self._transaction():
            while True:
                row = self._db.execute(
                    "SELECT id, text, path, buttons, chat, question_id, grp "
                    "FROM outbox WHERE status = 'queued' ORDER BY id LIMIT 1"
                ).fetchone()
                if row is None:
                    return None
                if row["question_id"] is not None:
                    q_status = self._value(
                        "SELECT status FROM questions WHERE id = ?", row["question_id"]
                    )
                    if q_status is not None and q_status != "open":
                        self._db.execute(
                            "UPDATE outbox SET status = 'cancelled' WHERE id = ?",
                            (row["id"],),
                        )
                        continue
                self._db.execute("UPDATE outbox SET status = 'sending' WHERE id = ?", (row["id"],))
                break
        return Outbound(
            id=row["id"],
            text=row["text"],
            path=row["path"],
            buttons=_load_buttons(row["buttons"]),
            chat=row["chat"],
            question_id=row["question_id"],
            group=row["grp"],
        )

    def mark_sent(self, id: int, message_id: int) -> None:
        with self._transaction():
            row = self._db.execute(
                "SELECT text, chat, question_id FROM outbox WHERE id = ?",
                (id,),
            ).fetchone()
            self._db.execute(
                "UPDATE outbox SET status = 'sent', message_id = ? WHERE id = ?",
                (message_id, id),
            )
            if row is not None and (row["chat"] is not None or row["question_id"] is not None):
                self._db.execute(
                    "INSERT OR REPLACE INTO messages (message_id, chat, question_id, preview) "
                    "VALUES (?, ?, ?, ?)",
                    (message_id, row["chat"], row["question_id"], _preview(row["text"])),
                )

    def mark_uncertain(self, id: int) -> None:
        self._db.execute("UPDATE outbox SET status = 'uncertain' WHERE id = ?", (id,))

    def delivered(self, group: str, *, chat: str | None = None) -> int | None:
        """The last message id of the group, only when every row in it was sent."""
        if chat is None:
            row = self._db.execute(
                "SELECT COUNT(*), SUM(status = 'sent'), MAX(message_id) "
                "FROM outbox WHERE grp = ?",
                (group,),
            ).fetchone()
        else:
            row = self._db.execute(
                "SELECT COUNT(*), SUM(status = 'sent'), MAX(message_id) "
                "FROM outbox WHERE grp = ? AND chat = ?",
                (group, chat),
            ).fetchone()
        total, sent, last = row
        return last if total and sent == total else None

    # --- messages ----------------------------------------------------------

    def map_message(
        self,
        message_id: int,
        chat: str | None,
        question_id: str | None = None,
        preview: str = "",
    ) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO messages (message_id, chat, question_id, preview) "
            "VALUES (?, ?, ?, ?)",
            (message_id, chat, question_id, _preview(preview)),
        )

    def message_target(self, message_id: int) -> MessageTarget | None:
        row = self._db.execute(
            "SELECT message_id, chat, question_id, preview FROM messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
        return None if row is None else MessageTarget(*row)

    # --- questions ---------------------------------------------------------

    def save_question(self, q: QuestionRecord) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO questions "
            "(id, chat, interaction_id, question_key, report_tag, design_id, shape, "
            "prompt, computer_only, status, message_id, data, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                q.id,
                q.chat,
                q.interaction_id,
                q.question_key,
                q.report_tag,
                q.design_id,
                q.shape,
                q.prompt,
                int(q.computer_only),
                q.status,
                q.message_id,
                json.dumps(q.data or {}, ensure_ascii=False),
                q.created_at,
            ),
        )

    def get_question(self, question_id: str) -> QuestionRecord | None:
        row = self._db.execute(
            "SELECT * FROM questions WHERE id = ?", (question_id,)
        ).fetchone()
        return None if row is None else _question_from_row(row)

    def open_questions(self, chat: str | None = None) -> list[QuestionRecord]:
        if chat is None:
            rows = self._db.execute(
                "SELECT * FROM questions WHERE status = 'open' ORDER BY created_at, id"
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM questions WHERE status = 'open' AND chat = ? "
                "ORDER BY created_at, id",
                (chat,),
            ).fetchall()
        return [_question_from_row(row) for row in rows]

    def find_questions_by_tag(self, tag: str, *, chat: str | None = None) -> list[QuestionRecord]:
        if chat is None:
            rows = self._db.execute(
                "SELECT * FROM questions WHERE report_tag = ? ORDER BY created_at, id",
                (tag,),
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM questions WHERE report_tag = ? AND chat = ? "
                "ORDER BY created_at, id",
                (tag, chat),
            ).fetchall()
        return [_question_from_row(row) for row in rows]

    def find_question_by_tag(self, tag: str) -> QuestionRecord | None:
        row = self._db.execute(
            "SELECT * FROM questions WHERE report_tag = ? ORDER BY created_at DESC LIMIT 1",
            (tag,),
        ).fetchone()
        return None if row is None else _question_from_row(row)

    def find_questions_by_interaction(self, interaction_id: str) -> list[QuestionRecord]:
        rows = self._db.execute(
            "SELECT * FROM questions WHERE interaction_id = ? ORDER BY created_at, id",
            (interaction_id,),
        ).fetchall()
        return [_question_from_row(row) for row in rows]

    def cancel_question_outbound(self, question_id: str) -> int:
        cursor = self._db.execute(
            "UPDATE outbox SET status = 'cancelled' WHERE question_id = ? AND status = 'queued'",
            (question_id,),
        )
        return cursor.rowcount

    def set_question_status(self, question_id: str, status: str) -> None:
        with self._transaction():
            self._db.execute(
                "UPDATE questions SET status = ? WHERE id = ?", (status, question_id)
            )
            if status != "open":
                self.cancel_question_outbound(question_id)

    def set_question_message(self, question_id: str, message_id: int) -> None:
        self._db.execute(
            "UPDATE questions SET message_id = ? WHERE id = ?", (message_id, question_id)
        )

    def design_used(self, design_id: str) -> bool:
        return self._value("SELECT 1 FROM questions WHERE design_id = ?", design_id) is not None

    # --- holds -------------------------------------------------------------

    def put_hold(self, hold_id: str, kind: str, data: dict, created_at: int = 0) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO holds (id, kind, data, created_at) VALUES (?, ?, ?, ?)",
            (hold_id, kind, json.dumps(data, ensure_ascii=False), created_at),
        )

    def get_hold(self, hold_id: str) -> Hold | None:
        row = self._db.execute(
            "SELECT id, kind, data, created_at FROM holds WHERE id = ?", (hold_id,)
        ).fetchone()
        if row is None:
            return None
        return Hold(row["id"], row["kind"], json.loads(row["data"]), row["created_at"])

    def list_holds(self, kind: str | None = None) -> list[Hold]:
        if kind is None:
            rows = self._db.execute(
                "SELECT id, kind, data, created_at FROM holds ORDER BY created_at, id"
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT id, kind, data, created_at FROM holds WHERE kind = ? "
                "ORDER BY created_at, id",
                (kind,),
            ).fetchall()
        return [Hold(r["id"], r["kind"], json.loads(r["data"]), r["created_at"]) for r in rows]

    def delete_hold(self, hold_id: str) -> None:
        self._db.execute("DELETE FROM holds WHERE id = ?", (hold_id,))

    # --- actions -----------------------------------------------------------

    def put_action(self, action_id: str, kind: str, data: dict, created_at: int = 0) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO actions (id, kind, data, used, created_at) "
            "VALUES (?, ?, ?, 0, ?)",
            (action_id, kind, json.dumps(data, ensure_ascii=False), created_at),
        )

    def get_action(self, action_id: str) -> Action | None:
        row = self._db.execute(
            "SELECT id, kind, data, used, created_at FROM actions WHERE id = ?",
            (action_id,),
        ).fetchone()
        if row is None:
            return None
        return Action(
            row["id"], row["kind"], json.loads(row["data"]), bool(row["used"]), row["created_at"]
        )

    def mark_action_used(self, action_id: str) -> bool:
        cursor = self._db.execute(
            "UPDATE actions SET used = 1 WHERE id = ? AND used = 0", (action_id,)
        )
        return cursor.rowcount == 1

    def unmark_action_used(self, action_id: str) -> None:
        self._db.execute("UPDATE actions SET used = 0 WHERE id = ?", (action_id,))

    def delete_action(self, action_id: str) -> None:
        self._db.execute("DELETE FROM actions WHERE id = ?", (action_id,))

    # --- queued ------------------------------------------------------------

    def add_queued(self, chat: str, summary: str = "", created_at: int = 0) -> int:
        cursor = self._db.execute(
            "INSERT INTO queued (chat, summary, notified, created_at) VALUES (?, ?, 0, ?)",
            (chat, summary, created_at),
        )
        return cursor.lastrowid

    def pending_queued(self, chat: str | None = None) -> list[QueuedMessage]:
        if chat is None:
            rows = self._db.execute(
                "SELECT id, chat, summary, notified, created_at FROM queued "
                "WHERE notified = 0 ORDER BY id"
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT id, chat, summary, notified, created_at FROM queued "
                "WHERE notified = 0 AND chat = ? ORDER BY id",
                (chat,),
            ).fetchall()
        return [
            QueuedMessage(r["id"], r["chat"], r["summary"], bool(r["notified"]), r["created_at"])
            for r in rows
        ]

    def mark_queued_notified(self, chat: str) -> int:
        cursor = self._db.execute(
            "UPDATE queued SET notified = 1 WHERE chat = ? AND notified = 0", (chat,)
        )
        return cursor.rowcount

    # --- restart -----------------------------------------------------------

    def recover(self) -> int:
        """Mark interrupted sends and claims as uncertain, so they are never replayed."""
        with self._transaction():
            claims = self._db.execute(
                "UPDATE updates SET status = 'uncertain' WHERE status = 'claimed'"
            ).rowcount
            sends = self._db.execute(
                "UPDATE outbox SET status = 'uncertain' WHERE status = 'sending'"
            ).rowcount
        return claims + sends
