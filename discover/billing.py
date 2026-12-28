"""Billing through Polar (sandbox by default).

The access token is read once and sent only as a request header. Errors carry
fixed messages so neither the token nor Polar responses can leak to the page.

Environment:
  POLAR_WEBHOOK_SECRET     signing secret: Standard Webhooks whsec_<base64>
                           (key is decoded bytes after the prefix) or legacy
                           raw string (key is the string itself); a malformed
                           whsec_ value is treated as missing (503) and logged once
  POLAR_ACCESS_TOKEN       organization access token (sandbox token for sandbox)
  POLAR_SERVER             "sandbox" (default) or "production"
  POLAR_PRODUCT_STARTER    Polar product ID for each plan; a plan without
  POLAR_PRODUCT_PRO        an ID is shown but cannot be bought
  POLAR_SUCCESS_URL        where Polar returns after payment (optional)
"""

import base64
import binascii
import hashlib
import hmac
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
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
# Measured on the Polar sandbox on 20 December 2026: a checkout session
# lives exactly 24 hours (expires_at - created_at). Polar does not honor
# Idempotency-Key on checkout creation (the same key created a second,
# different session), so the replay window is 0 and an ambiguous create
# cannot be retried automatically. An ambiguous create is recovered by
# listing the account's checkout sessions; the 24-hour lifetime is only
# the fallback when that listing cannot settle it. Sandbox finding: the
# external_customer_id filter of the list matches only sessions whose Polar
# customer already exists, so the list is walked unfiltered and filtered here.
CHECKOUT_MAX_LIFETIME = 24 * 60 * 60
POLAR_IDEMPOTENCY_WINDOW = 0
# Seconds to wait before an ambiguous create without a listed session counts as lost.
LOST_CHECKOUT_GRACE = 120
# Seconds of clock difference tolerated between this server and Polar.
CHECKOUT_CLOCK_ALLOWANCE = 120
# Most pages (100 sessions each) one listing walk may read.
CHECKOUT_LIST_MAX_PAGES = 10


class BillingError(Exception):
    """Polar is not configured or the call failed."""


class CheckoutDefinite(BillingError):
    """Polar rejected the create request before creating a session."""


class CheckoutAmbiguous(BillingError):
    """The checkout session may have been created."""


@dataclass(frozen=True)
class Created:
    id: str
    url: str
    expires: str


@dataclass(frozen=True)
class CheckoutSession:
    id: str
    status: str
    created: datetime
    account: str
    url: str | None = field(default=None, repr=False)
    expires: str | None = None


def _https_url(value):
    if isinstance(value, str):
        try:
            url = urlsplit(value)
            if url.scheme == "https" and url.hostname and not url.username:
                return value
        except ValueError:
            pass
    raise BillingError("Billing provider error")


