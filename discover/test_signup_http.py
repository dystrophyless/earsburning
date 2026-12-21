"""The email-first signup API and the two server modes over real HTTP.

test_postgres runs the same checks on PostgreSQL.
"""
import http.client
import json
import os
import re
import tempfile
import unittest
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from discover import db as database
from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.mailer import FakeMailer
from discover.verify import Verifier

PASSWORD = "correct horse battery"
CLIENT = "198.51.100.10"
APP_URL = "https://app.example.test"


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


class Browser:
    """A cookie jar that honours Path, talking to one server."""

    def __init__(self, port, client=CLIENT):
        self.port, self.client, self.cookies, self.paths = port, client, {}, {}

    def request(self, method, path, payload=None, enrollment=None, headers=None):
        headers = {"X-Real-IP": self.client, **(headers or {})}
        jar = [f"{name}={value}" for name, value in self.cookies.items() if path.startswith(self.paths[name])]
        if jar:
            headers["Cookie"] = "; ".join(jar)
        if enrollment is not None:
            headers["X-Signup-Enrollment-Id"] = enrollment
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers["Content-Type"] = "application/json"
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)) as conn:
            conn.request(method, path, body=body, headers=headers)
            with conn.getresponse() as res:
                raw = res.read()
                set_cookies = res.headers.get_all("Set-Cookie") or []
                for line in set_cookies:
                    for name, morsel in SimpleCookie(line).items():
                        self.cookies[name], self.paths[name] = morsel.value, morsel["path"]
                kind = res.headers.get("Content-Type") or ""
                data = json.loads(raw) if raw and kind == "application/json" else None
                return res.status, data, set_cookies, res.headers


