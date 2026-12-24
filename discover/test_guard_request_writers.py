"""Exercise request writes on either side of account cleanup."""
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

from discover import db as database
from discover.account_guard import AccountGone
from discover.facts import FactStore
from discover.feed import Store
from discover.guardtest import deleting, paused_writer
from discover.profile import ProfileStore
from discover.signals import Competitors
from discover.test_profile import confirmed
from discover.test_support import close_idle_connections
from discover.verify import Verifier

ACCOUNT = "u0000000000000001"
EMAIL = "fixture@example.test"
FACTS = [{"kind": "audience", "name": "Founders", "value": "Founders",
          "source": "founder", "dated": "2026-01-01"}]
WRITERS = {
    "configure": {"feeds": 1},
    "setup_reset": {"feeds": 1, "setups": 1},
    "setup_keep": {"feeds": 1, "setups": 1},
    "decide": {"decisions": 1},
    "facts": {"product_facts": 1},
    "profile": {"profiles": 1},
    "competitors": {"brand_competitors": 1},
    "verify": {"email_codes": 1},
}
RACING_WRITERS = ("setup_reset", "setup_keep", "decide", "facts", "competitors", "verify")


class CleanupRefused(Exception):
    pass


class RequestWriterChecks:
    def setUp(self):
        self.path = self.database_path()
        self.mailer = Mock()
        self.verifier = Verifier(self.path, self.mailer)
        self.owner_store = Store(self.path)
        self.store = Store(self.path, ACCOUNT)
        self.facts = FactStore(self.path)
        self.profile = ProfileStore(self.path, ACCOUNT)
        self.competitors = Competitors(self.path, ACCOUNT)
        with closing(database.connect(self.path)) as db, db:
            db.execute("CREATE TABLE users (email TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE)")

    def prepare(self, name, account=ACCOUNT):
        self.mailer.reset_mock()
        with closing(database.connect(self.path)) as db, db:
            for table in ("users", "feeds", "setups", "decisions", "product_facts",
                          "profiles", "brand_competitors", "email_codes"):
                db.execute(f"DELETE FROM {table}")
            if account == ACCOUNT:
                db.execute("INSERT INTO users VALUES (?, ?)", (EMAIL, ACCOUNT))
            if name == "decide":
                db.execute("INSERT INTO feeds(account, product, terms, items) VALUES (?, ?, ?, ?)",
                           (account, "Planner", '["planning"]', '[{"id":"post"}]'))
        store = self.owner_store if account == "owner" else self.store
        if name == "profile":
            profile = self.profile if account == ACCOUNT else ProfileStore(self.path, account)
            return lambda: profile.confirm(confirmed())
        if name == "competitors":
            competitors = self.competitors if account == ACCOUNT else Competitors(self.path, account)
            return lambda: competitors.save(["Example"], brand="Planner")
        return {
            "configure": lambda: store.configure("Planner", ["planning"]),
            "setup_reset": lambda: store.setup("Planner", ["planning"], reset=True),
            "setup_keep": lambda: store.setup("Planner", ["planning"], reset=False),
            "decide": lambda: store.decide("Planner", "post", "watch"),
            "facts": lambda: self.facts.save(f"profile:{account}:1", FACTS),
            "verify": lambda: self.verifier.start(EMAIL),
        }[name]

    def counts(self, db, name):
        return {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in WRITERS[name]}

    def assert_written(self, name):
        with closing(database.connect(self.path)) as db:
            self.assertEqual(self.counts(db, name), WRITERS[name])
            if name == "profile":
                self.assertGreater(db.execute("SELECT COUNT(*) FROM product_facts").fetchone()[0], 0)
        if name == "verify":
            self.mailer.send_code.assert_called_once()

    def assert_empty(self, name):
        with closing(database.connect(self.path)) as db:
            self.assertEqual(self.counts(db, name), dict.fromkeys(WRITERS[name], 0))
            if name == "profile":
                self.assertEqual(db.execute("SELECT COUNT(*) FROM product_facts").fetchone()[0], 0)
        self.mailer.send_code.assert_not_called()

    def test_existing_and_deleted_accounts(self):
        for name in WRITERS:
            with self.subTest(writer=name, account="existing"):
                self.prepare(name)()
                self.assert_written(name)
            with self.subTest(writer=name, account="deleted"):
                write = self.prepare(name)
                with deleting(self.path, ACCOUNT):
                    pass
                with self.assertRaises(AccountGone):
                    write()
                self.assert_empty(name)

    def test_owner_and_non_profile_facts(self):
        for name in WRITERS.keys() - {"verify"}:
            with self.subTest(writer=name):
                self.prepare(name, "owner")()
                self.assert_written(name)
        self.assertEqual(self.facts.save("Server product", FACTS), FACTS)

    def test_profile_upsert_checks_the_account_after_saving_facts(self):
        write = self.prepare("profile")

        def delete_between_writes(*_):
            with deleting(self.path, ACCOUNT):
                pass

        with patch.object(self.profile.facts, "save", side_effect=delete_between_writes):
            with self.assertRaises(AccountGone):
                write()
        self.assert_empty("profile")

    def test_verify_without_users(self):
        with closing(database.connect(self.path)) as db, db:
            db.execute("DROP TABLE users")
        self.verifier.start(EMAIL)
        self.assert_written("verify")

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
        for name in RACING_WRITERS:
            with self.subTest(writer=name):
                write = self.prepare(name)

                def cleanup():
                    try:
                        with deleting(self.path, ACCOUNT) as db:
                            if any(self.counts(db, name).values()):
                                raise CleanupRefused()
                    except CleanupRefused:
                        return False
                    return True

                with ThreadPoolExecutor(1) as pool:
                    with paused_writer(write) as writer:
                        cleanup_result = self.submit_blocked(pool, cleanup)
                    writer.result(timeout=5)
                    self.assertEqual(cleanup_result.result(timeout=5), name == "verify")
                if name == "verify":
                    self.assertFalse(self.verifier.pending(EMAIL))
                    self.mailer.send_code.assert_called_once()
                else:
                    self.assert_written(name)

    def test_writer_waits_for_cleanup_then_refuses_deleted_account(self):
        for name in RACING_WRITERS:
            with self.subTest(writer=name):
                write = self.prepare(name)
                with ThreadPoolExecutor(1) as pool:
                    with deleting(self.path, ACCOUNT):
                        writer = self.submit_blocked(pool, write)
                    with self.assertRaises(AccountGone):
                        writer.result(timeout=5)
                self.assert_empty(name)


class SQLiteRequestWriterTests(RequestWriterChecks, unittest.TestCase):
    def database_path(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        return str(Path(directory) / "writers.sqlite")


class PostgresRequestWriterTests(RequestWriterChecks, unittest.TestCase):
    def database_path(self):
        url = os.environ.get("EB_TEST_DATABASE_URL", "")
        if not database.is_postgres(url):
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                self.fail("EB_TEST_DATABASE_URL must name a disposable PostgreSQL database")
            self.skipTest("set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
        self.addCleanup(close_idle_connections)
        schema = "request_writers_" + uuid4().hex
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
