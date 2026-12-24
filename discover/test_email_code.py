import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler, make_verifier
from discover.auth import Auth
from discover.feed import Store
from discover.mailer import RESEND_URL, FakeMailer, MailError, ResendMailer
from discover.test_support import cheap_hashing
from discover.verify import Verifier

KEY = "re_test_secret_key_123"


def setUpModule():
    cheap_hashing()


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Opener:
    def __init__(self, outcomes):
        self.outcomes, self.requests = list(outcomes), []

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return Response(b'{"id":"x"}')


def http_error(code):
    return urllib.error.HTTPError(RESEND_URL, code, "err", {}, io.BytesIO(b""))


class EmailCodeHttpTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.owner = Store(self.path, account="owner")
        self.owner.configure("p", ["CRM"])
        self.owner.refresh("p", lambda term: [])
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)
        self.mailer = FakeMailer()
        self.verifier = Verifier(self.path, self.mailer, clock=self.clock)
        server = ThreadingHTTPServer(("127.0.0.1", 0),
                                     handler(self.owner, "p", auth=self.auth, verifier=self.verifier))
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        self.bodies = []

    def request(self, method, path, payload=None, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers, body = {}, None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=body, headers=headers)
            res = conn.getresponse()
            raw = res.read()
            self.bodies.append(raw)
            data = json.loads(raw) if raw and res.getheader("Content-Type") == "application/json" else None
            return res.status, data, res.getheader("Set-Cookie")
        finally:
            conn.close()

    def signup(self, email="Ann@Example.com"):
        """Seed an account left unverified by the previous signup flow and return its session."""
        email, token = self.auth.signup(email, "correct horse")
        self.verifier.start(email)
        return token

    def test_code_is_sent_to_the_signup_address_and_unlocks_the_account(self):
        token = self.signup()
        self.assertEqual(len(self.mailer.sent), 1)
        email, code = self.mailer.sent[0]
        self.assertEqual(email, "ann@example.com")
        self.assertRegex(code, r"^\d{6}$")
        self.assertEqual(self.request("GET", "/api/auth/me", token=token)[1],
                         {"email": "ann@example.com", "verified": False})
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": code}, token)[:2],
                         (200, {"email": "ann@example.com", "verified": True}))
        self.assertEqual(self.request("GET", "/api/auth/me", token=token)[1]["verified"], True)
        self.assertEqual(self.request("GET", "/api/discover/product", token=token)[0], 404)

    def test_unverified_session_cannot_read_or_change_the_feed(self):
        token = self.signup()
        for method, path, payload in (("GET", "/api/discover", None), ("GET", "/api/discover/product", None),
                                      ("PUT", "/api/discover/product", {"product": "x", "phrases": ["y"]}),
                                      ("POST", "/api/discover/decisions", {"item": "a", "decision": "save"})):
            status, data, _ = self.request(method, path, payload, token)
            self.assertEqual((status, data), (403, {"error": "verify"}), path)
        self.assertEqual(Store.setup_accounts(self.path), [])

    def test_only_a_hash_of_the_code_is_stored(self):
        self.signup()
        code = self.mailer.sent[0][1]
        with open(self.path, "rb") as f:
            self.assertNotIn(code.encode(), f.read().replace(b"\x00", b""))

    def test_wrong_code_is_rejected(self):
        token = self.signup()
        code = self.mailer.sent[0][1]
        wrong = "000000" if code != "000000" else "111111"
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": wrong}, token)[:2],
                         (400, {"error": "Wrong code"}))
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": "abc"}, token)[0], 400)
        self.assertEqual(self.request("GET", "/api/discover", token=token)[0], 403)

    def test_code_expires_after_ten_minutes(self):
        token = self.signup()
        code = self.mailer.sent[0][1]
        self.clock.t += 10 * 60 + 1
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": code}, token)[:2],
                         (400, {"error": "Code expired, ask for a new code"}))
        self.assertEqual(self.request("POST", "/api/auth/resend", token=token)[0], 204)
        fresh = self.mailer.sent[-1][1]
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": fresh}, token)[0], 200)

    def test_five_wrong_attempts_lock_the_code(self):
        token = self.signup()
        code = self.mailer.sent[0][1]
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.request("POST", "/api/auth/verify", {"code": wrong}, token)[0], 400)
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": code}, token)[0], 429)
        self.assertEqual(self.request("GET", "/api/discover", token=token)[0], 403)

    def test_resend_is_limited_to_once_a_minute(self):
        token = self.signup()
        self.assertEqual(self.request("POST", "/api/auth/resend", token=token)[0], 429)
        self.clock.t += 59
        self.assertEqual(self.request("POST", "/api/auth/resend", token=token)[0], 429)
        self.clock.t += 1
        self.assertEqual(self.request("POST", "/api/auth/resend", token=token)[0], 204)
        self.assertEqual(len(self.mailer.sent), 2)
        old, new = self.mailer.sent[0][1], self.mailer.sent[1][1]
        if old != new:
            self.assertEqual(self.request("POST", "/api/auth/verify", {"code": old}, token)[0], 400)
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": new}, token)[0], 200)

    def test_verify_and_resend_require_a_session(self):
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": "123456"})[0], 401)
        self.assertEqual(self.request("POST", "/api/auth/resend")[0], 401)

    def test_login_keeps_an_unverified_account_blocked(self):
        self.signup()
        status, _, cookie = self.request("POST", "/api/auth/login",
                                         {"email": "ann@example.com", "password": "correct horse"})
        self.assertEqual(status, 200)
        token = cookie.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.request("GET", "/api/discover", token=token)[0], 403)

    def test_without_verification_signup_is_unchanged(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.owner, "p", auth=self.auth))
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        status, data, cookie = self.request("POST", "/api/auth/signup",
                                            {"email": "bob@example.com", "password": "correct horse"})
        self.assertEqual((status, data), (201, {"email": "bob@example.com"}))
        token = cookie.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.request("GET", "/api/auth/me", token=token)[1],
                         {"email": "bob@example.com"})
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": "1"}, token)[0], 404)
        self.assertEqual(self.mailer.sent, [])


