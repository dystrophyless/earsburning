import io
import json
from pathlib import Path
import sqlite3
import unittest
from urllib.error import HTTPError, URLError

from discover import reddit, reddit_sources as rs

FIXTURES = Path(__file__).parent / "fixtures"
LISTING = (FIXTURES / "arctic_shift_listing.json").read_bytes()
SEARCH = (FIXTURES / "arctic_shift_search.json").read_bytes()
PAGE = (FIXTURES / "reddit_listing.html").read_bytes()
PAGE_GONE = (FIXTURES / "reddit_listing_gone.html").read_bytes()
CHALLENGE = (FIXTURES / "reddit_challenge.html").read_bytes()


class Headers:
    def __init__(self, kind):
        self.kind = kind

    def get_content_type(self):
        return self.kind


class Response:
    def __init__(self, body, kind="text/html", status=200):
        self.body, self.status, self.headers = body, status, Headers(kind)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


def http_error(code):
    return HTTPError("https://example.test", code, "x", {}, io.BytesIO(b""))


class Opener:
    """Replays a script of bodies or exceptions; records every request."""

    def __init__(self, *script, kind="text/html"):
        self.script, self.kind, self.requests = list(script), kind, []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, BaseException):
            raise item
        return Response(item, self.kind)


def pages_transport(*script):
    opener = Opener(*script)
    return rs.PageTransport(reddit_fetch_pages(opener)), opener


def reddit_fetch_pages(opener):
    from discover import reddit_fetch
    return reddit_fetch.Pages(opener=opener, sleep=lambda s: None)


def arctic_transport(*script, sleeps=None):
    opener = Opener(*script, kind="application/json")
    getter = rs.JsonGetter(opener=opener, sleep=(sleeps.append if sleeps is not None else lambda s: None),
                           clock=lambda: 0.0, jitter=lambda a, b: 0.5)
    return rs.ArcticShiftTransport(getter), opener


def failover(pages, arctic, now=1000):
    db = sqlite3.connect(":memory:")
    clock = [now]
    health = rs.Health(db, lambda: clock[0])
    health.setup()
    return rs.Failover([pages, arctic], health, lambda: clock[0]), health, clock, db


class FailingStub:
    name = "pages"
    supports_search = True

    def __init__(self, reason="403"):
        self.reason, self.calls = reason, 0

    def community(self, name, token=None):
        self.calls += 1
        raise rs.SourceFailure(self.name, self.reason)

    search = community


class PageFailureFailoverTests(unittest.TestCase):
    def check(self, script):
        pages, p_open = pages_transport(*script)
        arctic, _ = arctic_transport(LISTING)
        chain, health, _, _ = failover(pages, arctic)
        raws, token = chain.community("SaaS")
        self.assertEqual(chain.last_source, "arctic_shift")
        self.assertTrue(raws)
        rows = {r["source"]: r for r in health.rows()}
        self.assertEqual(rows["pages"]["state"], "failing")
        self.assertEqual(rows["arctic_shift"]["state"], "ready")
        return rows["pages"]["reason"]

    def test_403(self):
        self.assertEqual(self.check([http_error(403)]), "403")

    def test_429(self):
        self.assertEqual(self.check([http_error(429)]), "429")

    def test_timeout(self):
        self.assertEqual(self.check([TimeoutError()]), "timeout")

    def test_connection(self):
        self.assertEqual(self.check([URLError("down")]), "connection")

    def test_unreadable(self):
        self.assertEqual(self.check([b"   "]), "unreadable")

    def test_challenge(self):
        self.assertEqual(self.check([CHALLENGE]), "challenge")


class BackoffTests(unittest.TestCase):
    def test_first_429_is_one_request_and_blocks_for_an_hour(self):
        arctic, opener = arctic_transport(http_error(429))
        chain, health, clock, db = failover(FailingStub(), arctic)
        with self.assertRaises(rs.SourceFailure):
            chain.community("SaaS")
        self.assertEqual(len(opener.requests), 1)
        # A new chain within the hour sends nothing.
        again = rs.Failover([FailingStub(), arctic], rs.Health(db, lambda: clock[0]), lambda: clock[0])
        clock[0] += 3599
        with self.assertRaises(rs.SourceFailure):
            again.community("SaaS")
        self.assertEqual(len(opener.requests), 1)
        # After the hour it asks again.
        clock[0] += 2
        opener.script = [LISTING]
        opener.kind = "application/json"
        later = rs.Failover([FailingStub(), arctic], rs.Health(db, lambda: clock[0]), lambda: clock[0])
        later.community("SaaS")
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(later.last_source, "arctic_shift")


