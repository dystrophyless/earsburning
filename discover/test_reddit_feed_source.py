"""FeedSource must fail loudly, not hide a database error as an empty result (#187)."""
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from discover import feed, reddit, reddit_collect as rc
from discover.test_reddit_chain import profile_data
from discover.profile import ProfileStore


class FeedSourceErrorTests(unittest.TestCase):
    def test_a_database_error_keeps_the_previous_snapshot(self):
        path = str(Path(self.enterContext(tempfile.TemporaryDirectory())) / "d.sqlite")
        store = feed.Store(path, account="ann")
        store.setup("Planner", ["scheduling tool"])
        ProfileStore(path, "ann").confirm(profile_data())
        hn = lambda product, terms: [{"id": "hn:1", "posted": "2026-01-01T00:00:00Z", "title": "x"}]  # noqa: E731
        store.refresh("Planner", sources=[hn, rc.FeedSource(path)])
        self.assertEqual(store.feed("Planner")["state"], "ready")
        source = rc.FeedSource(path)
        with mock.patch("discover.reddit_collect.database.connect", side_effect=sqlite3.OperationalError("down")):
            with self.assertRaises(reddit.Unavailable):
                source("Planner", [], account="ann")
            store.refresh("Planner", sources=[hn, source])
        snapshot = store.feed("Planner")
        self.assertEqual(snapshot["state"], "stale")
        self.assertEqual([i["id"] for i in snapshot["items"]], ["hn:1"])


if __name__ == "__main__":
    unittest.main()
