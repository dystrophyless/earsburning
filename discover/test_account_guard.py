"""Test user holds and cleanup schema classification on both databases."""
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from discover import account_guard as guard, db as database, migrate, reddit_collect, scoring, social_schedule, status
from discover.access import Access
from discover.auth import Auth
from discover.feed import Store
from discover.free_check import FreeChecks
from discover.guardtest import deleting, paused_writer
from discover.profile import ProfileStore
from discover.signals import Competitors
from discover.test_support import close_idle_connections
from discover.trial_reminder import send_due
from discover.verify import Verifier

EMAIL = "fixture@example.test"
ACCOUNT, GONE = "u0000000000000001", "u0000000000000000"


class GuardChecks:
    def test_holds_follow_database_layout(self):
        with closing(database.connect(self.path)) as db, db:
            self.assertFalse(guard.has_users(db))
            guard.hold_account(db, GONE)
            self.assertIsNone(guard.hold_email(db, EMAIL))
            self.assertEqual(guard.hold_existing(db, [GONE, "owner"]), {GONE, "owner"})
            self.create_user(db)
            self.assertTrue(guard.has_users(db))
            with patch.object(guard, "_after_hold") as hook:
                guard.hold_account(db, ACCOUNT)
                self.assertEqual(guard.hold_email(db, EMAIL), ACCOUNT)
                guard.hold_account(db, "owner")
                with self.assertRaises(guard.AccountGone):
                    guard.hold_account(db, GONE)
                with self.assertRaises(guard.AccountGone):
                    guard.hold_email(db, "absent@example.test")
                self.assertEqual(hook.call_count, 2)
            db.execute("DROP TABLE users")
            self.assertFalse(guard.has_users(db))

    def test_hold_joins_an_existing_write_transaction(self):
        with closing(database.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.create_user(db)
            guard.hold_account(db, ACCOUNT)
            self.assertEqual(guard.hold_email(db, EMAIL), ACCOUNT)
            self.assertEqual(guard.hold_existing(db, [ACCOUNT]), {ACCOUNT})

    def test_bulk_holds_only_living_accounts_in_order(self):
        with closing(database.connect(self.path)) as db, db:
            self.create_user(db)
            traced = Mock(wraps=db, dialect=getattr(db, "dialect", "sqlite"))
            if not database.is_postgres(self.path):
                traced.in_transaction = db.in_transaction
            actual = guard.hold_existing(traced, [ACCOUNT, "owner", GONE, ACCOUNT])
            self.assertEqual(actual, {ACCOUNT, "owner"})
            queries = [call.args for call in traced.execute.call_args_list if "WHERE account=" in call.args[0]]
            self.assertEqual([params for _, params in queries], [(GONE,), (ACCOUNT,)])
            if database.is_postgres(self.path):
                self.assertTrue(all(sql.endswith("FOR KEY SHARE") for sql, _ in queries))

    def test_full_schema_has_no_unclassified_or_missing_tables(self):
        self.create_schema()
        with closing(database.connect(self.path)) as db, db:
            reddit_collect.setup(db)
            self.assertEqual(guard.unclassified_tables(db), [])
            self.assertEqual(guard.missing_tables(db), [])
            self.assertIsNotNone(db.execute("SELECT COUNT(*) FROM signup_slots").fetchone())
            self.assertEqual(db.execute("SELECT checkout_lost_at FROM billing_access").fetchall(), [])
            db.execute("DROP TABLE product_facts")
            self.assertEqual(guard.missing_tables(db), ["product_facts"])

    def test_extra_account_table_reported(self):
        with closing(database.connect(self.path)) as db, db:
            db.execute("CREATE TABLE extra_account_data (account TEXT)")
            self.assertEqual(guard.unclassified_tables(db), ["extra_account_data"])

    def create_user(self, db):
        db.execute("""CREATE TABLE users (
            email TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE)""")
        db.execute("INSERT INTO users VALUES (?, ?)", (EMAIL, ACCOUNT))


class SQLiteGuardTests(GuardChecks, unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = str(Path(directory) / "guard.sqlite")

    def create_schema(self):
        Auth(self.path)
        Verifier(self.path, None)
        Store(self.path)
        ProfileStore(self.path, "owner")
        Competitors(self.path, "owner")
        FreeChecks(self.path, {}, None)
        access = Access(self.path, None, {"EB_PAYMENTS": "1"})
        send_due(access, self.path, None, "")
        social_schedule.ensure(self.path)
        status.ensure(self.path)
        with closing(database.connect(self.path)) as db, db:
            scoring.setup(db)

    def test_fact_key_account(self):
        self.assertEqual(guard.fact_key_account(f"profile:{ACCOUNT}:42"), ACCOUNT)
        self.assertIsNone(guard.fact_key_account("profile:"))
        self.assertIsNone(guard.fact_key_account("profile::42"))
        self.assertIsNone(guard.fact_key_account("server product"))


class PostgresGuardTests(GuardChecks, unittest.TestCase):
    def setUp(self):
        url = os.environ.get("EB_TEST_DATABASE_URL", "")
        if not database.is_postgres(url):
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                self.fail("EB_TEST_DATABASE_URL must name a disposable PostgreSQL database")
            self.skipTest("set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
        self.addCleanup(close_idle_connections)
        schema = "guard_" + uuid4().hex
        with closing(database.connect(url)) as db, db:
            db.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(self.drop_schema, url, schema)
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["options"] = f"{query.get('options', '')} -csearch_path={schema}".strip()
        self.path = urlunsplit(parts._replace(query=urlencode(query)))

    def drop_schema(self, url, schema):
        with closing(database.connect(url)) as db, db:
            db.execute(f"DROP SCHEMA {schema} CASCADE")

    def create_schema(self):
        migrate.run(self.path)
        with closing(database.connect(self.path)) as db:
            applied = {version for (version,) in db.execute("SELECT version FROM discover_schema_migrations")}
        self.assertTrue({7, 8} <= applied)

    def test_deleting_waits_for_held_row(self):
        with closing(database.connect(self.path)) as db, db:
            self.create_user(db)
        writer_pid = []

        def write():
            with closing(database.connect(self.path)) as db, db:
                writer_pid.append(db.execute("SELECT pg_backend_pid()").fetchone()[0])
                guard.hold_account(db, ACCOUNT)

        def delete():
            with deleting(self.path, ACCOUNT):
                pass

        with ThreadPoolExecutor(1) as pool:
            with paused_writer(write) as writer:
                deletion = pool.submit(delete)
                self.assert_delete_blocked(writer_pid[0])
            writer.result(timeout=5)
            deletion.result(timeout=5)
        with closing(database.connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM users WHERE account=?", (ACCOUNT,)).fetchone())

    def assert_delete_blocked(self, writer_pid):
        deadline = time.monotonic() + 5
        with closing(database.connect(self.path, isolation_level=None)) as db:
            while time.monotonic() < deadline:
                if db.execute(
                    "SELECT 1 FROM pg_stat_activity WHERE ? = ANY(pg_blocking_pids(pid))", (writer_pid,)
                ).fetchone():
                    return
                time.sleep(0.02)
        self.fail("Cleanup never waited on the writer's PostgreSQL row lock")
