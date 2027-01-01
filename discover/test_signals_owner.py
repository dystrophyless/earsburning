import http.client
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from discover import signals
from discover.__main__ import handler
from discover.feed import Store
from discover.test_product_setup import FakeSource
from discover.test_profile import confirmed
from discover.test_signals import hit
from discover.test_support import serve


BRAND = "Straße App"
ALIAS = "  STRASSE\t APP  "
RIVAL = "Buffer"


class OwnerTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.searched = []
        app = handler(Store(Path(directory) / "signals.sqlite"), None,
                      options={"sources": [FakeSource()]},
                      brand_signals=signals.Signals(self.fetch, background=False))
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        self.port = serve(self, server)

    def fetch(self, name, _since, until=None):
        if until is None:
            self.searched.append(name)
        hits = [hit(1, f"{BRAND} is great")] if name == BRAND else [hit(2, f"{RIVAL} is great")]
        return hits, len(hits)

    def request(self, method, route, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request(method, f"/api/discover/{route}", None if payload is None else json.dumps(payload),
                         headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def setup_profile(self, product, competitors):
        payload = confirmed(product=product, competitors=[{"text": name, "source": "founder"} for name in competitors])
        self.assertEqual(self.request("PUT", "profile", payload)[0], 200)

    def assert_counts(self, body):
        self.assertEqual(self.searched, [BRAND, RIVAL])
        self.assertEqual([(p["name"], p["own"], p["count"], p["share"]) for p in body["products"]],
                         [(BRAND, True, 1, 50.0), (RIVAL, False, 1, 50.0)])
        self.assertEqual(body["all_competitors"]["count"], 1)
        self.assertEqual([(p["id"], p["matched"]) for p in body["posts"]], [("hn:1", [BRAND]), ("hn:2", [RIVAL])])

    def assert_signals(self):
        status, body = self.request("GET", "signals")
        self.assertEqual((status, body["state"], body["competitors"]), (200, "ready", [RIVAL]))
        self.assert_counts(body)

    def test_manual_put_rejects_the_owner_and_preserves_the_saved_list(self):
        self.setup_profile(BRAND, [])
        status, body = self.request("PUT", "competitors", {"competitors": [RIVAL]})
        self.assertEqual((status, body), (200, {"competitors": [RIVAL]}))
        for name in (BRAND, ALIAS):
            with self.subTest(name=name):
                status, body = self.request("PUT", "competitors", {"competitors": [name, "Other Rival"]})
                self.assertEqual(status, 400)
                self.assertIn("Your product is already included", body["error"])
        self.assert_signals()

    def test_excludes_the_owner_from_profile_competitors(self):
        self.setup_profile(BRAND, [ALIAS, RIVAL])
        self.assert_signals()

    def test_excludes_the_owner_from_existing_saved_competitors(self):
        self.setup_profile("Previous Product", ["Profile Rival"])
        self.assertEqual(self.request("PUT", "competitors", {"competitors": [ALIAS, RIVAL]})[0], 200)
        # Changing the current product through this endpoint keeps the saved competitor list.
        self.assertEqual(self.request("PUT", "product", {"product": BRAND, "phrases": ["schedule"]})[0], 200)
        self.assert_signals()

    def test_collect_queries_and_counts_the_owner_once(self):
        self.assert_counts(signals.collect(BRAND, [BRAND, ALIAS, RIVAL], self.fetch))
