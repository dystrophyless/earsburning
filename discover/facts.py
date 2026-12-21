"""Store dated product facts and retain their history in SQLite or PostgreSQL."""

import re
from contextlib import closing
from datetime import date, datetime, timezone

from . import db as database
from .account_guard import fact_key_account, hold_account
from .db import connect


KINDS = ("audience", "task", "capability", "limit", "plan", "competitor", "phrase", "community")
CAPABILITY_VALUES = ("supported", "unsupported")


def _required_text(value, field, maximum, *, trimmed_length=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    if len(value.strip() if trimmed_length else value) > maximum:
        raise ValueError(f"{field} must be at most {maximum} characters")
    return value


class FactStore:
    """Append product facts and read the latest evidence for each kind and name."""

    def __init__(self, path):
        self.path = path
        if database.once(path, "facts", self._create_postgres):
            return
        with closing(connect(path)) as connection, connection:
            connection.executescript(
                """
                BEGIN;
                CREATE TABLE IF NOT EXISTS product_facts (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    product TEXT NOT NULL,
                    kind TEXT NOT NULL CHECK (kind IN ('audience', 'task', 'capability', 'limit', 'plan', 'competitor', 'phrase', 'community')),
                    name TEXT NOT NULL,
                    value TEXT NOT NULL,
                    source TEXT NOT NULL,
                    dated TEXT NOT NULL,
                    saved TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS product_facts_lookup
                    ON product_facts (product, kind, name, seq);
                """
            )
            self._widen_kinds(connection)

    @staticmethod
    def _create_postgres(connection):
        connection.execute(f"""CREATE TABLE IF NOT EXISTS product_facts (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            product TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ({", ".join(repr(k) for k in KINDS)})),
            name TEXT NOT NULL,
            value TEXT NOT NULL,
            source TEXT NOT NULL,
            dated TEXT NOT NULL,
            saved TEXT NOT NULL)""")
        connection.execute("CREATE INDEX IF NOT EXISTS product_facts_lookup ON product_facts (product, kind, name, seq)")

    @staticmethod
    def _widen_kinds(connection):
        """Rebuild a table created before the profile kinds so its CHECK accepts them."""
        sql = connection.execute("SELECT sql FROM sqlite_master WHERE name = 'product_facts'").fetchone()[0]
        if "'community'" in sql:
            return
        connection.executescript(
            f"""
            BEGIN;
            ALTER TABLE product_facts RENAME TO product_facts_old;
            DROP INDEX IF EXISTS product_facts_lookup;
            CREATE TABLE product_facts (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                product TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ({", ".join(repr(k) for k in KINDS)})),
                name TEXT NOT NULL,
                value TEXT NOT NULL,
                source TEXT NOT NULL,
                dated TEXT NOT NULL,
                saved TEXT NOT NULL
            );
            INSERT INTO product_facts SELECT * FROM product_facts_old;
            DROP TABLE product_facts_old;
            CREATE INDEX product_facts_lookup ON product_facts (product, kind, name, seq);
            """
        )

    def save(self, product, facts):
        """Append a valid batch and return the product's current facts."""
        _required_text(product, "product", 80, trimmed_length=True)
        if not isinstance(facts, list) or not facts:
            raise ValueError("facts must be a non-empty list")

        now = datetime.now(timezone.utc)
        saved = now.isoformat()
        rows = []
        seen = set()
        for fact in facts:
            if not isinstance(fact, dict):
                raise ValueError("each fact must be a dict")
            kind = fact.get("kind")
            if kind not in KINDS:
                raise ValueError("invalid fact kind")
            name = _required_text(fact.get("name"), "name", 80, trimmed_length=True)
            value = _required_text(fact.get("value"), "value", 500)
            if kind == "capability" and value not in CAPABILITY_VALUES:
                raise ValueError("capability value must be supported or unsupported")
            source = _required_text(fact.get("source"), "source", 500, trimmed_length=True)
            dated = fact.get("dated")
            if not isinstance(dated, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", dated) is None:
                raise ValueError("dated must be a calendar date in YYYY-MM-DD format")
            if date.fromisoformat(dated) > now.date():
                raise ValueError("dated must be today or earlier in UTC")
            identity = (kind, name)
            if identity in seen:
                raise ValueError("duplicate kind and name in batch")
            seen.add(identity)
            rows.append((product, kind, name, value, source, dated, saved))

        account = fact_key_account(product)
        try:
            with closing(connect(self.path)) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                if account is not None:
                    hold_account(connection, account)
                connection.executemany(
                    """
                    INSERT INTO product_facts (product, kind, name, value, source, dated, saved)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
                return self._facts(connection, product)
        except database.Error as error:
            raise ValueError("could not save product facts") from error

    def facts(self, product):
        """Return current facts for the product in save order."""
        with closing(connect(self.path)) as connection:
            return self._facts(connection, product)

    @staticmethod
    def _facts(connection, product):
        connection.row_factory = database.NAMED_ROWS
        rows = connection.execute(
            """
            SELECT kind, name, value, source, dated
            FROM product_facts
            WHERE seq IN (
                SELECT MAX(seq) FROM product_facts
                WHERE product = ? GROUP BY kind, name
            )
            ORDER BY seq
            """,
            (product,),
        )
        return [dict(row) for row in rows]

    def capability(self, product, name):
        """Return current capability evidence or an unknown result."""
        with closing(connect(self.path)) as connection:
            connection.row_factory = database.NAMED_ROWS
            row = connection.execute(
                """
                SELECT kind, name, value, source, dated FROM product_facts
                WHERE product = ? AND kind = 'capability' AND name = ?
                ORDER BY seq DESC LIMIT 1
                """,
                (product, name),
            ).fetchone()
        if row is None:
            return {"kind": "capability", "name": name, "value": "unknown", "source": None, "dated": None}
        return dict(row)

    def history(self, product, kind, name):
        """Return every version of a fact, including when it was saved."""
        with closing(connect(self.path)) as connection:
            connection.row_factory = database.NAMED_ROWS
            rows = connection.execute(
                """
                SELECT kind, name, value, source, dated, saved FROM product_facts
                WHERE product = ? AND kind = ? AND name = ?
                ORDER BY seq
                """,
                (product, kind, name),
            )
            return [dict(row) for row in rows]
