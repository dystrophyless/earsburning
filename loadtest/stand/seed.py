"""Seed the load-test stand or manage its tuning index inventory."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from discover import db
from discover.auth import Auth
from discover.scoring import RuleProvider, scorer
from loadtest import fixtures


INDEXES_SQL = Path(__file__).with_name("indexes.sql")
INDEX_COLUMNS = ("schemaname", "tablename", "indexname", "indexdef")


def database_url():
    if override := os.environ.get("LOADTEST_DATABASE_URL"):
        return override
    host = os.environ.get("DB_HOST", "")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise ValueError("DB_HOST must be a database hostname")
    # libpq reads the ECS-injected PGPASSWORD directly from the environment.
    return f"postgresql://discover@{host}:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem"


def seed_shard(target, s3, bucket, run, offset, count, browser):
    auth = Auth(target)
    refresh = {"sources": [fixtures.fixture_source], "scorer": scorer(RuleProvider())}
    with TemporaryDirectory(prefix="loadtest-seed-") as temp_dir:
        manifest = Path(temp_dir) / f"{offset}.json"
        # fixtures.seed creates the new file exclusively with mode 0600.
        fixtures.seed(auth, manifest, count, browser, refresh)
        s3.upload_file(str(manifest), bucket, f"{run}/seed/{offset}.json",
                       ExtraArgs={"ContentType": "application/json"})


def postgres_connection(target):
    if not db.is_postgres(target):
        raise ValueError("Index operations require PostgreSQL")
    return db.connect(target)


def apply_indexes(target):
    with closing(postgres_connection(target)) as connection, connection:
        connection.executescript(INDEXES_SQL.read_text(encoding="utf-8"))


def upload_inventory(target, s3, bucket, run, label):
    with closing(postgres_connection(target)) as connection:
        rows = connection.execute("""
            SELECT schemaname, tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
            ORDER BY tablename, indexname
        """).fetchall()
    inventory = {
        "label": label,
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "indexes": [dict(zip(INDEX_COLUMNS, row)) for row in rows],
    }
    s3.put_object(Bucket=bucket, Key=f"{run}/inventory/{label}.json",
                  Body=json.dumps(inventory).encode("utf-8"), ContentType="application/json")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offset", type=int, help="Seed shard offset")
    mode.add_argument("--apply-indexes", action="store_true")
    mode.add_argument("--inventory", action="store_true")
    parser.add_argument("--count", type=int)
    parser.add_argument("--browser", type=int)
    parser.add_argument("--bucket")
    parser.add_argument("--run")
    parser.add_argument("--label")
    args = parser.parse_args(argv)
    if args.apply_indexes:
        if any(value is not None for value in (args.count, args.browser, args.bucket, args.run, args.label)):
            parser.error("--apply-indexes takes no additional flags")
        return args
    if not args.bucket or not args.run:
        parser.error("--bucket and --run are required")
    if args.inventory:
        if not args.label or not re.fullmatch(r"[A-Za-z0-9_-]+", args.label):
            parser.error("--inventory requires a label containing letters, digits, underscores or hyphens")
        if args.count is not None or args.browser is not None:
            parser.error("--count and --browser apply only to seed shards")
    else:
        if args.label is not None:
            parser.error("--label applies only to --inventory")
        args.browser = 0 if args.browser is None else args.browser
        if args.count is None or min(args.offset, args.count, args.browser) < 0 or args.count + args.browser == 0:
            parser.error("Seed shards require a non-negative offset and counts, and at least one account")
    return args


def main(argv=None):
    args = parse_args(argv)
    operation = "Apply indexes" if args.apply_indexes else "Capture inventory" if args.inventory else "Seed shard"
    try:
        target = database_url()
        if args.apply_indexes:
            apply_indexes(target)
            return

        import boto3

        with closing(boto3.client("s3")) as s3:
            if args.inventory:
                upload_inventory(target, s3, args.bucket, args.run, args.label)
            else:
                seed_shard(target, s3, args.bucket, args.run, args.offset, args.count, args.browser)
    except Exception as error:
        # Database and upload errors can contain private row or connection details.
        raise SystemExit(f"{operation} failed ({type(error).__name__})") from None


if __name__ == "__main__":
    main()
