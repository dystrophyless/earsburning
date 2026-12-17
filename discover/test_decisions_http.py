import http.client
import json
import os
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.feed import Store


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class DecisionHttpTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(os.path.join(self.dir.name, "d.sqlite"))
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "p"))
        self.port = self.server.server_port
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def post(self, payload, path="/api/discover/decisions", headers=None):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        return self.request("POST", path, body, h)

    def history(self):
        return self.store.history("p", "hn:123")

    def test_valid_decision_then_get(self):
        status, body = self.post({"item": "hn:123", "decision": "watch"})
        self.assertEqual(status, 200)
        item = json.loads(body)
        self.assertEqual(item["decision"], "watch")
        status, body = self.request("GET", "/api/discover")
        self.assertEqual(status, 200)
        got = json.loads(body)["items"][0]
        self.assertEqual((got["decision"], got["decided"]), ("watch", item["decided"]))
        self.assertEqual(len(self.history()), 1)

    def test_bad_requests_return_400(self):
        cases = [
            self.post({"item": "hn:123", "decision": "maybe"}),
            self.post(b"{not json"),
            self.post([1, 2]),
            self.post({"item": "hn:123"}),
            self.post({"decision": "pass"}),
            self.post({"item": 5, "decision": "pass"}),
            self.post({"item": "hn:123", "decision": None}),
            self.post({"item": "hn:123", "decision": "pass"}, headers={"Content-Type": "text/plain"}),
            self.request("POST", "/api/discover/decisions", b'{"item":"hn:123","decision":"pass"}'),
            self.post({"item": "hn:123", "decision": "pass", "pad": "x" * 5000}),
            self.post({"item": "hn:123", "decision": "pass"}, headers={"Content-Length": "abc"}),
        ]
        for status, _ in cases:
            self.assertEqual(status, 400)
        self.assertEqual(self.history(), [])

    def test_missing_content_length_returns_400(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.putrequest("POST", "/api/discover/decisions")
            conn.putheader("Content-Type", "application/json")
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 400)
        finally:
            conn.close()
        self.assertEqual(self.history(), [])

    def test_unknown_item_host_and_path(self):
        self.assertEqual(self.post({"item": "hn:999", "decision": "pass"})[0], 404)
        self.assertEqual(
            self.post({"item": "hn:123", "decision": "pass"}, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post({"item": "hn:123", "decision": "pass"}, path="/api/other")[0], 404)
        self.assertEqual(self.history(), [])

    def test_get_unchanged(self):
        self.assertEqual(self.request("GET", "/api/discover")[0], 200)
        self.assertEqual(self.request("GET", "/api/discover/decisions")[0], 404)
        self.assertEqual(self.request("GET", "/api/discover", headers={"Host": "evil.example"})[0], 403)


if __name__ == "__main__":
    unittest.main()
