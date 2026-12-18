import http.client
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


class AuthHttpTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.owner = Store(self.path, account="owner")
        self.owner.configure("p", ["CRM"])
        self.owner.refresh("p", lambda term: [hit("1")])
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)

    def serve(self, secure=False):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.owner, "p", auth=self.auth, secure=secure))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def request(self, port, method, path, payload=None, token=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port)
        h = dict(headers or {})
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            h["Content-Type"] = "application/json"
        if token:
            h["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=body, headers=h)
            res = conn.getresponse()
            raw = res.read()
            parsed = json.loads(raw) if raw and res.getheader("Content-Type") == "application/json" else None
            return res.status, parsed, res.getheader("Set-Cookie")
        finally:
            conn.close()

    @staticmethod
    def token(cookie):
        return cookie.split(";")[0].split("=", 1)[1]

    def account(self, email):
        return Store(self.path, account=self.auth.account(email))

    def test_referral_signup(self):
        from contextlib import closing
        from discover.db import connect

        port = self.serve()
        _, token = self.auth.signup("inviter@example.org", "password1")
        path = "/api/auth/referral"
        self.assertEqual(self.request(port, "GET", path)[0], 401)
        status, body, _ = self.request(port, "GET", path, token=token)
        self.assertEqual(status, 200)
        self.assertEqual(self.request(port, "GET", path, token=token)[1], body)
        payload = {"email": "new@example.org", "password": "password1", "ref": body["ref"],
                   "utm_source": "share", "utm_medium": "referral", "utm_campaign": "invite",
                   "utm_term": [], "utm_content": "x" * 129}
        self.assertEqual(self.request(port, "POST", "/api/auth/signup", payload)[0], 201)
        self.auth.signup("other@example.org", "password1", {"ref": "unknown"})
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT * FROM signup_attribution").fetchall(), [
                (self.auth.account(payload["email"]), body["ref"], "share", "referral", "invite", None, None)])

    def test_signup_me_logout_login(self):
        port = self.serve()
        status, body, cookie = self.request(port, "POST", "/api/auth/signup",
                                            {"email": "Ann@Example.com", "password": "password1"})
        self.assertEqual((status, body), (201, {"email": "ann@example.com"}))
        for attr in ("HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(attr, cookie)
        self.assertNotIn("Secure", cookie)
        self.assertTrue(cookie.startswith("eb_session="))
        token = self.token(cookie)
        self.assertEqual(self.request(port, "GET", "/api/auth/me", token=token)[:2],
                         (200, {"email": "ann@example.com"}))
        status, body, cleared = self.request(port, "POST", "/api/auth/logout", token=token)
        self.assertEqual((status, body), (204, None))
        self.assertIn("Max-Age=0", cleared)
        self.assertEqual(self.request(port, "GET", "/api/auth/me", token=token)[0], 401)
        status, body, cookie = self.request(port, "POST", "/api/auth/login",
                                            {"email": "ann@example.com", "password": "password1"})
        self.assertEqual((status, body), (200, {"email": "ann@example.com"}))
        self.assertEqual(self.request(port, "GET", "/api/auth/me", token=self.token(cookie))[0], 200)

    def test_secure_cookie_flag(self):
        port = self.serve(secure=True)
        cookie = self.request(port, "POST", "/api/auth/signup",
                              {"email": "a@example.com", "password": "password1"})[2]
        self.assertIn("Secure", cookie)

    def test_signup_errors(self):
        port = self.serve()
        self.assertEqual(self.request(port, "POST", "/api/auth/signup",
                                      {"email": "bad", "password": "password1"})[0], 400)
        self.assertEqual(self.request(port, "POST", "/api/auth/signup",
                                      {"email": "a@example.com", "password": "short"})[0], 400)
        self.assertEqual(self.request(port, "POST", "/api/auth/signup",
                                      {"email": "a@example.com", "password": "password1"})[0], 201)
        self.assertEqual(self.request(port, "POST", "/api/auth/signup",
                                      {"email": "A@example.com", "password": "password2"})[0], 409)

    def test_bad_credentials_same_message(self):
        port = self.serve()
        self.request(port, "POST", "/api/auth/signup", {"email": "a@example.com", "password": "password1"})
        wrong = self.request(port, "POST", "/api/auth/login", {"email": "a@example.com", "password": "nope-nope"})
        unknown = self.request(port, "POST", "/api/auth/login", {"email": "z@example.com", "password": "password1"})
        self.assertEqual(wrong[0], 401)
        self.assertEqual(wrong[:2], unknown[:2])
        self.assertIsNone(wrong[2])

    def test_discover_requires_session(self):
        port = self.serve()
        self.assertEqual(self.request(port, "GET", "/api/discover")[0], 401)
        self.assertEqual(self.request(port, "GET", "/api/discover", token="forged")[0], 401)
        self.assertEqual(self.request(port, "GET", "/api/auth/me")[0], 401)
        status = self.request(port, "POST", "/api/discover/decisions",
                              {"item": "hn:1", "decision": "watch"},
                              headers={"X-Discover-Account": "owner"})[0]
        self.assertEqual(status, 401)
        self.assertEqual(self.owner.history("p", "hn:1"), [])

    def test_two_users_see_only_their_own_feed_and_decisions(self):
        port = self.serve()
        tokens = {}
        for email, key in (("a@example.com", "10"), ("b@example.com", "20")):
            cookie = self.request(port, "POST", "/api/auth/signup", {"email": email, "password": "password1"})[2]
            tokens[email] = self.token(cookie)
            store = self.account(email)
            store.configure("p", ["CRM"])
            store.refresh("p", lambda term, key=key: [hit(key)])
        a, b = tokens["a@example.com"], tokens["b@example.com"]
        status, feed, _ = self.request(port, "GET", "/api/discover", token=a)
        self.assertEqual(status, 200)
        self.assertEqual([i["id"] for i in feed["items"]], ["hn:10"])
        status, feed, _ = self.request(port, "GET", "/api/discover?account=owner", token=b)
        self.assertEqual(status, 404)
        status, feed, _ = self.request(port, "GET", "/api/discover", token=b)
        self.assertEqual([i["id"] for i in feed["items"]], ["hn:20"])
        status = self.request(port, "POST", "/api/discover/decisions",
                              {"item": "hn:10", "decision": "watch", "account": self.auth.account("a@example.com")},
                              token=b)[0]
        self.assertEqual(status, 404)
        status = self.request(port, "POST", "/api/discover/decisions",
                              {"item": "hn:20", "decision": "ready"}, token=b)[0]
        self.assertEqual(status, 200)
        self.assertEqual(self.account("a@example.com").history("p", "hn:10"), [])
        self.assertEqual([h["decision"] for h in self.account("b@example.com").history("p", "hn:20")], ["ready"])
        self.assertEqual(self.owner.history("p", "hn:1"), [])
        self.assertIsNone(self.request(port, "GET", "/api/discover", token=a)[1]["items"][0]["decision"])

    def test_expired_session_is_rejected(self):
        port = self.serve()
        cookie = self.request(port, "POST", "/api/auth/signup", {"email": "a@example.com", "password": "password1"})[2]
        token = self.token(cookie)
        self.clock.t += 7 * 24 * 3600 + 1
        self.assertEqual(self.request(port, "GET", "/api/auth/me", token=token)[0], 401)
        self.assertEqual(self.request(port, "GET", "/api/discover", token=token)[0], 401)

    def test_lockout_returns_429(self):
        port = self.serve()
        self.request(port, "POST", "/api/auth/signup", {"email": "a@example.com", "password": "password1"})
        for _ in range(5):
            self.assertEqual(self.request(port, "POST", "/api/auth/login",
                                          {"email": "a@example.com", "password": "wrong-pass"})[0], 401)
        self.assertEqual(self.request(port, "POST", "/api/auth/login",
                                      {"email": "a@example.com", "password": "password1"})[0], 429)

    def test_auth_routes_absent_without_flag(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.owner, "p"))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_port
        self.assertEqual(self.request(port, "GET", "/api/discover")[0], 200)
        self.assertEqual(self.request(port, "GET", "/api/auth/me")[0], 404)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
