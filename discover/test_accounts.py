import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing

from discover.feed import Store

OWNER, SECOND = "fixture-owner", "fixture-second"


def hit(key, title="Looking for a CRM tool"):
    return dict(objectID=key, title=title, story_text="", created_at_i=1700000000)


class AccountStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")

    def rows(self, sql):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(sql).fetchall()

    def owner(self):
        store = Store(self.path, account=OWNER)
        store.configure("p", ["CRM"])
        store.refresh("p", lambda term: [hit("123")])
        store.decide("p", "hn:123", "watch")
        return store

    def test_default_account_is_owner(self):
        self.assertEqual(Store(self.path).account, "owner")
        Store(self.path).configure("p", ["CRM"])
        self.assertEqual(self.rows("SELECT account, product FROM feeds"), [("owner", "p")])

    def test_second_account_cannot_read_or_write_owner_data(self):
        owner = self.owner()
        before = owner.history("p", "hn:123")
        second = Store(self.path, account=SECOND)
        with self.assertRaises(KeyError):
            second.feed("p")
        with self.assertRaises(KeyError):
            second.decide("p", "hn:123", "ready")
        with self.assertRaises(KeyError):
            second.refresh("p", lambda term: [hit("999")])
        self.assertEqual(second.history("p", "hn:123"), [])
        self.assertEqual(second.products(), [])
        self.assertEqual(owner.history("p", "hn:123"), before)
        self.assertEqual(owner.products(), ["p"])
        self.assertEqual(owner.feed("p")["items"][0]["decision"], "watch")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM decisions"), [(1,)])

    def test_same_product_name_is_independent_per_account(self):
        owner = self.owner()
        second = Store(self.path, account=SECOND)
        second.configure("p", ["calendar"])
        second.refresh("p", lambda term: [hit("456", "Looking for a calendar app")])
        second.decide("p", "hn:456", "ready")
        second.decide("p", "hn:456", "pass")
        got = owner.feed("p")
        self.assertEqual(got["terms"], ["CRM"])
        self.assertEqual([i["id"] for i in got["items"]], ["hn:123"])
        self.assertEqual(got["items"][0]["decision"], "watch")
        self.assertEqual([h["decision"] for h in owner.history("p", "hn:123")], ["watch"])
        owner.configure("p", ["CRM", "ERP"])
        owner.refresh("p", lambda term: [hit("123")])
        owner.decide("p", "hn:123", "ready")
        other = second.feed("p")
        self.assertEqual(other["terms"], ["calendar"])
        self.assertEqual([i["id"] for i in other["items"]], ["hn:456"])
        self.assertEqual(other["items"][0]["decision"], "pass")
        self.assertEqual([h["decision"] for h in second.history("p", "hn:456")], ["ready", "pass"])
        self.assertEqual(second.history("p", "hn:123"), [])
        with self.assertRaises(KeyError):
            second.decide("p", "hn:123", "watch")

    def test_invalid_account_rejected_before_any_write(self):
        for bad in ("", "Bad Name", "-x", "a" * 65, "UPPER", "a.b", None, 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Store(self.path, account=bad)
        self.assertFalse(os.path.exists(self.path))
        Store(self.path, account="a" * 64)
        Store(self.path, account="0_a-b")

    def test_legacy_database_migrates_to_owner_once(self):
        items = [dict(id="hn:123", productId="p", title="Looking for a CRM tool")]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE feeds (
                product TEXT PRIMARY KEY, terms TEXT NOT NULL, state TEXT DEFAULT 'pending',
                checked TEXT, success TEXT, items TEXT DEFAULT '[]')""")
            db.execute("""CREATE TABLE decisions (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL, item TEXT NOT NULL,
                decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready')),
                saved TEXT NOT NULL)""")
            db.execute("CREATE INDEX decisions_item ON decisions(product, item, seq)")
            db.execute("INSERT INTO feeds VALUES ('p', ?, 'ready', 't1', 't1', ?)",
                       (json.dumps(["CRM"]), json.dumps(items)))
            db.executemany("INSERT INTO decisions(product, item, decision, saved) VALUES (?, ?, ?, ?)",
                           [("p", "hn:123", "watch", "t2"), ("p", "hn:123", "ready", "t3")])
        Store(self.path)
        store = Store(self.path)
        got = store.feed("p")
        self.assertEqual((got["terms"], got["state"], got["last_success"]), (["CRM"], "ready", "t1"))
        self.assertEqual(got["items"][0]["id"], "hn:123")
        self.assertEqual((got["items"][0]["decision"], got["items"][0]["decided"]), ("ready", "t3"))
        self.assertEqual(store.history("p", "hn:123"),
                         [dict(decision="watch", saved="t2", reason=None),
                          dict(decision="ready", saved="t3", reason=None)])
        self.assertEqual(self.rows("SELECT account, product FROM feeds"), [("owner", "p")])
        self.assertEqual(self.rows("SELECT account, COUNT(*) FROM decisions GROUP BY account"), [("owner", 2)])
        with self.assertRaises(KeyError):
            Store(self.path, account=SECOND).feed("p")

    def test_legacy_database_with_empty_decisions(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE feeds (product TEXT PRIMARY KEY, terms TEXT NOT NULL,
                state TEXT DEFAULT 'pending', checked TEXT, success TEXT, items TEXT DEFAULT '[]')""")
            db.execute("""CREATE TABLE decisions (seq INTEGER PRIMARY KEY AUTOINCREMENT,
                product TEXT NOT NULL, item TEXT NOT NULL, decision TEXT NOT NULL, saved TEXT NOT NULL)""")
            db.execute("INSERT INTO feeds(product, terms) VALUES ('p', ?)", (json.dumps(["CRM"]),))
        store = Store(self.path)
        store.refresh("p", lambda term: [hit("123")])
        store.decide("p", "hn:123", "pass")
        self.assertEqual(self.rows("SELECT account, decision FROM decisions"), [("owner", "pass")])


if __name__ == "__main__":
    unittest.main()
