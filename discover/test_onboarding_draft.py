import http.client
import json
import os
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover import profile
from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.model import ModelError
from discover.pages import PageError
from discover.reply import Limiter
from discover.test_product_setup import FakeSource
from discover.test_profile import DRAFT, FakeModel, confirmed


class OnboardingDraftUnitTests(unittest.TestCase):
    def test_system_prompt_requires_audience_count_and_keeps_guardrails(self):
        self.assertIn("1 to 10", profile.SYSTEM)
        self.assertIn("audience", profile.SYSTEM)
        self.assertIn("product", profile.SYSTEM)
        self.assertIn("never invent a name", profile.SYSTEM)

    def test_parse_draft_still_raises_model_error_on_incomplete_output(self):
        for bad in (
            "not json",
            "[]",
            json.dumps({**DRAFT, "capabilities": []}),
            json.dumps({**DRAFT, "phrases": "x"}),
            json.dumps({**DRAFT, "communities": ["SaaS"]}),
        ):
            with self.assertRaises(ModelError):
                profile.parse_draft(bad, "founder")

    def test_fake_model_without_search_competitors_returns_failed_search_and_ready_draft(self):
        model = FakeModel({**DRAFT, "product": "Planner", "description": "Schedules posts."})
        result = profile.start(None, {"url": "https://planner.example"}, model, lambda url: "Planner page")
        self.assertEqual(result["draft_status"], "ready")
        self.assertIsNotNone(result["draft"])
        self.assertEqual(result["details"], {"product": "Planner", "description": "Schedules posts."})
        self.assertEqual(result["competitor_search"], {"status": "failed", "items": []})

    def test_valid_json_missing_readiness_fields_returns_needs_details_without_search(self):
        cases = [
            ("empty audience", {**DRAFT, "product": "P", "description": "D", "audience": []}),
            ("missing audience", {**{k: v for k, v in DRAFT.items() if k != "audience"},
                                  "product": "P", "description": "D"}),
            ("rejected audience (>80 chars? no, non-string)",
             {**DRAFT, "product": "P", "description": "D", "audience": [123, "   "]}),
            ("empty capabilities", {**DRAFT, "product": "P", "description": "D", "capabilities": []}),
            ("empty phrases", {**DRAFT, "product": "P", "description": "D", "phrases": []}),
            ("too few communities", {**DRAFT, "product": "P", "description": "D", "communities": ["SaaS"]}),
            ("empty product name", {**DRAFT, "product": "", "description": "D"}),
            ("empty description", {**DRAFT, "product": "P", "description": ""}),
        ]
        for label, reply in cases:
            with self.subTest(label=label):
                search_calls = []
                result = profile.start(
                    None,
                    {"url": "https://planner.example"},
                    FakeModel(reply),
                    lambda url: "Thin page",
                    search_competitors=lambda *a, **kw: search_calls.append(a) or {"status": "found", "items": []},
                )
                self.assertEqual(result["draft_status"], "needs_details")
                self.assertIsNone(result["draft"])
                self.assertNotIn("model_failed", result)
                self.assertEqual(result["competitor_search"], {"status": "not_run", "items": []})
                self.assertEqual(search_calls, [])
                self.assertIsInstance(result["details"], dict)

    def test_model_unavailable_conditions(self):
        search_calls = []

        def search(*a, **kw):
            search_calls.append(a)
            return {"status": "found", "items": []}

        res_none = profile.start(None, {"product": "P", "description": "D"}, None, None, search_competitors=search)
        self.assertEqual(res_none["draft_status"], "model_unavailable")
        self.assertIsNone(res_none["draft"])
        self.assertIsNone(res_none["details"])
        self.assertNotIn("model_failed", res_none)
        self.assertEqual(res_none["competitor_search"], {"status": "not_run", "items": []})

        for bad in (
            ModelError("boom"),
            "not json at all",
            "[]",
            json.dumps({**DRAFT, "phrases": "not a list"}),
        ):
            res = profile.start(None, {"product": "P", "description": "D"}, FakeModel(bad), None,
                                search_competitors=search)
            self.assertEqual(res["draft_status"], "model_unavailable")
            self.assertTrue(res["model_failed"])
            self.assertIsNone(res["draft"])
            self.assertIsNone(res["details"])
            self.assertEqual(res["competitor_search"], {"status": "not_run", "items": []})

        self.assertEqual(search_calls, [])


