"""Per-source collection status for operators: last success, last error. Not shown to users."""
from contextlib import closing
from datetime import datetime, timezone

from . import db as database
from .db import connect


def _create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS source_status (
        source TEXT PRIMARY KEY, checked TEXT, success TEXT, error TEXT)""")


def ensure(path):
    if not database.once(path, "source_status", _create):
        with closing(connect(path)) as db, db:
            _create(db)


def record(path, source, error=None):
    ensure(path)
    stamp = datetime.now(timezone.utc).isoformat()
    success = None if error else stamp
    with closing(connect(path)) as db, db:
        db.execute("""INSERT INTO source_status(source, checked, success, error) VALUES (?, ?, ?, ?)
            ON CONFLICT(source) DO UPDATE SET checked=excluded.checked,
            success=COALESCE(excluded.success, source_status.success),
            error=COALESCE(excluded.error, source_status.error)""", (source, stamp, success, error))


def read(path):
    ensure(path)
    with closing(connect(path)) as db:
        return {source: dict(checked=checked, last_success=success, last_error=error,
                             failing=success != checked)
                for source, checked, success, error in db.execute(
                    "SELECT source, checked, success, error FROM source_status ORDER BY source")}