class ResendMailerTests(unittest.TestCase):
    def test_posts_the_code_with_bearer_key_and_timeout(self):
        opener = Opener([None])
        ResendMailer(KEY, "earsburning <noreply@earsburning.app>", opener=opener).send_code("a@b.co", "123456")
        (request, timeout), = opener.requests
        self.assertEqual((request.full_url, request.get_method(), timeout), (RESEND_URL, "POST", 10))
        self.assertEqual(request.get_header("Authorization"), "Bearer " + KEY)
        body = json.loads(request.data)
        self.assertEqual(body["from"], "earsburning <noreply@earsburning.app>")
        self.assertEqual(body["to"], ["a@b.co"])
        self.assertIn("123456", body["text"])
        self.assertIn("123456", body["html"])
        self.assertTrue(body["subject"])

    def test_retries_rate_limits_server_and_network_errors_with_backoff(self):
        delays = []
        opener = Opener([http_error(429), http_error(503), urllib.error.URLError("down"), None])
        ResendMailer(KEY, "s@x.co", opener=opener, sleep=delays.append).send_code("a@b.co", "1")
        self.assertEqual(len(opener.requests), 4)
        self.assertEqual(len(delays), 3)
        self.assertTrue(delays[0] < delays[1] < delays[2])

    def test_gives_up_without_leaking_the_key(self):
        opener = Opener([http_error(500)] * 4)
        mailer = ResendMailer(KEY, "s@x.co", opener=opener, sleep=lambda s: None)
        with self.assertRaises(MailError) as caught:
            mailer.send_code("a@b.co", "1")
        self.assertEqual(len(opener.requests), 4)
        self.assertNotIn(KEY, str(caught.exception))
        self.assertNotIn(KEY, repr(mailer))

    def test_client_errors_are_not_retried(self):
        opener = Opener([http_error(422)])
        with self.assertRaises(MailError):
            ResendMailer(KEY, "s@x.co", opener=opener, sleep=lambda s: None).send_code("a@b.co", "1")
        self.assertEqual(len(opener.requests), 1)


class KeyNotInResponsesTests(EmailCodeHttpTests):
    """Run a full flow through ResendMailer with a fake opener and check no response carries the key."""

    def setUp(self):
        super().setUp()
        self.opener = Opener([None] * 10)
        self.verifier.mailer = ResendMailer(KEY, "s@x.co", opener=self.opener)

    def test_key_never_in_responses(self):
        token = self.signup()
        self.request("GET", "/api/auth/me", token=token)
        self.request("POST", "/api/auth/verify", {"code": "000000"}, token)
        self.request("POST", "/api/auth/resend", token=token)
        self.clock.t += 61
        self.request("POST", "/api/auth/resend", token=token)
        self.assertEqual(len(self.opener.requests), 2)
        self.assertTrue(self.bodies)
        for raw in self.bodies:
            self.assertNotIn(KEY.encode(), raw)

    # The parent's FakeMailer-based tests are not repeated here.
    test_code_is_sent_to_the_signup_address_and_unlocks_the_account = None
    test_only_a_hash_of_the_code_is_stored = None
    test_wrong_code_is_rejected = None
    test_code_expires_after_ten_minutes = None
    test_five_wrong_attempts_lock_the_code = None
    test_resend_is_limited_to_once_a_minute = None
    test_without_verification_signup_is_unchanged = None


class StartupTests(unittest.TestCase):
    def run_server(self, *args, env=None):
        environ = {k: v for k, v in os.environ.items() if k not in ("RESEND_API_KEY", "EB_MAIL_FROM")}
        environ.update(env or {})
        with tempfile.TemporaryDirectory() as d:
            return subprocess.run([sys.executable, "-B", "-m", "discover", "--auth", "--port", "0",
                                   "--db", os.path.join(d, "x.sqlite"), *args],
                                  capture_output=True, text=True, env=environ, timeout=60)

    def test_refuses_to_start_without_key(self):
        result = self.run_server("--verify-email", env={"EB_MAIL_FROM": "s@x.co"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("RESEND_API_KEY", result.stderr)

    def test_refuses_to_start_without_sender(self):
        result = self.run_server("--verify-email", env={"RESEND_API_KEY": KEY})
        self.assertEqual(result.returncode, 2)
        self.assertIn("EB_MAIL_FROM", result.stderr)
        self.assertNotIn(KEY, result.stderr + result.stdout)

    def test_make_verifier_reports_missing_environment(self):
        errors = []

        def error(message):
            errors.append(message)
            raise SystemExit(2)

        with self.assertRaises(SystemExit):
            make_verifier(":memory:", {}, error)
        self.assertIn("RESEND_API_KEY", errors[0])


if __name__ == "__main__":
    unittest.main()
