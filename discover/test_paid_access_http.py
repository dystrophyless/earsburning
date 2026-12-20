"""HTTP gates for #298: switch, access, isolation and webhooks. All providers are local fakes."""
import base64
import hmac
import http.client
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from discover import billing as billing_module
from discover.__main__ import handler, refresh_all
from discover.access import Access
from discover.auth import Auth
from discover.billing import Billing, CheckoutAmbiguous, CheckoutDefinite, Created
from discover.feed import Store
from discover.free_check import FreeChecks
from discover.model import ModelError
from discover.profile import ProfileStore
from discover.test_access_state import FakeClock
from discover.test_free_check_run import BatchFit, post

SECRET = "whsec_test"
FROZEN = "Your feed is paused. Choose a plan to make changes."


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class Fit(BatchFit):
    def refresh(self, targets):
        pass


class Chat:
    """Model stand-in. `before` runs inside the call, like a slow provider."""

    def __init__(self):
        self.calls, self.fail, self.before = 0, False, None

    def complete(self, system, user, max_tokens=None):
        self.calls += 1
        if self.before is not None:
            self.before()
        if self.fail:
            raise ModelError("down")
        return "A helpful reply"


class HttpBilling(Billing):
    """The real webhook verification over a scripted Polar."""

    def __init__(self):
        super().__init__("token", products={"starter": "starter-id", "pro": "pro-id"}, webhook_secret=SECRET)
        self.rows, self.reads, self.unavailable = {}, [], False
        self.creates, self.bodies, self.sessions, self.urls = [], [], {}, {}
        self.ack, self.status, self.hook, self.selected = "open", "open", None, []

    def subscriptions(self, account):
        self.reads.append(account)
        if self.unavailable:
            raise billing_module.BillingError("Billing provider unavailable")
        return self.rows.get(account, [])

    def checkout_sessions(self, account, *, since=None):
        raise billing_module.BillingError("Billing provider unavailable")

    def invoices(self, account):
        return []

    def next_payment(self, account):
        return None

    def checkout_body(self, plan, account, email, return_url, trial):
        body = {"account": account, "plan": plan, "trial": trial}
        self.bodies.append(body)
        return body

    def create_checkout(self, body, idempotency_key):
        self.creates.append(idempotency_key)
        if self.hook is not None:
            self.hook(body, idempotency_key)
        if idempotency_key not in self.sessions:
            number = len(self.sessions)
            self.sessions[idempotency_key] = Created(f"co-{number}", f"https://pay.example/{number}", "tomorrow")
            self.urls[f"co-{number}"] = f"https://pay.example/{number}"
        if self.ack == "lost":
            raise CheckoutAmbiguous("Billing provider unavailable")
        if self.ack == "rejected":
            raise CheckoutDefinite("Billing provider rejected checkout")
        return self.sessions[idempotency_key]

    def checkout_status(self, checkout_id):
        return self.status

    def select_checkout_product(self, checkout_id, plan):
        self.selected.append((checkout_id, plan))
        return self.urls[checkout_id]

    def portal_url(self, account):
        return "https://portal.example/" + account


def signed(body):
    event_id, stamp = "evt_1", str(int(time.time()))
    digest = hmac.digest(SECRET.encode(), f"{event_id}.{stamp}.".encode() + body, "sha256")
    return {"webhook-id": event_id, "webhook-timestamp": stamp,
            "webhook-signature": "v1," + base64.b64encode(digest).decode(), "Content-Type": "application/json"}


