import io
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from discover import stackexchange
from discover.feed import Store
from discover.live import Unavailable

FIXTURE = (Path(__file__).parent / "fixtures" / "stackexchange_search.json.gz").read_bytes()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def client(*outcomes, clock=lambda: 0.0):
    calls, sleeps = [], []

    def fake(request, timeout):
        calls.append((request, timeout))
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return Response(outcome)
    c = stackexchange.SEClient(opener=fake, sleep=sleeps.append, clock=clock, jitter=lambda a, b: 0.5)
    return c, calls, sleeps


def http_error(code):
    return HTTPError("https://api.stackexchange.com/2.3/search/advanced", code, "error", {}, None)


class StackExchangeTests(unittest.TestCase):
    def test_items_match_feed_shape_without_authors(self):
        c, calls, _ = client(FIXTURE)
        items = stackexchange.collect("demo", ["scheduling tool"],
                                      lambda term, site: stackexchange.search(term, site, c))
        self.assertEqual([i["id"] for i in items],
                         ["stackexchange:softwarerecs:91201", "stackexchange:softwarerecs:75836"])
        first, second = items
        self.assertEqual(set(first), {"id", "productId", "title", "platform", "community", "url",
                                      "posted", "intent", "matched_terms", "excerpt"})
        self.assertEqual(first["platform"], "stackexchange")
        self.assertEqual(first["community"], "softwarerecs")
        self.assertEqual(first["title"], 'Looking for a "scheduling tool" for shifts')
        self.assertEqual(first["posted"], "2024-09-21T11:21:52+00:00")
        self.assertTrue(first["url"].startswith("https://softwarerecs.stackexchange.com/questions/91201/"))
        self.assertEqual(second["excerpt"],
                         "We need a scheduling tool for trainers & rooms. Any recommendation? Ask [user].")
        self.assertNotIn("someone", str(items))
        url = calls[0][0].full_url
        self.assertIn("site=softwarerecs", url)
        self.assertIn("q=scheduling+tool", url)
        self.assertIn("filter=withbody", url)

    def test_dedupes_across_phrases_and_uses_configured_sites(self):
        seen = []

        def fetch(term, site):
            seen.append(site)
            return stackexchange.search(term, site, client(FIXTURE)[0])
        items = stackexchange.collect("demo", ["scheduling tool", "Scheduling Tool"], fetch, sites=("superuser",))
        self.assertEqual(seen, ["superuser", "superuser"])
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["matched_terms"], ["scheduling tool", "Scheduling Tool"])
        self.assertEqual(items[0]["community"], "superuser")

    def test_respects_backoff_and_quota(self):
        now = [0.0]
        c, calls, sleeps = client(FIXTURE, clock=lambda: now[0])
        c.get("https://x.test/")
        c.get("https://x.test/")
        self.assertEqual(sleeps, [5.0])
        self.assertEqual(c.quota, 298)
        c.quota = 0
        with self.assertRaises(Unavailable):
            c.get("https://x.test/")
        self.assertEqual(len(calls), 2)

    def test_retries_with_backoff_then_gives_up(self):
        c, calls, sleeps = client(http_error(503), URLError("down"), FIXTURE)
        self.assertEqual(len(c.get("https://x.test/")["items"]), 3)
        self.assertEqual(sleeps, [1.5, 1.0, 2.5, 1.0])
        self.assertEqual(calls[0][1], 10)
        c, calls, _ = client(http_error(429))
        with self.assertRaises(Unavailable):
            c.get("https://x.test/")
        self.assertEqual(len(calls), 4)
        c, calls, _ = client(http_error(400))
        with self.assertRaises(Unavailable):
            c.get("https://x.test/")
        self.assertEqual(len(calls), 1)

    def test_failure_keeps_last_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "d.sqlite3")
            store.configure("demo", ["scheduling tool"])
            ok = lambda p, t: stackexchange.collect(  # noqa: E731
                p, t, lambda term, site: stackexchange.search(term, site, client(FIXTURE)[0]))
            store.refresh("demo", sources=[ok])
            self.assertEqual(store.feed("demo")["state"], "ready")
            bad = lambda p, t: stackexchange.collect(  # noqa: E731
                p, t, lambda term, site: stackexchange.search(term, site, client(http_error(400))[0]))
            store.refresh("demo", sources=[bad])
            feed = store.feed("demo")
            self.assertEqual(feed["state"], "stale")
            self.assertEqual(len(feed["items"]), 2)

    def test_initial_failure_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "d.sqlite3")
            store.configure("demo", ["scheduling tool"])
            bad = lambda p, t: stackexchange.collect(p, t, lambda term, site: [{"question_id": "x"}])  # noqa: E731
            store.refresh("demo", sources=[bad])
            self.assertEqual(store.feed("demo")["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