class ServerCase(unittest.TestCase):
    def database_path(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return os.path.join(directory.name, "d.sqlite")

    def setUp(self):
        # Password strength is test_auth's concern; these journeys only need hashes that round-trip.
        cheap = patch("discover.auth.ITERATIONS", 1_000)
        cheap.start()
        self.addCleanup(cheap.stop)
        self.path = self.database_path()
        self.clock = Clock()
        self.mailer = FakeMailer(clock=self.clock)

    def rows(self, sql):
        with closing(database.connect(self.path)) as db:
            return [tuple(row) for row in db.execute(sql).fetchall()]

    def serve(self, *, verify=True, secure=False):
        auth = Auth(self.path, clock=self.clock)
        verifier = Verifier(self.path, self.mailer, clock=self.clock) if verify else None
        app = handler(Store(self.path), None, auth=auth, verifier=verifier, secure=secure,
                      trust_client_ip=True, app_url=APP_URL, app_dir=os.devnull)
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def code(self):
        return re.search(r"\b\d{6}\b", self.mailer.messages[-1][3]).group()

    def wrong_code(self):
        return "000000" if self.code() != "000000" else "111111"

    def start(self, browser, email="ann@example.com", **extra):
        status, body, _, _ = browser.request("POST", "/api/auth/signup/start", {"email": email, **extra})
        self.assertEqual(status, 202, body)
        return body["enrollmentId"]

    def verified(self, browser, email="ann@example.com"):
        enrollment = self.start(browser, email)
        status, body, _, _ = browser.request("POST", "/api/auth/signup/verify", {"code": self.code()}, enrollment)
        self.assertEqual(status, 200, body)
        return enrollment

    def complete(self, browser, enrollment, password=PASSWORD):
        return browser.request("POST", "/api/auth/signup/complete", {"password": password}, enrollment)


class SignupHttpChecks:
    """Mixed into a ServerCase for each database backend."""

    def assert_error(self, response, status, code):
        self.assertEqual((response[0], response[1] and response[1].get("code")), (status, code), response[1])

    def assert_no_accounts(self):
        for table in ("users", "sessions", "signup_sessions", "signup_slots"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(0,)], table)

    def test_direct_mode_keeps_immediate_signup_and_hides_email_first_routes(self):
        browser = Browser(self.serve(verify=False))
        status, body, _, headers = browser.request("GET", "/api/auth/signup/status")
        self.assertEqual((status, body, headers["Cache-Control"]), (200, {"mode": "direct"}, "no-store"))
        for action in ("start", "verify", "resend", "complete"):
            self.assertEqual(browser.request("POST", "/api/auth/signup/" + action, {})[0], 404, action)
        self.assertEqual(browser.request("DELETE", "/api/auth/signup/status", enrollment="x")[0], 404)
        status, body, cookies, _ = browser.request("POST", "/api/auth/signup",
                                                   {"email": "bob@example.com", "password": PASSWORD})
        self.assertEqual((status, body, len(cookies)), (201, {"email": "bob@example.com"}, 1))
        self.assertEqual(browser.request("GET", "/api/auth/me")[1], {"email": "bob@example.com"})
        self.assertEqual(self.mailer.messages, [])

    def test_email_first_mode_rejects_the_direct_endpoint(self):
        browser = Browser(self.serve())
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1],
                         {"mode": "email-first", "stage": "idle"})
        response = browser.request("POST", "/api/auth/signup",
                                   {"email": "bob@example.com", "password": PASSWORD})
        self.assert_error(response, 409, "signup_email_first_required")
        self.assertEqual(response[2], [])
        self.assert_no_accounts()

    def test_journey_creates_the_account_only_at_completion(self):
        browser = Browser(self.serve())
        self.assert_error(browser.request("POST", "/api/auth/signup/start", {"email": "nope"}),
                          400, "signup_invalid_email")
        self.assertEqual(self.mailer.messages, [])
        status, body, cookies, headers = browser.request(
            "POST", "/api/auth/signup/start", {"email": " Ann@Example.com ", "utm_source": "test"})
        enrollment = body["enrollmentId"]
        self.assertEqual((status, body["stage"], body["email"]), (202, "code", "ann@example.com"))
        self.assertTrue(body["resendAt"].endswith("Z"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        (cookie,) = cookies
        self.assertTrue(cookie.startswith("eb_signup="))
        for part in ("HttpOnly", "SameSite=Strict", "Path=/api/auth/signup", "Max-Age="):
            self.assertIn(part, cookie)
        self.assertNotIn("Secure", cookie)
        found = browser.request("GET", "/api/auth/signup/status")[1]
        self.assertEqual((found["stage"], found["enrollmentId"], found["email"]),
                         ("code", enrollment, "ann@example.com"))
        self.assertIn("codeExpiresAt", found)

        status, body, cookies, _ = browser.request("POST", "/api/auth/signup/verify",
                                                   {"code": self.code()}, enrollment)
        self.assertEqual((status, body["stage"], body["enrollmentId"], cookies), (200, "password", enrollment, []))
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1],
                         {"mode": "email-first", **body})
        self.assert_no_accounts()
        # An enrollment cookie is not a session, even when a client presents it everywhere.
        forced = {"Cookie": "eb_signup=" + browser.cookies["eb_signup"]}
        for path in ("/api/auth/me", "/api/discover", "/api/discover/product"):
            self.assertEqual(browser.request("GET", path, headers=forced)[0], 401, path)
        forced = {"Cookie": "eb_session=" + browser.cookies["eb_signup"]}
        self.assertEqual(browser.request("GET", "/api/auth/me", headers=forced)[0], 401)

        self.assert_error(self.complete(browser, enrollment, "short"), 400, "signup_invalid_password")
        status, body, cookies, _ = self.complete(browser, enrollment)
        self.assertEqual((status, body), (201, {"email": "ann@example.com", "verified": True}))
        (cookie,) = cookies
        self.assertTrue(cookie.startswith("eb_session="))
        self.assertEqual(browser.request("GET", "/api/auth/me")[1], {"email": "ann@example.com", "verified": True})
        self.assertEqual(browser.request("GET", "/api/discover/product")[0], 404)
        self.assertEqual(self.rows("SELECT utm_source FROM signup_attribution"), [("test",)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_sessions"), [(1,)])
        self.assert_error(self.complete(browser, enrollment, "another password"), 409, "signup_used")
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1]["stage"], "idle")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM users"), [(1,)])

    def test_secure_server_marks_the_enrollment_cookie_secure(self):
        browser = Browser(self.serve(secure=True))
        cookies = browser.request("POST", "/api/auth/signup/start", {"email": "ann@example.com"})[2]
        self.assertIn("; Secure", cookies[0])

    def test_stale_enrollment_cannot_touch_the_newer_one(self):
        browser = Browser(self.serve())
        old = self.start(browser, "old@example.com")
        new = self.start(browser, "new@example.com")
        code, mails = self.code(), len(self.mailer.messages)
        self.clock.t += 61
        stale = (("POST", "/api/auth/signup/verify", {"code": code}),
                 ("POST", "/api/auth/signup/resend", None),
                 ("POST", "/api/auth/signup/complete", {"password": PASSWORD}),
                 ("DELETE", "/api/auth/signup/status", None))
        for method, path, payload in stale:
            response = browser.request(method, path, payload, old)
            self.assert_error(response, 409, "signup_enrollment_changed")
            self.assertEqual(response[2], [], path)
            self.assert_error(browser.request(method, path, payload), 400, "signup_enrollment_missing")
        self.assertEqual(len(self.mailer.messages), mails)
        self.assertEqual(browser.request("POST", "/api/auth/signup/verify", {"code": code}, new)[0], 200)
        self.assert_error(self.complete(browser, old), 409, "signup_enrollment_changed")
        self.assert_error(browser.request("DELETE", "/api/auth/signup/status", enrollment=old),
                          409, "signup_enrollment_changed")
        status, body, _, _ = self.complete(browser, new)
        self.assertEqual((status, body["email"]), (201, "new@example.com"))
        self.assertEqual(self.rows("SELECT email FROM users"), [("new@example.com",)])

    def test_matching_cancel_revokes_the_enrollment(self):
        browser = Browser(self.serve())
        enrollment = self.verified(browser)
        for _ in range(2):
            status, _, cookies, _ = browser.request("DELETE", "/api/auth/signup/status", enrollment=enrollment)
            self.assertEqual((status, cookies), (204, []))
        self.assert_error(self.complete(browser, enrollment), 400, "signup_enrollment_missing")
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1]["stage"], "idle")
        self.assertEqual(Browser(browser.port).request(
            "DELETE", "/api/auth/signup/status", enrollment=enrollment)[0], 204)
        self.assert_no_accounts()

    def test_another_browser_cannot_use_a_verification(self):
        port = self.serve()
        browser, other = Browser(port), Browser(port)
        enrollment = self.verified(browser)
        self.assert_error(self.complete(other, enrollment), 400, "signup_enrollment_missing")
        self.start(other, "eve@example.com")
        self.assert_error(self.complete(other, enrollment), 409, "signup_enrollment_changed")
        self.assert_no_accounts()

    def test_code_and_password_window_expiry_and_attempt_limit(self):
        browser = Browser(self.serve())
        enrollment = self.start(browser)
        unverified = self.complete(browser, enrollment)
        self.assert_error(unverified, 409, "signup_not_verified")
        self.clock.t += 601
        self.assert_error(browser.request("POST", "/api/auth/signup/verify", {"code": self.code()}, enrollment),
                          400, "signup_code_expired")
        self.assertEqual(browser.request("POST", "/api/auth/signup/resend", enrollment=enrollment)[0], 202)
        for _ in range(5):
            self.assert_error(browser.request("POST", "/api/auth/signup/verify",
                                              {"code": self.wrong_code()}, enrollment), 400, "signup_code_wrong")
        self.assert_error(browser.request("POST", "/api/auth/signup/verify", {"code": self.code()}, enrollment),
                          429, "signup_code_attempts")
        self.clock.t += 61
        self.assertEqual(browser.request("POST", "/api/auth/signup/resend", enrollment=enrollment)[0], 202)
        self.assertEqual(browser.request("POST", "/api/auth/signup/verify",
                                         {"code": self.code()}, enrollment)[0], 200)
        self.assert_error(browser.request("POST", "/api/auth/signup/resend", enrollment=enrollment),
                          409, "signup_expired")
        self.clock.t += 15 * 60
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1]["stage"], "expired")
        self.assert_error(self.complete(browser, enrollment), 409, "signup_expired")
        self.assert_no_accounts()

    def test_existing_accounts_get_the_same_public_responses_and_private_guidance(self):
        port = self.serve()
        Auth(self.path, clock=self.clock).signup("taken@example.com", PASSWORD)
        Auth(self.path, clock=self.clock).signup("legacy@example.com", PASSWORD)
        Verifier(self.path, self.mailer, clock=self.clock).start("legacy@example.com")
        before = self.rows("SELECT email, account FROM users ORDER BY email")
        self.clock.t += 61
        shapes = []
        for email in ("fresh@example.com", "taken@example.com", "legacy@example.com"):
            browser = Browser(port, client=email)
            status, body, cookies, _ = browser.request("POST", "/api/auth/signup/start", {"email": email})
            enrollment = body["enrollmentId"]
            found = browser.request("GET", "/api/auth/signup/status")[1]
            shapes.append((status, sorted(body), len(cookies), sorted(found), found["stage"]))
            if email != "fresh@example.com":
                text = self.mailer.messages[-1][3]
                self.assertIn(APP_URL + "/login", text)
                self.assertNotRegex(text, r"\b\d{6}\b")
                self.assert_error(browser.request("POST", "/api/auth/signup/verify", {"code": "123456"},
                                                  enrollment), 400, "signup_code_wrong")
                self.assert_error(self.complete(browser, enrollment), 409, "signup_not_verified")
        self.assertEqual(shapes, [shapes[0]] * 3)
        self.assertEqual(self.rows("SELECT email, account FROM users ORDER BY email"), before)

    def test_legacy_unverified_account_finishes_with_its_password(self):
        port = self.serve()
        Auth(self.path, clock=self.clock).signup("legacy@example.com", PASSWORD)
        verifier = Verifier(self.path, self.mailer, clock=self.clock)
        verifier.start("legacy@example.com")
        browser = Browser(port)
        self.assertEqual(browser.request("POST", "/api/auth/login",
                                         {"email": "legacy@example.com", "password": PASSWORD})[0], 200)
        self.assertEqual(browser.request("GET", "/api/discover")[0], 403)
        self.clock.t += 61
        self.assertEqual(browser.request("POST", "/api/auth/resend")[0], 204)
        self.assertEqual(browser.request("POST", "/api/auth/verify", {"code": self.mailer.sent[-1][1]})[:2],
                         (200, {"email": "legacy@example.com", "verified": True}))
        self.assertEqual(browser.request("GET", "/api/discover/product")[0], 404)

    def test_start_limit_and_send_cooldown_report_retry_after(self):
        port = self.serve()
        browser = Browser(port)
        enrollment = self.start(browser)
        response = browser.request("POST", "/api/auth/signup/resend", enrollment=enrollment)
        self.assert_error(response, 429, "signup_rate_limited")
        self.assertEqual((response[3]["Retry-After"], response[1]["retryAfter"]), ("60", 60))
        self.assert_error(Browser(port, client="203.0.113.9").request(
            "POST", "/api/auth/signup/start", {"email": "ann@example.com"}), 429, "signup_rate_limited")
        for i in range(4):
            self.start(browser, f"a{i}@example.com")
        mails = len(self.mailer.messages)
        response = browser.request("POST", "/api/auth/signup/start", {"email": "sixth@example.com"})
        self.assert_error(response, 429, "signup_rate_limited")
        self.assertEqual(response[3]["Retry-After"], "3600")
        self.assertEqual((response[2], len(self.mailer.messages)), ([], mails))

    def test_completion_limit_keeps_the_verification(self):
        browser = Browser(self.serve())
        enrollment = self.verified(browser)
        with closing(database.connect(self.path)) as db, db:
            for _ in range(5):
                db.execute("INSERT INTO signup_slots (client, at) VALUES (?, ?)", (CLIENT, self.clock.t))
        response = self.complete(browser, enrollment)
        self.assert_error(response, 429, "signup_rate_limited")
        self.assertEqual(response[2], [])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM users"), [(0,)])
        self.assertEqual(browser.request("GET", "/api/auth/signup/status")[1]["stage"], "password")

    def test_rejected_and_unconfirmed_delivery(self):
        browser = Browser(self.serve())
        self.mailer.outcomes = ["rejected", "timeout"]
        response = browser.request("POST", "/api/auth/signup/start", {"email": "ann@example.com"})
        self.assert_error(response, 502, "signup_delivery_failed")
        self.assertEqual(response[2], [])
        self.clock.t += 61
        status, body, cookies, _ = browser.request("POST", "/api/auth/signup/start", {"email": "ann@example.com"})
        self.assertEqual((status, body["stage"], len(cookies)), (202, "code", 1))
        self.clock.t += 61
        self.mailer.outcomes = ["rejected"]
        self.assert_error(browser.request("POST", "/api/auth/signup/resend", enrollment=body["enrollmentId"]),
                          502, "signup_delivery_failed")
        self.assert_no_accounts()


class SQLiteSignupHttpTests(SignupHttpChecks, ServerCase):
    pass


if __name__ == "__main__":
    unittest.main()
