"""Exercise billing writers on both sides of the account cleanup transaction."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from functools import partial
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from discover import db, migrate
from discover.access import Access, _iso
from discover.account_guard import AccountGone
from discover.auth import Auth
from discover.free_check import FreeChecks
from discover.guardtest import deleting, paused_writer
from discover.test_access_state import FakeBilling, FakeClock
from discover.test_support import cheap_hashing, close_idle_connections
from discover.trial_reminder import _Reminders


def setUpModule():
    cheap_hashing()


class CleanupRefused(Exception):
    """Roll back the fixture deletion when the writer made the account ineligible."""


class BillingWriterChecks:
    def setup_stores(self, auth_path):
        self.auth = Auth(auth_path)
        self.account = self.create_account("first")
        self.clock = FakeClock()
        self.billing = FakeBilling()
        self.access = Access(self.path, self.billing, {"EB_PAYMENTS": "1"}, self.clock)
        self.jobs = []
        self.checks = FreeChecks(self.path, {}, None, lambda: self.clock().timestamp(), self.jobs.append)
        self.reminders = _Reminders(self.access, auth_path, None, "https://example.test", self.clock)
        self.reminders._due()

    def create_account(self, name):
        email, _ = self.auth.signup(f"{name}@example.test", "test-password")
        return self.auth.account(email)

    def add_trial(self, account):
        end = (self.clock() + timedelta(days=2)).isoformat()
        self.billing.rows[account] = [{
            "id": f"trial-{account}", "product_id": "pro-id", "status": "trialing",
            "trial_end": end, "current_period_end": end,
        }]
        self.assertTrue(self.access.sync(account))

    def start_check(self):
        store = SimpleNamespace(account=self.account, current=lambda: "Planner",
                                feed=lambda product: {"terms": ["calendar"]})
        return self.checks.start(self.account, store, {"product": "Planner", "description": "A calendar"})

    def draft_writer(self):
        item = {"id": "hn:one", "title": "Calendar help", "url": "https://example.test/one",
                "platform": "Hacker News", "posted": _iso(self.clock()), "match": {"state": "unscored"}}
        with closing(db.connect(self.path)) as conn, conn:
            check_id, = conn.execute("""INSERT INTO free_checks(account, seq, product, digest, state, started, items)
                VALUES (?, 1, 'Planner', 'version', 'done', ?, ?) RETURNING id""",
                (self.account, _iso(self.clock()), json.dumps([item]))).fetchone()
        return partial(self.checks.save_draft, self.account, check_id, item["id"], "Draft", "own")

    def checkout_sync(self):
        return self.access.sync(self.account, force=True)

    def has_row(self, table, account, conn=None):
        if conn is None:
            with closing(db.connect(self.path)) as connection:
                return self.has_row(table, account, connection)
        return conn.execute(f"SELECT 1 FROM {table} WHERE account = ?", (account,)).fetchone() is not None

    def submit_blocked(self, pool, operation):
        started = Event()

        def run():
            started.set()
            return operation()

        pending = pool.submit(run)
        self.assertTrue(started.wait(5))
        with self.assertRaises(TimeoutError):
            pending.result(timeout=0.2)
        return pending

    def writer_first(self, writer, table):
        def cleanup():
            # The helper deletes the user inside the transaction. Roll the deletion back
            # when the eligibility check sees the row the writer just committed.
            with self.assertRaises(CleanupRefused):
                with deleting(self.path, self.account) as conn:
                    if self.has_row(table, self.account, conn):
                        raise CleanupRefused()

        with ThreadPoolExecutor(1) as pool:
            with paused_writer(writer) as writing:
                cleaning = self.submit_blocked(pool, cleanup)
            writing.result(timeout=10)
            cleaning.result(timeout=10)
        self.assertTrue(self.has_row(table, self.account))
        self.assertTrue(self.has_row("users", self.account))

    def cleanup_first(self, writer, table, refused=False):
        with ThreadPoolExecutor(1) as pool:
            with deleting(self.path, self.account):
                writing = self.submit_blocked(pool, writer)
            if refused:
                with self.assertRaises(AccountGone):
                    writing.result(timeout=10)
            else:
                writing.result(timeout=10)
        self.assertFalse(self.has_row(table, self.account))

    def test_sync_before_cleanup(self):
        self.writer_first(self.checkout_sync, "billing_access")

    def test_cleanup_before_sync(self):
        self.cleanup_first(self.checkout_sync, "billing_access")
        with self.assertLogs("discover.access", "INFO") as logs:
            self.assertFalse(self.checkout_sync())
            state = self.access.state(self.account)
        self.assertEqual(logs.output, ["INFO:discover.access:billing_account_gone"] * 2)
        self.assertEqual(state["mode"], "restricted")
        self.assertFalse(state["trial_eligible"])
        self.assertFalse(self.has_row("billing_access", self.account))

    def test_start_before_cleanup(self):
        self.writer_first(self.start_check, "free_checks")
        self.assertEqual(len(self.jobs), 1)

    def test_cleanup_before_start(self):
        self.cleanup_first(self.start_check, "free_checks", refused=True)
        self.assertEqual(self.jobs, [])

    def test_save_draft_before_cleanup(self):
        self.writer_first(self.draft_writer(), "free_check_drafts")
        self.assertEqual(self.checks.drafts(self.account)[0]["text"], "Draft")

    def test_cleanup_before_save_draft(self):
        # Retain the completed check to exercise the account guard independently of draft validation.
        self.cleanup_first(self.draft_writer(), "free_check_drafts", refused=True)

    def test_due_before_cleanup(self):
        self.add_trial(self.account)
        self.writer_first(self.reminders._due, "trial_reminders")

    def test_cleanup_before_due(self):
        other = self.create_account("other")
        self.add_trial(self.account)
        self.add_trial(other)
        # The fixture retains the deleted account's stale billing row as a candidate.
        self.cleanup_first(self.reminders._due, "trial_reminders")
        self.assertTrue(self.has_row("trial_reminders", other))


class SQLiteBillingWriterTests(BillingWriterChecks, unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.directory / "billing.sqlite"
        self.setup_stores(self.path)

    def test_split_file_sync_and_reminders(self):
        self.path = self.directory / "split-billing.sqlite"
        self.setup_stores(self.directory / "split-auth.sqlite")
        self.add_trial(self.account)
        self.assertEqual(self.access.state(self.account)["mode"], "active")
        self.assertEqual(len(self.reminders._due()), 1)
        self.assertTrue(self.has_row("trial_reminders", self.account))


class PostgresBillingWriterTests(BillingWriterChecks, unittest.TestCase):
    def setUp(self):
        url = os.environ.get("EB_TEST_DATABASE_URL", "")
        if not db.is_postgres(url):
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                self.fail("EB_TEST_DATABASE_URL must name a disposable PostgreSQL database")
            self.skipTest("set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
        self.addCleanup(close_idle_connections)
        schema = "guard_billing_" + uuid4().hex
        with closing(db.connect(url)) as conn, conn:
            conn.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(self.drop_schema, url, schema)
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["options"] = f"{query.get('options', '')} -csearch_path={schema}".strip()
        self.path = urlunsplit(parts._replace(query=urlencode(query)))
        migrate.run(self.path)
        self.setup_stores(self.path)

    @staticmethod
    def drop_schema(url, schema):
        with closing(db.connect(url)) as conn, conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