class PaidCase(unittest.TestCase):
    payments = True

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.clock, self.billing = FakeClock(), HttpBilling()
        self.access = Access(self.path, self.billing, {"EB_PAYMENTS": "1"} if self.payments else {}, self.clock)
        self.fit, self.model, self.collected = Fit(), Chat(), []
        now = time.time()
        self.posts = [post(name, now - index - 1) for index, name in enumerate(("one", "two", "three", "four"))]
        self.checks = FreeChecks(self.path, {"hn": lambda *_: self.posts}, self.fit, runner=lambda job: job())
        self.auth = Auth(self.path)
        window = patch.object(billing_module, "POLAR_IDEMPOTENCY_WINDOW", 3600)
        window.start()
        self.addCleanup(window.stop)

        def source(product, terms):
            self.collected.append(product)
            return []

        options = {"fit_check": self.fit, "sources": [source]}
        app = handler(Store(self.path), "Planner", auth=self.auth, options=options, model=self.model,
                      billing=self.billing, access=self.access, free_checks=self.checks if self.payments else None)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.options = options

    def user(self, name="alice"):
        _, token = self.auth.signup(f"{name}@example.com", "password123")
        account = self.auth.lookup(token)[1]
        store = Store(self.path, account=account)
        store.setup("Planner", ["CRM"])
        store.refresh("Planner", lambda term: [hit("123")])
        ProfileStore(self.path, account).confirm({
            "product": "Planner", "description": "A shared calendar", "confirmed": True,
            "capabilities": [{"text": "Calendar", "source": "founder"}],
            "phrases": [{"text": "CRM", "source": "founder"}],
            "communities": [{"text": "software", "source": "founder"}],
            "competitors": [{"text": "Other Tool", "source": "founder"}],
        })
        return token, account

    def grant(self, account, status="active", days=2, **extra):
        until = (self.clock() + timedelta(days=days)).isoformat()
        row = {"id": "sub_" + account, "product_id": "starter-id", "status": status, "current_period_end": until}
        row.update(extra)
        self.billing.rows[account] = [row]
        return row

    def call(self, method, path, payload=None, token=None, headers=None, raw=None):
        sent = dict(headers or {})
        if token:
            sent["Cookie"] = "eb_session=" + token
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode()
            sent["Content-Type"] = "application/json"
        elif method in ("POST", "PUT") and body is None:
            body = b""
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        try:
            conn.request(method, path, body=body, headers=sent)
            res = conn.getresponse()
            data = res.read()
            try:
                return res.status, json.loads(data) if data else None
            except ValueError:
                return res.status, data.decode(errors="replace")
        finally:
            conn.close()

    def webhook(self, account, body_status="active"):
        raw = json.dumps({"type": "subscription.updated", "data": {
            "status": body_status, "customer": {"external_id": account}}}).encode()
        return self.call("POST", "/api/billing/webhook", headers=signed(raw), raw=raw)


