import tempfile
import unittest
from pathlib import Path

from discover.feed import Store, classify


def hit(title="Ask HN: Can anyone recommend a CRM?", text=""):
    return dict(objectID="123", title=title, story_text=text, created_at_i=1720000000)


class FeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.store = Store(self.path)
        self.store.configure("demo", ["CRM", "sales"])

    def test_repeated_search_and_restart(self):
        for _ in range(2):
            self.store.refresh("demo", lambda q: [hit(text="sales")])
        rows = Store(self.path).feed("demo")["items"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["matched_terms"], ["CRM", "sales"])
        self.assertEqual(rows[0]["url"], "https://news.ycombinator.com/item?id=123")

    def test_failure_preserves_snapshot_but_empty_clears(self):
        self.store.refresh("demo", lambda q: [hit()])
        before = self.store.feed("demo")
        self.store.refresh("demo", lambda q: [] if q == "CRM" else [{}])
        stale = self.store.feed("demo")
        self.assertEqual(stale["state"], "stale")
        self.assertEqual(stale["items"], before["items"])
        self.assertEqual(stale["last_success"], before["last_success"])
        self.store.refresh("demo", lambda q: [])
        self.assertEqual(self.store.feed("demo")["state"], "empty")
        self.assertEqual(self.store.feed("demo")["items"], [])

    def test_products_and_reconfiguration(self):
        self.store.configure("other", ["CRM"])
        for product in ("demo", "other"):
            self.store.refresh(product, lambda q: [hit()])
        self.store.configure("demo", ["database"])
        self.assertEqual(self.store.feed("demo")["state"], "pending")
        self.assertEqual(len(self.store.feed("other")["items"]), 1)

    def test_first_outage(self):
        def offline(_):
            raise TimeoutError
        self.store.refresh("demo", offline)
        self.assertEqual(self.store.feed("demo")["state"], "unavailable")

    def test_word_boundaries_and_duplicate_hits(self):
        self.store.refresh("demo", lambda q: [hit("Wholesale salespeople use a microCRM")])
        self.assertEqual(self.store.feed("demo")["state"], "empty")
        self.store.refresh("demo", lambda q: [hit(), hit()])
        self.assertEqual(self.store.feed("demo")["items"][0]["matched_terms"], ["CRM"])

    def test_late_response_does_not_replace_new_config(self):
        def delayed(term):
            self.store.configure("demo", ["email"])
            return [hit()]
        self.store.refresh("demo", delayed)
        self.assertEqual(self.store.feed("demo")["state"], "pending")
        self.assertEqual(self.store.feed("demo")["items"], [])

    def test_intent(self):
        self.assertEqual(classify("Ask HN: Who needs contributors? Looking for CRM"), "uncertain")
        self.assertEqual(classify("CRM " + "x" * 120 + " recommend a bike", "CRM"), "uncertain")
        for text, expected in [
            ("Can you recommend a CRM?", "request"),
            ("I built a CRM. Looking for feedback", "promotion"),
            ("Looking for CRM. Update: we chose Acme", "closed"),
            ("What did you build this week?", "uncertain"),
        ]:
            self.assertEqual(classify(text), expected)

    def test_refresh_timer(self):
        from unittest.mock import Mock
        from discover.__main__ import poll
        stop, store = Mock(), Mock()
        stop.wait.side_effect = [False, True]
        poll(store, "demo", stop, 900)
        store.refresh.assert_called_once_with("demo")
        stop.wait.assert_called_with(900)

    def test_http(self):
        import json
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import urlopen
        from discover.__main__ import handler
        self.store.refresh("demo", lambda q: [hit()])
        with ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "demo")) as server:
            server.timeout = 3
            thread = Thread(target=server.handle_request)
            thread.start()
            with urlopen(f"http://127.0.0.1:{server.server_port}/api/discover", timeout=3) as r:
                served = json.load(r)
            self.assertEqual(served.pop("provider"), "rules")
            for item in served["items"]:
                self.assertEqual(item.pop("fit")["verdict"], "unknown")  # no confirmed profile here
                self.assertEqual(item.pop("match")["state"], "off")
            self.assertEqual(served, self.store.feed("demo"))
            thread.join()
