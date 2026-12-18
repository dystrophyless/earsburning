"""Database connections for Discover: SQLite for a file path, PostgreSQL for a URL.

Stores call ``connect(target)`` instead of ``sqlite3.connect``. A target that
starts with ``postgresql://`` (or ``postgres://``) opens a pooled PostgreSQL
connection wrapped to behave like the small part of the sqlite3 API the stores
use: ``?`` placeholders, ``execute`` returning a cursor, ``with connection:``
committing or rolling back, ``isolation_level=None`` for explicit transactions
and ``row_factory`` for rows read by column name. Any other target is a SQLite
file path and goes straight to ``sqlite3``.

The password is never part of the URL in production: libpq reads it from
``PGPASSWORD`` in the environment.
"""
import os
import re
from .telemetry import operation
import sqlite3
from threading import Lock

PREFIXES = ("postgresql://", "postgres://")
# BEGIN IMMEDIATE takes SQLite's database write lock. PostgreSQL gets the same
# guarantee from one transaction-scoped advisory lock.
WRITE_LOCK = 4_212_018_826
POOL_SIZE = 8

try:  # The driver is only needed for PostgreSQL, so local SQLite runs keep zero dependencies.
    import psycopg
except ImportError:  # pragma: no cover - exercised only where the driver is absent
    psycopg = None

Error = (sqlite3.Error,) + ((psycopg.Error,) if psycopg else ())
IntegrityError = (sqlite3.IntegrityError,) + ((psycopg.IntegrityError,) if psycopg else ())


# Set as row_factory on either connection to read columns by name (sqlite3.Row on SQLite).
NAMED_ROWS = sqlite3.Row


def is_postgres(target):
    return isinstance(target, str) and target.startswith(PREFIXES)


def dialect(target):
    return "postgres" if is_postgres(target) else "sqlite"


def traced_sql(run, sql, params):
    with operation("SQL") as header:
        if header:
            sql = f"/*trace_id={header.split('-')[1]}*/ " + sql
        return run(sql, params)


class SQLiteConnection(sqlite3.Connection):
    def execute(self, sql, parameters=()):
        return traced_sql(super().execute, sql, parameters)

    def executemany(self, sql, parameters):
        return traced_sql(super().executemany, sql, parameters)


def connect(target, isolation_level=""):
    """Open a connection; ``isolation_level=None`` means autocommit with explicit BEGIN."""
    if is_postgres(target):
        return PgConnection(target, autocommit=isolation_level is None)
    return sqlite3.connect(target, isolation_level=isolation_level, factory=SQLiteConnection)


_once, _once_lock = set(), Lock()


def once(target, key, create):
    """Run legacy schema creation once per PostgreSQL process. Managed deployments use migrations.

    ``create`` receives a transaction holding the write lock. SQLite callers manage their own schema.
    """
    if not is_postgres(target):
        return False
    if os.environ.get("EB_MANAGED_SCHEMA") == "1":
        return True
    with _once_lock:
        if (target, key) in _once:
            return True
        db = PgConnection(target)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                create(db)
        finally:
            db.close()
        _once.add((target, key))
    return True


def ping(target):
    """True when the database answers a trivial query."""
    try:
        db = connect(target)
        try:
            return db.execute("SELECT 1").fetchone()[0] == 1
        finally:
            db.close()
    except (*Error, OSError):
        return False


_TYPES = ((re.compile(r"\bINTEGER PRIMARY KEY AUTOINCREMENT\b", re.I), "BIGSERIAL PRIMARY KEY"),
          (re.compile(r"\bBLOB\b"), "BYTEA"),
          (re.compile(r"\bREAL\b"), "DOUBLE PRECISION"))
_BEGIN = re.compile(r"\s*BEGIN(\s+(IMMEDIATE|EXCLUSIVE|DEFERRED))?\s*;?\s*", re.I)


def translate(sql):
    """SQLite SQL used by the stores -> PostgreSQL. Placeholders become %s, literal % is escaped."""
    sql = sql.replace("%", "%%").replace("?", "%s")
    if sql.lstrip()[:6].upper() == "CREATE":
        for pattern, replacement in _TYPES:
            sql = pattern.sub(replacement, sql)
    return sql


class Row(tuple):
    """A result row readable by position and by column name, like sqlite3.Row."""

    def __new__(cls, names, values):
        row = super().__new__(cls, values)
        row._names = names
        return row

    def keys(self):
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            return tuple.__getitem__(self, self._names.index(key))
        return tuple.__getitem__(self, key)


class Cursor:
    def __init__(self, cursor, rows_by_name):
        self._cursor, self._named = cursor, rows_by_name

    def _wrap(self, row):
        if row is None or not self._named:
            return row
        return Row([d.name for d in self._cursor.description], row)

    def fetchone(self):
        if self._cursor.description is None:
            return None
        return self._wrap(self._cursor.fetchone())

    def fetchall(self):
        if self._cursor.description is None:
            return []
        return [self._wrap(r) for r in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class _Pool:
    def __init__(self):
        self.idle, self.lock = {}, Lock()

    def get(self, url):
        with self.lock:
            idle = self.idle.setdefault(url, [])
            while idle:
                conn = idle.pop()
                if not conn.closed and conn.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
                    return conn
                conn.close()
        # A transaction pool can assign a different server connection per transaction.
        return psycopg.connect(url, connect_timeout=10, prepare_threshold=None)

    def put(self, url, conn):
        if conn.closed or conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            conn.close()
            return
        with self.lock:
            idle = self.idle.setdefault(url, [])
            if len(idle) < POOL_SIZE:
                idle.append(conn)
                return
        conn.close()


_pool = _Pool()


class PgConnection:
    """sqlite3-style facade over one pooled psycopg connection."""

    def __init__(self, url, autocommit=False):
        if psycopg is None:
            raise RuntimeError("PostgreSQL needs the psycopg package; see discover/README.md")
        self.url, self.row_factory, self._broken = url, None, False
        self._conn = _pool.get(url)
        self._conn.autocommit = autocommit

    @property
    def dialect(self):
        return "postgres"

    def execute(self, sql, params=()):
        if _BEGIN.fullmatch(sql):
            # Explicit transactions: BEGIN once (autocommit mode only), then take the write lock.
            if self._conn.autocommit:
                self._run("BEGIN", ())
            return self._run("SELECT pg_advisory_xact_lock(%s)", (WRITE_LOCK,))
        if sql.strip().upper() in ("COMMIT", "ROLLBACK"):
            return self._run(sql.strip().upper(), ())
        return self._run(translate(sql), params)

    def executemany(self, sql, rows):
        cursor = self._conn.cursor()
        try:
            traced_sql(cursor.executemany, translate(sql), rows)
        except psycopg.OperationalError:
            self._broken = True
            raise
        return Cursor(cursor, False)

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip() and not _BEGIN.fullmatch(statement) and statement.strip().upper() != "COMMIT":
                self.execute(statement)

    def _run(self, sql, params):
        cursor = self._conn.cursor()
        try:
            traced_sql(cursor.execute, sql, params)
        except psycopg.OperationalError:
            self._broken = True
            raise
        return Cursor(cursor, self.row_factory is not None)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        if self._conn is None or self._conn.closed or self._conn.autocommit:
            return False
        if kind is None:
            self._conn.commit()
        else:
            self._conn.rollback()
        return False

    def close(self):
        conn, self._conn = self._conn, None
        if conn is None:
            return
        if self._broken:
            conn.close()
            return
        try:
            if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                conn.rollback()
            conn.autocommit = False
        except psycopg.Error:
            conn.close()
            return
        _pool.put(self.url, conn)
