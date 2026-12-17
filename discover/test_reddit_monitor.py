from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from discover import reddit_monitor as monitor
from discover.feed import Store


def post(key, title, community="tools"):
    return dict(id=key, title=title, community="r/" + community, excerpt="", posted="2026-01-01",
                url="https://www.reddit.com/r/tools/comments/" + key + "/")


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.sqlite"
        self.owner = Store(self.path, "one")
        self.owner.configure("app", ["CRM"])
        Store(self.path, "two").configure("app", ["email"])
        self.db = self.enterContext(closing(sqlite3.connect(self.path)))
        monitor.setup(self.db)
        self.pages = Mock(limited=False)
        self.pages.listings.side_effect = lambda terms, names=(): iter(list(terms) + list(names))
        self.pages.thread.side_effect = lambda url: url.split("/")[-2]
        self.parser = Mock()
        self.posts = {
            "a": post("a", "Looking for a CRM"), "b": post("b", "email software"),
            "c": post("c", "CRM with email"), "d": post("d", "unrelated"),
        }
        self.index = {"CRM": "a", "email": "b", "tools": "abcd", "pinned": "d"}
        self.parser.parse_listing.side_effect = lambda html: [
            self.posts[k] for k in self.index.get(html, html)]
        self.parser.parse_thread.return_value = [{"text": "original"}]

    def run_at(self, stamp):
        return monitor.cycle(self.db, self.pages, self.parser, lambda: stamp)

    def items(self, account="one"):
        return {r["post"]["id"]: r for r in monitor.results(self.db, account, "app")}

    def test_opt_in_shared_community_and_account_matches(self):
        self.assertEqual(self.run_at(0), "idle")
        self.pages.listings.assert_not_called()
        monitor.configure(self.db, "one", "app", ["pinned"])
        monitor.configure(self.db, "two", "app", [])
        self.assertEqual(self.run_at(60), "ready")
        self.pages.listings.assert_called_with([], ["pinned", "tools"])
        self.assertEqual(self.pages.thread.call_count, 3)
        self.assertEqual(set(self.items()), {"a", "c"})
        self.assertEqual(set(self.items("two")), {"b", "c"})
        self.assertEqual(self.items()["c"]["post"]["matched_terms"], ["CRM"])
        monitor.configure(self.db, "one", "app")
        self.assertFalse(self.items())
        self.assertEqual(set(self.items("two")), {"b", "c"})

    def test_restart_edit_deletion_and_changed_terms(self):
        monitor.configure(self.db, "one", "app", [])
        self.run_at(0)
        with closing(sqlite3.connect(self.path)) as db:
            monitor.setup(db)
            monitor.cycle(db, self.pages, self.parser, lambda: 899)
        self.assertEqual(self.pages.thread.call_count, 2)
        self.index["CRM"] = "d"
        self.parser.parse_thread.return_value = [{"text": None}]
        self.run_at(900)
        self.assertEqual(self.items()["a"]["comments"], [{"text": None}])
        self.owner.configure("app", ["new phrase"])
        self.assertFalse(self.items())
        self.assertEqual(self.run_at(1800), "idle")

    def test_outage_and_cooldown(self):
        monitor.configure(self.db, "one", "app", [])
        self.run_at(0)
        previous = self.items()
        self.pages.limited = True
        self.pages.listings.side_effect = OSError()
        self.assertEqual(self.run_at(900), "limited")
        self.pages.listings.reset_mock()
        self.assertEqual(self.run_at(4499), "limited")
        self.pages.listings.assert_not_called()
        self.assertEqual(self.items(), previous)
        self.pages.limited = False
        self.assertEqual(self.run_at(4500), "unavailable")
        self.assertEqual(self.items(), previous)

    def test_empty_search_does_not_block_another_product(self):
        monitor.configure(self.db, "one", "app", [])
        monitor.configure(self.db, "two", "app", [])
        self.index["CRM"] = ""
        self.assertEqual(self.run_at(0), "partial")
        self.assertIn("b", self.items("two"))
