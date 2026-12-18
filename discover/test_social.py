"""Monid parsing, routes and the shared budget for X, Threads, LinkedIn and G2 (#239). No live calls."""
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from discover import social
from discover.__main__ import main
from discover.feed import Store
from discover.reddit_sources import Budget, SourceFailure

# Recorded output shapes of each endpoint (17 December 2026), with invented content.
SFT_X = {"query": "need a CRM", "posts": [
    {"id": "2093071931188597042", "url": "https://x.com/demo/status/2093071931188597042",
     "author": {"handle": "demo"}, "text": "We need a CRM\nfor a two-person team", "postedAt": "2026-12-17T20:23:30.000Z"},
    {"id": "17", "url": "https://x.com.example/demo/status/17", "text": "need a CRM", "postedAt": "2026-12-17T20:00:00Z"},
]}
SCRAPECREATORS_X = {"success": True, "posts": [
    {"rest_id": "55", "url": "https://x.com/demo/status/55",
     "legacy": {"full_text": "Anyone need a CRM?", "created_at": "Thu Dec 17 20:23:30 +0000 2026"}},
]}
THREADS = {"found": True, "data": {"nextCursor": None, "posts": [
    {"id": "3809006272541138501", "code": "DTcTwYeDJ5F", "createdUtc": 1797494469,
     "url": "https://www.threads.com/@demo/post/DTcTwYeDJ5F", "text": "Which CRM should I pick?"},
    {"id": "8", "createdUtc": 1797494469, "url": "https://www.threads.com/@demo/post/X", "text": None},
]}}
LINKEDIN = {"found": True, "data": {"nextCursor": "cur_1", "posts": [
    {"id": "7539238242483789825", "createdUtc": 1797494469, "authorName": "Demo",
     "url": "https://www.linkedin.com/feed/update/urn:li:activity:7539238242483789825/",
     "text": "Our CRM is a graveyard. Looking for a CRM that reminds us to follow up."},
]}}
G2 = {"found": True, "data": {"items": [
    {"id": "14379648", "createdUtc": 1796983201, "rating": 2.5, "productName": "Pipedrive",
     "title": "Good pipeline, poor reporting", "dislikes": "Reports cost extra.",
     "url": "https://www.g2.com/products/pipedrive/reviews/pipedrive-review-14379648"},
    {"id": "14379649", "createdUtc": 1796983201, "rating": 5, "productName": "Pipedrive", "title": "Love it",
     "url": "https://www.g2.com/products/pipedrive/reviews/pipedrive-review-14379649"},
]}}
NOT_FOUND = {"found": False, "data": None, "reason": "not_found"}


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def run(self, provider, endpoint, given, max_cost):
        self.calls.append((provider, endpoint, given, max_cost))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class ParseTests(unittest.TestCase):
    def test_each_endpoint_shape(self):
        x = social.parse("x", "/free/x/search", SFT_X)
        self.assertEqual([(p["id"], p["posted"]) for p in x],
                         [("x:2093071931188597042", "2026-12-17T20:23:30+00:00")])  # bad link skipped
        self.assertEqual(x[0]["text"], "We need a CRM for a two-person team")
        x = social.parse("x", "/twitter/search-posts", SCRAPECREATORS_X)
        self.assertEqual([(p["id"], p["posted"]) for p in x], [("x:55", "2026-12-17T20:23:30+00:00")])
        threads = social.parse("threads", "/threads.search", THREADS)
        self.assertEqual([p["id"] for p in threads], ["threads:3809006272541138501"])  # media-only skipped
        linkedin = social.parse("linkedin", "/linkedin.search_posts", LINKEDIN)
        self.assertEqual(linkedin[0]["url"], LINKEDIN["data"]["posts"][0]["url"])
        g2 = social.parse("g2", "/g2.reviews", G2)
        self.assertEqual([p["id"] for p in g2], ["g2:14379648"])  # only reviews rated 3 or lower
        self.assertEqual(g2[0]["text"], "Good pipeline, poor reporting Dislikes: Reports cost extra.")
        self.assertEqual(social.parse("g2", "/g2.reviews", NOT_FOUND), [])

    def test_wrong_shape_raises(self):
        with self.assertRaises(ValueError):
            social.parse("threads", "/threads.search", {"data": {"posts": "none"}})
        with self.assertRaises(ValueError):
            social.parse("x", "/free/x/search", None)

    def test_g2_slug(self):
        self.assertEqual(social.g2_slug("HubSpot CRM"), "hubspot-crm")
        self.assertEqual(social.g2_slug(" Monday.com "), "monday-com")

    def test_matches_literal_term_except_g2(self):
        posts = social.parse("x", "/free/x/search", SFT_X)
        self.assertEqual(len(social.matches("x", "need a CRM", posts)), 1)
        self.assertEqual(social.matches("x", "CRMs", posts), [])
        g2 = social.parse("g2", "/g2.reviews", G2)
        self.assertEqual(social.matches("g2", "Pipedrive", g2), g2)
        items = social.merge("g2", "demo", [("Pipedrive", g2[0])])
        self.assertEqual((items[0]["community"], items[0]["matched_terms"]), ("G2 · Pipedrive", ["Pipedrive"]))


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.budget = Budget(self.db, clock=lambda: 1797494469, limit_usd=0.004)
        self.budget.setup()

    def test_free_x_route_first_then_paid_fallback(self):
        client = FakeClient(SourceFailure("monid", "connection"), (SCRAPECREATORS_X, 1880))
        posts = social.search("x", "need a CRM", client, self.budget)
        self.assertEqual([c[:2] for c in client.calls], [("sft", "/free/x/search"),
                                                        ("scrapecreators", "/twitter/search-posts")])
        self.assertEqual(client.calls[1][2], {"queryParams": {"query": "need a CRM"}})
        self.assertEqual([p["id"] for p in posts], ["x:55"])
        self.assertEqual(self.budget.spent(), 1880)

    def test_charges_billed_amount_and_stops_at_budget(self):
        client = FakeClient((THREADS, 1200), (THREADS, 1200))
        social.search("threads", "CRM", client, self.budget)
        self.assertEqual(self.budget.spent(), 1200)
        with self.assertRaises(SourceFailure) as caught:
            social.search("threads", "CRM", client, self.budget)  # 1200 + 3500 reserve > 4000
        self.assertEqual(caught.exception.reason, "budget")
        self.assertEqual(len(client.calls), 1)

    def test_rejected_key_skips_fallback(self):
        client = FakeClient(SourceFailure("monid", "key"))
        with self.assertRaises(SourceFailure):
            social.search("x", "CRM", client, self.budget)
        self.assertEqual(len(client.calls), 1)

    def test_inputs(self):
        client = FakeClient((LINKEDIN, 1750), (G2, 2660))
        social.search("linkedin", "CRM", client)
        social.search("g2", "HubSpot CRM", client)
        self.assertEqual(client.calls[0][2]["body"]["datePosted"], "last-week")
        self.assertEqual(client.calls[1][2]["body"],
                         {"product": "hubspot-crm", "limit": 50, "sortBy": "recent", "max_cost_usd": 0.005})


