import os
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
