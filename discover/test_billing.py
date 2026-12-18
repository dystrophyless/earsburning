import unittest

from discover.billing import Billing, BillingError


class FakePolar:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, token, body=None):
        self.calls.append((method, url, body))
        if "/customers/external/" in url:
            return {"id": "cus_1"}
        if "/orders/?" in url:
            return {"items": [{"id": "ord-1", "created_at": "2026-12-17T10:00:00Z", "product": {"name": "Pro"},
                               "total_amount": 3900, "currency": "usd", "status": "paid", "paid": True}]}
        if "/subscriptions/?" in url:
            return {"items": [{"current_period_end": "2027-01-17T10:00:00Z", "amount": 1900, "currency": "usd"}]}
        if url.endswith("/checkouts/"):
            return {"url": "https://sandbox.polar.sh/checkout/abc"}
        if url.endswith("/invoice"):
            return {"url": "https://sandbox.polar.sh/invoice.pdf"}
        return None


class BillingTest(unittest.TestCase):
    def make(self):
        fake = FakePolar()
        return Billing("tok", products={"pro": "prod_pro"}, call=fake), fake

    def test_unconfigured_lists_plans_without_buying(self):
        billing = Billing.from_env({})
        self.assertFalse(billing.configured)
        self.assertEqual(billing.invoices("acct"), [])
        self.assertEqual([p["available"] for p in billing.plans()], [False, False])
        with self.assertRaises(BillingError):
            billing.checkout("pro", "acct", "a@b.c", "http://127.0.0.1/")

    def test_sandbox_is_default(self):
        billing, _ = self.make()
        self.assertEqual(billing.base, "https://sandbox-api.polar.sh/v1")

    def test_invoices_and_current_plan(self):
        billing, _ = self.make()
        rows = billing.invoices("acct")
        self.assertEqual(rows[0]["amount"], 3900)
        self.assertEqual(rows[0]["currency"], "USD")
        self.assertEqual(billing.current_plan(rows), "pro")

    def test_checkout_sends_product_and_customer(self):
        billing, fake = self.make()
        url = billing.checkout("pro", "acct", "a@b.c", "http://127.0.0.1/#billing-success")
        self.assertEqual(url, "https://sandbox.polar.sh/checkout/abc")
        body = fake.calls[-1][2]
        self.assertEqual(body["products"], ["prod_pro"])
        self.assertEqual(body["external_customer_id"], "acct")
        self.assertEqual(body["customer_email"], "a@b.c")

    def test_plan_without_product_cannot_be_bought(self):
        billing, _ = self.make()
        with self.assertRaises(BillingError):
            Billing("tok", products={}, call=FakePolar()).checkout("pro", "acct", "", "http://127.0.0.1/")

    def test_next_payment_comes_from_the_active_subscription(self):
        billing, _ = self.make()
        self.assertEqual(billing.next_payment("acct"),
                         {"amount": 1900, "currency": "USD", "date": "2027-01-17T10:00:00Z"})
        self.assertIsNone(Billing.from_env({}).next_payment("acct"))

    def test_no_paid_order_means_no_subscription(self):
        billing, _ = self.make()
        self.assertIsNone(billing.current_plan([]))

    def test_invoice_only_for_own_orders(self):
        billing, _ = self.make()
        self.assertEqual(billing.invoice_url("acct", "ord-1"), "https://sandbox.polar.sh/invoice.pdf")
        with self.assertRaises(BillingError):
            billing.invoice_url("acct", "ord-other")


if __name__ == "__main__":
    unittest.main()
