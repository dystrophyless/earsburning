import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from discover import __main__ as server, reddit, reddit_collect
from discover.feed import Store


class WiringTests(unittest.TestCase):
    def test_source_is_per_account_feed_source(self):
        self.assertIsInstance(server.SOURCES["reddit"], reddit_collect.FeedSource)
        self.assertTrue(server.SOURCES["reddit"].per_account)

    def test_old_path_is_gone(self):
        for name in ("search", "collect", "html_source"):
            self.assertFalse(hasattr(reddit, name))
        with self.assertRaises(ImportError):
            importlib.import_module("discover.reddit_monitor")

    def test_main_starts_scheduler_and_refresh_one_refreshes_one_account(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "d.db"
        seen = {}

        class FakeScheduler:
            def __init__(self, path, on_update=None):
                seen["path"], seen["on_update"] = path, on_update

            def run(self, stop):
                seen["ran"] = True

        class Stop(Exception):
            pass

        class FakeServer:
            def __init__(self, *a):
                raise Stop

        refreshed = []

        class FakeThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=None):
                self.target, self.args = target, args

            def start(self):
                if getattr(self.target, "__self__", None) is not None and \
                        isinstance(self.target.__self__, Store):
                    refreshed.append((self.target.__self__.account, self.args))
                else:
                    self.target(*self.args)

        argv = ["discover", "--db", str(db), "--auth", "--sources", "hn,reddit"]
        with patch.object(sys, "argv", argv), patch.object(reddit_collect, "Scheduler", FakeScheduler), \
                patch.object(server, "Thread", FakeThread), patch.object(server, "ThreadingHTTPServer", FakeServer):
            with self.assertRaises(Stop):
                server.main()
            seen["on_update"]("a1", "demo")
        self.assertEqual(seen["path"], db)
        self.assertTrue(seen["ran"])
        self.assertEqual(refreshed, [("a1", ("demo",))])


class FeedTests(unittest.TestCase):
    def test_items_and_decisions_survive_refresh(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "d.db"
        source = reddit_collect.FeedSource(db)
        store = Store(db, account="a1")
        store.configure("demo", ["scheduling tool"])
        post = dict(id="reddit:1abc23", productId="demo", title="Looking for a scheduling tool",
                    community="r/smallbusiness", posted="2026-12-17T10:00:00+00:00", excerpt="",
                    url="https://www.reddit.com/r/smallbusiness/comments/1abc23/x/")
        with patch.object(reddit_collect.ProfileStore, "get", lambda self: {"product": "demo"}), \
                patch.object(reddit_collect, "posts", lambda db, account, product: [dict(post, channels=[])]):
            store.refresh("demo", sources=[source])
            items = store.feed("demo")["items"]
            self.assertTrue(items)
            for item in items:
                self.assertEqual(item["platform"], "Reddit")
                self.assertTrue(item["url"].startswith("https://www.reddit.com/r/"))
            store.decide("demo", items[0]["id"], "watch")
            store.refresh("demo", sources=[source])
            kept = store.feed("demo")["items"]
            self.assertEqual([i["id"] for i in kept], [i["id"] for i in items])
            self.assertEqual(kept[0]["decision"], "watch")


if __name__ == "__main__":
    unittest.main()
