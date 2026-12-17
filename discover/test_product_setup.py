import http.client
import json
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from discover.__main__ import handler, refresh_all
from discover.auth import Auth
from discover.feed import Store

WEB = Path(__file__).resolve().parent / "web"


def item(key, title):
    return dict(id=key, title=title, url="https://example.com/" + key, platform="fake",
                community="test", posted="2026-12-17T10:00:00Z", kind="request",
                matched_terms=[], excerpt="")


class FakeSource:
    """Offline source: one item per phrase, recording every call."""

    def __init__(self):
        self.calls = []

    def __call__(self, product, terms):
        self.calls.append((product, list(terms)))
        return [item(f"fake:{product}:{n}", f"{product} needs {t}") for n, t in enumerate(terms)]


class ProductSetupTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.owner = Store(self.path, account="owner")
        self.auth = Auth(self.path)
        self.source = FakeSource()
        app = handler(self.owner, None, auth=self.auth, options={"sources": [self.source]},
                      source_names=["fake"])
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method, path, payload=None, token=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {}
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode()
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=body, headers=headers)
            res = conn.getresponse()
            data = res.read()
            parsed = json.loads(data) if data and res.getheader("Content-Type") == "application/json" else None
            return res.status, parsed
        finally:
            conn.close()

    def signup(self, email):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request("POST", "/api/auth/signup", body=json.dumps({"email": email, "password": "password1"}),
                         headers={"Content-Type": "application/json"})
            res = conn.getresponse()
            res.read()
            self.assertEqual(res.status, 201)
            return res.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        finally:
            conn.close()

    def wait_ready(self, token):
        for _ in range(100):
            status, body = self.request("GET", "/api/discover", token=token)
            if status == 200 and body["state"] != "pending":
                return body
            time.sleep(0.02)
        self.fail("refresh did not finish")

    def rows(self):
        with closing(sqlite3.connect(self.path)) as db:
            return (db.execute("SELECT COUNT(*) FROM feeds").fetchone()[0],
                    db.execute("SELECT COUNT(*) FROM setups").fetchone()[0])

    def test_new_user_has_no_product(self):
        token = self.signup("ann@example.com")
        self.assertEqual(self.request("GET", "/api/discover/product", token=token),
                         (404, {"error": "No product yet"}))
        self.assertEqual(self.request("GET", "/api/discover", token=token)[0], 404)

    def test_setup_is_isolated_between_users_and_feeds_own_product(self):
        ann, bob = self.signup("ann@example.com"), self.signup("bob@example.com")
        status, body = self.request("PUT", "/api/discover/product",
                                    {"product": " Planner ", "phrases": ["scheduling", "content  calendar"]},
                                    token=ann)
        self.assertEqual((status, body), (200, {"product": "Planner",
                                                "phrases": ["scheduling", "content calendar"],
                                                "sources": ["fake"]}))
        self.assertEqual(self.request("GET", "/api/discover/product", token=bob)[0], 404)
        self.assertEqual(self.request("PUT", "/api/discover/product",
                                      {"product": "Ledger", "phrases": ["invoicing"]}, token=bob)[0], 200)
        feed = self.wait_ready(ann)
        self.assertEqual(feed["productId"], "Planner")
        self.assertEqual(feed["state"], "ready")
        self.assertEqual([i["title"] for i in feed["items"]],
                         ["Planner needs scheduling", "Planner needs content calendar"])
        other = self.wait_ready(bob)
        self.assertEqual(other["productId"], "Ledger")
        self.assertEqual([i["title"] for i in other["items"]], ["Ledger needs invoicing"])
        self.assertEqual(self.request("GET", "/api/discover/product", token=bob)[1]["product"], "Ledger")
        self.assertNotIn("Ledger", self.owner.products())

    def test_edit_replaces_phrases_and_refreshes(self):
        token = self.signup("ann@example.com")
        self.request("PUT", "/api/discover/product", {"product": "Planner", "phrases": ["a"]}, token=token)
        self.wait_ready(token)
        status, _ = self.request("PUT", "/api/discover/product",
                                 {"product": "Planner", "phrases": ["b", "c"]}, token=token)
        self.assertEqual(status, 200)
        feed = self.wait_ready(token)
        self.assertEqual(feed["terms"], ["b", "c"])
        self.assertEqual(len(feed["items"]), 2)

    def test_invalid_input_is_rejected_and_nothing_stored(self):
        token = self.signup("ann@example.com")
        cases = [
            {"product": "", "phrases": ["a"]},
            {"product": "   ", "phrases": ["a"]},
            {"product": "x" * 81, "phrases": ["a"]},
            {"product": "P", "phrases": []},
            {"product": "P", "phrases": ["a"] * 11},
            {"product": "P", "phrases": ["x" * 101]},
            {"product": "P", "phrases": ["ok", "  "]},
            {"product": "P", "phrases": "a"},
            {"product": 5, "phrases": ["a"]},
            {"phrases": ["a"]},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                status, body = self.request("PUT", "/api/discover/product", payload, token=token)
                self.assertEqual(status, 400)
                self.assertTrue(body["error"])
        status, body = self.request("PUT", "/api/discover/product", raw=b"{not json", token=token)
        self.assertEqual(status, 400)
        self.assertTrue(body["error"])
        self.assertEqual(self.rows(), (0, 0))
        self.assertEqual(self.source.calls, [])

    def test_limits_are_inclusive(self):
        token = self.signup("ann@example.com")
        phrases = [f"{n}" + "x" * 99 for n in range(10)]
        status, body = self.request("PUT", "/api/discover/product",
                                    {"product": "p" * 80, "phrases": phrases}, token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(body["phrases"]), 10)

    def test_requires_session(self):
        self.assertEqual(self.request("GET", "/api/discover/product")[0], 401)
        self.assertEqual(self.request("PUT", "/api/discover/product", {"product": "P", "phrases": ["a"]})[0], 401)
        self.assertEqual(self.request("GET", "/api/discover", token="bogus")[0], 401)
        self.assertEqual(self.rows(), (0, 0))

    def test_refresh_all_covers_every_set_up_account(self):
        ann, bob = self.signup("ann@example.com"), self.signup("bob@example.com")
        self.request("PUT", "/api/discover/product", {"product": "A", "phrases": ["x"]}, token=ann)
        self.request("PUT", "/api/discover/product", {"product": "B", "phrases": ["y"]}, token=bob)
        self.wait_ready(ann)
        self.wait_ready(bob)
        self.source.calls.clear()
        refresh_all(self.owner, None, sources=[self.source])
        self.assertEqual(sorted(p for p, _ in self.source.calls), ["A", "B"])


class SetupPageTests(unittest.TestCase):
    def test_page_contains_setup_form(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for marker in ('id="setup"', 'id="setup-product"', 'id="setup-phrases"', 'id="edit-search"'):
            self.assertIn(marker, html)
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("/api/discover/product", script)
        self.assertNotIn("innerHTML", script)


if __name__ == "__main__":
    unittest.main()