class SwitchAndAccessTests(PaidCase):
    def test_every_new_route_requires_a_session(self):
        for method, path in (("GET", "/api/access"), ("GET", "/api/free-check"), ("POST", "/api/free-check"),
                             ("GET", "/api/free-check/drafts"), ("PUT", "/api/free-check/drafts"),
                             ("POST", "/api/billing/return"), ("POST", "/api/billing/portal"),
                             ("POST", "/api/billing/checkout")):
            with self.subTest(route=f"{method} {path}"):
                payload = {"plan": "starter"} if path.endswith("checkout") else None
                self.assertEqual(self.call(method, path, payload)[0], 401)
                self.assertEqual(self.call(method, path, payload, token="not-a-session")[0], 401)
        self.assertEqual(self.billing.creates, [])

    def test_legacy_account_can_start_a_check(self):
        token, account = self.user()
        status, body = self.call("GET", "/api/access", token=token)
        self.assertEqual((status, body["mode"], body["has_profile"], body["saved_posts"]),
                         (200, "restricted", True, True))
        self.assertEqual(body["free_check"]["attempt"], "none")
        status, body = self.call("POST", "/api/free-check", token=token)
        self.assertEqual((status, body["attempt"], body["checks_used"]), (202, "done", 1))
        self.assertEqual(self.call("GET", "/api/free-check", token=token)[1]["result"]["outcome"], "offer")

    def test_active_account_cannot_start_and_a_disabled_fit_check_is_503(self):
        token, account = self.user()
        self.fit.enabled = False
        status, body = self.call("POST", "/api/free-check", token=token)
        self.assertEqual((status, body["code"]), (503, "unavailable"))
        self.fit.enabled = True
        self.grant(account)
        self.call("GET", "/api/access", token=token)
        status, body = self.call("POST", "/api/free-check", token=token)
        self.assertEqual((status, body["code"]), (409, "not_restricted"))
        self.assertIsNone(self.checks.view(account))

    def test_trialing_account_is_unlimited_and_refreshed(self):
        token, account = self.user()
        _, other = self.user("bob")
        self.assertEqual(self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"},
                                   token)[0], 403)
        self.grant(account, "trialing", days=7, trial_end=(self.clock() + timedelta(days=7)).isoformat())
        status, body = self.call("GET", "/api/access", token=token)
        self.assertEqual((status, body["mode"], body["status"]), (200, "active", "trialing"))
        self.assertNotEqual(self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"},
                                      token)[0], 403)
        for _ in range(100):  # The first sync that sees access enqueues one refresh.
            if self.collected:
                break
            time.sleep(0.05)
        self.assertEqual(self.collected, ["Planner"])
        self.collected.clear()
        self.assertEqual(self.access.polling_accounts(), {account})
        refresh_all(Store(self.path), None, access=self.access, **self.options)
        self.assertEqual(self.collected, ["Planner"])
        self.assertNotIn(other, self.access.polling_accounts())

    def test_billing_shows_the_trial_end(self):
        token, account = self.user()
        end = (self.clock() + timedelta(days=7)).isoformat()
        self.grant(account, "trialing", trial_end=end, amount=1900, currency="usd")
        status, body = self.call("GET", "/api/billing", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(datetime.fromisoformat(body["subscription"]["trial_end"]), datetime.fromisoformat(end))
        self.assertEqual((body["next_payment"]["amount"], body["next_payment"]["currency"]), (1900, "USD"))
        self.assertEqual(datetime.fromisoformat(body["next_payment"]["date"]), datetime.fromisoformat(end))
        self.assertEqual((body["plan"], body["pending"], body["provider_error"]), ("starter", False, False))

    def test_revoked_subscription_freezes_and_no_refund_route_exists(self):
        token, account = self.user()
        self.grant(account)
        self.assertEqual(self.webhook(account)[0], 200)
        self.assertEqual(self.call("GET", "/api/access", token=token)[1]["mode"], "active")
        self.grant(account, "revoked")
        self.assertEqual(self.webhook(account)[0], 200)
        self.assertEqual(self.call("GET", "/api/access", token=token)[1]["mode"], "restricted")
        status, body = self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"}, token)
        self.assertEqual((status, body["code"], body["error"]), (403, "frozen", FROZEN))
        for path in ("/api/billing/refund", "/api/billing/cancel"):
            self.assertIn(self.call("POST", path, {}, token)[0], (404, 405))

    def test_forged_webhook_is_rejected_and_its_body_is_never_applied(self):
        token, account = self.user()
        raw = json.dumps({"type": "subscription.updated", "data": {
            "status": "active", "customer": {"external_id": account}}}).encode()
        forged = dict(signed(raw), **{"webhook-signature": "v1," + base64.b64encode(b"x" * 32).decode()})
        self.assertEqual(self.call("POST", "/api/billing/webhook", headers=forged, raw=raw)[0], 401)
        self.assertEqual(self.call("POST", "/api/billing/webhook", raw=raw,
                                   headers={"Content-Type": "application/json"})[0], 401)
        self.assertEqual(self.billing.reads, [])
        self.assertEqual(self.access.state(account)["mode"], "restricted")
        # A valid signature whose body claims "active" still follows the Polar read (nothing there).
        self.assertEqual(self.webhook(account, "active")[0], 200)
        self.assertEqual(self.billing.reads, [account])
        self.assertEqual(self.access.state(account)["mode"], "restricted")

    def test_accounts_only_see_their_own_data(self):
        alice, account = self.user()
        bob, _ = self.user("bob")
        self.call("POST", "/api/free-check", token=alice)
        view = self.call("GET", "/api/free-check", token=alice)[1]["result"]
        self.assertEqual(self.call("GET", "/api/free-check", token=bob)[0], 404)
        self.assertEqual(self.call("GET", "/api/free-check/drafts", token=bob), (200, []))
        self.call("PUT", "/api/free-check/drafts", {"check_id": view["check_id"], "item": "hn:one", "text": "mine"},
                  alice)
        self.assertEqual(self.call("PUT", "/api/free-check/drafts",
                                   {"check_id": view["check_id"], "item": "hn:one", "text": "theirs"}, bob)[0], 404)
        self.assertEqual([d["text"] for d in self.call("GET", "/api/free-check/drafts", token=alice)[1]], ["mine"])
        self.assertEqual(self.call("GET", "/api/access", token=bob)[1]["free_check"]["attempt"], "none")
        self.assertEqual(self.call("GET", "/api/access", token=alice)[1]["free_check"]["saved_drafts"], 1)

    def test_restricted_save_keeps_posts_and_starts_no_collection(self):
        token, account = self.user()
        status, _ = self.call("PUT", "/api/discover/product", {"product": "Planner", "phrases": ["CRM", "new"]},
                              token)
        self.assertEqual(status, 200)
        scoped = Store(self.path, account=account)
        self.assertEqual([item["id"] for item in scoped.feed("Planner")["items"]], ["hn:123"])
        self.assertEqual(self.collected, [])
        self.grant(account)
        self.call("GET", "/api/access", token=token)
        status, _ = self.call("PUT", "/api/discover/product", {"product": "Planner", "phrases": ["CRM"]}, token)
        self.assertEqual(status, 200)
        for _ in range(100):
            if self.collected:
                break
            time.sleep(0.05)
        self.assertTrue(self.collected)


class SwitchOffTests(PaidCase):
    payments = False

    def test_switch_off_keeps_todays_behavior(self):
        token, account = self.user()
        status, body = self.call("GET", "/api/access", token=token)
        self.assertEqual((status, body["payments"], body["mode"]), (200, False, "open"))
        self.assertEqual(self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"},
                                   token)[0], 200)
        self.assertEqual(self.call("PUT", "/api/discover/product", {"product": "Planner", "phrases": ["x"]},
                                   token)[0], 200)
        self.assertEqual(self.call("POST", "/api/free-check", token=token)[1]["code"], "not_restricted")
        self.assertEqual(self.call("GET", "/api/free-check", token=token)[0], 404)
        self.assertIsNone(self.access.polling_accounts())
        self.assertEqual(self.billing.reads, [])


if __name__ == "__main__":
    unittest.main()
