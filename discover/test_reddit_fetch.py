from email.message import Message
from io import BytesIO
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from discover.reddit_fetch import MAX_BYTES, ROOT, NoRedirect, Pages, Unavailable, collect

URL = ROOT + "/r/SaaS/comments/1aa001/example/"
POST = dict(id="reddit:1aa001", url=URL)


def response(data=b"<html>example</html>", media="text/html"):
    result = BytesIO(data)
    result.status = 200
    result.headers = Message()
    result.headers["Content-Type"] = media
    return result


def error(code):
    return HTTPError(URL, code, "failed", {}, BytesIO())


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.open = Mock()
        self.sleep = Mock()
        self.pages = Pages(self.open, self.sleep)

    def test_unique_pages_and_current_post(self):
        self.open.side_effect = [response(), response(), response(b"updated")]
        parser = Mock()
        parser.parse_listing.side_effect = [[POST], [POST], [dict(POST, title="new")]]
        parser.parse_thread.return_value = [{"text": "reply"}]
        data = collect(self.pages, parser, ["a & b"] * 2, ["SaaS", "saas"])
        self.assertEqual(data["coverage"], "initial_html_only")
        self.assertEqual(data["discussions"], [
            dict(post=dict(POST, title="new"), comments=[{"text": "reply"}])])
        parser.parse_thread.assert_called_once_with(["updated"])
        calls = self.open.call_args_list
        self.assertEqual([c.args[0].full_url for c in calls], [
            ROOT + "/r/saas/new/", ROOT + "/search/?q=a+%26+b&sort=new&type=posts", URL])
        self.assertIn("earsburning", calls[0].args[0].get_header("User-agent"))
        self.assertEqual(calls[0].kwargs["timeout"], 10)
        self.assertEqual(self.sleep.call_count, 2)

    def test_direct_priority_and_limit(self):
        self.open.side_effect = [response(), response()]
        parser = Mock()
        parser.parse_listing.side_effect = [
            [dict(id="reddit:b", url=ROOT + "/r/test/comments/b/")], [POST]]
        parser.parse_thread.return_value = []
        result = collect(self.pages, parser, ["test"], urls=[URL, URL], limit=1)
        self.assertTrue(result["truncated"])
        self.assertEqual(self.open.call_args.args[0].full_url, URL)

    def test_reject_untrusted_links(self):
        for url in [URL + "../", URL + "?next=x", ROOT + ".example/r/a/comments/b/",
                    URL.replace("https", "http"), URL + "x.json"]:
            with self.assertRaises(ValueError):
                self.pages.thread(url)
        with self.assertRaises(ValueError):
            list(self.pages.listings([], ["../"]))
        self.open.assert_not_called()
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, URL))

    def test_throttle_stops_run(self):
        self.open.side_effect = error(429)
        for _ in range(2):
            with self.assertRaises(Unavailable):
                self.pages.thread(URL)
        self.open.assert_called_once()

    def test_transient_failures(self):
        self.open.side_effect = [TimeoutError(), error(503), response(b"ok")]
        self.assertEqual(self.pages.thread(URL), "ok")
        self.assertEqual(self.sleep.call_count, 4)
        self.open.side_effect = TimeoutError()
        with self.assertRaises(Unavailable):
            self.pages.thread(URL)
        self.assertEqual(self.open.call_count, 6)

    def test_invalid_responses(self):
        for problem in [error(403), error(302), response(b""), response(b"\xff"),
                        response(b"x" * (MAX_BYTES + 1)), response(media="application/json")]:
            self.open.side_effect = [problem]
            with self.assertRaises(Unavailable):
                self.pages.thread(URL)

    def test_unrecognized_or_missing_post(self):
        parser = Mock()
        parser.parse_listing.return_value = []
        self.open.side_effect = [response(), response()]
        with self.assertRaises(Unavailable):
            collect(self.pages, parser, ["test"])
        with self.assertRaises(Unavailable):
            collect(self.pages, parser, urls=[URL])
        parser.parse_thread.assert_not_called()
