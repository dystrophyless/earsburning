from email.message import Message
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from discover import reddit_html
from discover.reddit_fetch import ROOT, Pages, Unavailable, is_challenge

FIXTURES = Path(__file__).parent / "fixtures"
URL = ROOT + "/r/SaaS/new/"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def response(data=b"<html>example</html>", media="text/html"):
    result = BytesIO(data)
    result.status = 200
    result.headers = Message()
    result.headers["Content-Type"] = media
    return result


def error(code):
    return HTTPError(URL, code, "failed", {}, BytesIO())


class Markers(unittest.TestCase):
    def pages(self, *outcomes):
        self.open = Mock(side_effect=list(outcomes))
        return Pages(self.open, Mock())

    def reason(self, *outcomes):
        pages = self.pages(*outcomes)
        with self.assertRaises(Unavailable) as caught:
            pages._get(URL)
        return caught.exception.reason

    def test_challenge_page_is_never_returned(self):
        data = fixture("reddit_challenge.html").encode()
        self.assertTrue(1000 <= len(data) <= 2500)
        self.assertEqual(self.reason(response(data)), "challenge")
        self.assertEqual(self.open.call_count, 1)
        request = self.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.data)
        self.assertNotIn("solution", request.full_url)

    def test_is_challenge(self):
        self.assertTrue(is_challenge(fixture("reddit_challenge.html")))
        self.assertTrue(is_challenge("<script>js_challenge</script>"))
        self.assertTrue(is_challenge('<form><input type="hidden" name="solution"></form>'))
        self.assertFalse(is_challenge(fixture("reddit_listing.html")))
        self.assertFalse(is_challenge(fixture("reddit_search.html")))
        self.assertFalse(is_challenge("<html>plain</html>"))

    def test_failure_reasons(self):
        self.assertEqual(self.reason(error(403)), "403")
        self.assertEqual(self.open.call_count, 1)
        self.assertEqual(self.reason(error(404)), "403")
        self.assertEqual(self.reason(error(500), error(502), error(503)), "connection")
        self.assertEqual(self.reason(TimeoutError(), TimeoutError(), TimeoutError()), "timeout")
        self.assertEqual(self.reason(OSError("down"), OSError("down"), OSError("down")), "connection")
        self.assertEqual(self.reason(response(media="application/json")), "unreadable")
        self.assertEqual(self.reason(response(b"  ")), "unreadable")
        self.assertEqual(self.reason(response(b"\xff\xfe")), "unreadable")

    def test_rate_limit_is_one_request(self):
        pages = self.pages(error(429))
        with self.assertRaises(Unavailable) as caught:
            pages._get(URL)
        self.assertEqual(caught.exception.reason, "429")
        with self.assertRaises(Unavailable) as again:
            pages._get(URL)
        self.assertEqual(again.exception.reason, "429")
        self.assertEqual(self.open.call_count, 1)

    def test_no_cookie_or_authorization(self):
        pages = self.pages(response())
        pages._get(URL)
        headers = {k.lower() for k in self.open.call_args.args[0].headers}
        self.assertEqual(headers, {"user-agent", "accept"})

    def test_gone_markers(self):
        html = fixture("reddit_listing_gone.html")
        default = reddit_html.parse_listing(html)
        self.assertEqual([p["id"] for p in default], ["reddit:1bb001"])
        items = reddit_html.parse_listing(html, include_gone=True)
        self.assertEqual(items[0], default[0])
        self.assertEqual(items[1], {"id": "reddit:1bb002", "gone": True,
                                    "posted": "2026-12-14T09:00:00+00:00"})
        self.assertNotIn("dana", str(items))


if __name__ == "__main__":
    unittest.main()
