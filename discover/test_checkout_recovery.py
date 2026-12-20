import sqlite3
import tempfile
from contextlib import closing
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from discover import billing
from discover.access import Access, Active, Ambiguous, Create, Pending, Reuse
from discover.billing import BillingError, CheckoutSession
from discover.test_checkout_reservation import URL, CheckoutBilling
from discover.test_access_state import FakeClock

GRACE = billing.LOST_CHECKOUT_GRACE
SUBSCRIPTION = {"id": "sub", "product_id": "starter-id", "status": "active",
                "current_period_end": "2027-06-01T00:00:00Z"}


class ListingBilling(CheckoutBilling):
    def __init__(self):
        super().__init__()
        self.listed = []
        self.since = []
        self.listing = []
        self.listing_error = False
        self.during = None

    def checkout_sessions(self, account, *, since=None):
        self.listed.append(account)
        self.since.append(since)
        if self.during is not None:
            self.during()
        if self.listing_error:
            raise BillingError("Billing provider unavailable")
        return [session for session in self.listing if session.account == account]


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.clock, self.billing = FakeClock(), ListingBilling()
        self.path, self.env = Path(temp.name) / "store.db", {"EB_PAYMENTS": "1"}
        self.access = Access(self.path, self.billing, self.env, self.clock)
        self.other = Access(self.path, self.billing, self.env, self.clock)
        window = patch.object(billing, "POLAR_IDEMPOTENCY_WINDOW", 0)
        window.start()
        self.addCleanup(window.stop)
        self.first = self.access.begin_checkout("account", "starter")
        self.assertIsInstance(self.first, Create)
        self.started = self.clock.now
        self.billing.sessions.clear()
        self.assertTrue(self.access.finish_checkout("account", self.first.token, Ambiguous()))
        self.lost = self.clock.now

    def session(self, status="open", offset=0, account="account", id="co-1", url=URL):
        return CheckoutSession(id, status, self.started + timedelta(seconds=offset), account,
                               url if status == "open" else None, "tomorrow" if status == "open" else None)

    def row(self):
        return self.access._read("account")

    def begin(self, plan="pro", access=None):
        return (access or self.access).begin_checkout("account", plan)

    def advance(self, seconds):
        self.clock.advance(seconds=seconds)

    def pause_is_3s(self):
        self.assertEqual(self.row()["checkout_inflight_until"], (self.clock.now + timedelta(seconds=3)).isoformat(
            timespec="microseconds"))

    def test_next_begin_lists_once_and_adopts_open_session(self):
        self.billing.listing = [self.session()]
        self.assertEqual(self.begin("pro"), Reuse(URL))
        self.assertEqual(self.billing.listed, ["account"])
        self.assertIn(("select", "co-1", "pro"), self.billing.calls)
        self.assertEqual(self.billing.sessions, {})
        row = self.row()
        self.assertEqual((row["checkout_state"], row["checkout_id"]), ("open", "co-1"))

    def test_paid_wins_and_grants_no_access(self):
        for sessions in ([self.session(), self.session("succeeded", 1, id="paid")],
                         [self.session("expired", 1), self.session("confirmed", 2, id="paid")],
                         [self.session("succeeded", 1, id="old"), self.session("succeeded", 2, id="paid")]):
            with self.subTest(sessions=[s.status for s in sessions]):
                self.billing.listing = sessions
                self.assertEqual(self.begin(), Pending())
                row = self.row()
                self.assertEqual((row["checkout_state"], row["checkout_id"]), ("completed", "paid"))
                self.assertTrue(self.access.state("account")["pending_checkout"])
                self.assertFalse(self.access.allows("account"))
                self.assertEqual(self.billing.sessions, {})
                self.reset_to_lost()

    def reset_to_lost(self):
        with self.access._connection(write=True) as conn:
            conn.execute("""UPDATE billing_access SET checkout_state = 'uncertain', checkout_id = NULL,
                            checkout_inflight_until = NULL WHERE account = 'account'""")
        self.advance(10)

    def test_paid_stays_unentitled_until_sync_shows_active_subscription(self):
        self.billing.listing = [self.session("succeeded")]
        self.assertEqual(self.begin(), Pending())
        self.assertFalse(self.access.allows("account"))
        self.billing.rows["account"] = [SUBSCRIPTION]
        self.assertTrue(self.access.sync("account", force=True))
        self.assertTrue(self.access.allows("account"))
        self.assertEqual(self.row()["checkout_state"], "none")

    def release_at_once(self, status):
        self.billing.listing = [self.session(status, 5)]
        decision = self.begin()
        self.assertIsInstance(decision, Create)
        self.assertNotEqual(decision.token, self.first.token)

    def test_expired_session_after_started_releases_at_once(self):
        self.release_at_once("expired")

    def test_failed_session_after_started_releases_at_once(self):
        self.release_at_once("failed")

    def test_failed_session_before_started_waits_for_grace(self):
        self.billing.listing = [self.session("failed", -60)]
        self.advance(10)
        self.assertEqual(self.begin(), Pending())
        self.advance(110)
        self.assertIsInstance(self.begin(), Create)
        self.assertEqual(len(self.billing.listed), 2)

    def test_absent_session_waits_until_grace(self):
        self.advance(GRACE - 3)
        self.assertEqual(self.begin(), Pending())
        self.pause_is_3s()
        self.advance(3)
        self.assertIsInstance(self.begin(), Create)

    def test_match_window_boundaries(self):
        self.billing.listing = [self.session("open", -119)]
        self.assertEqual(self.begin(), Reuse(URL))

    def test_session_outside_window_is_ignored(self):
        self.billing.listing = [self.session("open", -121)]
        self.assertEqual(self.begin(), Pending())
        self.assertEqual(self.row()["checkout_state"], "uncertain")
        self.advance(GRACE)
        self.assertIsInstance(self.begin(), Create)

    def test_failures_and_unclear_listings_stay_pending(self):
        cases = {
            "error": lambda: setattr(self.billing, "listing_error", True),
            "several_open": lambda: setattr(self.billing, "listing", [self.session(), self.session(id="co-2")]),
        }
        for name, arrange in cases.items():
            with self.subTest(name=name):
                self.billing.listing_error, self.billing.listing = False, []
                arrange()
                before = len(self.billing.listed)
                self.assertEqual(self.begin(), Pending())
                self.assertEqual(len(self.billing.listed), before + 1)
                self.assertEqual(self.row()["checkout_state"], "uncertain")
                self.assertEqual(self.billing.sessions, {})
                self.pause_is_3s()
                self.advance(3)

    def test_listing_passes_the_match_window_start(self):
        self.billing.listing = [self.session()]
        self.assertEqual(self.begin("pro"), Reuse(URL))
        self.assertEqual(self.billing.since, [self.started - timedelta(seconds=billing.CHECKOUT_CLOCK_ALLOWANCE)])

    def test_changed_token_returns_pending_without_listing(self):
        self.assertEqual(self.access._recover_lost("account", "stale-token", None), Pending())
        self.assertEqual(self.billing.listed, [])
        self.assertEqual(self.row()["checkout_state"], "uncertain")

    def test_only_another_accounts_sessions_wait_for_grace_then_create(self):
        self.billing.listing = [self.session(account="other")]
        self.advance(10)
        self.assertEqual(self.begin(), Pending())
        self.assertEqual(self.row()["checkout_state"], "uncertain")
        self.assertEqual(self.billing.listed, ["account"])
        self.advance(GRACE - 10)
        self.assertIsInstance(self.begin(), Create)

    def test_recovery_safety_net_rejects_foreign_session(self):
        from discover.access import Unclear, _recovery
        decision = _recovery([self.session(account="other")], "account", self.started, self.lost, self.clock.now)
        self.assertEqual(decision, Unclear("unreadable"))

    def test_fallback_still_releases_after_failed_lookup(self):
        self.billing.listing_error = True
        self.advance(billing.CHECKOUT_MAX_LIFETIME + 599)
        self.assertEqual(self.begin(), Pending())
        self.pause_is_3s()
        self.advance(1)
        before = len(self.billing.listed)
        self.assertIsInstance(self.begin(), Create)
        self.assertEqual(len(self.billing.listed), before)

    def test_call_during_pause_does_not_list(self):
        self.advance(10)
        self.assertEqual(self.begin(), Pending())
        lease = self.row()["checkout_inflight_until"]
        listed = len(self.billing.listed)
        self.advance(1)
        for access in (self.access, self.other):
            self.assertEqual(self.begin(access=access), Pending())
        self.assertEqual(len(self.billing.listed), listed)
        self.assertEqual(self.row()["checkout_inflight_until"], lease)

    def test_stale_token_result_is_dropped(self):
        def swap():
            self.billing.during = None
            with self.access._connection(write=True) as conn:
                self.access._clear(conn, "account", self.first.token)
                self.access._claim(conn, "account", "starter", self.clock.now)

        self.billing.listing = [self.session()]
        self.billing.during = swap
        self.assertEqual(self.begin(), Pending())
        row = self.row()
        self.assertEqual(row["checkout_state"], "creating")
        self.assertNotEqual(row["checkout_token"], self.first.token)
        self.assertIsNone(row["checkout_id"])

    def test_reconcile_adopts_open_without_selecting_a_product(self):
        self.billing.listing = [self.session()]
        self.access.reconcile()
        row = self.row()
        self.assertEqual((row["checkout_state"], row["checkout_id"]), ("open", "co-1"))
        self.assertFalse([call for call in self.billing.calls if call[0] == "select"])

    def test_reconcile_marks_paid(self):
        self.billing.listing = [self.session("succeeded")]
        self.access.reconcile()
        self.assertEqual(self.row()["checkout_state"], "completed")
        self.assertFalse(self.access.allows("account"))

    def test_reconcile_release_clears_and_never_creates(self):
        self.advance(GRACE - 1)
        self.access.reconcile()
        self.assertEqual(self.row()["checkout_state"], "uncertain")
        self.advance(5)
        self.access.reconcile()
        row = self.row()
        self.assertEqual(row["checkout_state"], "none")
        self.assertEqual(self.billing.sessions, {})

    def test_reconcile_failure_stays_pending(self):
        self.billing.listing_error = True
        self.access.reconcile()
        self.assertEqual(self.row()["checkout_state"], "uncertain")
        self.pause_is_3s()

    def test_reconcile_skips_active_retryable_and_leased_rows(self):
        listed = len(self.billing.listed)
        with patch.object(billing, "POLAR_IDEMPOTENCY_WINDOW", 3600):
            self.access.reconcile()
        self.assertEqual(len(self.billing.listed), listed)
        with self.access._connection(write=True) as conn:
            conn.execute("UPDATE billing_access SET checkout_inflight_until = ? WHERE account = 'account'",
                         ((self.clock.now + timedelta(seconds=30)).isoformat(),))
        self.access.reconcile()
        self.assertEqual(len(self.billing.listed), listed)
        with self.access._connection(write=True) as conn:
            conn.execute("UPDATE billing_access SET checkout_inflight_until = NULL WHERE account = 'account'")
        self.billing.rows["account"] = [SUBSCRIPTION]
        self.access.reconcile()
        self.assertEqual(len(self.billing.listed), listed)

    def test_definite_first_failure_and_known_session_never_list(self):
        self.setUp()
        with self.access._connection(write=True) as conn:
            self.access._clear(conn, "account", self.first.token)
        again = self.begin("starter")
        self.assertIsInstance(again, Create)
        from discover.access import Definite
        self.assertTrue(self.access.finish_checkout("account", again.token, Definite()))
        self.assertEqual(self.row()["checkout_state"], "none")
        third = self.begin("starter")
        created = self.billing.create_checkout(third.body, third.key)
        self.assertTrue(self.access.finish_checkout("account", third.token, created))
        self.assertEqual(self.begin("pro"), Reuse(URL))
        self.assertEqual(self.billing.listed, [])

    def test_active_account_is_not_listed(self):
        self.billing.rows["account"] = [SUBSCRIPTION]
        self.access.sync("account", force=True)
        self.assertEqual(self.begin(), Active())
        self.assertEqual(self.billing.listed, [])


class SqliteColumnTest(unittest.TestCase):
    def test_column_is_added_to_existing_database_and_two_instances_start(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "old.db"
            old = Path(billing.__file__).with_name("migrations") / "0006_paid_access.sql"
            with closing(sqlite3.connect(path)) as conn:
                conn.execute(old.read_text(encoding="utf-8").split(";", 1)[0])
            clock = FakeClock()
            first = Access(path, ListingBilling(), {"EB_PAYMENTS": "1"}, clock)
            second = Access(path, ListingBilling(), {"EB_PAYMENTS": "1"}, clock)
            with closing(sqlite3.connect(path)) as conn:
                columns = [row[1] for row in conn.execute("PRAGMA table_info(billing_access)")]
            self.assertEqual(columns.count("checkout_lost_at"), 1)
            self.assertEqual(first.state("a")["mode"], second.state("a")["mode"])


if __name__ == "__main__":
    unittest.main()
