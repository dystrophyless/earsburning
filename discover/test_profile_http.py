import http.client
import json
import os
import tempfile
import time
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.pages import PageError
from discover.test_profile import DRAFT, FakeModel, confirmed
from discover.test_product_setup import FakeSource


class ProfileHttpTests(unittest.TestCase):
    def start(self, model, fetch_page, **extra):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.fetched = []

        def fetch(url):
            self.fetched.append(url)
            return fetch_page(url)

        app = handler(Store(self.path), None, auth=Auth(self.path), options={"sources": [FakeSource()]},
                      source_names=["fake"], model=model, fetch_page=fetch, **extra)
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method, path, payload=None, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=None if payload is None else json.dumps(payload), headers=headers)
            res = conn.getresponse()
            data = res.read()
            return res.status, json.loads(data) if data else None
        finally:
            conn.close()

    def signup(self, email):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request("POST", "/api/auth/signup", body=json.dumps({"email": email, "password": "password1"}),
                         headers={"Content-Type": "application/json"})
            res = conn.getresponse()
            res.read()
            return res.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        finally:
            conn.close()

    def test_draft_confirm_reload_and_edit(self):
        self.start(FakeModel(DRAFT), lambda url: "Planner schedules posts")
        token = self.signup("ann@example.com")
        status, body = self.request("GET", "/api/discover/profile", token=token)
        self.assertEqual((status, body["profile"], body["model"]), (200, None, True))
        status, body = self.request("POST", "/api/discover/profile/draft",
                                    {"product": "Planner", "url": "https://example.com", "description": "d"},
                                    token=token)
        self.assertEqual(status, 200)
        self.assertEqual(self.fetched, ["https://example.com"])
        self.assertEqual(len(body["draft"]["communities"]), 5)
        # A draft alone changes nothing.
        self.assertIsNone(self.request("GET", "/api/discover/profile", token=token)[1]["profile"])
        self.assertEqual(self.request("GET", "/api/discover/product", token=token)[0], 404)

        status, body = self.request("PUT", "/api/discover/profile", confirmed(confirmed=False), token=token)
        self.assertEqual(status, 400)
        self.assertEqual(self.request("GET", "/api/discover/product", token=token)[0], 404)

        status, body = self.request("PUT", "/api/discover/profile", confirmed(), token=token)
        self.assertEqual(status, 200)
        self.assertEqual(body["profile"]["product"], "Planner")
        status, product = self.request("GET", "/api/discover/product", token=token)
        self.assertEqual((status, product["phrases"]), (200, ["post scheduler"]))

        edited = confirmed(product="Planner Pro", phrases=[{"text": "calendar tool", "source": "founder"}])
        self.assertEqual(self.request("PUT", "/api/discover/profile", edited, token=token)[0], 200)
        profile = self.request("GET", "/api/discover/profile", token=token)[1]["profile"]
        self.assertEqual((profile["product"], [p["text"] for p in profile["phrases"]]),
                         ("Planner Pro", ["calendar tool"]))
        for _ in range(100):
            if self.request("GET", "/api/discover", token=token)[1]["state"] != "pending":
                break
            time.sleep(0.02)

    def test_url_only_draft_prefills_name_description_and_competitors(self):
        self.start(FakeModel({**DRAFT, "product": "Planner", "description": "Schedules posts for solo founders."}),
                   lambda url: "Planner schedules posts")
        token = self.signup("ann@example.com")
        status, body = self.request("POST", "/api/discover/profile/draft", {"url": "https://example.com"},
                                    token=token)
        self.assertEqual(status, 200)
        self.assertEqual(body["details"], {"product": "Planner", "description": "Schedules posts for solo founders."})
        self.assertEqual(body["draft"]["competitors"], [{"text": "Buffer", "source": "product page"}])
        # Saving still needs a name.
        self.assertEqual(self.request("PUT", "/api/discover/profile", confirmed(product=""), token=token)[0], 400)

    def test_profile_drafts_are_limited_per_account(self):
        from discover.reply import Limiter
        self.start(FakeModel(DRAFT), lambda url: "", draft_limiter=Limiter(limit=2))
        ann, bob = self.signup("ann@example.com"), self.signup("bob@example.com")
        for _ in range(2):
            self.assertEqual(self.request("POST", "/api/discover/profile/draft", {"description": "d"}, token=ann)[0],
                             200)
        status, body = self.request("POST", "/api/discover/profile/draft", {"description": "d"}, token=ann)
        self.assertEqual((status, body["error"]), (429, "You've used 10 AI profile drafts this hour. Try again later."))
        self.assertEqual(self.request("POST", "/api/discover/profile/draft", {"description": "d"}, token=bob)[0], 200)
        # Invalid input does not use up the limit.
        self.assertEqual(self.request("POST", "/api/discover/profile/draft", {}, token=bob)[0], 400)

    def test_second_account_cannot_read_or_change_the_profile(self):
        self.start(FakeModel(DRAFT), lambda url: "")
        ann, bob = self.signup("ann@example.com"), self.signup("bob@example.com")
        self.request("PUT", "/api/discover/profile", confirmed(product="Ann Product"), token=ann)
        self.assertIsNone(self.request("GET", "/api/discover/profile", token=bob)[1]["profile"])
        self.request("PUT", "/api/discover/profile", confirmed(product="Bob Product"), token=bob)
        self.assertEqual(self.request("GET", "/api/discover/profile", token=ann)[1]["profile"]["product"],
                         "Ann Product")
        self.assertEqual(self.request("GET", "/api/discover/profile")[0], 401)
        self.assertEqual(self.request("PUT", "/api/discover/profile", confirmed())[0], 401)
        self.assertEqual(self.request("POST", "/api/discover/profile/draft",
                                      {"product": "P", "description": "d"})[0], 401)

    def test_without_model_the_founder_fills_the_profile_by_hand(self):
        self.start(None, lambda url: "")
        token = self.signup("ann@example.com")
        self.assertFalse(self.request("GET", "/api/discover/profile", token=token)[1]["model"])
        status, body = self.request("POST", "/api/discover/profile/draft",
                                    {"product": "Planner", "description": "d"}, token=token)
        self.assertEqual((status, body["model"], body["draft"], body["details"]), (200, False, None, None))
        self.assertEqual(self.request("PUT", "/api/discover/profile", confirmed(), token=token)[0], 200)

    def test_failed_fetch_falls_back_to_description_and_model_failure_is_reported(self):
        def broken(url):
            raise PageError("Could not fetch the page")

        self.start(FakeModel(DRAFT), broken)
        token = self.signup("ann@example.com")
        status, body = self.request("POST", "/api/discover/profile/draft",
                                    {"product": "P", "url": "https://example.com", "description": "d"}, token=token)
        self.assertEqual((status, body["page_failed"], body["draft"] is not None), (200, True, True))
        status, body = self.request("POST", "/api/discover/profile/draft",
                                    {"product": "P", "url": "https://example.com"}, token=token)
        self.assertEqual(status, 200)
        self.assertEqual((body["page"], body["page_failed"], body["draft"], body["details"], body["draft_status"],
                          body["competitor_search"]),
                         (False, True, None, None, "needs_details", {"status": "not_run", "items": []}))

    def test_garbled_model_reply_leaves_manual_path(self):
        self.start(FakeModel("sorry, no"), lambda url: "")
        token = self.signup("ann@example.com")
        status, body = self.request("POST", "/api/discover/profile/draft",
                                    {"product": "P", "description": "d"}, token=token)
        self.assertEqual((status, body["draft"], body["model_failed"]), (200, None, True))

    def test_invalid_requests_are_rejected(self):
        self.start(FakeModel(DRAFT), lambda url: "")
        token = self.signup("ann@example.com")
        self.assertEqual(self.request("POST", "/api/discover/profile/draft", {}, token=token)[0], 400)
        self.assertEqual(self.request("POST", "/api/discover/profile/draft", {"product": 5, "description": "d"},
                                      token=token)[0], 400)
        self.assertEqual(self.request("POST", "/api/discover/profile/draft",
                                      {"product": "P", "url": "file:///etc/passwd"}, token=token)[0], 400)
        self.assertEqual(self.request("PUT", "/api/discover/profile", {"confirmed": True}, token=token)[0], 400)


class ProfilePageTests(unittest.TestCase):
    def test_setup_page_has_profile_fields_and_calls_profile_api(self):
        from pathlib import Path
        web = Path(__file__).resolve().parent / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        script = (web / "app.js").read_text(encoding="utf-8")
        for field in ("url", "description", "capabilities", "limits", "plans", "audience", "competitors",
                      "phrases", "communities", "confirm", "draft"):
            self.assertIn(f'id="setup-{field}"', html)
        for path in ("/api/discover/profile", "/api/discover/profile/draft"):
            self.assertIn(path, script)


if __name__ == "__main__":
    unittest.main()
