"""Billing through Polar (sandbox by default).

The access token is read once and sent only as a request header. Errors carry
fixed messages so neither the token nor Polar responses can leak to the page.

Environment:
  POLAR_WEBHOOK_SECRET     signing secret for standard webhook deliveries
  POLAR_ACCESS_TOKEN       organization access token (sandbox token for sandbox)
  POLAR_SERVER             "sandbox" (default) or "production"
  POLAR_PRODUCT_STARTER    Polar product ID for each plan; a plan without
  POLAR_PRODUCT_PRO        an ID is shown but cannot be bought
  POLAR_SUCCESS_URL        where Polar returns after payment (optional)
"""

import base64
import hashlib
import hmac
import time
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

SERVERS = {"sandbox": "https://sandbox-api.polar.sh/v1", "production": "https://api.polar.sh/v1"}
# Current pilot offer: docs/PROJECT.md and pilot/index.html (pricing table).
FEATURES = ("Keywords or phrases", "Competitors tracked", "Tracked conversations", "Inbox history",
            "Testimonials", "Inbox access", "Notifications")
PLANS = (
    {"slug": "starter", "name": "Starter", "price": 19, "pitch": "For one person monitoring one product.",
     "features": ["10", "3", "25", "30 days", "20 on 1 site", "Just you", "Email, Telegram"]},
    {"slug": "pro", "name": "Pro", "price": 39, "pitch": "A shared inbox for up to three people.",
     "features": ["30", "10", "100", "12 months", "100 on 2 sites", "Up to 3 people",
                  "Email, Telegram, Slack, Discord, webhooks"]},
)
ORDER_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


class BillingError(Exception):
    """Polar is not configured or the call failed."""


def _call(method, url, token, body=None, timeout=20):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "discover-billing"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if method == "POST":
        # Collapse retries of the same write within a five-minute bucket.
        material = json.dumps([url, body, int(time.time()) // 300], sort_keys=True)
        headers["Idempotency-Key"] = hashlib.sha256(material.encode()).hexdigest()
    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(2_000_000)
        return json.loads(raw) if raw else None


class Billing:
    def __init__(self, token, server="sandbox", products=None, success_url=None, call=_call, webhook_secret=""):
        self._secret = webhook_secret.encode()
        self._token = token
        self.server = server if server in SERVERS else "sandbox"
        self.base = SERVERS[self.server]
        self.products = {k: v for k, v in (products or {}).items() if v}
        self.success_url = success_url
        self.call = call

    def __repr__(self):
        return f"Billing({self.server!r})"

    @classmethod
    def from_env(cls, environ):
        """Billing from the environment; the token may be missing (then nothing can be bought)."""
        products = {p["slug"]: (environ.get(f"POLAR_PRODUCT_{p['slug'].upper()}") or "").strip()
                    for p in PLANS}
        return cls((environ.get("POLAR_ACCESS_TOKEN") or "").strip(),
                   server=(environ.get("POLAR_SERVER") or "sandbox").strip().lower(),
                   products=products, webhook_secret=environ.get("POLAR_WEBHOOK_SECRET", "").strip(),
                   success_url=(environ.get("POLAR_SUCCESS_URL") or "").strip() or None)

    def webhook(self, headers, raw):
        """Authenticate and acknowledge only. Entitlements always come from Polar orders."""
        if not self._secret:
            return 503
        event_id = headers.get("webhook-id", "")
        stamp = headers.get("webhook-timestamp", "")
        if not event_id or not re.fullmatch("[0-9]{1,12}", stamp) or abs(int(time.time()) - int(stamp)) > 300:
            return 401
        signed = f"{event_id}.{stamp}.".encode() + raw
        expected = b"v1," + base64.b64encode(hmac.digest(self._secret, signed, "sha256"))
        if not any(hmac.compare_digest(expected, sig.encode())
                   for sig in headers.get("webhook-signature", "").split()):
            return 401
        try:
            event = json.loads(raw)
        except (ValueError, RecursionError):
            return 400
        if not isinstance(event, dict) or not isinstance(event.get("type"), str) or not event["type"]:
            return 400
        return 200

    @property
    def configured(self):
        return bool(self._token)

    def _request(self, method, path, body=None):
        if not self.configured:
            raise BillingError("Billing is not configured")
        try:
            return self.call(method, self.base + path, self._token, body)
        except HTTPError as e:
            if e.code == 404:
                return None
            raise BillingError("Billing provider error") from None
        except (URLError, OSError, ValueError):
            raise BillingError("Billing provider unavailable") from None

    def plans(self):
        return [dict(p, available=self.configured and p["slug"] in self.products) for p in PLANS]

    def invoices(self, account):
        """Orders of this account, newest first. Empty when Polar does not know the customer."""
        if not self.configured:
            return []
        customer = self._request("GET", "/customers/external/" + quote(account, safe=""))
        if not customer or not customer.get("id"):
            return []
        page = self._request("GET", "/orders/?" + urlencode(
            {"customer_id": customer["id"], "limit": 50, "sorting": "-created_at"})) or {}
        rows = []
        for order in page.get("items") or []:
            product = order.get("product") or {}
            rows.append({
                "id": str(order.get("id") or ""),
                "created_at": order.get("created_at") or "",
                "product": product.get("name") or order.get("description") or "",
                "amount": order.get("total_amount", order.get("amount", 0)) or 0,
                "currency": (order.get("currency") or "usd").upper(),
                "status": order.get("status") or "",
                "paid": bool(order.get("paid", order.get("status") == "paid")),
            })
        return rows

    def next_payment(self, account):
        """{"amount", "currency", "date"} of the active subscription's renewal, or None."""
        if not self.configured:
            return None
        customer = self._request("GET", "/customers/external/" + quote(account, safe=""))
        if not customer or not customer.get("id"):
            return None
        page = self._request("GET", "/subscriptions/?" + urlencode(
            {"customer_id": customer["id"], "active": "true", "limit": 1})) or {}
        for sub in page.get("items") or []:
            end = sub.get("current_period_end")
            if end and not sub.get("cancel_at_period_end"):
                return {"amount": sub.get("amount") or 0, "currency": (sub.get("currency") or "usd").upper(),
                        "date": end}
        return None

    def current_plan(self, invoices):
        """Slug of the newest paid plan, or None for an account without a subscription."""
        for row in invoices:
            if row["paid"] and row["status"] != "refunded":
                for plan in PLANS:
                    if plan["name"].lower() in row["product"].lower():
                        return plan["slug"]
        return None

    def checkout(self, plan, account, email, return_url):
        product = self.products.get(plan)
        if not self.configured or not product:
            raise BillingError("This plan is not available yet")
        body = {"products": [product], "external_customer_id": account,
                "success_url": self.success_url or return_url}
        if email:
            body["customer_email"] = email
        result = self._request("POST", "/checkouts/", body) or {}
        url = result.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise BillingError("Billing provider error")
        return url

    def invoice_url(self, account, order_id):
        """Hosted invoice PDF for one of this account's orders, or None while Polar generates it."""
        if not ORDER_ID.fullmatch(order_id or ""):
            raise BillingError("Unknown invoice")
        if order_id not in {row["id"] for row in self.invoices(account)}:
            raise BillingError("Unknown invoice")
        found = self._request("GET", f"/orders/{order_id}/invoice")
        if found and isinstance(found.get("url"), str):
            return found["url"]
        self._request("POST", f"/orders/{order_id}/invoice")
        return None