class PageTransportTests(unittest.TestCase):
    def test_after_challenge_no_more_requests(self):
        pages, opener = pages_transport(CHALLENGE)
        with self.assertRaises(rs.SourceFailure) as caught:
            pages.community("SaaS")
        self.assertEqual(caught.exception.reason, "challenge")
        self.assertEqual(len(opener.requests), 1)
        with self.assertRaises(rs.SourceFailure):
            pages.community("SaaS")
        with self.assertRaises(rs.SourceFailure):
            pages.search("anything")
        self.assertEqual(len(opener.requests), 1)

    def test_live_and_gone_raws(self):
        pages, _ = pages_transport(PAGE_GONE)
        raws, token = pages.community("SaaS")
        live = [r for r in raws if r["removed_by_category"] is None]
        gone = [r for r in raws if r["removed_by_category"]]
        self.assertEqual([r["id"] for r in gone], ["1bb002"])
        self.assertEqual(gone[0]["removed_by_category"], "deleted")
        self.assertEqual(live[0]["id"], "1bb001")
        self.assertEqual(live[0]["permalink"], "/r/SaaS/comments/1bb001/live_post/")
        self.assertEqual(live[0]["subreddit"], "SaaS")
        self.assertEqual(live[0]["selftext"], "Still here.")
        self.assertEqual(token, f"before:{int(live[0]['created_utc'])}")
        self.assertTrue(all("author" not in r for r in raws))

    def test_search_has_no_token(self):
        pages, _ = pages_transport(PAGE)
        raws, token = pages.search("scheduling")
        self.assertTrue(raws)
        self.assertIsNone(token)

    def test_empty_page_is_unreadable(self):
        pages, _ = pages_transport(b"<html><body>nothing</body></html>")
        with self.assertRaises(rs.SourceFailure) as caught:
            pages.community("SaaS")
        self.assertEqual(caught.exception.reason, "unreadable")


class ArcticShiftTests(unittest.TestCase):
    def test_before_token_goes_straight_to_arctic_shift(self):
        pages, p_open = pages_transport(PAGE)
        arctic, a_open = arctic_transport(LISTING)
        chain, _, _, _ = failover(pages, arctic)
        chain.community("SaaS", "before:1797497000")
        self.assertEqual(p_open.requests, [])
        self.assertEqual(len(a_open.requests), 1)
        self.assertIn("before=1797497000", a_open.requests[0].full_url)
        self.assertIn("subreddit=SaaS", a_open.requests[0].full_url)
        self.assertEqual(chain.last_source, "arctic_shift")

    def test_search_query_parameters(self):
        arctic, opener = arctic_transport(SEARCH)
        raws, token = arctic.search("alternative to Calendly")
        url = opener.requests[0].full_url
        self.assertIn("query=alternative+to+Calendly", url)
        self.assertIn("limit=100", url)
        self.assertIn("sort=desc", url)
        self.assertNotIn("before=", url)
        self.assertIsNone(token)

    def test_gone_raws_and_no_author(self):
        arctic, _ = arctic_transport(LISTING)
        raws, token = arctic.community("SaaS")
        by_id = {r["id"]: r for r in raws}
        self.assertIsNone(by_id["c3a001"]["removed_by_category"])
        self.assertTrue(by_id["c3a002"]["removed_by_category"])    # deleted author
        self.assertEqual(by_id["c3a003"]["removed_by_category"], "moderator")
        self.assertTrue(by_id["c3a004"]["removed_by_category"])    # [removed] title
        self.assertIsNone(by_id["c3a005"]["removed_by_category"])
        self.assertTrue(all("author" not in r for r in raws))
        self.assertIsNone(token)

    def test_token_only_for_full_page(self):
        data = {"data": [dict(id=f"p{i:03d}", title="t", selftext="", subreddit="SaaS",
                              permalink="/r/SaaS/comments/x/", created_utc=2000000000.0 - i,
                              removed_by_category=None) for i in range(100)]}
        arctic, _ = arctic_transport(json.dumps(data).encode())
        raws, token = arctic.community("SaaS")
        self.assertEqual(len(raws), 100)
        self.assertEqual(token, "before:%d" % int(2000000000.0 - 99))

    def test_bad_shapes_are_unreadable(self):
        for body in (b"not json", b'{"data": 5}', b'{"data": [{"id": "BAD ID"}]}',
                     b'{"data": [{"id": "a1", "title": "t"}]}'):
            arctic, _ = arctic_transport(body)
            with self.assertRaises(rs.SourceFailure) as caught:
                arctic.community("SaaS")
            self.assertEqual(caught.exception.reason, "unreadable")


