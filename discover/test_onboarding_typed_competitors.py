import http.client
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from discover import signals
from discover.__main__ import handler
from discover.feed import Store
from discover.test_product_setup import FakeSource
from discover.test_profile import confirmed


TYPED = ["syften", "RedShip"]


class TypedCompetitorsTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        app = handler(Store(Path(directory) / "signals.sqlite"), None,
                      options={"sources": [FakeSource()]},
                      brand_signals=signals.Signals(lambda _name, _since: ([], 0), background=False))
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), app))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method, route, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request(method, f"/api/discover/{route}", None if payload is None else json.dumps(payload),
                         headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_typed_founder_competitors_appear_in_brand_signals_unchanged(self):
        payload = confirmed(product="Typed Product",
                            competitors=[{"text": name, "source": "founder"} for name in TYPED])
        self.assertEqual(self.request("PUT", "profile", payload)[0], 200)
        status, body = self.request("GET", "signals")
        self.assertEqual(status, 200)
        self.assertEqual(body["competitors"], TYPED)


if __name__ == "__main__":
    unittest.main()
