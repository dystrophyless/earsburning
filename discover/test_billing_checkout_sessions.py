import unittest
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from discover.billing import (CHECKOUT_CLOCK_ALLOWANCE, CHECKOUT_LIST_MAX_PAGES, LOST_CHECKOUT_GRACE, Billing,
                              BillingError)

SINCE = datetime(2026, 12, 20, 9, tzinfo=timezone.utc)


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
        self.assertEqual((LOST_CHECKOUT_GRACE, CHECKOUT_CLOCK_ALLOWANCE, CHECKOUT_LIST_MAX_PAGES), (120, 120, 10))

    def test_request_walks_the_unfiltered_list(self):
        self.responses = [page([])]
        self.assertEqual(self.billing.checkout_sessions("account", since=SINCE), [])
        method, url = self.calls[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url.path, "/v1/checkouts/")
        self.assertEqual(parse_qs(url.query), {"sorting": ["-created_at"], "page": ["1"], "limit": ["100"]})
        self.assertNotIn("external_customer_id", url.query)

    def test_mixed_page_keeps_only_own_sessions(self):
        foreign = item(id="f", external_customer_id="other", status="bogus", created_at="2026-12-20T11:30:00Z")
        bare = item(id="n", created_at="2026-12-20T11:00:00Z", status="bogus")
        del bare["external_customer_id"]
        fallback = item(id="fb", created_at="2026-12-20T10:30:00Z")
        del fallback["external_customer_id"]
        fallback["customer_external_id"] = "account"
        self.responses = [page([foreign, bare, fallback, item(id="own")])]
        found = self.billing.checkout_sessions("account", since=SINCE)
        self.assertEqual([s.id for s in found], ["fb", "own"])
        self.assertEqual(found[1].created, datetime(2026, 12, 20, 10, tzinfo=timezone.utc))

    def test_stops_at_first_older_item_and_keeps_item_at_since(self):
        self.responses = [page([item(id="a"), item(id="edge", created_at="2026-12-20T09:00:00Z"),
                                item(id="old", created_at="2026-12-20T08:59:59Z")], 3)]
        found = self.billing.checkout_sessions("account", since=SINCE)
        self.assertEqual([s.id for s in found], ["a", "edge"])
        self.assertEqual(len(self.calls), 1)

    def test_two_pages_when_first_is_all_newer(self):
        self.responses = [page([item(id="a")], 2), page([item(id="b", created_at="2026-12-20T09:30:00Z")], 2)]
        found = self.billing.checkout_sessions("account", since=SINCE)
        self.assertEqual([s.id for s in found], ["a", "b"])
        self.assertEqual(parse_qs(self.calls[1][1].query)["page"], ["2"])

    def test_last_page_ends_walk(self):
        self.responses = [page([item(id="a")], 1)]
        self.assertEqual(len(self.billing.checkout_sessions("account", since=SINCE)), 1)
        self.assertEqual(len(self.calls), 1)

    def test_open_session_keeps_url_and_expiry(self):
        self.responses = [page([item(status="open", url="https://pay.example/c", expires_at="2026-12-21T10:00:00Z")])]
        found = self.billing.checkout_sessions("account", since=SINCE)[0]
        self.assertEqual((found.url, found.expires), ("https://pay.example/c", "2026-12-21T10:00:00Z"))
        self.assertNotIn("pay.example", repr(found))

    def test_out_of_order_raises(self):
        older, newer = item(id="a", created_at="2026-12-20T10:00:00Z"), item(id="b", created_at="2026-12-20T10:01:00Z")
        for responses in ([page([older, newer])], [page([older], 2), page([newer], 2)]):
            with self.subTest(pages=len(responses)):
                self.calls.clear()
                self.responses = list(responses)
                with self.assertRaises(BillingError):
                    self.billing.checkout_sessions("account", since=SINCE)

    def test_item_without_valid_created_at_raises(self):
        for value in (None, "yesterday", "2026-12-20T10:00:00"):
            with self.subTest(value=value):
                self.responses = [page([item(id="x", external_customer_id="other", created_at=value)])]
                with self.assertRaises(BillingError):
                    self.billing.checkout_sessions("account", since=SINCE)

    def test_page_failure_raises(self):
        self.responses = [page([item()], 2), HTTPError("https://x", 500, "no", {}, None)]
        with self.assertRaises(BillingError):
            self.billing.checkout_sessions("account", since=SINCE)

    def test_cap_of_ten_full_pages_raises(self):
        self.responses = [page([item(id="p%d" % n)], 99) for n in range(CHECKOUT_LIST_MAX_PAGES)]
        with self.assertRaises(BillingError):
            self.billing.checkout_sessions("account", since=SINCE)
        self.assertEqual(len(self.calls), CHECKOUT_LIST_MAX_PAGES)

    def test_duplicate_id_across_pages_returned_once(self):
        self.responses = [page([item(id="a")], 2), page([item(id="a")], 2)]
        self.assertEqual(len(self.billing.checkout_sessions("account", since=SINCE)), 1)

    def test_not_configured_raises(self):
        with self.assertRaises(BillingError):
            Billing("", call=self.call).checkout_sessions("account", since=SINCE)
        self.assertEqual(self.calls, [])

    def test_malformed_pages_raise(self):
        for body in (None, [], {"pagination": {"max_page": 1}}, {"items": []},
                     {"items": [], "pagination": {"max_page": "1"}}, {"items": [1], "pagination": {"max_page": 1}}):
            with self.subTest(body=body):
                self.responses = [body]
                with self.assertRaises(BillingError):
                    self.billing.checkout_sessions("account", since=SINCE)

    def test_malformed_items_raise(self):
        cases = {
            "bad id": item(id="bad id!"),
            "unknown status": item(status="pending"),
            "bad created": item(created_at="yesterday"),
            "missing created": item(created_at=None),
            "naive created": item(created_at="2026-12-20T10:00:00"),
            "open without url": item(status="open", expires_at="2026-12-21T10:00:00Z"),
            "open http url": item(status="open", url="http://x.example", expires_at="2026-12-21T10:00:00Z"),
            "open without expiry": item(status="open", url="https://x.example"),
        }
        for name, row in cases.items():
            with self.subTest(name):
                self.responses = [page([row])]
                with self.assertRaises(BillingError) as raised:
                    self.billing.checkout_sessions("account", since=SINCE)
                self.assertEqual(str(raised.exception), "Billing provider error")


if __name__ == "__main__":
    unittest.main()
