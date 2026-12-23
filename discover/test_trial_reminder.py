import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from threading import Event
from unittest.mock import patch

from discover.access import Access
from discover.auth import Auth
from discover.db import NAMED_ROWS, connect
from discover.mailer import FakeMailer, trial_reminder_message
from discover.test_access_state import FakeBilling, FakeClock
from discover.test_support import cheap_hashing
from discover.trial_reminder import send_due


def setUpModule():
    cheap_hashing()


class ReminderFixture:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "store.sqlite"
        self.auth_path = Path(temp.name) / "auth.sqlite"
        auth = Auth(self.auth_path)
        self.email, _ = auth.signup("founder@example.test", "test-password")
        self.account = auth.account(self.email)
        self.clock = FakeClock()
        self.billing = FakeBilling()
        self.env = {"EB_PAYMENTS": "1"}
        self.access = Access(self.path, self.billing, self.env, self.clock)
        self.mailer = FakeMailer(self.clock)
        self.trial_end = (self.clock() + timedelta(days=2)).isoformat()
        self.subscription = {
            "id": "sub-reminder", "product_id": "pro-id", "status": "trialing",
            "trial_end": self.trial_end, "current_period_end": self.trial_end, "amount": 3900, "currency": "usd",
        }
        self.billing.rows[self.account] = [self.subscription]
        self.access.sync(self.account)

    def dispatch(self, access=None):
        send_due(access or self.access, self.auth_path, self.mailer, "https://app.example.test", self.clock)

    def reminders(self):
        with closing(connect(self.path)) as conn:
            conn.row_factory = NAMED_ROWS
            return [dict(row) for row in conn.execute("SELECT * FROM trial_reminders ORDER BY trial_end")]


class TrialReminderTests(ReminderFixture, unittest.TestCase):
    def test_dispatch_at_48_hours_once_with_approved_message(self):
        self.clock.advance(seconds=-1)
        self.dispatch()
        self.assertEqual(self.reminders(), [])
        self.clock.advance(seconds=1)
        self.dispatch()
        self.dispatch()
        self.dispatch(Access(self.path, self.billing, self.env, self.clock))
        (email_id, recipient, subject, message, html, sent_at), = self.mailer.messages
        self.assertEqual(recipient, self.email)
        self.assertEqual(sent_at, self.clock())
        self.assertEqual(subject, "Your earsburning trial ends on Dec 22, 2026")
        self.assertEqual(message, (
            "Your 7-day earsburning trial of Pro ends on Dec 22, 2026.\n\n"
            "On that day we'll charge $39.00 to the card you added, and then $39.00 every month.\n\n"
            "To keep looking for new posts, you don't need to do anything.\n"
            "To stop before you're charged, cancel from your billing page: https://app.example.test/billing\n\n"
            "If earsburning finds no post that fits your product in your first paid month, "
            "reply to this email and we'll look into a refund."
        ))
        self.assertIn("<strong>Dec 22, 2026</strong>", html)
        self.assertEqual(html.count("<strong>$39.00</strong>"), 2)
        self.assertEqual(html.count("<a "), 1)
        self.assertNotIn("<img", html)
        (row,) = self.reminders()
        self.assertEqual((row["state"], row["email_id"], row["attempts"]), ("sent", email_id, 1))

    def test_two_instances_cannot_send_concurrently(self):
        second_access = Access(self.path, self.billing, self.env, self.clock)
        sending, release = Event(), Event()
        original = self.mailer.send_message

        def pause_send(*args, **kwargs):
            sending.set()
            if not release.wait(5):
                raise TimeoutError("send did not resume")
            return original(*args, **kwargs)

        with patch.object(self.mailer, "send_message", side_effect=pause_send), ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.dispatch)
            try:
                self.assertTrue(sending.wait(5))
                pool.submit(self.dispatch, second_access).result(5)
            finally:
                release.set()
            first.result(5)
        self.assertEqual(len(self.mailer.messages), 1)
        self.assertEqual(self.reminders()[0]["attempts"], 1)

    def test_previously_synced_cancellation_prevents_creation(self):
        self.subscription["cancel_at_period_end"] = True
        self.access.sync(self.account, force=True)
        self.dispatch()
        self.assertEqual(self.reminders(), [])
        self.assertEqual(self.mailer.keys, [])

    def test_rechecks_polar_after_claim_and_skips_cancelled_trial(self):
        initial = self.billing.subscriptions

        def cancel_after_claim(account):
            self.assertEqual(self.reminders()[0]["state"], "sending")
            self.subscription["cancel_at_period_end"] = True
            return initial(account)

        with patch.object(self.billing, "subscriptions", side_effect=cancel_after_claim):
            self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "skipped")
        self.assertEqual(self.mailer.keys, [])

    def test_switch_off_leaves_existing_reminders_untouched(self):
        self.mailer.outcomes.append("rejected")
        self.dispatch()
        rows = self.reminders()
        self.env.clear()
        self.dispatch()
        self.assertEqual(self.reminders(), rows)
        self.assertEqual(len(self.mailer.keys), 1)

    def test_escapes_every_value_in_html(self):
        _, text, html = trial_reminder_message("<Pro>", "<$39>", "<date>", 'https://app.example.test/"&')
        for value in ("&lt;Pro&gt;", "&lt;$39&gt;", "&lt;date&gt;", "&quot;&amp;/billing"):
            self.assertIn(value, html)
        self.assertNotIn("<Pro>", html)
        self.assertIn("<Pro>", text)