def _call(method, url, token, body=None, timeout=20, *, idempotency_key=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "discover-billing"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    elif method == "POST":
        # Collapse retries of the same write within a five-minute bucket.
        material = json.dumps([url, body, int(time.time()) // 300], sort_keys=True)
        headers["Idempotency-Key"] = hashlib.sha256(material.encode()).hexdigest()
    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(2_000_000)
        return json.loads(raw) if raw else None


def _signing_key(secret: str) -> bytes | None:
    if not secret:
        return b""
    if secret.startswith("whsec_"):
        try:
            key = base64.b64decode(secret[len("whsec_"):], validate=True)
        except (binascii.Error, ValueError):
            return None
        return key or None
    return secret.encode()


class Billing:
    def __init__(self, token, server="sandbox", products=None, success_url=None, call=_call, webhook_secret=""):
        key = _signing_key(webhook_secret)
        if key is None:
            logging.getLogger(__name__).error("Polar webhook secret configuration error (invalid_whsec)")
            self._secret = b""
        else:
            self._secret = key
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

    def webhook(self, headers, raw, *, customer_reference=False):
        """Verify a delivery. Opt in to the customer reference when scheduling an API sync."""
        status, account = self._webhook_customer(headers, raw)
        return (status, account) if customer_reference else status

    def _webhook_customer(self, headers, raw):
        if not self._secret:
            return 503, None
        event_id = headers.get("webhook-id", "")
        stamp = headers.get("webhook-timestamp", "")
        if not event_id or not re.fullmatch("[0-9]{1,12}", stamp) or abs(int(time.time()) - int(stamp)) > 300:
            return 401, None
        signed = f"{event_id}.{stamp}.".encode() + raw
        expected = b"v1," + base64.b64encode(hmac.digest(self._secret, signed, "sha256"))
        if not any(hmac.compare_digest(expected, sig.encode())
                   for sig in headers.get("webhook-signature", "").split()):
            return 401, None
        try:
            event = json.loads(raw)
        except (ValueError, RecursionError):
            return 400, None
        if not isinstance(event, dict) or not isinstance(event.get("type"), str) or not event["type"]:
            return 400, None
        data = event.get("data")
        if not isinstance(data, dict):
            return 200, None
        kind = event["type"]
        customer = data.get("customer")
        if kind.startswith("customer."):
            account = data.get("external_id")
        else:
            account = customer.get("external_id") if isinstance(customer, dict) else None
            if not account and kind.startswith("checkout."):
                account = data.get("external_customer_id") or data.get("customer_external_id")
        return 200, account if isinstance(account, str) and account else None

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
        except (URLError, OSError, HTTPException, ValueError):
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

    def subscriptions(self, account):
        """Read every status, including historical subscriptions used for trial eligibility."""
        rows, page = [], 1
        while True:
            found = self._request("GET", "/subscriptions/?" + urlencode({
                "external_customer_id": account, "page": page, "limit": 100,
            }))
            if not isinstance(found, dict) or not isinstance(found.get("items"), list):
                raise BillingError("Billing provider error")
            items = found["items"]
            if any(not isinstance(row, dict) or not row.get("id") or not row.get("status") for row in items):
                raise BillingError("Billing provider error")
            rows.extend(items)
            pagination = found.get("pagination")
            if not isinstance(pagination, dict) or not isinstance(pagination.get("max_page"), int):
                raise BillingError("Billing provider error")
            if page >= pagination["max_page"]:
                return rows
            page += 1

    def checkout_sessions(self, account, *, since):
        """The account's checkout sessions created at or after `since`, newest first.

        Walks the organisation's checkout list and filters on our side; malformed data raises.
        """
        if not self.configured:
            raise BillingError("Billing provider error")
        sessions, seen, previous = [], set(), None
        for number in range(1, CHECKOUT_LIST_MAX_PAGES + 1):
            found = self._request("GET", "/checkouts/?" + urlencode({
                "sorting": "-created_at", "page": number, "limit": 100,
            }))
            if not isinstance(found, dict) or not isinstance(found.get("items"), list):
                raise BillingError("Billing provider error")
            pagination = found.get("pagination")
            if not isinstance(pagination, dict) or type(pagination.get("max_page")) is not int:
                raise BillingError("Billing provider error")
            for row in found["items"]:
                created = self._created_at(row)
                if previous is not None and created > previous:
                    raise BillingError("Billing provider error")
                previous = created
                if created < since:
                    return sessions
                reference = row.get("external_customer_id") or row.get("customer_external_id")
                if reference != account:
                    continue
                session = self._checkout_session(row)
                if session.id not in seen:
                    seen.add(session.id)
                    sessions.append(session)
            if number >= pagination["max_page"]:
                return sessions
        raise BillingError("Billing provider error")

    @staticmethod
    def _created_at(item):
        if not isinstance(item, dict):
            raise BillingError("Billing provider error")
        try:
            created = datetime.fromisoformat(item.get("created_at"))
        except (TypeError, ValueError):
            raise BillingError("Billing provider error") from None
        if created.tzinfo is None:
            raise BillingError("Billing provider error")
        return created.astimezone(timezone.utc)

    @staticmethod
    def _checkout_session(item):
        if not isinstance(item, dict):
            raise BillingError("Billing provider error")
        session_id, status = item.get("id"), item.get("status")
        if not isinstance(session_id, str) or not ORDER_ID.fullmatch(session_id) or status not in (
            "open", "confirmed", "succeeded", "expired", "failed"
        ):
            raise BillingError("Billing provider error")
        stamp = item.get("created_at")
        try:
            created = datetime.fromisoformat(stamp)
        except (TypeError, ValueError):
            raise BillingError("Billing provider error") from None
        if created.tzinfo is None:
            raise BillingError("Billing provider error")
        created = created.astimezone(timezone.utc)
        reference = item.get("external_customer_id") or item.get("customer_external_id")
        if not isinstance(reference, str) or not reference:
            raise BillingError("Billing provider error")
        url = expires = None
        if status == "open":
            url = _https_url(item.get("url"))
            expires = item.get("expires_at")
            if not isinstance(expires, str) or not expires:
                raise BillingError("Billing provider error")
        return CheckoutSession(session_id, status, created, reference, url, expires)

    def checkout_body(self, plan, account, email, return_url, trial):
        other = {"starter": "pro", "pro": "starter"}.get(plan)
        if not self.configured or not other or not all(self.products.get(p) for p in (plan, other)):
            raise BillingError("This plan is not available yet")
        # Polar selects the first product in this list.
        body = {"products": [self.products[plan], self.products[other]],
                "external_customer_id": account, "allow_trial": trial}
        if self.success_url or return_url:
            body["success_url"] = self.success_url or return_url
        if email:
            body["customer_email"] = email
        if trial:
            body.update(trial_interval="day", trial_interval_count=7)
        return body

    def create_checkout(self, body, idempotency_key):
        if not self.configured:
            raise CheckoutDefinite("Billing is not configured")
        try:
            result = self.call("POST", self.base + "/checkouts/", self._token, body,
                               idempotency_key=idempotency_key)
            if not isinstance(result, dict):
                raise CheckoutAmbiguous("Billing provider error")
            checkout_id, expires = result.get("id"), result.get("expires_at")
            if not isinstance(checkout_id, str) or not ORDER_ID.fullmatch(checkout_id) or not expires:
                raise CheckoutAmbiguous("Billing provider error")
            return Created(checkout_id, _https_url(result.get("url")), expires)
        except HTTPError as error:
            # Treat timeout and conflict responses as uncertain alongside transport failures.
            if 400 <= error.code < 500 and error.code not in (408, 409, 425, 429):
                raise CheckoutDefinite("Billing provider rejected checkout") from None
            raise CheckoutAmbiguous("Billing provider unavailable") from None
        except (BillingError, URLError, OSError, HTTPException, ValueError):
            raise CheckoutAmbiguous("Billing provider unavailable") from None

    def checkout_status(self, checkout_id):
        found = self._request("GET", "/checkouts/" + quote(checkout_id, safe=""))
        if not isinstance(found, dict) or found.get("status") not in (
            "open", "confirmed", "succeeded", "expired", "failed"
        ):
            raise BillingError("Billing provider error")
        return found["status"]

    def select_checkout_product(self, checkout_id, plan):
        product = self.products.get(plan)
        if not product:
            raise BillingError("This plan is not available yet")
        found = self._request("PATCH", "/checkouts/" + quote(checkout_id, safe=""), {"product_id": product})
        if not isinstance(found, dict) or found.get("status") != "open":
            raise BillingError("Billing provider error")
        return _https_url(found.get("url"))

    def portal_url(self, account):
        found = self._request("POST", "/customer-sessions/", {"external_customer_id": account})
        return _https_url(found.get("customer_portal_url") if isinstance(found, dict) else None)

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
