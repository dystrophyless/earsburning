import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from discover import billing
from discover.access import Access, Active, Ambiguous, Create, Created, Definite, Pending, Retry, Reuse
from discover.test_access_state import FakeBilling, FakeClock

URL = "https://example.com/checkout"


class CheckoutBilling(FakeBilling):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.sessions = {}
        self.ack = "open"

    def checkout_body(self, plan, account, email, return_url, trial):
        return {"account": account, "plan": plan, "trial": trial}

    def create_checkout(self, body, key):
        session = self.sessions.setdefault(key, Created("checkout-" + str(len(self.sessions)), URL, "tomorrow"))
        if self.ack == "lost":
            raise billing.CheckoutAmbiguous("Billing provider unavailable")
        if self.ack == "rejected":
            raise billing.CheckoutDefinite("Billing provider rejected checkout")
        return session

    def checkout_status(self, checkout_id):
        self.calls.append(("status", checkout_id))
        return self.ack

    def select_checkout_product(self, checkout_id, plan):
        self.calls.append(("select", checkout_id, plan))
        return URL


class CheckoutReservationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.clock, self.billing = FakeClock(), CheckoutBilling()
        self.path, self.env = Path(temp.name) / "store.db", {"EB_PAYMENTS": "1"}
        self.access = Access(self.path, self.billing, self.env, self.clock)
        self.other = Access(self.path, self.billing, self.env, self.clock)
        replay_window = patch.object(billing, "POLAR_IDEMPOTENCY_WINDOW", 3600)
        replay_window.start()
        self.addCleanup(replay_window.stop)

    def begin(self, plan="starter"):
        return self.access.begin_checkout("account", plan)

    def finish(self, claim, outcome):
        return self.access.finish_checkout("account", claim.token, outcome)

    def test_concurrent_requests_have_exactly_one_claim(self):
        entered, release = Event(), Event()
        original = self.billing.subscriptions

        def read(account):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("subscription test timed out")
            return original(account)

        with patch.object(self.billing, "subscriptions", read), ThreadPoolExecutor(2) as pool:
            future = pool.submit(self.begin)
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.other.begin_checkout("account", "pro"), Pending())
            finally:
                release.set()
            self.assertIsInstance(future.result(), Create)
        self.assertEqual(self.billing.reads, ["account"])

    def test_definite_first_failure_releases_and_an_eligibility_error_creates_nothing(self):
        first = self.begin()
        self.assertTrue(self.finish(first, Definite()))
        self.billing.unavailable = True
        with self.assertRaises(billing.BillingError):
            self.begin()
        self.assertEqual(self.access._read("account")["checkout_state"], "none")
        self.assertEqual(self.billing.sessions, {})
        self.billing.unavailable = False
        self.billing.rows["account"] = [{"id": "history", "status": "canceled", "trial_end": "2026-11-01T00:00:00Z"}]
        second = self.begin()
        self.assertNotEqual(first.token, second.token)
        self.assertFalse(second.trial)

    def test_lost_acknowledgement_replays_same_body_key_and_session(self):
        first = self.begin()
        self.billing.ack = "lost"
        with self.assertRaises(billing.CheckoutAmbiguous):
            self.billing.create_checkout(first.body, first.key)
        self.assertTrue(self.finish(first, Ambiguous()))
        retry = self.begin("pro")
        self.assertEqual(retry, Retry(first.token, first.body, first.key))
        self.billing.ack = "open"
        created = self.billing.create_checkout(retry.body, retry.key)
        self.assertTrue(self.finish(retry, created))
        self.assertEqual(set(self.billing.sessions), {first.key})
        self.assertEqual(self.access._read("account")["checkout_id"], created.id)

    def test_concurrent_retry_has_one_lease(self):
        first = self.begin()
        self.finish(first, Ambiguous())
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.submit(self.begin), pool.submit(self.other.begin_checkout, "account", "pro")
            self.assertCountEqual([a.result(), b.result()], [Retry(first.token, first.body, first.key), Pending()])

    def test_rejected_retry_stays_uncertain_and_old_result_is_fenced(self):
        first = self.begin()
        self.billing.ack = "lost"
        with self.assertRaises(billing.CheckoutAmbiguous):
            self.billing.create_checkout(first.body, first.key)
        self.finish(first, Ambiguous())
        retry = self.begin()
        self.billing.ack = "rejected"
        with self.assertRaises(billing.CheckoutDefinite):
            self.billing.create_checkout(retry.body, retry.key)
        self.assertTrue(self.finish(retry, Definite()))
        self.assertEqual(self.access._read("account")["checkout_state"], "uncertain")
        self.clock.advance(seconds=billing.CHECKOUT_MAX_LIFETIME + 599)
        self.assertTrue(self.access.pending("account"))
        self.assertEqual(self.begin(), Pending())
        self.clock.advance(seconds=1)
        self.assertFalse(self.access.pending("account"))
        replacement = self.begin()
        before = self.access._read("account")
        self.assertIsInstance(replacement, Create)
        self.assertNotEqual(first.token, replacement.token)
        self.assertFalse(self.finish(first, self.billing.sessions[first.key]))
        self.assertEqual(self.access._read("account"), before)

    def test_stale_creating_is_ambiguous_and_no_unverified_replay(self):
        first = self.begin()
        self.clock.advance(seconds=60)
        with patch.object(billing, "POLAR_IDEMPOTENCY_WINDOW", 0):
            self.assertEqual(self.begin(), Pending())
        row = self.access._read("account")
        self.assertEqual(row["checkout_token"], first.token)
        self.assertEqual(row["checkout_state"], "uncertain")
        self.assertEqual(row["checkout_ambiguous"], 1)

    def test_old_open_checkout_is_reused_after_confirmation_and_never_recreated(self):
        first = self.begin()
        self.finish(first, self.billing.create_checkout(first.body, first.key))
        self.clock.advance(minutes=40)
        self.assertEqual(self.begin("pro"), Reuse(URL))
        self.access.mark_return("account")
        self.assertTrue(self.access.pending("account"))
        before = list(self.billing.calls)
        self.assertEqual(self.begin(), Pending())
        self.assertEqual(self.billing.calls, before)
        self.clock.advance(minutes=15)
        self.assertEqual(self.begin(), Reuse(URL))
        self.assertEqual(set(self.billing.sessions), {first.key})

    def test_expired_then_completed_then_active(self):
        first = self.begin()
        self.finish(first, self.billing.create_checkout(first.body, first.key))
        self.billing.ack = "expired"
        second = self.begin()
        self.assertIsInstance(second, Create)
        self.assertNotEqual(first.token, second.token)
        self.finish(second, self.billing.create_checkout(second.body, second.key))
        self.billing.ack = "succeeded"
        self.assertEqual(self.begin(), Pending())
        self.assertTrue(self.access.pending("account"))
        self.billing.rows["account"] = [{"id": "sub", "product_id": "starter-id", "status": "active",
                                         "current_period_end": "2027-01-01T00:00:00Z"}]
        self.assertTrue(self.access.sync("account"))
        self.assertFalse(self.access.pending("account"))
        self.assertEqual(self.access._read("account")["checkout_state"], "none")
        self.assertEqual(self.begin(), Active())

    def test_begin_refuses_if_polar_sees_access_before_the_current_row(self):
        self.billing.rows["account"] = [{"id": "sub", "product_id": "starter-id", "status": "active",
                                         "current_period_end": "2027-01-01T00:00:00Z"}]
        self.assertEqual(self.begin(), Active())
        self.assertEqual(self.billing.sessions, {})
