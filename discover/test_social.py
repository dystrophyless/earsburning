from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from discover import social
from discover.__main__ import main, poll
from discover.feed import Store

THREAD = dict(id="123", text="Looking for a CRM & email tool", timestamp="2026-12-17T13:00:00+0100",
              permalink="https://www.threads.com/@demo/post/ABC-123")
TWEET = dict(id="123", text=THREAD["text"], created_at="2026-12-17T13:00:00Z")


def response(request, data):
    reply = BytesIO(json.dumps(data).encode())
    reply.status = 200
    reply.geturl = lambda: request.full_url
    return reply


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, THREADS_ACCESS_TOKEN="fake-meta", X_BEARER_TOKEN="fake-x"))
        self.open = self.enterContext(patch("discover.social.urlopen"))
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite"
        self.store = Store(self.db)
        self.store.configure("demo", ["CRM"])

    def test_once_mixed_feed(self):
        def fake(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual(timeout, 10)
            self.assertEqual(url.scheme, "https")
            self.assertNotIn("fake-", request.full_url)
            query = parse_qs(url.query)
            if url.hostname == "graph.threads.net":
                self.assertEqual(url.path, "/keyword_search")
                self.assertEqual(query["q"], ["CRM & email"])
                self.assertEqual(query["search_type"], ["RECENT"])
                self.assertEqual(request.get_header("Authorization"), "Bearer fake-meta")
                return response(request, {"data": [THREAD]})
            self.assertEqual(url.hostname, "api.x.com")
            self.assertEqual(url.path, "/2/tweets/search/recent")
            self.assertEqual(query["query"], ['"CRM & email" -is:retweet'])
            self.assertEqual(query["tweet.fields"], ["created_at"])
            self.assertEqual(request.get_header("Authorization"), "Bearer fake-x")
            return response(request, {"data": [TWEET, TWEET]})

        self.open.side_effect = fake
        output = StringIO()
        with patch("sys.argv", ["discover", "demo", "CRM & email", "--once", "--db", str(self.db),
                                "--sources", "threads,x,x"]), redirect_stdout(output):
            main()
        self.assertEqual(self.open.call_count, 2)
        items = json.loads(output.getvalue())["items"]
        self.assertEqual([p["id"] for p in items], ["x:123", "threads:123"])
        self.assertEqual(items[0]["url"], "https://x.com/i/status/123")
        self.assertEqual(items[1]["posted"], "2026-12-17T12:00:00+00:00")
        self.assertEqual(items[1]["intent"], "request")
        self.assertNotIn(b"fake-", self.db.read_bytes())

    def test_matches(self):
        self.open.side_effect = lambda req, timeout: response(req, {"data": [
            THREAD, dict(THREAD, id="9", text="CRMs"), dict(THREAD, id="8", text=None)]})
        items = social.source("threads")("demo", ["CRM", "email", "CRM"])
        self.assertEqual(self.open.call_count, 2)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["matched_terms"], ["CRM", "email"])

    def test_poll_and_throttle(self):
        self.open.side_effect = lambda req, timeout: response(req, {"data": [TWEET]})
        options = dict(sources=[social.source("x")])
        stop = Mock()
        stop.wait.side_effect = [False, True]
        poll(self.store, "demo", stop, 900, **options)
        stop.wait.assert_called_with(900)
        prior = self.store.feed("demo")
        self.assertEqual(prior["state"], "ready")
        self.open.side_effect = HTTPError("", 429, "limit", {}, None)
        self.store.refresh("demo", **options)
        stale = self.store.feed("demo")
        self.assertEqual(stale["state"], "stale")
        self.assertEqual(stale["items"], prior["items"])
        self.assertEqual(self.open.call_count, 2)

    def test_empty_and_errors(self):
        for data, state in [
            ({"errors": [{}], "data": []}, "unavailable"),
            ({"data": [dict(TWEET, created_at="unknown")]}, "unavailable"),
            ({"meta": {"result_count": 0}}, "empty"),
            ({"error": {"message": "invalid"}}, "stale"),
        ]:
            self.open.side_effect = lambda req, timeout: response(req, data)
            self.store.refresh("demo", sources=[social.source("x")])
            self.assertEqual(self.store.feed("demo")["state"], state)

    def test_bad_link(self):
        with self.assertRaises(ValueError):
            social.normalize("threads", dict(THREAD, permalink="https://www.threads.com.example/@a/post/b"))

    def test_configuration_before_any_request(self):
        del os.environ["X_BEARER_TOKEN"]
        with patch("sys.argv", ["discover", "demo", "replace", "--db", str(self.db),
                                "--sources", "threads,x"]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main()
        self.open.assert_not_called()
        self.assertEqual(self.store.feed("demo")["terms"], ["CRM"])
