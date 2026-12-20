import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from discover.access import Access
from discover.billing import BillingError


class FakeClock:
    def __init__(self):
        self.now = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **interval):
        self.now += timedelta(**interval)


class FakeBilling:
    products = {"starter": "starter-id", "pro": "pro-id"}

    def __init__(self):
        self.rows = {}
        self.reads = []
        self.unavailable = False

    def subscriptions(self, account):
        self.reads.append(account)
        if self.unavailable:
            raise BillingError("Billing provider unavailable")
        return self.rows.get(account, [])

    def checkout_sessions(self, account, *, since=None):
        raise BillingError("Billing provider unavailable")


class AccessStateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.clock = FakeClock()
        self.billing = FakeBilling()
        self.env = {"EB_PAYMENTS": "1"}
        self.access = Access(Path(temp.name) / "store.db", self.billing, self.env, self.clock)

    def subscription(self, status, **extra):
        row = {"id": "sub_1", "product_id": "starter-id", "status": status,
               "current_period_end": (self.clock() + timedelta(days=2)).isoformat()}
        row.update(extra)
        self.billing.rows["account"] = [row]
        return row

    def test_switch_and_legacy_account(self):
        self.assertEqual(self.access.state("legacy")["mode"], "restricted")
        self.assertFalse(self.access.allows("legacy"))
        self.assertEqual(self.access.polling_accounts(), set())
        self.env.clear()
        self.assertEqual(self.access.state("legacy")["mode"], "open")
        self.assertTrue(self.access.allows("legacy"))
        self.assertIsNone(self.access.polling_accounts())
        self.assertFalse(self.access.sync("legacy"))
        self.assertEqual(self.billing.reads, [])

    def test_subscription_states_dates_and_revocation(self):
        trial_end = self.clock() + timedelta(days=1)
        for status, extra, active, field in (
            ("trialing", {"trial_end": trial_end.isoformat()}, True, "trial_end"),
            ("trialing", {"trial_end": trial_end.isoformat(), "cancel_at_period_end": True},
             True, "current_period_end"),
            ("active", {}, True, "current_period_end"),
            ("past_due", {}, True, "current_period_end"),
            ("canceled", {"cancel_at_period_end": True}, True, "current_period_end"),
            ("canceled", {"ended_at": self.clock().isoformat()}, False, None),
            ("revoked", {}, False, None),
            ("incomplete", {}, False, None),
            ("incomplete_expired", {}, False, None),
            ("unpaid", {}, False, None),
        ):
            with self.subTest(status=status, extra=extra):
                row = self.subscription(status, **extra)
                self.access.sync("account", force=True)
                state = self.access.state("account")
                self.assertEqual(state["mode"], "active" if active else "restricted")
                expected = datetime.fromisoformat(row[field]) if field else None
                actual = datetime.fromisoformat(state["access_until"]) if state["access_until"] else None
                self.assertEqual(actual, expected)

    def test_expiry_and_outage_extension_never_grants_unentitled_account(self):
        self.subscription("active")
        self.assertTrue(self.access.sync("account"))
        self.assertFalse(self.access.sync("account"))
        self.assertEqual(self.access.polling_accounts(), {"account"})
        self.clock.advance(days=2)
        self.assertFalse(self.access.allows("account"))
        self.billing.unavailable = True
        with self.assertLogs("discover.access", "WARNING"):
            self.assertEqual(self.access.reconcile(), set())
            with self.assertRaises(BillingError):
                self.access.sync("legacy")
        self.assertTrue(self.access.allows("account"))
        self.assertFalse(self.access.allows("legacy"))
        self.assertTrue(self.access.state("account")["provider_error"])
        self.billing.unavailable = False
        self.billing.rows.clear()
        self.access.sync("account", force=True)
        self.assertFalse(self.access.allows("account"))
        self.assertFalse(self.access.state("account")["provider_error"])
        self.assertEqual(self.access.state("account")["ended"]["kind"], "plan")

    def test_old_trial_is_remembered_even_when_provider_removes_it(self):
        self.subscription("canceled", trial_start=self.clock().isoformat())
        self.assertFalse(self.access.trial_eligible("account"))
        self.access.sync("account")
        self.billing.rows.clear()
        self.assertFalse(self.access.trial_eligible("account"))
        self.assertTrue(self.access.trial_eligible("legacy"))
        self.billing.unavailable = True
        with self.assertRaises(BillingError):
            self.access.trial_eligible("account")

    def test_outage_cannot_restore_a_period_already_confirmed_ended(self):
        self.subscription("past_due", current_period_end=self.clock().isoformat())
        self.assertFalse(self.access.sync("account"))
        self.billing.unavailable = True
        with self.assertLogs("discover.access", "WARNING"), self.assertRaises(BillingError):
            self.access.sync("account", force=True)
        self.assertFalse(self.access.allows("account"))

    def test_duplicate_alert_and_pending_clear(self):
        first = self.subscription("trialing", trial_end=(self.clock() + timedelta(days=1)).isoformat())
        self.billing.rows["account"].append(dict(first, id="sub_2"))
        self.access.mark_return("account")
        self.assertTrue(self.access.pending("account"))
        with self.assertLogs("discover.access", "WARNING") as logs:
            self.assertTrue(self.access.sync("account"))
        self.assertIn("billing_duplicate_subscription", logs.output[0])
        self.assertFalse(self.access.pending("account"))
        self.assertIsNone(self.access._read("account")["return_confirming_until"])
        self.assertEqual(self.access.state("legacy")["subscription"], None)

    def test_sync_intervals(self):
        self.access.sync("account")
        self.clock.advance(seconds=2)
        self.access.sync("account", min_interval=3)
        self.clock.advance(seconds=1)
        self.access.sync("account")
        self.assertEqual(len(self.billing.reads), 1)
        self.access.sync("account", min_interval=3)
        self.access.mark_return("account")
        self.clock.advance(seconds=3)
        self.access.sync("account")
        self.assertEqual(len(self.billing.reads), 3)
