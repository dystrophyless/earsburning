"""Exercise background account writes on either side of cleanup."""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from discover import db as database, fit_cache, reddit_collect, scoring
from discover.guardtest import deleting, paused_writer
from discover.test_reddit_collect import NOW, Recorded, profile_data
from discover.test_support import close_idle_connections

ACCOUNT = "u0000000000000001"
OTHER = "u0000000000000002"
TABLES = {
    "scoring": ("post_scores",),
    "fit": ("fit_matches",),
    "collector": ("collected_channels", "collected_gone", "collected_posts", "collected_status"),
    "collector_failure": ("collected_status",),
}


class CleanupRefused(Exception):
    pass


class WorkerWriterChecks:
    def setUp(self):
        self.path = self.database_path()
        self.profile = profile_data()
        with closing(database.connect(self.path)) as db, db:
            db.execute("CREATE TABLE users (email TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE)")
            for account in ACCOUNT, OTHER:
                db.execute("INSERT INTO users VALUES (?, ?)", (f"{account}@example.test", account))
            scoring.setup(db)
            fit_cache.setup(db)
            reddit_collect.setup(db)

    def write(self, name, account):
        if name == "scoring":
            items = [{"id": "post", "title": "Looking for a scheduling tool"}]
            return scoring.score_items(self.path, account, items, scoring.RuleProvider(), self.profile)
        if name == "fit":
            key = (account, self.profile["product"], "post", "post-v1", "facts-v1", "model", "evaluator")
            return fit_cache._save(self.path, key, {"state": "checked"})

        transport = Recorded()
        transport.fail = name == "collector_failure"
        updated = Mock()
        scheduler = reddit_collect.Scheduler(
            self.path, transport_factory=lambda db, clock: transport, on_update=updated, clock=lambda: NOW,
        )
        # A profile loaded before cleanup can still be in the scheduler's current batch.
        with patch.object(scheduler, "_profiles", return_value=[(account, self.profile)]):
            self.assertEqual(scheduler.step(), scheduler.gap)
        return updated.call_count

    def counts(self, db, name, account):
        return [db.execute(f"SELECT COUNT(*) FROM {table} WHERE account=?", (account,)).fetchone()[0]
                for table in TABLES[name]]

    def assert_written(self, name, account):
        with closing(database.connect(self.path)) as db:
            counts = self.counts(db, name, account)
            self.assertTrue(all(counts), dict(zip(TABLES[name], counts)))

    def assert_empty(self, name, account):
        tables = TABLES["collector"] if name == "collector_failure" else TABLES[name]
        with closing(database.connect(self.path)) as db:
            for table in tables:
                self.assertIsNone(db.execute(f"SELECT 1 FROM {table} WHERE account=?", (account,)).fetchone(),
                                  table)

    def assert_skipped(self, name, result):
        self.assertEqual(result, {"scoring": (0, 0), "fit": False,
                                  "collector": 0, "collector_failure": 0}[name])

    def test_deleted_account_is_skipped_and_other_account_and_owner_can_write(self):
        with deleting(self.path, ACCOUNT):
            pass
        # The failure case needs a fresh status row for each account.
        for name in ("scoring", "fit", "collector_failure", "collector"):
            with self.subTest(writer=name):
                with self.assertLogs("discover", level="INFO") as logs:
                    result = self.write(name, ACCOUNT)
                self.assertTrue(any("skipped because the account was deleted" in line for line in logs.output))
                self.assert_skipped(name, result)
                self.assert_empty(name, ACCOUNT)
                for account in OTHER, "owner":
                    self.write(name, account)
                    self.assert_written(name, account)
                if name == "collector_failure":
                    with closing(database.connect(self.path)) as db, db:
                        db.execute("DELETE FROM collected_status")

    def test_writers_can_use_a_database_without_users(self):
        with closing(database.connect(self.path)) as db, db:
            db.execute("DROP TABLE users")
        for name in ("scoring", "fit", "collector"):
            with self.subTest(writer=name):
                self.write(name, ACCOUNT)
                self.assert_written(name, ACCOUNT)

    def submit_blocked(self, pool, operation):
        started = Event()

        def run():
            started.set()
            return operation()

        future = pool.submit(run)
        self.assertTrue(started.wait(5))
        with self.assertRaises(TimeoutError):
            future.result(timeout=0.1)
        return future

    def test_writer_holds_account_until_cleanup_can_see_the_write(self):
        for name in TABLES:
            with self.subTest(writer=name):
                # Clear the status row left by the successful collector before testing failure.
                if name == "collector_failure":
                    with closing(database.connect(self.path)) as db, db:
                        for table in TABLES["collector"]:
                            db.execute(f"DELETE FROM {table}")

                def cleanup():
                    with deleting(self.path, ACCOUNT) as db:
                        if any(self.counts(db, name, ACCOUNT)):
                            raise CleanupRefused()

                with ThreadPoolExecutor(1) as pool:
                    with paused_writer(lambda: self.write(name, ACCOUNT)) as writer:
                        cleanup_result = self.submit_blocked(pool, cleanup)
                    writer.result(timeout=5)
                    with self.assertRaises(CleanupRefused):
                        cleanup_result.result(timeout=5)
                self.assert_written(name, ACCOUNT)

    def test_writer_waits_for_cleanup_then_skips_account(self):
        for name in TABLES:
            with self.subTest(writer=name):
                with closing(database.connect(self.path)) as db, db:
                    db.execute("INSERT INTO users VALUES (?, ?) ON CONFLICT DO NOTHING",
                               (f"{ACCOUNT}@example.test", ACCOUNT))
                with ThreadPoolExecutor(1) as pool:
                    with deleting(self.path, ACCOUNT):
                        writer = self.submit_blocked(pool, lambda: self.write(name, ACCOUNT))
                    self.assert_skipped(name, writer.result(timeout=5))
                self.assert_empty(name, ACCOUNT)


class SQLiteWorkerWriterTests(WorkerWriterChecks, unittest.TestCase):
    def database_path(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        return str(Path(directory) / "workers.sqlite")


class PostgresWorkerWriterTests(WorkerWriterChecks, unittest.TestCase):
    def database_path(self):
        url = os.environ.get("EB_TEST_DATABASE_URL", "")
        if not database.is_postgres(url):
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                self.fail("EB_TEST_DATABASE_URL must name a disposable PostgreSQL database")
            self.skipTest("set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
        self.addCleanup(close_idle_connections)
        schema = "worker_writers_" + uuid4().hex
        with closing(database.connect(url)) as db, db:
            db.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(self.drop_schema, url, schema)
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["options"] = f"{query.get('options', '')} -csearch_path={schema}".strip()
        return urlunsplit(parts._replace(query=urlencode(query)))

    @staticmethod
    def drop_schema(url, schema):
        with closing(database.connect(url)) as db, db:
            db.execute(f"DROP SCHEMA {schema} CASCADE")