class FailureAndLogTests(unittest.TestCase):
    def test_both_failing_raises(self):
        arctic, _ = arctic_transport(http_error(403))
        chain, health, _, _ = failover(FailingStub("challenge"), arctic)
        with self.assertRaises(rs.SourceFailure) as caught:
            chain.community("SaaS")
        self.assertEqual(caught.exception.source, "failover")
        self.assertEqual(caught.exception.reason, "403")
        self.assertIsInstance(caught.exception, reddit.Unavailable)
        self.assertEqual({r["source"] for r in health.rows()}, {"pages", "arctic_shift"})

    def test_log_has_source_reason_time_and_no_query(self):
        arctic, _ = arctic_transport(LISTING)
        chain, _, _, _ = failover(FailingStub("challenge"), arctic, now=1234)
        with self.assertLogs("discover.reddit", level="WARNING") as logs:
            chain.search("secret phrase about Acme")
            chain.community("PrivateCommunity")
        text = "\n".join(logs.output)
        self.assertIn("source=pages", text)
        self.assertIn("reason=challenge", text)
        self.assertIn("at=1234", text)
        for secret in ("secret phrase", "Acme", "PrivateCommunity"):
            self.assertNotIn(secret, text)
        # The page source is stopped after the first challenge, so only one failure is logged.
        self.assertEqual(len(logs.output), 1)

    def test_health_counts_failures_and_resets(self):
        db = sqlite3.connect(":memory:")
        health = rs.Health(db, lambda: 50)
        health.setup()
        health.failed("pages", "403")
        health.failed("pages", "timeout")
        row = health.rows()[0]
        self.assertEqual((row["failures"], row["reason"], row["backoff_until"]), (2, "timeout", None))
        health.ok("pages")
        row = health.rows()[0]
        self.assertEqual((row["state"], row["failures"], row["success"]), ("ready", 0, 50))
        health.failed("pages", "429")
        self.assertTrue(health.blocked("pages"))


class RequestHygieneTests(unittest.TestCase):
    def test_headers_and_pacing(self):
        sleeps = []
        arctic, opener = arctic_transport(LISTING, sleeps=sleeps)
        arctic.community("a")
        arctic.community("b")
        pages, p_open = pages_transport(PAGE)
        pages.community("SaaS")
        for request in opener.requests + p_open.requests:
            names = {k.lower() for k in request.headers}
            self.assertNotIn("cookie", names)
            self.assertNotIn("authorization", names)
            self.assertIn("earsburning", request.get_header("User-agent"))
        self.assertEqual(opener.requests[0].get_header("User-agent"), reddit.USER_AGENT)
        self.assertEqual(opener.requests[0].get_header("Accept"), "application/json")
        self.assertEqual(sleeps, [2.0])  # the second request waits out min_delay

    def test_retry_after_server_error_sleeps_with_jitter(self):
        sleeps = []
        arctic, opener = arctic_transport(http_error(503), LISTING, sleeps=sleeps)
        arctic.community("a")
        self.assertEqual(len(opener.requests), 2)
        self.assertIn(1.5, sleeps)

    def test_429_is_not_retried(self):
        arctic, opener = arctic_transport(http_error(429), LISTING)
        with self.assertRaises(rs.SourceFailure) as caught:
            arctic.community("a")
        self.assertEqual(caught.exception.reason, "429")
        self.assertEqual(len(opener.requests), 1)


if __name__ == "__main__":
    unittest.main()
