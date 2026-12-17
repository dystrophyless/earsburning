import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from discover import reddit
from discover.feed import Store

FIXTURE = (Path(__file__).parent / "fixtures" / "reddit_search.json").read_bytes()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def opener(*outcomes):
    calls = []

    def fake(request, timeout):
        calls.append((request, timeout))
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return Response(outcome)
    return fake, calls


def http_error(code):
    return HTTPError("https://www.reddit.com/search.json", code, "error", {}, None)


def client(*outcomes, **kwargs):
    fake, calls = opener(*outcomes)
    sleeps = []
    c = reddit.Client(opener=fake, sleep=sleeps.append, clock=lambda: 0.0,
                      jitter=lambda a, b: 0.5, **kwargs)
    return c, calls, sleeps


def fixture_fetch(term):
    return reddit.search(term, client(FIXTURE)[0])


class RedditTests(unittest.TestCase):
    def test_items_match_feed_shape_and_skip_removed(self):
        items = reddit.collect("demo", ["scheduling tool", "Calendly"], fixture_fetch)
        self.assertEqual([i["id"] for i in items], ["reddit:1abc23", "reddit:1abc26"])
        first = items[0]
        self.assertEqual(set(first) - {"excerpt"}, {"id", "productId", "title", "platform", "community",
                                                    "url", "posted", "intent", "matched_terms"})
        self.assertEqual(first["platform"], "reddit")
        self.assertEqual(first["community"], "r/smallbusiness")
        self.assertEqual(first["url"], "https://www.reddit.com/r/smallbusiness/comments/1abc23/"
                                       "looking_for_a_scheduling_tool/")
        self.assertEqual(first["posted"], "2025-12-16T15:46:40+00:00")
        self.assertEqual(first["intent"], "request")
        self.assertEqual(first["matched_terms"], ["scheduling tool", "Calendly"])
        dumped = json.dumps(items)
        for author in ("clinic_owner", "founder42", "someone"):
            self.assertNotIn(author, dumped)
        self.assertIn("[user]", first["excerpt"])

    def test_request_has_user_agent_timeout_and_no_credentials(self):
        c, calls, _ = client(FIXTURE, timeout=7)
        reddit.search("scheduling tool", c)
        request, timeout = calls[0]
        self.assertEqual(timeout, 7)
        self.assertIn("earsburning", request.get_header("User-agent"))
        self.assertIsNone(request.get_header("Authorization"))
        self.assertTrue(request.full_url.startswith("https://www.reddit.com/search.json?q=scheduling+tool"))

    def test_retries_with_backoff_then_succeeds(self):
        c, calls, sleeps = client(http_error(429), http_error(503), FIXTURE, backoff=1.0, min_delay=0)
        self.assertEqual(len(reddit.search("x", c)), 5)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [1.5, 2.5])

    def test_minimum_delay_between_requests(self):
        c, _, sleeps = client(FIXTURE, min_delay=2.0)
        reddit.search("a", c)
        reddit.search("b", c)
        self.assertEqual(sleeps, [2.0])

    def test_exhausted_retries_and_client_errors_raise(self):
        c, calls, _ = client(http_error(429), retries=2, min_delay=0)
        with self.assertRaises(reddit.Unavailable):
            reddit.search("x", c)
        self.assertEqual(len(calls), 3)
        c, calls, _ = client(http_error(403), min_delay=0)
        with self.assertRaises(reddit.Unavailable):
            reddit.search("x", c)
        self.assertEqual(len(calls), 1)
        c, _, _ = client(URLError("down"), retries=1, min_delay=0)
        with self.assertRaises(reddit.Unavailable):
            reddit.search("x", c)


class CombinedFeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "test.db")
        self.store.configure("demo", ["scheduling tool"])

    def hn(self, term):
        return [dict(objectID="123", title="Ask HN: Looking for a scheduling tool?",
                     story_text="", created_at_i=1765950000)]

    def test_combines_sources_and_keeps_snapshot_on_rate_limit(self):
        from discover.feed import collect
        hn = lambda p, t: collect(p, t, self.hn)  # noqa: E731
        ok = lambda p, t: reddit.collect(p, t, fixture_fetch)  # noqa: E731
        self.store.refresh("demo", sources=[hn, ok])
        feed = self.store.feed("demo")
        self.assertEqual(feed["state"], "ready")
        self.assertEqual([i["id"] for i in feed["items"]], ["hn:123", "reddit:1abc23", "reddit:1abc26"])

        def limited(term):
            return reddit.search(term, client(http_error(429), retries=1, min_delay=0)[0])
        self.store.refresh("demo", sources=[hn, lambda p, t: reddit.collect(p, t, limited)])
        stale = self.store.feed("demo")
        self.assertEqual(stale["state"], "stale")
        self.assertEqual(stale["items"], feed["items"])
        self.assertEqual(stale["last_success"], feed["last_success"])

    def test_initial_failure_is_unavailable(self):
        def down(term):
            return reddit.search(term, client(http_error(500), retries=0)[0])
        self.store.refresh("demo", sources=[lambda p, t: reddit.collect(p, t, down)])
        self.assertEqual(self.store.feed("demo")["state"], "unavailable")

    def test_cli_rejects_unknown_source(self):
        import sys
        from unittest.mock import patch
        from discover.__main__ import main
        with patch.object(sys, "argv", ["discover", "demo", "--sources", "hn,twitter"]), \
                patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            main()


if __name__ == "__main__":
    unittest.main()
