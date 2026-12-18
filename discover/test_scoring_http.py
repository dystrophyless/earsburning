import http.client
import json
import tempfile
import unittest
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from discover import scoring
from discover.__main__ import handler
from discover.feed import Store
from discover.profile import ProfileStore
from discover.test_scoring import Fake, profile_data


class ScoredFeedHttpTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "d.sqlite"
        self.store = Store(self.path)
        ProfileStore(self.path, "owner").confirm(profile_data())
        self.store.setup("Planner", ["scheduler"])
        stamp = int(datetime.now(timezone.utc).timestamp())

        def hits(term):
            return [dict(objectID=str(n), title=title, story_text="", created_at_i=stamp - n)
                    for n, title in ((1, "Need a VPS scheduler, recommend one"), (2, "Recommend a scheduler"),
                                     (3, "FAIL scheduler please"))]
        provider = Fake(0.8, 0.8)
        self.store.refresh("Planner", hits, scorer=scoring.scorer(provider))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "Planner", provider=provider))
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_feed_carries_verdicts_in_rank_order(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        conn.putrequest("GET", "/api/discover", skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.server.server_port}")
        conn.endheaders()
        res = conn.getresponse()
        body = json.loads(res.read())
        self.assertEqual(res.status, 200)
        self.assertEqual([(i["id"], i["fit"]["label"]) for i in body["items"]],
                         [("hn:2", "Fits"), ("hn:1", "No fit"), ("hn:3", "Unknown")])
        self.assertEqual(body["items"][1]["fit"]["fact"]["name"], "not a VPS")
        self.assertEqual(body["provider"], "fake")

    def test_page_renders_verdict_and_top_list(self):
        web = Path(__file__).resolve().parent / "web"
        js = (web / "app.js").read_text(encoding="utf-8")
        self.assertIn("fitBlock", js)
        self.assertIn("const TOP = 10", js)
        self.assertIn("fit-no_fit", (web / "app.css").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
