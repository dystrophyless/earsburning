"""HTTP gate for #308: a lost checkout acknowledgement is recovered through the real handler."""
import json
import unittest
from unittest.mock import patch

from discover import billing as billing_module
from discover.billing import CheckoutSession
from discover.test_paid_access_http import HttpBilling, PaidCase
from discover.test_support import cheap_hashing

BILLING_FAILED = "We couldn't reach our payment provider. Try again in a moment."
SECRET_BODY = "polar-body-secret"


def setUpModule():
    cheap_hashing()


class ListingBilling(HttpBilling):
    """HttpBilling whose checkout listing is scripted by the test."""

    def __init__(self):
        super().__init__()
        self.listing, self.listed, self.since = [], [], []

    def checkout_sessions(self, account, *, since=None):
        self.listed.append(account)
        self.since.append(since)
        return [session for session in self.listing if session.account == account]


class RecoveryHttpCase(PaidCase):
    def setUp(self):
        scripted = patch("discover.test_paid_access_http.HttpBilling", ListingBilling)
        scripted.start()
        self.addCleanup(scripted.stop)
        super().setUp()
        window = patch.object(billing_module, "POLAR_IDEMPOTENCY_WINDOW", 0)
        window.start()
        self.addCleanup(window.stop)
        self.token, self.account = self.user()

    def click(self):
        return self.call("POST", "/api/billing/checkout", {"plan": "starter"}, self.token)

    def lose_the_acknowledgement(self):
        self.billing.ack = "lost"
        started = self.clock.now
        status, body = self.click()
        self.billing.ack = "open"
        self.assertEqual((status, body), (502, {"error": BILLING_FAILED}))
        self.assertEqual(len(self.billing.creates), 1)
        return started

    def open_session(self, started):
        return CheckoutSession("co-0", "open", started, self.account, "https://pay.example/0", "tomorrow")

    def assertNoProviderContent(self, *responses):
        text = json.dumps(responses)
        for leak in (SECRET_BODY, "co-0", "Billing provider", "checkout/"):
            self.assertNotIn(leak, text)


class LostAcknowledgementTests(RecoveryHttpCase):
    def test_lost_acknowledgement_then_adopt_the_open_session(self):
        started = self.lose_the_acknowledgement()
        self.billing.listing = [self.open_session(started)]
        self.clock.advance(seconds=61)
        status, body = self.click()
        self.assertEqual((status, body), (200, {"url": "https://pay.example/0"}))
        self.assertEqual(len(self.billing.creates), 1)
        self.assertEqual(self.billing.listed, [self.account])
        self.assertNoProviderContent(body)

    def test_lost_acknowledgement_then_empty_listing_waits_and_creates_anew(self):
        self.lose_the_acknowledgement()
        self.clock.advance(seconds=60)
        pending = self.click()
        self.assertEqual(pending[0], 409)
        self.assertEqual(pending[1]["code"], "pending")
        self.assertTrue(self.call("GET", "/api/access", token=self.token)[1]["pending_checkout"])
        self.assertEqual(len(self.billing.creates), 1)
        self.clock.advance(seconds=61)
        status, body = self.click()
        self.assertEqual(status, 200)
        self.assertEqual(body, {"url": "https://pay.example/1"})
        self.assertEqual(len(self.billing.creates), 2)
        self.assertNoProviderContent(pending, (status, body))


if __name__ == "__main__":
    unittest.main()
