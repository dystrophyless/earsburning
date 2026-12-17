import os
import sqlite3
import tempfile
import unittest
from contextlib import closing

from discover.feed import Store


def hit(key, title="Looking for a CRM tool"):
    return dict(objectID=key, title=title, story_text="", created_at_i=1700000000)


class DecisionStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.store = Store(self.path)
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])

    def test_save_and_persist(self):
        item = self.store.decide("p", "hn:123", "watch")
        self.assertEqual(item["decision"], "watch")
        self.store.refresh("p", lambda term: [hit("123")])
        for store in (self.store, Store(self.path)):
            got = store.feed("p")["items"][0]
            self.assertEqual((got["decision"], got["decided"]), ("watch", item["decided"]))

    def test_history_order_and_duplicate(self):
        for value in ("pass", "watch", "pass", "pass"):
            item = self.store.decide("p", "hn:123", value)
        history = self.store.history("p", "hn:123")
        self.assertEqual([h["decision"] for h in history], ["pass", "watch", "pass"])
        self.assertEqual(item["decided"], history[2]["saved"])
        self.assertEqual(self.store.feed("p")["items"][0]["decided"], history[2]["saved"])

    def test_rejections_change_nothing(self):
        self.store.decide("p", "hn:123", "pass")
        before = (self.store.feed("p"), self.store.history("p", "hn:123"))
        with self.assertRaises(ValueError):
            self.store.decide("p", "hn:123", "maybe")
        with self.assertRaises(ValueError):
            self.store.decide("p", "hn:123", None)
        with self.assertRaises(KeyError):
            self.store.decide("nope", "hn:123", "pass")
        with self.assertRaises(KeyError):
            self.store.decide("p", "hn:999", "pass")
        self.assertEqual(before, (self.store.feed("p"), self.store.history("p", "hn:123")))
        self.assertEqual(self.store.history("p", "hn:999"), [])

    def test_dropped_item_and_return(self):
        self.store.refresh("p", lambda term: [hit("124")])
        self.assertEqual([i["id"] for i in self.store.feed("p")["items"]], ["hn:124"])
        self.assertIsNone(self.store.feed("p")["items"][0]["decision"])
        self.assertIsNone(self.store.feed("p")["items"][0]["decided"])
        self.store.refresh("p", lambda term: [hit("125")])
        with self.assertRaises(KeyError):
            self.store.decide("p", "hn:123", "ready")
        self.store.refresh("p", lambda term: [hit("123")])
        self.store.refresh("p", lambda term: [hit("123")])
        self.assertIsNone(self.store.feed("p")["items"][0]["decision"])


class ReturnTests(unittest.TestCase):
    def test_earlier_decision_returns(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(os.path.join(d, "d.sqlite"))
            store.configure("p", ["CRM"])
            store.refresh("p", lambda term: [hit("123")])
            store.decide("p", "hn:123", "ready")
            store.refresh("p", lambda term: [hit("124")])
            store.refresh("p", lambda term: [hit("123")])
            self.assertEqual(store.feed("p")["items"][0]["decision"], "ready")


class RepliedTests(unittest.TestCase):
    def test_replied_is_a_decision_and_unknown_values_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(os.path.join(d, "d.sqlite"))
            store.configure("p", ["CRM"])
            store.refresh("p", lambda term: [hit("123")])
            self.assertEqual(store.decide("p", "hn:123", "replied")["decision"], "replied")
            self.assertEqual(Store(os.path.join(d, "d.sqlite")).feed("p")["items"][0]["decision"], "replied")
            with self.assertRaises(ValueError):
                store.decide("p", "hn:123", "posted")

    def test_older_database_keeps_its_history_and_accepts_replied(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "d.sqlite")
            store = Store(path)
            store.configure("p", ["CRM"])
            store.refresh("p", lambda term: [hit("123")])
            store.decide("p", "hn:123", "watch")
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("DROP TABLE decisions")
                db.execute("""CREATE TABLE decisions (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL DEFAULT 'owner',
                    product TEXT NOT NULL, item TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready')),
                    saved TEXT NOT NULL)""")
                db.execute("""INSERT INTO decisions(seq, account, product, item, decision, saved)
                    VALUES (7, 'owner', 'p', 'hn:123', 'ready', '2026-12-01T00:00:00+00:00')""")
            store = Store(path)
            self.assertEqual(store.history("p", "hn:123"),
                             [dict(decision="ready", saved="2026-12-01T00:00:00+00:00", reason=None)])
            store.decide("p", "hn:123", "replied")
            self.assertEqual([h["decision"] for h in Store(path).history("p", "hn:123")], ["ready", "replied"])

    def test_widening_keeps_columns_added_later(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "d.sqlite")
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("""CREATE TABLE decisions (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL DEFAULT 'owner',
                    product TEXT NOT NULL, item TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready')),
                    saved TEXT NOT NULL)""")
                db.execute("ALTER TABLE decisions ADD COLUMN reason TEXT")
                db.execute("""INSERT INTO decisions(account, product, item, decision, saved, reason)
                    VALUES ('owner', 'p', 'hn:1', 'pass', '2026-12-01T00:00:00+00:00', 'no_fit')""")
            Store(path)
            Store(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT item, decision, reason FROM decisions").fetchall(),
                                 [("hn:1", "pass", "no_fit")])
                db.execute("""INSERT INTO decisions(account, product, item, decision, saved)
                    VALUES ('owner', 'p', 'hn:1', 'replied', '2026-12-02T00:00:00+00:00')""")


if __name__ == "__main__":
    unittest.main()
