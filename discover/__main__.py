"""Local Discover server: feed API, sign-in, product setup and the web page."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import logging
import os
import re
import time
from pathlib import Path
from http.cookies import CookieError, SimpleCookie
from threading import Event, Thread
from urllib.parse import urlsplit

from . import (db as database, events, feed, lemmy, migrate, pages, profile, reddit_collect,
               reddit_sources, reply, scoring, signals, social, social_schedule, stackexchange, status)
from .account_guard import AccountGone
from .auth import SESSION_SECONDS, Auth, Locked, SignupLimited
from .access import Access, Active, Ambiguous, Definite, Pending, Reuse, payments_on
from .billing import FEATURES, Billing, BillingError, CheckoutDefinite, Created
from .feed import ACCOUNT_RE, Store
from .fit_cache import FitCheck
from .fit_contract import FitCheckError
from .fit_openrouter import OpenRouterClient
from .free_check import FreeChecks, FreeCheckRefused, default_collectors, digest, snapshot
from .mailer import MailError, ResendMailer
from .model import Model, ModelError
from .signup import (SIGNUP_COOKIE, SIGNUP_HEADER, DeliveryFailed, EnrollmentChanged, EnrollmentExpired,
                     EnrollmentIdRequired, EnrollmentMissing, EnrollmentNotVerified, EnrollmentUsed, SignupStore)
from contextvars import copy_context
from .telemetry import current, Telemetry, new_span_id, trace_context
from .trial_reminder import send_due
from .verify import EmailSendLimited, TooMany, Verifier
from .work_queue import QueueUnavailable, WorkQueue

COOKIE = "eb_session"
# Server-side enrollment state decides what is still valid; the cookie only has to outlive resends.
SIGNUP_COOKIE_SECONDS = 24 * 3600
SOURCES = {"hn": lambda p, t: feed.collect(p, t, feed.search), "reddit": reddit_collect.FeedSource(".runs/discover.sqlite3"),
           "stackexchange": stackexchange.source(), "lemmy": lemmy.source(),
           **dict.fromkeys(social.PLATFORMS)}
APP = Path(__file__).resolve().parent.parent / "app" / "dist"
# Client-side routes of the app; each returns index.html and the app picks the screen.
ROUTES = frozenset({"/", "/login", "/signup", "/verify", "/onboarding", "/feed", "/feed/drafts", "/signals",
                    "/product", "/billing", "/billing/plans", "/settings"})
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".ico": "image/x-icon", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8",
         ".webmanifest": "application/manifest+json"}
ASSET_RE = re.compile(r"/(?:[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}/){0,3}[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}")
# The plain page from before the app, kept at /classic until product profile
# onboarding and pass reasons move into the app.
WEB = Path(__file__).resolve().parent / "web"
CLASSIC = {
    "/classic": ("index.html", "text/html; charset=utf-8"),
    "/web/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/web/app.css": ("app.css", "text/css; charset=utf-8"),
}
PROFILE_LIMIT = 32768
CSP = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'"
NO_MODEL = "AI drafts aren't available on this server. Write the reply yourself."
REPLY_FAILED = "The AI couldn't draft a reply. Try again or write it yourself."
REPLY_LIMITED = "You've used 10 AI drafts this hour. Try again later."
PROFILE_LIMITED = "You've used 10 AI profile drafts this hour. Try again later."
MISSING = b"The earsburning app is not built yet. Run: cd app && npm ci && npm run build\n"
FROZEN = "Your feed is paused. Choose a plan to make changes."
BILLING_FAILED = "We couldn't reach our payment provider. Try again in a moment."
CHECKOUT_PENDING = "We're confirming your subscription. This may take a moment."
# Enrollment errors shared by verify, resend, complete and cancel: (status, code, message).
SIGNUP_ERRORS = {
    EnrollmentIdRequired: (400, "signup_enrollment_missing", "Start signup again"),
    EnrollmentMissing: (400, "signup_enrollment_missing", "Start signup again"),
    EnrollmentChanged: (409, "signup_enrollment_changed", "Signup changed in another tab"),
    EnrollmentExpired: (409, "signup_expired", "Verification expired, start again"),
    EnrollmentUsed: (409, "signup_used", "This signup was already completed"),
    EnrollmentNotVerified: (409, "signup_not_verified", "Verify your email first"),
}


def timestamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def client_key(value):
    """Limiter key from an X-Real-IP value: IPv4 as is, IPv6 by its /64, else one shared key."""
    try:
        address = ipaddress.ip_address((value or "").strip())
    except ValueError:
        return "unknown"
    if address.version == 6:
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def trusted_clients(headers):
    """Count both keys when the proxy and load balancer addresses disagree."""
    real = client_key(headers.get("X-Real-IP"))
    # Repeated field lines are equivalent to a single comma-separated list.
    forwarded = None
    for name, value in headers.items():
        if name.lower() == "x-forwarded-for":
            forwarded = value
    if forwarded is None:
        return real
    last = client_key(forwarded.rsplit(",", 1)[-1])
    return real if last == real else (real, last)


def trust_from(args, environ):
    off = environ.get("EB_TRUST_PROXY_CLIENT_IP")
    if off is None:
        return args.trust_proxy_client_ip
    if off != "0":
        raise ValueError("EB_TRUST_PROXY_CLIENT_IP must be unset or 0")
    return False


def refresh_all(store, product, queue=None, *, access=None, **options):
    """Refresh the process product and every account that saved a product through setup."""
    fit_check = options.get("fit_check") if queue is None else None
    targets = []
    if fit_check is not None:
        options["match_targets"] = targets

    eligible = access.polling_accounts() if access is not None else None

    def refresh(scoped, current):
        if eligible is None or scoped.account in eligible:
            try:
                refresh_account(scoped, current, queue, options)
            except QueueUnavailable:
                print("Scheduled collection could not be queued", flush=True)

    if product is not None:
        refresh(store, product)
    if not isinstance(store, Store):
        return
    for account in Store.setup_accounts(store.path):
        scoped = Store(store.path, account=account)
        current = scoped.current()
        if current is not None and (account, current) != (store.account, product):
            refresh(scoped, current)
    if fit_check is not None:
        fit_check.refresh(targets)


def refresh_account(scoped, product, queue, options, *, background=False):
    if queue is not None:
        queue.enqueue(scoped.account, product)
    elif background:
        Thread(target=copy_context().run, args=(scoped.refresh, product), kwargs=options, daemon=True).start()
    else:
        scoped.refresh(product, **options)


def poll(store, product, stop, interval, *, access=None, auth_path=None, mailer=None, app_url=None, **options):
    while not stop.wait(interval):
        if access is not None:
            access.reconcile()
            if auth_path is not None and mailer is not None and app_url:
                send_due(access, auth_path, mailer, app_url, access.clock)
        refresh_all(store, product, access=access, **options)


def handler(store, product, auth=None, secure=False, options=None, source_names=("hn",), verifier=None,
            model=None, fetch_page=pages.fetch, provider=None, app_dir=APP, queue=None, telemetry=None,
            reply_limiter=None, draft_limiter=None, search_competitors=None, billing=None, brand_signals=None,
            access=None, free_checks=None, trust_client_ip=False, app_url=""):
    options = options or {}
    billing = billing or Billing(None)
    brand_signals = brand_signals or signals.Signals(model=model)
    reply_limiter = reply_limiter or reply.Limiter()
    draft_limiter = draft_limiter or reply.Limiter()
    provider = provider or scoring.RuleProvider()
    fit_check = options.get("fit_check") or FitCheck(provider)
    app_dir = Path(app_dir).resolve()
    path = auth.path if auth is not None else store.path
    # Email-first signup exists exactly when new accounts have to prove their address.
    signup = (SignupStore(path, auth, verifier.mailer, clock=auth.clock, app_url=app_url)
              if auth is not None and verifier is not None else None)
    access = access or Access(path, billing, os.environ)
    if free_checks is None and payments_on(access.environ):
        free_checks = FreeChecks(path, default_collectors(path, source_names), fit_check)

    def sync_access(account, **kwargs):
        try:
            activated = access.sync(account, **kwargs)
        except BillingError:
            return
        if activated:
            scoped = Store(path, account=account)
            saved = scoped.current()
            if saved is None and account == store.account:
                saved = product
            if saved is not None and access.allows(account):
                try:
                    refresh_account(scoped, saved, queue, options, background=True)
                except QueueUnavailable:
                    logging.getLogger(__name__).warning("Paid access refresh could not be queued")

    class Feed(BaseHTTPRequestHandler):
        account = None
        status = None

        def parse_request(self):
            parsed = super().parse_request()
            if parsed and telemetry is not None:
                self.trace, self.parent = trace_context(self.headers)
                self.span = new_span_id()
                self.trace_token = current.set((self.trace, self.span, telemetry.exporter))
            return parsed

        def handle_one_request(self):
            if telemetry is not None:
                self.trace_token = None
                start = (time.monotonic_ns(), time.time_ns())
                self.account, self.status, self.command = None, None, None
            try:
                super().handle_one_request()
            except AccountGone:
                self.send_json(401, {"error": "Sign in again"})
            finally:
                if telemetry is not None:
                    if self.trace_token:
                        current.reset(self.trace_token)
                    elif self.command:
                        self.trace, self.parent = trace_context({})
                        self.span = new_span_id()
                    if self.command:
                        telemetry.request(self.command, getattr(self, "path", ""), self.status, start,
                                          self.trace, self.span, self.parent, self.account)

        def send_response(self, code, message=None):
            self.status = code
            super().send_response(code, message)

        def log_request(self, code="-", size="-"):
            if telemetry is None:
                super().log_request(code, size)

        def log_message(self, format, *args):
            if telemetry is None:
                return super().log_message(format, *args)
            telemetry.log("warn", format % args if args else format)

        def lookup(self):
            """Session (email, account) or None; remembers the account for the request log."""
            found = auth.lookup(self.token())
            self.account = found[1] if found is not None else None
            return found

        def send_json(self, status, obj=None, cookie=None, *, signup_cookie=None, retry_after=None):
            body = b"" if obj is None else json.dumps(obj).encode()
            self.send_response(status)
            if obj is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cookie is not None:
                attrs = "; HttpOnly; SameSite=Strict; Path=/" + ("; Secure" if secure else "")
                if cookie:
                    attrs += f"; Max-Age={SESSION_SECONDS}"
                else:
                    attrs += "; Max-Age=0"
                self.send_header("Set-Cookie", f"{COOKIE}={cookie}{attrs}")
            if signup_cookie is not None:
                attrs = "; HttpOnly; SameSite=Strict; Path=/api/auth/signup" + ("; Secure" if secure else "")
                self.send_header("Set-Cookie",
                                 f"{SIGNUP_COOKIE}={signup_cookie}{attrs}; Max-Age={SIGNUP_COOKIE_SECONDS}")
            if retry_after is not None:
                self.send_header("Retry-After", str(retry_after))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def static(self, path):
            """Serve a file of the built app, or index.html for a client route."""
            if path in CLASSIC:
                name, kind = CLASSIC[path]
                try:
                    return self.send_body(200, (WEB / name).read_bytes(), kind, "no-store")
                except OSError:
                    return self.send_error(404)
            if path in ROUTES:
                file, cache = app_dir / "index.html", "no-store"
            elif ASSET_RE.fullmatch(path) and ".." not in path and path != "/index.html":
                file = (app_dir / path[1:]).resolve()
                if app_dir not in file.parents or file.suffix not in TYPES:
                    return self.send_error(404)
                hashed = path.startswith("/assets/")
                cache = "public, max-age=31536000, immutable" if hashed else "no-cache"
            else:
                return self.send_error(404)
            try:
                body = file.read_bytes()
            except OSError:
                if path not in ROUTES:
                    return self.send_error(404)
                return self.send_body(503, MISSING, "text/plain; charset=utf-8", "no-store")
            self.send_body(200, body, TYPES[file.suffix], cache)

        def send_body(self, status, body, kind, cache):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def read_json(self, limit=4096):
            kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if kind != "application/json":
                return None
            length = (self.headers.get("Content-Length") or "").strip()
            if not (length.isascii() and length.isdigit()) or int(length) > limit:
                return None
            raw = self.rfile.read(int(length))
            if len(raw) != int(length):
                return None
            try:
                data = json.loads(raw)
            except (ValueError, RecursionError):
                return None
            return data if isinstance(data, dict) else None

        def token(self, name=COOKIE):
            try:
                jar = SimpleCookie(self.headers.get("Cookie") or "")
            except CookieError:
                return None
            morsel = jar.get(name)
            return morsel.value if morsel else None

        def account_store(self, *, require_session=False):
            """Store for this request, or None after sending 401."""
            if auth is None and not require_session:
                return store
            found = self.lookup() if auth is not None else None
            if found is None:
                self.send_json(401, {"error": "Sign in required"})
                return None
            if verifier is not None and verifier.pending(found[0]):
                self.send_json(403, {"error": "verify"})
                return None
            return Store(auth.path, account=found[1])

        def identity(self, *, require_session=False):
            """(account, email) for billing, or None after sending 401/403."""
            if auth is None and not require_session:
                return store.account, ""
            found = self.lookup() if auth is not None else None
            if found is None:
                self.send_json(401, {"error": "Sign in required"})
                return None
            if verifier is not None and verifier.pending(found[0]):
                self.send_json(403, {"error": "verify"})
                return None
            return found[1], found[0]

        def get_access(self, scoped):
            sync_access(scoped.account)
            state = access.state(scoped.account)
            state.pop("subscription")
            saved = profile.ProfileStore(scoped.path, scoped.account).get()
            try:
                items = scoped.feed(scoped.current() or product)["items"]
            except KeyError:
                items = []
            try:
                current_digest = digest(snapshot(scoped, saved))
            except FreeCheckRefused:
                current_digest = None
            summary = (free_checks.summary(scoped.account, current_digest) if state["payments"]
                       else dict(attempt="none", checks_used=0, rerun="unavailable", drafts_used=0, saved_drafts=0))
            self.send_json(200, dict(state, saved_posts=bool(items), has_profile=saved is not None,
                                     free_check=summary))

        def start_free_check(self, scoped):
            if access.allows(scoped.account):
                return self.send_json(409, {"code": "not_restricted", "error": "Free checks require restricted access."})
            if not fit_check.enabled:
                return self.free_check_unavailable()
            saved = profile.ProfileStore(scoped.path, scoped.account).get()
            try:
                summary = free_checks.start(scoped.account, scoped, saved)
            except FreeCheckRefused as e:
                if e.code == "unavailable":
                    return self.free_check_unavailable()
                return self.send_json(409, {"code": e.code, "error": "The free check couldn't start."})
            self.send_json(202, summary)

        def free_check_unavailable(self):
            self.send_json(503, {"code": "unavailable", "error": "The free check is temporarily unavailable."})

        def get_free_check(self, scoped):
            result = free_checks.view(scoped.account) if free_checks is not None else None
            if result is None:
                return self.send_json(404, {"error": "No free check yet."})
            self.send_json(200, result)

        def put_free_check_draft(self, scoped):
            if access.allows(scoped.account):
                return self.frozen()
            data = self.read_json(limit=65_536)
            if (data is None or type(data.get("check_id")) is not int
                    or not 0 < data["check_id"] <= 2**63 - 1 or not isinstance(data.get("item"), str)
                    or not isinstance(data.get("text"), str) or len(data["text"]) > 10_000):
                return self.send_json(400, {"error": "Send a check ID, an item and draft text."})
            try:
                free_checks.save_draft(scoped.account, data["check_id"], data["item"], data["text"], "own")
            except KeyError:
                return self.send_json(404, {"error": "That post is no longer in your check."})
            self.send_json(204)

        def frozen(self):
            self.send_json(403, {"code": "frozen", "error": FROZEN})

        def get_billing(self):
            who = self.identity()
            if who is None:
                return
            if payments_on(access.environ):
                return self.get_paid_billing(who[0])
            try:
                invoices, error = billing.invoices(who[0]), None
                next_payment = billing.next_payment(who[0])
            except BillingError as e:
                invoices, error, next_payment = [], str(e), None
            self.send_json(200, {"plan": billing.current_plan(invoices), "plans": billing.plans(),
                                 "features": list(FEATURES), "invoices": invoices,
                                 "configured": billing.configured, "server": billing.server, "error": error,
                                 "next_payment": next_payment})

        def get_paid_billing(self, account):
            sync_access(account, min_interval=3)
            state = access.state(account)
            active = state["mode"] == "active"
            subscription = state["subscription"]
            next_payment = None
            if active and subscription and not subscription["cancel_at_period_end"]:
                date = (subscription["trial_end"] if subscription["status"] == "trialing"
                        else subscription["current_period_end"])
                if date:
                    next_payment = {"amount": subscription["amount"] or 0,
                                    "currency": subscription["currency"], "date": date}
            try:
                invoices, error = billing.invoices(account), None
            except BillingError:
                invoices, error = [], BILLING_FAILED
            self.send_json(200, {"plan": state["plan"] if active else None, "plans": billing.plans(),
                                 "features": list(FEATURES), "invoices": invoices,
                                 "configured": billing.configured, "server": billing.server, "error": error,
                                 "next_payment": next_payment, "subscription": subscription,
                                 "trial_eligible": state["trial_eligible"], "pending": state["pending_checkout"],
                                 "provider_error": state["provider_error"] or error is not None})

        def get_invoice(self, order_id):
            who = self.identity()
            if who is None:
                return
            try:
                url = billing.invoice_url(who[0], order_id)
            except BillingError as e:
                return self.send_json(404 if str(e) == "Unknown invoice" else 502, {"error": str(e)})
            if url is None:
                return self.send_json(202, {"error": "The invoice is being generated. Try again in a moment."})
            self.send_json(200, {"url": url})

        def post_checkout(self):
            paid = payments_on(access.environ)
            who = self.identity(require_session=paid)
            if who is None:
                return
            data = self.read_json()
            plan = data.get("plan") if isinstance(data, dict) else None
            if not isinstance(plan, str):
                return self.send_json(400, {"error": "Choose a plan"})
            return_url = f"http://127.0.0.1:{self.server.server_port}/billing?paid=1"
            if paid:
                if plan not in ("starter", "pro"):
                    return self.send_json(400, {"error": "Choose a plan"})
                return self.post_paid_checkout(who[0], who[1], plan, return_url)
            try:
                url = billing.checkout(plan, who[0], who[1], return_url)
            except BillingError as e:
                return self.send_json(502 if "provider" in str(e) else 400, {"error": str(e)})
            self.send_json(200, {"url": url})

        def post_paid_checkout(self, account, email, plan, return_url):
            try:
                decision = access.begin_checkout(account, plan, email=email, return_url=return_url)
            except BillingError:
                return self.send_json(502, {"error": BILLING_FAILED})
            if isinstance(decision, Reuse):
                return self.send_json(200, {"url": decision.url})
            if isinstance(decision, Active):
                return self.send_json(409, {"code": "active", "error": "Your subscription is already active."})
            if not isinstance(decision, Pending):
                try:
                    outcome = billing.create_checkout(decision.body, decision.key)
                except CheckoutDefinite:
                    outcome = Definite()
                except BillingError:
                    outcome = Ambiguous()
                if access.finish_checkout(account, decision.token, outcome):
                    if isinstance(outcome, Created):
                        return self.send_json(200, {"url": outcome.url})
                    return self.send_json(502, {"error": BILLING_FAILED})
            self.send_json(409, {"code": "pending", "error": CHECKOUT_PENDING})

        def post_billing_action(self):
            who = self.identity(require_session=True)
            if who is None:
                return
            if self.path == "/api/billing/return":
                access.mark_return(who[0])
                return self.send_json(204)
            try:
                url = billing.portal_url(who[0])
            except BillingError:
                return self.send_json(502, {"error": "We couldn't open your subscription settings. Try again in a moment."})
            self.send_json(200, {"url": url})

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path == "/healthz":
                ok = database.ping(auth.path if auth is not None else store.path)
                return self.send_body(200 if ok else 503, b"ok\n" if ok else b"database unavailable\n",
                                      "text/plain; charset=utf-8", "no-store")
            if auth is not None and self.path == "/api/auth/referral":
                who = self.identity()
                if who is None:
                    return
                return self.send_json(200, {"ref": auth.referral_code(who[0])})
            if auth is not None and self.path == "/api/auth/signup/status":
                return self.signup_status()
            if auth is not None and self.path == "/api/auth/me":
                found = self.lookup()
                if found is None:
                    return self.send_json(401, {"error": "Sign in required"})
                if verifier is None:
                    return self.send_json(200, {"email": found[0]})
                return self.send_json(200, {"email": found[0], "verified": not verifier.pending(found[0])})
            if not self.path.startswith("/api/"):
                return self.static(urlsplit(self.path).path)
            if self.path in ("/api/access", "/api/free-check", "/api/free-check/drafts"):
                scoped = self.account_store(require_session=True)
                if scoped is None:
                    return
                if self.path == "/api/access":
                    return self.get_access(scoped)
                if self.path == "/api/free-check":
                    return self.get_free_check(scoped)
                return self.send_json(200, free_checks.drafts(scoped.account) if free_checks is not None else [])
            if self.path == "/api/billing":
                return self.get_billing()
            if self.path.startswith("/api/billing/invoice?id="):
                return self.get_invoice(self.path.split("=", 1)[1])
            if self.path == "/api/discover/product":
                return self.get_product()
            if self.path == "/api/discover/profile":
                return self.get_profile()
            if self.path == "/api/discover/signals":
                return self.get_signals()
            if self.path != "/api/discover":
                return self.send_error(404)
            scoped = self.account_store()
            if scoped is None:
                return
            try:
                result = fit_check.annotate(scoped, scoped.feed(scoped.current() or product))
            except KeyError:
                return self.send_json(404, {"error": "No product yet"})
            self.send_json(200, result)

        def get_product(self):
            scoped = self.account_store()
            if scoped is None:
                return
            current = scoped.current()
            if current is None:
                return self.send_json(404, {"error": "No product yet"})
            terms = scoped.feed(current)["terms"]
            self.send_json(200, {"product": current, "phrases": terms, "sources": list(source_names)})

        def get_profile(self):
            scoped = self.account_store()
            if scoped is None:
                return
            saved = profile.ProfileStore(scoped.path, scoped.account).get()
            self.send_json(200, {"profile": saved, "model": model is not None, "sources": list(source_names)})

        def competitors(self, scoped):
            saved = signals.Competitors(scoped.path, scoped.account).get()
            if saved is not None:
                return saved
            confirmed = profile.ProfileStore(scoped.path, scoped.account).get()
            return [i["text"] for i in confirmed["competitors"]] if confirmed else []

        def get_signals(self):
            scoped = self.account_store()
            if scoped is None:
                return
            current = scoped.current()
            if current is None:
                return self.send_json(404, {"error": "No product yet"})
            self.send_json(200, brand_signals.get(scoped.account, current, self.competitors(scoped)))

        def put_competitors(self, scoped):
            data = self.read_json()
            current = scoped.current()
            if data is None or current is None:
                return self.send_json(400, {"error": "Set up your product, then send a JSON object with competitors"})
            try:
                names = signals.Competitors(scoped.path, scoped.account).save(data.get("competitors"), brand=current)
            except ValueError as e:
                return self.send_json(400, {"error": str(e)})
            self.send_json(200, {"competitors": names})

        def refresh_product(self, scoped, product, result):
            if access.allows(scoped.account):
                try:
                    refresh_account(scoped, product, queue, options, background=True)
                except QueueUnavailable:
                    return self.send_json(503, {"error": "Saved, but collection could not be queued. Try again."})
            self.send_json(200, result)

        def put_profile(self, scoped):
            data = self.read_json(PROFILE_LIMIT)
            if data is None:
                return self.send_json(400, {"error": "Send a JSON object with the profile"})
            try:
                saved = profile.ProfileStore(scoped.path, scoped.account).confirm(data)
                scoped.setup(saved["product"], [i["text"] for i in saved["phrases"]],
                             reset=access.allows(scoped.account))
            except ValueError as e:
                return self.send_json(400, {"error": str(e)})
            signals.Competitors(scoped.path, scoped.account).reset()
            self.refresh_product(scoped, saved["product"],
                                 {"profile": saved, "model": model is not None, "sources": list(source_names)})

        def do_PUT(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path == "/api/free-check/drafts":
                scoped = self.account_store(require_session=True)
                if scoped is not None:
                    return self.put_free_check_draft(scoped)
                return
            if self.path not in ("/api/discover/product", "/api/discover/profile", "/api/discover/competitors"):
                return self.send_error(404)
            scoped = self.account_store()
            if scoped is None:
                return
            if self.path == "/api/discover/profile":
                return self.put_profile(scoped)
            if self.path == "/api/discover/competitors":
                return self.put_competitors(scoped)
            data = self.read_json()
            if data is None:
                return self.send_json(400, {"error": "Send a JSON object with product and phrases"})
            try:
                name, terms = scoped.setup(data.get("product"), data.get("phrases"), reset=access.allows(scoped.account))
            except ValueError as e:
                return self.send_json(400, {"error": str(e)})
            self.refresh_product(scoped, name, {"product": name, "phrases": terms, "sources": list(source_names)})

        def do_DELETE(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if signup is None or self.path != "/api/auth/signup/status":
                return self.send_error(404)
            try:
                signup.cancel(self.token(SIGNUP_COOKIE), self.headers.get(SIGNUP_HEADER))
            except tuple(SIGNUP_ERRORS) as e:
                return self.signup_error(*SIGNUP_ERRORS[type(e)])
            # No Set-Cookie: a newer enrollment's cookie must survive a late cancel.
            self.send_json(204)

        def do_POST(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if auth is not None and self.path.startswith("/api/auth/"):
                return self.auth_post()
            if self.path == "/api/billing/webhook":
                length = self.headers.get("Content-Length", "")
                if not re.fullmatch("[0-9]{1,7}", length) or not 0 < int(length) <= 1_048_576:
                    return self.send_json(400)
                raw = self.rfile.read(int(length))
                if len(raw) != int(length):
                    return self.send_json(400, {"accepted": False})
                if payments_on(access.environ):
                    status, account = billing.webhook(self.headers, raw, customer_reference=True)
                    if status == 200 and account and ACCOUNT_RE.fullmatch(account):
                        sync_access(account, force=True)
                else:
                    status = billing.webhook(self.headers, raw)
                return self.send_json(status, {"accepted": status == 200})
            if self.path == "/api/billing/checkout":
                return self.post_checkout()
            if self.path in ("/api/billing/return", "/api/billing/portal"):
                return self.post_billing_action()
            if self.path == "/api/free-check":
                scoped = self.account_store(require_session=True)
                if scoped is not None:
                    return self.start_free_check(scoped)
                return
            if self.path not in ("/api/discover/decisions", "/api/discover/profile/draft", "/api/discover/reply/draft"):
                return self.send_error(404)
            scoped = self.account_store()
            if scoped is None:
                return
            if self.path == "/api/discover/profile/draft":
                return self.post_draft(scoped)
            if self.path == "/api/discover/reply/draft":
                return self.post_reply(scoped)
            if not access.allows(scoped.account):
                return self.frozen()
            data = self.read_json()
            if data is None:
                return self.send_error(400)
            item, decision, reason = data.get("item"), data.get("decision"), data.get("reason")
            if not isinstance(item, str) or not isinstance(decision, str):
                return self.send_error(400)
            if reason is not None and not isinstance(reason, str):
                return self.send_error(400)
            try:
                result = scoped.decide(scoped.current() or product, item, decision, reason)
            except ValueError:
                return self.send_error(400)
            except KeyError:
                return self.send_error(404)
            self.send_json(200, result)

        def post_draft(self, scoped):
            data = self.read_json(PROFILE_LIMIT)
            if data is None:
                return self.send_json(400, {"error": "Send a JSON object with the product details"})
            try:
                profile.parse_input(data)
                profile.parse_exclude_host(data)
                if model is not None and not draft_limiter.take(scoped.account):
                    return self.send_json(429, {"error": PROFILE_LIMITED})
                result = profile.start(scoped, data, model, fetch_page, search_competitors=search_competitors)
            except profile.NeedsDetailsError:
                return self.send_json(200, {
                    "page": False,
                    "page_failed": True,
                    "model": model is not None,
                    "draft": None,
                    "details": None,
                    "draft_status": "needs_details",
                    "competitor_search": {"status": "not_run", "items": []},
                })
            except ValueError as e:
                return self.send_json(400, {"error": str(e)})
            self.send_json(200, result)

        def post_reply(self, scoped):
            data = self.read_json()
            item = data.get("item") if data is not None else None
            if not isinstance(item, str) or not item:
                return self.send_json(400, {"error": "Send a JSON object with the feed item"})
            if not access.allows(scoped.account):
                return self.post_free_check_reply(scoped, item)
            if model is None:
                return self.send_json(503, {"error": NO_MODEL})
            try:
                items = scoped.feed(scoped.current() or product)["items"]
            except KeyError:
                items = []
            found = next((i for i in items if i.get("id") == item), None)
            if found is None:
                return self.send_json(404, {"error": "That post is no longer in your feed."})
            saved = profile.ProfileStore(scoped.path, scoped.account).get()
            if saved is None:
                return self.send_json(409, {"error": "Confirm your product profile first."})
            if not reply_limiter.take(scoped.account):
                return self.send_json(429, {"error": REPLY_LIMITED})
            try:
                text = reply.draft_reply(model, saved, found)
            except ModelError:
                return self.send_json(502, {"error": REPLY_FAILED})
            self.send_json(200, {"text": text})

        def post_free_check_reply(self, scoped, item):
            account = scoped.account
            result = (free_checks.view(account) or {}).get("result")
            if result is None or not any(post["id"] == item for post in result["items"]):
                return self.frozen()
            if model is None:
                return self.send_json(503, {"error": NO_MODEL})
            saved = profile.ProfileStore(scoped.path, account).get()
            if saved is None:
                return self.send_json(409, {"error": "Confirm your product profile first."})
            try:
                reservation = free_checks.reserve_draft(account, item)
            except KeyError:
                return self.frozen()
            except FreeCheckRefused:
                return self.send_json(403, {"code": "draft_limit", "error": "You've used your 3 free AI drafts."})

            check_id = reservation.check_id
            if result["check_id"] != check_id:
                # The only successful rerun finished between reading and reserving.
                result = free_checks.view(account)["result"]
            found = next(post for post in result["items"] if post["id"] == item)
            if not reply_limiter.take(account):
                free_checks.release_draft(account, check_id)
                return self.send_json(429, {"error": REPLY_LIMITED})
            try:
                text = reply.draft_reply(model, saved, found)
            except ModelError:
                free_checks.release_draft(account, check_id)
                return self.send_json(502, {"error": REPLY_FAILED})
            free_checks.save_draft(account, check_id, item, text, "ai")
            drafts_used, is_current = free_checks.draft_count(account, check_id)
            self.send_json(200, {"text": text, "check_id": check_id,
                                 "drafts_used": drafts_used, "current": is_current})

        def auth_post(self):
            if self.path == "/api/auth/logout":
                auth.logout(self.token())
                return self.send_json(204, cookie="")
            if self.path == "/api/auth/password":
                return self.password_post()
            if verifier is not None and self.path in ("/api/auth/verify", "/api/auth/resend"):
                return self.verify_post()
            if signup is not None:
                if self.path == "/api/auth/signup/start":
                    return self.signup_start()
                if self.path == "/api/auth/signup/verify":
                    return self.signup_verify()
                if self.path == "/api/auth/signup/resend":
                    return self.signup_resend()
                if self.path == "/api/auth/signup/complete":
                    return self.signup_complete()
            if self.path not in ("/api/auth/signup", "/api/auth/login"):
                return self.send_error(404)
            data = self.read_json()
            if data is None:
                return self.send_json(400, {"error": "Invalid request"})
            email, password = data.get("email"), data.get("password")
            if self.path == "/api/auth/signup" and signup is not None:
                return self.signup_error(409, "signup_email_first_required", "Verify your email to sign up")
            if self.path == "/api/auth/signup":
                client = trusted_clients(self.headers) if trust_client_ip else None
                try:
                    email, token = auth.signup(email, password, data, client=client)
                except Locked:
                    return self.send_json(429, {"error": "Too many attempts, try again later"})
                except ValueError:
                    return self.send_json(400, {"error": "Invalid email or password"})
                except KeyError:
                    return self.send_json(409, {"error": "Email already registered"})
                return self.send_json(201, {"email": email}, cookie=token)
            try:
                result = auth.login(email, password)
            except Locked:
                return self.send_json(429, {"error": "Too many attempts, try again later"})
            if result is None:
                return self.send_json(401, {"error": "Wrong email or password"})
            return self.send_json(200, {"email": result[0]}, cookie=result[1])

        def signup_status(self):
            if signup is None:
                return self.send_json(200, {"mode": "direct"})
            found = signup.status(self.token(SIGNUP_COOKIE))
            body = {"mode": "email-first", "stage": found.stage}
            if found.stage != "idle":
                body.update(enrollmentId=found.enrollment_id, email=found.email)
            if found.stage == "code":
                body["resendAt"] = timestamp(found.resend_at)
                if found.code_expires_at is not None:
                    body["codeExpiresAt"] = timestamp(found.code_expires_at)
            elif found.stage == "password":
                body["expiresAt"] = timestamp(found.password_expires_at)
            self.send_json(200, body)

        def signup_error(self, status, code, message, retry_after=None):
            body = {"error": message, "code": code}
            if retry_after is not None:
                body["retryAfter"] = retry_after
            self.send_json(status, body, retry_after=retry_after)

        def signup_challenge(self, result, cookie=None):
            self.send_json(202, {"stage": "code", "enrollmentId": result.enrollment_id, "email": result.email,
                                 "resendAt": timestamp(result.resend_at)}, signup_cookie=cookie)

        def signup_delivery_failed(self, failure):
            # The provider may have accepted an unconfirmed message, so let the person enter its code.
            if failure.ambiguous:
                return self.signup_challenge(failure, failure.cookie)
            self.log_message("signup email was rejected")
            self.signup_error(502, "signup_delivery_failed", "Could not send the code, try again later")

        def signup_start(self):
            data = self.read_json()
            if data is None:
                return self.signup_error(400, "signup_invalid_email", "Enter a valid email address")
            client = trusted_clients(self.headers) if trust_client_ip else None
            try:
                result = signup.start(data.get("email"), data, client=client,
                                      previous_cookie=self.token(SIGNUP_COOKIE))
            except ValueError:
                return self.signup_error(400, "signup_invalid_email", "Enter a valid email address")
            except (SignupLimited, EmailSendLimited) as e:
                return self.signup_error(429, "signup_rate_limited", "Too many attempts, try again later",
                                         e.retry_after)
            except DeliveryFailed as e:
                return self.signup_delivery_failed(e)
            self.signup_challenge(result, result.cookie)

        def signup_resend(self):
            try:
                result = signup.resend(self.token(SIGNUP_COOKIE), self.headers.get(SIGNUP_HEADER))
            except tuple(SIGNUP_ERRORS) as e:
                return self.signup_error(*SIGNUP_ERRORS[type(e)])
            except EmailSendLimited as e:
                return self.signup_error(429, "signup_rate_limited", "Wait before asking for another code",
                                         e.retry_after)
            except DeliveryFailed as e:
                return self.signup_delivery_failed(e)
            self.signup_challenge(result)

        def signup_verify(self):
            data = self.read_json()
            if data is None:
                return self.signup_error(400, "signup_code_wrong", "Wrong code")
            try:
                result = signup.verify(self.token(SIGNUP_COOKIE), self.headers.get(SIGNUP_HEADER),
                                       data.get("code"))
            except tuple(SIGNUP_ERRORS) as e:
                return self.signup_error(*SIGNUP_ERRORS[type(e)])
            except TooMany:
                return self.signup_error(429, "signup_code_attempts", "Too many attempts, ask for a new code")
            if result.status == "expired":
                return self.signup_error(400, "signup_code_expired", "Code expired, ask for a new code")
            if result.status == "wrong":
                return self.signup_error(400, "signup_code_wrong", "Wrong code")
            self.send_json(200, {"stage": "password", "enrollmentId": result.enrollment_id, "email": result.email,
                                 "expiresAt": timestamp(result.password_expires_at)})

        def signup_complete(self):
            data = self.read_json()
            if data is None:
                return self.signup_error(400, "signup_invalid_password", "Use 8 to 1024 characters")
            client = trusted_clients(self.headers) if trust_client_ip else None
            try:
                result = signup.complete(self.token(SIGNUP_COOKIE), self.headers.get(SIGNUP_HEADER),
                                         data.get("password"), client=client)
            except tuple(SIGNUP_ERRORS) as e:
                return self.signup_error(*SIGNUP_ERRORS[type(e)])
            except ValueError:
                return self.signup_error(400, "signup_invalid_password", "Use 8 to 1024 characters")
            except SignupLimited:
                return self.signup_error(429, "signup_rate_limited", "Too many attempts, try again later")
            except KeyError:
                return self.signup_error(409, "signup_used", "Email already registered")
            self.send_json(201, {"email": result.email, "verified": True}, cookie=result.token)

        def password_post(self):
            if self.lookup() is None:
                return self.send_json(401, {"error": "Sign in required"})
            data = self.read_json()
            if data is None:
                return self.send_json(400, {"error": "Invalid request"})
            try:
                changed = auth.change_password(self.token(), data.get("current"), data.get("new"))
            except Locked:
                return self.send_json(429, {"error": "Too many attempts, try again later"})
            except ValueError:
                return self.send_json(400, {"error": "Use 8 to 1024 characters for the new password"})
            if not changed:
                return self.send_json(401, {"error": "Wrong current password"})
            return self.send_json(204)

        def verify_post(self):
            found = self.lookup()
            if found is None:
                return self.send_json(401, {"error": "Sign in required"})
            email = found[0]
            if self.path == "/api/auth/resend":
                try:
                    verifier.resend(email)
                except TooMany:
                    return self.send_json(429, {"error": "Wait a minute before asking for another code"})
                except MailError:
                    return self.send_json(502, {"error": "Could not send the code, try again later"})
                return self.send_json(204)
            data = self.read_json()
            if data is None:
                return self.send_json(400, {"error": "Invalid request"})
            try:
                outcome = verifier.check(email, data.get("code"))
            except TooMany:
                return self.send_json(429, {"error": "Too many attempts, ask for a new code"})
            if outcome == "expired":
                return self.send_json(400, {"error": "Code expired, ask for a new code"})
            if outcome == "wrong":
                return self.send_json(400, {"error": "Wrong code"})
            return self.send_json(200, {"email": email, "verified": True})
    return Feed


def tagged(source, name):
    """Name a source so a failure keeps its previous posts and is recorded in source status."""
    if getattr(source, "per_account", False):
        def collect(product, terms, account):
            return source(product, terms, account=account)
        collect.per_account = True
    else:
        def collect(product, terms):
            return source(product, terms)
    collect.prefix = getattr(source, "prefix", name)
    return collect


def scheduled(platform, path, extra, environ):
    prefix = f"EB_{platform.upper()}_"
    cap, interval = environ.get(prefix + "DAILY_CAP"), environ.get(prefix + "INTERVAL_SECONDS")
    return social_schedule.Scheduler(
        path, platform, cap=int(cap) if cap else None, interval=int(interval) if interval else None,
        extra=extra).source()


def check_tokens(names, environ, path=None):
    """Report an unreadable Monid key at startup while the other sources stay available.

    With Reddit, the key event is claimed once per UTC day in the database at ``path``.
    """
    reddit = "reddit" in names
    if any(name in (*social.PLATFORMS, "reddit") for name in names) and not reddit_sources.monid_key(
            environ, log_failure=not reddit):
        secret = environ.get("MONID_SECRET_ID") or "MONID_API_KEY"
        events.emit("source_secret_missing", source="monid", secret=secret, reason="missing")
        if reddit and path is not None:
            try:
                with closing(database.connect(path)) as db:
                    budget = reddit_sources.Budget(db, time.time)
                    budget.setup()
                    if not budget.claim("key-alert"):
                        return
            except database.Error as error:
                reddit_sources.LOG.warning(reddit_sources.CLAIM_FAILED, type(error).__name__)
                return
        events.emit("monid_key_rejected", source="monid", reason="missing")


def collection_sources(names, path, environ, extra=()):
    """Named sources for a long-running collector; the Monid platforms go through the shared schedule."""
    return [scheduled(n, path, list(extra), environ) if n in social.PLATFORMS
            else tagged(reddit_collect.FeedSource(path), n) if n == "reddit" else tagged(SOURCES[n], n)
            for n in names]


def server_collects_reddit(names, queue):
    """The server runs the Reddit collector only without a work queue; with one, the worker does (#230)."""
    return "reddit" in names and queue is None


def make_verifier(path, environ, error):
    """Build the Resend verifier from the environment, or call error() when it is incomplete."""
    key, sender = environ.get("RESEND_API_KEY"), environ.get("EB_MAIL_FROM")
    if not key or not sender:
        error("--verify-email needs the RESEND_API_KEY and EB_MAIL_FROM environment variables")
    return Verifier(path, ResendMailer(key, sender))


def make_fit_check(enabled, provider, environ):
    if not enabled:
        return FitCheck(provider)
    try:
        return FitCheck(provider, OpenRouterClient.from_env(environ))
    except FitCheckError:
        logging.getLogger("discover.fit_cache").error("Fit check configuration error (invalid_route_config)")
        return FitCheck(provider, invalid_config=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("product", nargs="?")
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--fit-check", action="store_true", help="check requests against confirmed product facts")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--db", default=os.environ.get("EB_DATABASE_URL") or ".runs/discover.sqlite3",
                        help="SQLite file path, or a postgresql:// URL (default: EB_DATABASE_URL); "
                             "PostgreSQL reads the password from PGPASSWORD")
    parser.add_argument("--account", default=os.environ.get("DISCOVER_ACCOUNT") or "owner")
    parser.add_argument("--sources", default=os.environ.get("EB_SOURCES") or "hn",
                        help="comma-separated: " + ",".join(SOURCES) + " (default: EB_SOURCES or hn)")
    parser.add_argument("--source-status", action="store_true",
                        help="print each source's last success and last error as JSON and exit")
    parser.add_argument("--se-sites", default=",".join(stackexchange.SITES),
                        help="comma-separated Stack Exchange sites")
    parser.add_argument("--lemmy-instance", default=lemmy.INSTANCE, help="Lemmy instance host")
    parser.add_argument("--auth", action="store_true", help="require sign-in; account comes from the session")
    parser.add_argument("--verify-email", action="store_true",
                        help="send a one-time code through Resend before a new account can use Discover")
    parser.add_argument("--trust-proxy-client-ip", action="store_true",
                        help="limit signups using the trusted proxy's X-Real-IP and the load balancer's "
                             "last X-Forwarded-For entry; EB_TRUST_PROXY_CLIENT_IP=0 disables this")
    parser.add_argument("--secure-cookies", action="store_true", help="mark the session cookie Secure")
    args = parser.parse_args()
    try:
        trust_client_ip = trust_from(args, os.environ)
    except ValueError as e:
        parser.error(str(e))
    if args.source_status:
        print(json.dumps(status.read(args.db if database.is_postgres(args.db) else Path(args.db)), indent=2))
        return
    if args.verify_email and not args.auth:
        parser.error("--verify-email requires --auth")
    if args.verify_email and (not os.environ.get("RESEND_API_KEY") or not os.environ.get("EB_MAIL_FROM")):
        parser.error("--verify-email needs the RESEND_API_KEY and EB_MAIL_FROM environment variables")
    if not ACCOUNT_RE.fullmatch(args.account):
        parser.error("Invalid account")
    sites = tuple(s.strip() for s in args.se_sites.split(",") if s.strip())
    if not sites or any(not re.fullmatch(r"[a-z0-9.-]{1,64}", s) for s in sites):
        parser.error("--se-sites takes comma-separated site names such as softwarerecs")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", args.lemmy_instance):
        parser.error("--lemmy-instance takes a host name such as lemmy.world")
    SOURCES.update(reddit=reddit_collect.FeedSource(args.db), stackexchange=stackexchange.source(sites),
                   lemmy=lemmy.source(args.lemmy_instance))
    names = list(dict.fromkeys(n.strip() for n in args.sources.split(",") if n.strip()))
    if not names or any(n not in SOURCES for n in names):
        parser.error("--sources takes a comma-separated subset of " + ",".join(SOURCES))
    provider = scoring.provider_from_env(os.environ)
    fit_check = make_fit_check(args.fit_check, provider, os.environ)
    options = dict(scorer=scoring.scorer(provider), fit_check=fit_check)
    if args.product is None and (args.once or not args.auth):
        parser.error("Supply a product, or use --auth so each user sets one up on the page")
    if not database.is_postgres(args.db):
        args.db = Path(args.db)
        args.db.parent.mkdir(parents=True, exist_ok=True)
    migrate.require_current(args.db)
    check_tokens(names, os.environ, args.db)
    queue_url = os.environ.get("QUEUE_URL")
    queue = WorkQueue.connect(queue_url) if queue_url and not args.once else None
    try:
        store = Store(args.db, account=args.account)
    except ValueError as e:
        parser.error(str(e))
    billing = Billing.from_env(os.environ)
    access = Access(args.db, billing, os.environ)
    if names != ["hn"]:
        if args.once:
            options["sources"] = [tagged(social.source(n, args.db) if n in social.PLATFORMS else SOURCES[n], n)
                                  for n in names]
        else:
            extra = [(args.account, args.product)] if args.product is not None else []
            options["sources"] = collection_sources(names, args.db, os.environ, extra)
    if args.product is not None:
        if args.terms:
            if access.allows(store.account):
                store.configure(args.product, args.terms)
            else:
                store.setup(args.product, args.terms, reset=False)
        try:
            if not access.allows(store.account):
                store.feed(args.product)
            elif queue is None:
                store.refresh(args.product, **options)
            else:
                store.feed(args.product)  # Verify the product is configured before enqueueing.
                queue.enqueue(store.account, args.product)
        except KeyError:
            parser.error("Supply search terms on the first run for this product")
    if args.once:
        print(json.dumps(store.feed(args.product)))
        return
    auth = Auth(args.db) if args.auth else None
    verifier = make_verifier(args.db, os.environ, parser.error) if args.verify_email else None
    mailer = verifier.mailer if verifier is not None else None
    if mailer is None and payments_on(os.environ):
        key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("EB_MAIL_FROM")
        if key and sender:
            mailer = ResendMailer(key, sender)
    free_checks = None
    if payments_on(os.environ):
        collectors = default_collectors(args.db, names, se_source=SOURCES["stackexchange"],
                                        lemmy_source=SOURCES["lemmy"])
        free_checks = FreeChecks(args.db, collectors, fit_check)
    stop = Event()
    # Public origin for the sign-in link in signup guidance mail; a hosted server never links to loopback.
    success = urlsplit(billing.success_url or "")
    if success.scheme and success.netloc:
        public_url = f"{success.scheme}://{success.netloc}"
    else:
        public_url = "" if args.secure_cookies or not args.port else f"http://127.0.0.1:{args.port}"
    app = handler(store, args.product, auth=auth, secure=args.secure_cookies, queue=queue,
                  options=options, source_names=names, verifier=verifier,
                  model=Model.from_env(os.environ), provider=provider, telemetry=Telemetry(os.environ),
                  billing=billing, access=access, free_checks=free_checks,
                  trust_client_ip=trust_client_ip, app_url=public_url)
    with ThreadingHTTPServer(("127.0.0.1", args.port), app) as server:
        collection = dict(options, queue=queue, access=access)
        success = urlsplit(billing.success_url or f"http://127.0.0.1:{server.server_port}")
        app_url = f"{success.scheme}://{success.netloc}" if success.scheme and success.netloc else None
        jobs = dict(collection, auth_path=auth.path if auth is not None else None, mailer=mailer, app_url=app_url)
        worker = Thread(target=poll, args=(store, args.product, stop, 900), kwargs=jobs, daemon=True)
        worker.start()
        Thread(target=refresh_all, args=(store, None), kwargs=collection, daemon=True).start()
        if server_collects_reddit(names, queue):
            def refresh_one(account, product):
                if access.allows(account):
                    refresh_account(Store(args.db, account=account), product, queue, options, background=True)

            Thread(target=reddit_collect.Scheduler(args.db, on_update=refresh_one).run, args=(stop,),
                   daemon=True).start()
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__ == "__main__":
    main()
