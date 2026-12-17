import io
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from discover import lemmy
from discover.feed import Store
from discover.live import Client, Unavailable

FIXTURE = (Path(__file__).parent / "fixtures" / "lemmy_search.json").read_bytes()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def client(*outcomes):
    calls, sleeps = [], []

    def fake(request, timeout):
        calls.append((request, timeout))
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return Response(outcome)
    c = Client("Lemmy", opener=fake, sleep=sleeps.append, clock=lambda: 0.0, jitter=lambda a, b: 0.5)
    return c, calls, sleeps


def fixture_fetch(term, instance="lemmy.world"):
    return lemmy.search(term, instance, client(FIXTURE)[0])


class LemmyTests(unittest.TestCase):
    def test_items_match_feed_shape_skip_removed_and_unrelated(self):
        items = lemmy.collect("demo", ["scheduling tool"], fixture_fetch)
        self.assertEqual([i["id"] for i in items], ["lemmy:lemmy.world:67725227"])
        item = items[0]
        self.assertEqual(set(item), {"id", "productId", "title", "platform", "community", "url",
                                     "posted", "intent", "matched_terms", "excerpt"})
        self.assertEqual(item["platform"], "lemmy")
        self.assertEqual(item["community"], "selfhosted")
        self.assertEqual(item["url"], "https://sh.itjust.works/post/67725227")
        self.assertEqual(item["posted"], "2026-10-03T12:03:23.414696+00:00")
        self.assertEqual(item["excerpt"], "We tried spreadsheets. [user] suggested a scheduling tool.")
        for name in ("alice", "bob", "carol"):
            self.assertNotIn(name, str(items))

    def test_dedupes_and_uses_configured_instance(self):
        c, calls, _ = client(FIXTURE)
        items = lemmy.collect("demo", ["scheduling tool", "volunteer group"],
                              lambda term: lemmy.search(term, "lemmy.ml", c), instance="lemmy.ml")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["matched_terms"], ["scheduling tool", "volunteer group"])
        self.assertTrue(calls[0][0].full_url.startswith("https://lemmy.ml/api/v3/search?q=scheduling+tool"))
        self.assertIn("type_=Posts", calls[0][0].full_url)
        self.assertEqual(len(calls), 2)
        with self.assertRaises(ValueError):
            lemmy.collect("demo", ["x"], fixture_fetch, instance="evil/host")

    def test_retries_minimum_delay_and_unavailable(self):
        c, calls, sleeps = client(http_error(502), URLError("down"), FIXTURE)
        c.get("https://x.test/")
        self.assertEqual(sleeps, [1.5, 1.0, 2.5, 1.0])
        self.assertEqual(calls[0][1], 10)
        c, calls, _ = client(http_error(404))
        with self.assertRaises(Unavailable):
            c.get("https://x.test/")
        self.assertEqual(len(calls), 1)

    def test_failure_keeps_last_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "d.sqlite3")
            store.configure("demo", ["scheduling tool"])
            store.refresh("demo", sources=[lambda p, t: lemmy.collect(p, t, fixture_fetch)])
            self.assertEqual(store.feed("demo")["state"], "ready")
            bad = lambda p, t: lemmy.collect(  # noqa: E731
                p, t, lambda term: lemmy.search(term, "lemmy.world", client(TimeoutError())[0]))
            store.refresh("demo", sources=[bad])
            feed = store.feed("demo")
            self.assertEqual(feed["state"], "stale")
            self.assertEqual([i["id"] for i in feed["items"]], ["lemmy:lemmy.world:67725227"])


def http_error(code):
    return HTTPError("https://lemmy.world/api/v3/search", code, "error", {}, None)


if __name__ == "__main__":
    unittest.main()
