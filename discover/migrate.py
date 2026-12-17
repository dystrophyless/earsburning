"""Apply numbered PostgreSQL migrations from the release image."""
from contextlib import closing
from pathlib import Path
import os

from . import db


DIRECTORY = Path(__file__).with_name("migrations")


def migrations():
    files = sorted(DIRECTORY.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    steps = [(int(file.name[:4]), file) for file in files]
    if not steps or [n for n, _ in steps] != list(range(1, len(steps) + 1)):
        raise RuntimeError("Migration versions must be contiguous starting at 0001")
    return steps


def run(url):
    steps = migrations()
    with db.psycopg.connect(url, connect_timeout=10, prepare_threshold=None) as conn:
        # Share the legacy schema creation lock during the first rolling upgrade.
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (db.WRITE_LOCK,))
        conn.execute("CREATE TABLE IF NOT EXISTS discover_schema_migrations (version INTEGER PRIMARY KEY)")
        applied = {row[0] for row in conn.execute("SELECT version FROM discover_schema_migrations")}
        if applied != set(range(1, max(applied, default=0) + 1)):
            raise RuntimeError("The migration ledger has gaps")
        for version, file in steps:
            if version not in applied:
                conn.execute(file.read_text(encoding="utf-8"), prepare=False)
                conn.execute("INSERT INTO discover_schema_migrations VALUES (%s)", (version,))
    print(f"Discover schema ready through migration {steps[-1][0]:04d}", flush=True)


def require_current(url):
    if os.environ.get("EB_MANAGED_SCHEMA") != "1":
        return
    if not db.is_postgres(url):
        raise RuntimeError("Managed schema requires PostgreSQL")
    with closing(db.connect(url)) as conn:
        applied = {row[0] for row in conn.execute("SELECT version FROM discover_schema_migrations")}
    if any(version not in applied for version, _ in migrations()):
        raise RuntimeError("Run the release migration task before starting Discover")


if __name__ == "__main__":
    url = os.environ.get("EB_DATABASE_URL", "")
    if not db.is_postgres(url) or db.psycopg is None:
        raise SystemExit("Migration requires EB_DATABASE_URL and psycopg")
    run(url)