class MonidSearchTests(unittest.TestCase):
    def test_shares_reddit_spend_table(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite"
        search = social.MonidSearch(path, FakeClient((THREADS, 1200)))
        search("threads", "CRM")
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT SUM(micro) FROM collected_spend").fetchone()[0], 1200)


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite"

    def test_once_mixed_feed(self):
        client = FakeClient((THREADS, 1200), (THREADS, 1200), (SFT_X, 0), (SFT_X, 0))
        with patch.dict(os.environ, MONID_API_KEY="fake-monid"), \
             patch("discover.social.MonidClient", return_value=client), \
             patch("sys.argv", ["discover", "demo", "CRM", "need a CRM", "--once", "--db", str(self.db),
                                "--sources", "threads,x"]), redirect_stdout(StringIO()) as output:
            main()
        items = json.loads(output.getvalue())["items"]
        self.assertEqual({p["id"] for p in items}, {"threads:3809006272541138501", "x:2093071931188597042"})
        self.assertNotIn(b"fake-monid", self.db.read_bytes())

    def test_missing_key_is_reported_in_one_shot_mode(self):
        Store(self.db).configure("demo", ["CRM"])
        env = {k: v for k, v in os.environ.items() if k not in ("MONID_API_KEY", "MONID_SECRET_ID")}
        with patch.dict(os.environ, env, clear=True), patch("discover.social.MonidClient") as client, \
             patch("sys.argv", ["discover", "demo", "--db", str(self.db), "--sources", "linkedin", "--once"]), \
             redirect_stderr(StringIO()) as log, redirect_stdout(StringIO()), \
             patch.object(client.return_value, "run", side_effect=SourceFailure("monid", "key", billed=0)):
            main()
        self.assertIn('"source_secret_missing"', log.getvalue())
        self.assertIn('"monid_key_rejected"', log.getvalue())
        self.assertEqual(Store(self.db).feed("demo")["terms"], ["CRM"])


if __name__ == "__main__":
    unittest.main()
