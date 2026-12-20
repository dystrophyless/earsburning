import unittest
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from discover.billing import CHECKOUT_CLOCK_ALLOWANCE, LOST_CHECKOUT_GRACE, Billing, BillingError


def item(**changes):
    row = {"id": "chk-1", "status": "expired", "created_at": "2026-12-20T10:00:00Z",
           "external_customer_id": "account"}
    row.update(changes)
    return row


def page(items, max_page=1):
    return {"items": items, "pagination": {"max_page": max_page}}


class CheckoutSessionsTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = []
        self.billing = Billing("fake-token", call=self.call)

    def call(self, method, url, token, body, **kwargs):
        self.calls.append((method, urlsplit(url)))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def test_constants(self):
        self.assertEqual((LOST_CHECKOUT_GRACE, CHECKOUT_CLOCK_ALLOWANCE), (120, 120))

    def test_request_is_scoped_to_account_and_paged(self):
        self.responses = [page([])]
        self.assertEqual(self.billing.checkout_sessions("account"), [])
        method, url = self.calls[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url.path, "/v1/checkouts/")
        self.assertEqual(parse_qs(url.query),
                         {"external_customer_id": ["account"], "page": ["1"], "limit": ["100"]})

    def test_two_pages_are_combined(self):
        self.responses = [page([item(id="a")], 2), page([item(id="b", status="succeeded")], 2)]
        found = self.billing.checkout_sessions("account")
        self.assertEqual([s.id for s in found], ["a", "b"])
        self.assertEqual(parse_qs(self.calls[1][1].query)["page"], ["2"])
        self.assertEqual(found[0].created, datetime(2026, 12, 20, 10, tzinfo=timezone.utc))

    def test_open_session_keeps_url_and_expiry(self):
        self.responses = [page([item(status="open", url="https://pay.example/c", expires_at="2026-12-21T10:00:00Z")])]
        found = self.billing.checkout_sessions("account")[0]
        self.assertEqual((found.url, found.expires), ("https://pay.example/c", "2026-12-21T10:00:00Z"))
        self.assertNotIn("pay.example", repr(found))

    def test_reference_fallback_and_foreign_reference_returned(self):
        row = item(id="x")
        del row["external_customer_id"]
        row["customer_external_id"] = "someone-else"
        self.responses = [page([row])]
        self.assertEqual(self.billing.checkout_sessions("account")[0].account, "someone-else")

    def test_page_failure_raises(self):
        self.responses = [page([item()], 2), HTTPError("https://x", 500, "no", {}, None)]
        with self.assertRaises(BillingError):
            self.billing.checkout_sessions("account")

    def test_not_configured_raises(self):
        with self.assertRaises(BillingError):
            Billing("", call=self.call).checkout_sessions("account")
        self.assertEqual(self.calls, [])

    def test_malformed_pages_raise(self):
        for body in (None, [], {"pagination": {"max_page": 1}}, {"items": []},
                     {"items": [], "pagination": {"max_page": "1"}}, {"items": [1], "pagination": {"max_page": 1}}):
            with self.subTest(body=body):
                self.responses = [body]
                with self.assertRaises(BillingError):
                    self.billing.checkout_sessions("account")

    def test_malformed_items_raise(self):
        cases = {
            "bad id": item(id="bad id!"),
            "unknown status": item(status="pending"),
            "bad created": item(created_at="yesterday"),
            "missing created": item(created_at=None),
            "naive created": item(created_at="2026-12-20T10:00:00"),
            "missing reference": item(external_customer_id=None),
            "open without url": item(status="open", expires_at="2026-12-21T10:00:00Z"),
            "open http url": item(status="open", url="http://x.example", expires_at="2026-12-21T10:00:00Z"),
            "open without expiry": item(status="open", url="https://x.example"),
        }
        for name, row in cases.items():
            with self.subTest(name):
                self.responses = [page([row])]
                with self.assertRaises(BillingError) as raised:
                    self.billing.checkout_sessions("account")
                self.assertEqual(str(raised.exception), "Billing provider error")


if __name__ == "__main__":
    unittest.main()
