"""Checkout routes for #298 against a scripted Polar."""
import sqlite3
import unittest
from contextlib import closing
from threading import Event, Thread

from discover.test_paid_access_http import PaidCase
from discover.test_support import cheap_hashing

CHECKOUT = "/api/billing/checkout"
PENDING = "We're confirming your subscription. This may take a moment."


def setUpModule():
    cheap_hashing()


class CheckoutHttpTests(PaidCase):
    def pay(self, token, plan="starter"):
        return self.call("POST", CHECKOUT, {"plan": plan}, token)

    def test_a_quiet_result_is_still_a_trial(self):
        token, account = self.user()
        self.fit.percentages = {post["id"]: 10 for post in self.posts}
        self.assertEqual(self.call("POST", "/api/free-check", token=token)[0], 202)
        self.assertEqual(self.call("GET", "/api/free-check", token=token)[1]["result"]["outcome"], "quiet")
        status, body = self.pay(token)
        self.assertEqual((status, body), (200, {"url": "https://pay.example/0"}))
        self.assertEqual(self.billing.bodies, [{"account": account, "plan": "starter", "trial": True}])

    def test_an_account_that_had_a_trial_is_charged_at_once(self):
        token, account = self.user()
        self.billing.rows[account] = [{"id": "old", "status": "canceled", "product_id": "starter-id",
                                       "trial_end": "2026-11-01T00:00:00Z", "ended_at": "2026-11-02T00:00:00Z"}]
        self.assertEqual(self.pay(token)[0], 200)
        self.assertFalse(self.billing.bodies[0]["trial"])

    def test_two_concurrent_checkouts_make_one_create(self):
        token, _ = self.user()
        entered, release, first = Event(), Event(), []

        def hold(body, key):
            entered.set()
            self.assertTrue(release.wait(5))

        self.billing.hook = hold
        worker = Thread(target=lambda: first.append(self.pay(token)))
        worker.start()
        try:
            self.assertTrue(entered.wait(5))
            status, body = self.pay(token, "pro")
            self.assertEqual((status, body["code"], body["error"]), (409, "pending", PENDING))
        finally:
            release.set()
            worker.join(5)
        self.assertEqual(first, [(200, {"url": "https://pay.example/0"})])
        self.assertEqual(len(self.billing.creates), 1)

    def test_ambiguous_create_is_retried_with_the_same_key_and_returns_the_same_url(self):
        token, _ = self.user()
        self.billing.ack = "lost"
        status, body = self.pay(token)
        self.assertEqual(status, 502)
        self.assertNotIn("url", body)
        self.billing.ack = "open"
        self.clock.advance(minutes=2)
        self.assertEqual(self.pay(token), (200, {"url": "https://pay.example/0"}))
        self.assertEqual(len(set(self.billing.creates)), 1)
        self.assertEqual(len(self.billing.sessions), 1)

    def test_rejected_retry_after_an_ambiguous_create_waits_out_the_session_lifetime(self):
        token, _ = self.user()
        self.billing.ack = "lost"
        self.assertEqual(self.pay(token)[0], 502)
        self.billing.ack = "rejected"
        self.clock.advance(minutes=2)
        self.assertEqual(self.pay(token)[0], 502)
        self.billing.ack = "open"
        self.clock.advance(hours=2)  # Past the replay window.
        creates = len(self.billing.creates)
        self.assertEqual(self.pay(token)[1]["code"], "pending")
        self.clock.advance(hours=22)
        self.assertEqual(self.pay(token)[1]["code"], "pending")
        self.assertEqual(len(self.billing.creates), creates)
        self.clock.advance(hours=1)  # 24 h session lifetime plus 10 minutes has passed.
        status, body = self.pay(token)
        self.assertEqual((status, body), (200, {"url": "https://pay.example/1"}))
        self.assertEqual(len(set(self.billing.creates)), 2)

    def test_a_stale_token_result_is_not_returned_or_stored(self):
        token, account = self.user()

        def supersede(body, key):
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("UPDATE billing_access SET checkout_token='newer' WHERE account=?", (account,))

        self.billing.hook = supersede
        status, body = self.pay(token)
        self.assertEqual((status, body["code"]), (409, "pending"))
        row = self.access._read(account)
        self.assertEqual((row["checkout_token"], row["checkout_url"], row["checkout_state"]),
                         ("newer", None, "creating"))

    def test_payment_return_blocks_checkout_without_calling_polar(self):
        token, account = self.user()
        self.assertEqual(self.call("POST", "/api/billing/return", token=token), (204, None))
        status, body = self.pay(token)
        self.assertEqual((status, body["code"]), (409, "pending"))
        self.assertEqual((self.billing.creates, self.billing.reads, self.billing.selected), ([], [], []))
        self.assertTrue(self.call("GET", "/api/billing", token=token)[1]["pending"])

    def test_expired_confirmation_reuses_the_open_session(self):
        token, _ = self.user()
        self.assertEqual(self.pay(token), (200, {"url": "https://pay.example/0"}))
        self.call("POST", "/api/billing/return", token=token)
        self.clock.advance(minutes=16)
        self.assertEqual(self.pay(token, "pro"), (200, {"url": "https://pay.example/0"}))
        self.assertEqual(len(self.billing.creates), 1)
        self.assertEqual(self.billing.selected, [("co-0", "pro")])

    def test_active_account_and_unknown_plan_are_refused(self):
        token, account = self.user()
        self.assertEqual(self.pay(token, "enterprise")[0], 400)
        self.grant(account)
        self.call("GET", "/api/access", token=token)
        self.assertEqual(self.pay(token)[1]["code"], "active")
        self.assertEqual(self.billing.creates, [])

    def test_polar_outage_while_checking_eligibility_is_a_502_without_a_create(self):
        token, _ = self.user()
        self.billing.unavailable = True
        status, body = self.pay(token)
        self.assertEqual(status, 502)
        self.assertEqual(self.billing.creates, [])

    def test_portal_and_return_use_only_the_session_account(self):
        token, account = self.user()
        self.assertEqual(self.call("POST", "/api/billing/portal", {"account": "other"}, token),
                         (200, {"url": "https://portal.example/" + account}))
        self.assertEqual(self.access._read("other"), {})


if __name__ == "__main__":
    unittest.main()
