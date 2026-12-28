import base64
import hmac
import json
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from discover.billing import Billing, CheckoutAmbiguous, CheckoutDefinite, Created


class BillingTrialTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = []
        self.billing = Billing("fake-token", products={"starter": "one", "pro": "two"},
                               call=self.call, webhook_secret="fixture")

    def call(self, method, url, token, body, **kwargs):
        self.calls.append((method, urlsplit(url), body, kwargs))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def test_both_products_selected_first_and_trial_only_when_eligible(self):
        args = ("pro", "account", "account@example.com", "https://example.com/billing?paid=1")
        trial = self.billing.checkout_body(*args, trial=True)
        paid = self.billing.checkout_body(*args, trial=False)
        self.assertEqual(trial["products"], ["two", "one"])
        self.assertEqual(trial["external_customer_id"], "account")
        self.assertEqual(trial["success_url"], args[-1])
        self.assertEqual(trial["trial_interval"], "day")
        self.assertEqual(trial["trial_interval_count"], 7)
        self.assertTrue(trial["allow_trial"])
        self.assertFalse(paid["allow_trial"])
        self.assertNotIn("trial_interval", paid)
        self.assertNotIn("trial_interval_count", paid)

    def test_subscription_pages_are_scoped_to_external_account_and_include_old_trials(self):
        old = {"id": "old", "status": "canceled", "trial_end": "2026-11-01T00:00:00Z"}
        new = {"id": "new", "status": "active"}
        self.responses.extend([{"items": [old], "pagination": {"max_page": 2}},
                               {"items": [new], "pagination": {"max_page": 2}}])
        self.assertEqual(self.billing.subscriptions("account/&"), [old, new])
        for index, (method, url, _, _) in enumerate(self.calls, 1):
            self.assertEqual(method, "GET")
            self.assertEqual(parse_qs(url.query),
                             {"external_customer_id": ["account/&"], "page": [str(index)], "limit": ["100"]})

    def test_create_passes_the_stable_key_and_classifies_failures(self):
        response = {"id": "checkout-1", "url": "https://sandbox.polar.sh/checkout",
                    "expires_at": "2026-12-21T00:00:00Z"}
        self.responses.append(response)
        self.assertEqual(self.billing.create_checkout({"products": ["one", "two"]}, "stable"),
                         Created(response["id"], response["url"], response["expires_at"]))
        self.assertEqual(self.calls[0][3], {"idempotency_key": "stable"})
        for failure, expected in (
            (HTTPError("", 422, "private response", {}, None), CheckoutDefinite),
            (HTTPError("", 409, "private response", {}, None), CheckoutAmbiguous),
            (HTTPError("", 502, "private response", {}, None), CheckoutAmbiguous),
            (TimeoutError("private response"), CheckoutAmbiguous),
            ({"url": "https://sandbox.polar.sh/checkout"}, CheckoutAmbiguous),
        ):
            with self.subTest(failure=failure):
                self.responses.append(failure)
                with self.assertRaises(expected) as caught:
                    self.billing.create_checkout({}, "stable")
                self.assertNotIn("private response", str(caught.exception))

    def test_known_checkout_status_update_and_customer_portal(self):
        checkout = {"status": "open", "url": "https://sandbox.polar.sh/checkout"}
        portal = {"customer_portal_url": "https://sandbox.polar.sh/portal"}
        self.responses.extend([checkout, checkout, portal])
        self.assertEqual(self.billing.checkout_status("id"), "open")
        self.assertEqual(self.billing.select_checkout_product("id", "pro"), checkout["url"])
        self.assertEqual(self.billing.portal_url("account"), portal["customer_portal_url"])
        self.assertEqual(self.calls[1][0], "PATCH")
        self.assertEqual(self.calls[1][2], {"product_id": "two"})
        self.assertEqual(self.calls[2][2], {"external_customer_id": "account"})

    def test_verified_webhook_exposes_only_the_customer_reference(self):
        for kind, data in (
            ("subscription.updated", {"customer": {"external_id": "account"}, "status": "active"}),
            ("customer.state_changed", {"external_id": "account", "active_subscriptions": []}),
            ("checkout.updated", {"external_customer_id": "account", "status": "succeeded"}),
        ):
            with self.subTest(kind=kind):
                body = json.dumps({"type": kind, "data": data}).encode()
                ts = str(int(time.time()))
                signed = b"event." + ts.encode() + b"." + body
                signature = base64.b64encode(hmac.digest(b"fixture", signed, "sha256")).decode()
                headers = {"webhook-id": "event", "webhook-timestamp": ts, "webhook-signature": "v1," + signature}
                self.assertEqual(self.billing.webhook(headers, body, customer_reference=True), (200, "account"))
                self.assertEqual(self.billing.webhook(headers, body + b" ", customer_reference=True), (401, None))
                self.assertEqual(self.billing.webhook({}, body, customer_reference=True), (401, None))
        self.assertEqual(self.calls, [])