class OnboardingDraftHttpTests(unittest.TestCase):
    def start(self, model, fetch_page, search_competitors=None, draft_limiter=None):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.fetched = []

        def fetch(url):
            self.fetched.append(url)
            return fetch_page(url)

        app = handler(
            Store(self.path),
            None,
            auth=Auth(self.path),
            options={"sources": [FakeSource()]},
            source_names=["fake"],
            model=model,
            fetch_page=fetch,
            draft_limiter=draft_limiter,
            search_competitors=search_competitors,
        )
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
            conn.request(
                "POST",
                "/api/auth/signup",
                body=json.dumps({"email": email, "password": "password1"}),
                headers={"Content-Type": "application/json"},
            )
            res = conn.getresponse()
            res.read()
            return res.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        finally:
            conn.close()

    def test_url_draft_short_input_with_and_without_exclude_host_and_confirm(self):
        seen_excludes = []

        def search(product, description, exclude_hosts=()):
            seen_excludes.append(exclude_hosts)
            return {
                "status": "found",
                "items": [
                    {"name": "OwnSite", "url": "https://www.planner.example/features"},
                    {"name": "Buffer", "url": "https://buffer.com"},
                    {"name": "Hootsuite", "url": "https://hootsuite.com"},
                ],
            }

        self.start(
            FakeModel({**DRAFT, "product": "Planner", "description": "Schedules posts."}),
            lambda url: "Planner website content",
            search_competitors=search,
        )
        token = self.signup("ann@example.com")

        # 1. URL-only path fetches page and excludes own domain from URL.
        status, body = self.request("POST", "/api/discover/profile/draft", {"url": "https://WWW.Planner.example/app"},
                                    token=token)
        self.assertEqual(status, 200)
        self.assertEqual(self.fetched, ["https://WWW.Planner.example/app"])
        self.assertEqual(body["draft_status"], "ready")
        self.assertEqual(body["competitor_search"], {
            "status": "found",
            "items": [
                {"name": "Buffer", "url": "https://buffer.com"},
                {"name": "Hootsuite", "url": "https://hootsuite.com"},
            ],
        })
        self.assertEqual(seen_excludes[-1], ("planner.example",))

        # 2. Short input with exclude_host does NOT call fetch_page, still excludes own domain.
        status, body = self.request(
            "POST",
            "/api/discover/profile/draft",
            {"product": "Planner", "description": "Schedules posts.", "exclude_host": "planner.example"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(self.fetched), 1)
        self.assertEqual(body["draft_status"], "ready")
        self.assertEqual([i["name"] for i in body["competitor_search"]["items"]], ["Buffer", "Hootsuite"])
        self.assertEqual(seen_excludes[-1], ("planner.example",))

        # 3. Short input without exclude_host does NOT call fetch_page.
        status, body = self.request(
            "POST",
            "/api/discover/profile/draft",
            {"product": "Planner", "description": "Schedules posts."},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(self.fetched), 1)
        self.assertEqual(seen_excludes[-1], ())
        self.assertEqual(len(body["competitor_search"]["items"]), 3)

        # 4. Confirm with selected competitors, then re-confirm with [].
        status, put_body = self.request(
            "PUT",
            "/api/discover/profile",
            confirmed(competitors=[{"text": "Buffer", "source": "founder"}]),
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual([c["text"] for c in put_body["profile"]["competitors"]], ["Buffer"])
        status, prof = self.request("GET", "/api/discover/profile", token=token)
        self.assertEqual(status, 200)
        self.assertEqual([c["text"] for c in prof["profile"]["competitors"]], ["Buffer"])
        status, prod = self.request("GET", "/api/discover/product", token=token)
        self.assertEqual((status, prod["product"], prod["phrases"]), (200, "Planner", ["post scheduler"]))

        status, put_empty = self.request("PUT", "/api/discover/profile", confirmed(competitors=[]), token=token)
        self.assertEqual(status, 200)
        self.assertEqual(put_empty["profile"]["competitors"], [])

    def test_invalid_exclude_host_returns_400_without_consuming_rate_limit(self):
        self.start(
            FakeModel({**DRAFT, "product": "Planner", "description": "Schedules posts."}),
            lambda url: "",
            search_competitors=lambda *a, **kw: {"status": "empty", "items": []},
            draft_limiter=Limiter(limit=1),
        )
        token = self.signup("ann@example.com")

        for bad in ("", "   ", 123, None, "https://example.com", "example.com:8080", "example.com/path",
                    "example.com?q=1", "user@example.com", "bad host", "localhost", "-bad.example"):
            status, body = self.request(
                "POST",
                "/api/discover/profile/draft",
                {"product": "Planner", "description": "Schedules posts.", "exclude_host": bad},
                token=token,
            )
            self.assertEqual(status, 400, msg=f"expected 400 for exclude_host={bad!r}")
            self.assertIn("error", body)

        # Limiter still has its 1 allowed call available.
        status, body = self.request(
            "POST",
            "/api/discover/profile/draft",
            {"product": "Planner", "description": "Schedules posts.", "exclude_host": "example.com"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["draft_status"], "ready")

        # Next valid call hits 429.
        status, _ = self.request(
            "POST",
            "/api/discover/profile/draft",
            {"product": "Planner", "description": "Schedules posts."},
            token=token,
        )
        self.assertEqual(status, 429)

    def test_unreadable_page_returns_200_needs_details_without_calling_search(self):
        search_calls = []

        def broken(url):
            raise PageError("Could not fetch")

        self.start(
            FakeModel({**DRAFT, "product": "Planner", "description": "Schedules posts."}),
            broken,
            search_competitors=lambda *a, **kw: search_calls.append(a) or {"status": "found", "items": []},
        )
        token = self.signup("ann@example.com")
        status, body = self.request("POST", "/api/discover/profile/draft", {"url": "https://example.com"},
                                    token=token)
        self.assertEqual(status, 200)
        self.assertEqual(body, {
            "page": False,
            "page_failed": True,
            "model": True,
            "draft": None,
            "details": None,
            "draft_status": "needs_details",
            "competitor_search": {"status": "not_run", "items": []},
        })
        self.assertEqual(search_calls, [])


if __name__ == "__main__":
    unittest.main()
