import http.client
from contextlib import closing
import json
import os
import sqlite3
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.feed import PASS_REASONS, Store


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class PassReasonStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.store = Store(self.path)
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])

    def test_each_reason_saved_and_survives_reload(self):
        for reason in PASS_REASONS:
            item = self.store.decide("p", "hn:123", "pass", reason)
            self.assertEqual(item["reason"], reason)
            self.assertEqual(Store(self.path).feed("p")["items"][0]["reason"], reason)

    def test_pass_without_reason_and_later_reason(self):
        self.assertIsNone(self.store.decide("p", "hn:123", "pass")["reason"])
        self.store.decide("p", "hn:123", "pass", "too_late")
        self.store.decide("p", "hn:123", "pass", "too_late")
        history = self.store.history("p", "hn:123")
        self.assertEqual([h["reason"] for h in history], [None, "too_late"])

    def test_changing_decision_clears_reason(self):
        self.store.decide("p", "hn:123", "pass", "advertising")
        self.store.decide("p", "hn:123", "watch")
        got = self.store.feed("p")["items"][0]
        self.assertEqual((got["decision"], got["reason"]), ("watch", None))

    def test_invalid_reason_changes_nothing(self):
        self.store.decide("p", "hn:123", "pass", "no_fit")
        before = self.store.history("p", "hn:123")
        for decision, reason in (("pass", "spam"), ("pass", 5), ("watch", "no_fit"), ("ready", "other")):
            with self.assertRaises(ValueError):
                self.store.decide("p", "hn:123", decision, reason)
        self.assertEqual(before, self.store.history("p", "hn:123"))

    def test_other_account_cannot_see_reason(self):
        self.store.decide("p", "hn:123", "pass", "advertising")
        other = Store(self.path, account="other")
        other.configure("p", ["CRM"])
        other.refresh("p", lambda term: [hit("123")])
        got = other.feed("p")["items"][0]
        self.assertEqual((got["decision"], got["reason"]), (None, None))
        self.assertEqual(other.history("p", "hn:123"), [])

    def test_existing_database_without_reason_column(self):
        path = os.path.join(self.dir.name, "old.sqlite")
        Store(path).configure("p", ["CRM"])
        with closing(sqlite3.connect(path)) as db:
            db.execute("ALTER TABLE decisions DROP COLUMN reason")
            db.execute("INSERT INTO decisions(account, product, item, decision, saved) "
                       "VALUES ('owner','p','hn:123','pass','2026-01-01T00:00:00Z')")
            db.commit()
        store = Store(path)
        store.refresh("p", lambda term: [hit("123")])
        got = store.feed("p")["items"][0]
        self.assertEqual((got["decision"], got["reason"]), ("pass", None))
        self.assertEqual(store.decide("p", "hn:123", "pass", "other")["reason"], "other")


class PassReasonHttpTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(os.path.join(self.dir.name, "d.sqlite"))
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "p"))
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        try:
            body = None if payload is None else json.dumps(payload).encode()
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def test_reason_saved_and_returned_by_feed(self):
        status, body = self.call("POST", "/api/discover/decisions",
                                 {"item": "hn:123", "decision": "pass", "reason": "too_late"})
        self.assertEqual((status, json.loads(body)["reason"]), (200, "too_late"))
        got = json.loads(self.call("GET", "/api/discover")[1])["items"][0]
        self.assertEqual((got["decision"], got["reason"]), ("pass", "too_late"))

    def test_decision_without_reason_still_works(self):
        status, body = self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"})
        self.assertEqual((status, json.loads(body)["reason"]), (200, None))

    def test_bad_reasons_return_400_and_store_nothing(self):
        for payload in ({"decision": "pass", "reason": "spam"}, {"decision": "pass", "reason": 3},
                        {"decision": "pass", "reason": ["other"]}, {"decision": "watch", "reason": "other"}):
            payload["item"] = "hn:123"
            self.assertEqual(self.call("POST", "/api/discover/decisions", payload)[0], 400)
        self.assertEqual(self.store.history("p", "hn:123"), [])


if __name__ == "__main__":
    unittest.main()
