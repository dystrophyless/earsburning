import io
import json
from pathlib import Path
import sqlite3
import unittest
from urllib.error import HTTPError, URLError

from discover import reddit, reddit_sources as rs

FIXTURES = Path(__file__).parent / "fixtures"
LISTING = (FIXTURES / "monid_listing.json").read_bytes()
SEARCH = (FIXTURES / "monid_search.json").read_bytes()
RUNNING = b'{"runId": "01CCCCCCCCCCCCCCCCCCCCCCCC", "status": "RUNNING"}'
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


def monid_transport(*script, sleeps=None, budget=None, key="test-key"):
    opener = Opener(*script, kind="application/json")
    client = rs.MonidClient(key=key, opener=opener, sleep=(sleeps.append if sleeps is not None else lambda s: None),
                            clock=lambda: 0.0, jitter=lambda a, b: 0.5)
    return rs.MonidTransport(client, budget), opener


def sent(request):
    return json.loads(request.data)


def failover(*transports, now=1000):
    db = sqlite3.connect(":memory:")
    clock = [now]
    health = rs.Health(db, lambda: clock[0])
    health.setup()
    return rs.Failover(list(transports), health, lambda: clock[0]), health, clock, db


class FailingStub:
    name = "pages"
    supports_search = True

    def __init__(self, reason="403"):
        self.reason, self.calls = reason, 0

    def community(self, name, token=None):
        self.calls += 1
        raise rs.SourceFailure(self.name, self.reason)

    search = community


class MonidRequestTests(unittest.TestCase):
    def test_community_asks_for_the_newest_posts_under_a_price_cap(self):
        monid, opener = monid_transport(LISTING)
        raws, token = monid.community("SaaS")
        request = opener.requests[0]
        self.assertEqual(request.full_url, "https://api.monid.ai/v1/run")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertNotIn("cookie", {k.lower() for k in request.headers})
        body = sent(request)
        self.assertEqual((body["provider"], body["endpoint"]), ("anyapi", "/reddit.subreddit_posts"))
        self.assertEqual(body["input"]["body"], {"subreddit": "SaaS", "sort": "new", "limit": 100,
                                                 "max_cost_usd": rs.LISTING_PRICE})
        self.assertEqual(body["maxCost"], rs.LISTING_PRICE)
        self.assertEqual(token, "cursor:cur_page2")

    def test_search_is_one_page_of_the_newest_reddit_wide_titles_of_the_month(self):
        monid, opener = monid_transport(SEARCH)
        raws, token = monid.search("alternative to Calendly", "before:1797497000")
        body = sent(opener.requests[0])
        self.assertEqual((body["provider"], body["endpoint"], body["maxCost"]),
                         ("litescrape", "/reddit/search", rs.SEARCH_PRICE))
        self.assertEqual(body["input"], {"queryParams": {"q": "alternative to Calendly", "sort": "new",
                                                         "time": "month", "limit": 100}})
        by_id = {r["id"]: r for r in raws}
        self.assertEqual(set(by_id), {"m3b001", "m3b002", "m3b004"})  # the u_ profile post is dropped
        self.assertEqual(by_id["m3b001"]["permalink"], "/r/smallbusiness/comments/m3b001/post/")
        self.assertEqual(by_id["m3b001"]["created_utc"], 1797415200.0)
        self.assertEqual(by_id["m3b001"]["selftext"], "")
        self.assertTrue(by_id["m3b004"]["removed_by_category"])
        self.assertTrue(all("author" not in r for r in raws))
        self.assertIsNone(token)

    def test_a_cursor_token_continues_and_a_before_token_restarts_from_the_newest_page(self):
        monid, opener = monid_transport(LISTING)
        monid.community("SaaS", "cursor:cur_page2")
        monid.community("SaaS", "before:1797497000")
        self.assertEqual(sent(opener.requests[0])["input"]["body"]["cursor"], "cur_page2")
        self.assertNotIn("cursor", sent(opener.requests[1])["input"]["body"])

    def test_a_running_job_is_polled_until_it_completes(self):
        sleeps = []
        monid, opener = monid_transport(RUNNING, LISTING, sleeps=sleeps)
        raws, _ = monid.community("SaaS")
        self.assertTrue(raws)
        self.assertEqual(opener.requests[1].full_url, "https://api.monid.ai/v1/runs/01CCCCCCCCCCCCCCCCCCCCCCCC")
        self.assertEqual(opener.requests[1].get_method(), "GET")
        self.assertEqual(sleeps, [2.0])

    def test_a_job_that_never_completes_times_out(self):
        ticks = iter(range(0, 1000, 50))
        opener = Opener(RUNNING, kind="application/json")
        client = rs.MonidClient(key="k", opener=opener, sleep=lambda s: None, clock=lambda: next(ticks))
        with self.assertRaises(rs.SourceFailure) as caught:
            rs.MonidTransport(client).community("SaaS")
        self.assertEqual(caught.exception.reason, "timeout")

    def test_a_missing_key_sends_nothing(self):
        monid, opener = monid_transport(LISTING, key="")
        with self.assertRaises(rs.SourceFailure) as caught:
            monid.community("SaaS")
        self.assertEqual(caught.exception.reason, "key")
        self.assertEqual(opener.requests, [])


class MonidResponseTests(unittest.TestCase):
    def test_gone_raws_profile_posts_and_no_author(self):
        monid, _ = monid_transport(LISTING)
        raws, _ = monid.community("SaaS")
        by_id = {r["id"]: r for r in raws}
        self.assertEqual(set(by_id), {"m3a001", "m3a002", "m3a003", "m3a005"})  # the u_ profile post is dropped
        self.assertIsNone(by_id["m3a001"]["removed_by_category"])
        self.assertEqual(by_id["m3a001"]["permalink"], "/r/SaaS/comments/m3a001/post/")
        self.assertEqual(by_id["m3a001"]["created_utc"], 1797500000.0)
        self.assertTrue(by_id["m3a002"]["removed_by_category"])    # deleted author
        self.assertTrue(by_id["m3a003"]["removed_by_category"])    # [removed] title
        self.assertTrue(all("author" not in r for r in raws))

    def test_bad_shapes_are_unreadable(self):
        def run(output):
            return json.dumps({"status": "COMPLETED", "cost": {"value": 0.0003}, "output": output}).encode()
        for body in (b"not json", run(5), run({"data": {"posts": 5}}),
                     run({"data": {"posts": [{"id": "BAD ID", "subreddit": "SaaS", "permalink": "/r/SaaS/x"}]}}),
                     run({"data": {"posts": [{"id": "a1", "subreddit": "SaaS", "permalink": "/r/SaaS/x"}]}})):
            monid, _ = monid_transport(body)
            with self.assertRaises(rs.SourceFailure) as caught:
                monid.community("SaaS")
            self.assertEqual(caught.exception.reason, "unreadable")

    def test_a_completed_run_with_a_provider_error_is_a_failure_with_its_reason(self):
        for code, reason in ((400, "unreadable"), (429, "429"), (502, "connection"), (402, "budget")):
            body = json.dumps({"status": "COMPLETED", "cost": {"value": 0}, "output": None,
                               "providerResponse": {"httpStatus": code, "error": {"code": "x"}}}).encode()
            monid, _ = monid_transport(body)
            with self.assertRaises(rs.SourceFailure) as caught:
                monid.search("anything")
            self.assertEqual(caught.exception.reason, reason)

    def test_bad_search_shapes_are_unreadable(self):
        def run(posts):
            return json.dumps({"status": "COMPLETED", "cost": {"value": 0.00015}, "output": {"posts": posts}}).encode()
        for body in (run(5), run([5]), run([{"id": "t3_a1", "published_at": "yesterday"}]),
                     run([{"id": "t3_BAD", "subreddit": "SaaS", "link": "https://www.reddit.com/r/SaaS/x"}])):
            monid, _ = monid_transport(body)
            with self.assertRaises(rs.SourceFailure) as caught:
                monid.search("x")
            self.assertEqual(caught.exception.reason, "unreadable")

    def test_a_failed_run_is_a_connection_failure(self):
        monid, _ = monid_transport(b'{"status": "FAILED"}')
        with self.assertRaises(rs.SourceFailure) as caught:
            monid.community("SaaS")
        self.assertEqual(caught.exception.reason, "connection")


class MonidErrorTests(unittest.TestCase):
    def reason(self, *script, requests=1):
        monid, opener = monid_transport(*script)
        with self.assertRaises(rs.SourceFailure) as caught:
            monid.community("SaaS")
        self.assertEqual(len(opener.requests), requests)
        self.assertEqual(caught.exception.source, "monid")
        return caught.exception.reason

    def test_mapping(self):
        self.assertEqual(self.reason(http_error(429)), "429")
        self.assertEqual(self.reason(http_error(401)), "key")
        self.assertEqual(self.reason(http_error(402)), "budget")
        self.assertEqual(self.reason(http_error(400)), "unreadable")
        self.assertEqual(self.reason(http_error(408), requests=2), "timeout")
        self.assertEqual(self.reason(http_error(502), requests=2), "connection")
        self.assertEqual(self.reason(TimeoutError(), requests=2), "timeout")
        self.assertEqual(self.reason(URLError("down"), requests=2), "connection")

    def test_retry_after_server_error_sleeps_with_jitter(self):
        sleeps = []
        monid, opener = monid_transport(http_error(503), LISTING, sleeps=sleeps)
        monid.community("a")
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(sleeps, [1.5])


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.clock = [1797500000]
        self.budget = rs.Budget(self.db, lambda: self.clock[0], limit_usd=0.001)
        self.budget.setup()

    def test_spending_is_counted_and_the_cap_stops_requests_until_the_next_day(self):
        monid, opener = monid_transport(LISTING, budget=self.budget)
        monid.community("a")
        monid.community("b")
        monid.community("c")
        self.assertEqual(self.budget.spent(), 3 * 320)
        with self.assertRaises(rs.SourceFailure) as caught:
            monid.community("d")
        self.assertEqual(caught.exception.reason, "budget")
        self.assertEqual(len(opener.requests), 3)
        self.clock[0] += 86400
        monid.community("d")
        self.assertEqual(len(opener.requests), 4)

    def test_the_daily_limit_comes_from_the_environment(self):
        from unittest import mock
        with mock.patch.dict("os.environ", {"MONID_DAILY_USD": "2.5"}):
            self.assertEqual(rs.Budget(self.db).limit, 2_500_000)
        with mock.patch.dict("os.environ", {"MONID_DAILY_USD": "oops"}):
            self.assertEqual(rs.Budget(self.db).limit, round(rs.DAILY_USD * 1_000_000))

    def test_a_budget_stop_skips_monid_for_the_rest_of_the_chain(self):
        monid, opener = monid_transport(LISTING, budget=rs.Budget(self.db, lambda: self.clock[0], limit_usd=0))
        chain, health, _, _ = failover(monid)
        with self.assertRaises(rs.SourceFailure) as caught:
            chain.community("a")
        self.assertEqual(caught.exception.reason, "budget")
        with self.assertRaises(rs.SourceFailure):
            chain.search("b")
        self.assertEqual(opener.requests, [])
        self.assertEqual(health.rows()[0]["reason"], "budget")


class FailoverTests(unittest.TestCase):
    def test_monid_answers_and_health_is_ready(self):
        monid, _ = monid_transport(LISTING)
        chain, health, _, _ = failover(monid)
        raws, token = chain.community("SaaS")
        self.assertTrue(raws)
        self.assertEqual((chain.last_source, chain.last_lagging), ("monid", False))
        self.assertEqual(health.rows()[0]["state"], "ready")

    def test_a_page_failure_falls_over_to_monid(self):
        for script, reason in (([http_error(403)], "403"), ([TimeoutError()], "timeout"),
                               ([b"   "], "unreadable"), ([CHALLENGE], "challenge")):
            pages, _ = pages_transport(*script)
            monid, _ = monid_transport(LISTING)
            chain, health, _, _ = failover(pages, monid)
            chain.community("SaaS")
            rows = {r["source"]: r for r in health.rows()}
            self.assertEqual((rows["pages"]["reason"], rows["monid"]["state"]), (reason, "ready"))

    def test_a_token_skips_a_source_that_cannot_continue(self):
        pages, p_open = pages_transport(PAGE)
        monid, m_open = monid_transport(LISTING)
        chain, _, _, _ = failover(pages, monid)
        chain.community("SaaS", "cursor:cur_page2")
        self.assertEqual((len(p_open.requests), len(m_open.requests)), (0, 1))

    def test_first_429_is_one_request_and_blocks_for_an_hour(self):
        monid, opener = monid_transport(http_error(429))
        chain, health, clock, db = failover(monid)
        with self.assertRaises(rs.SourceFailure):
            chain.community("SaaS")
        self.assertEqual(len(opener.requests), 1)
        clock[0] += 3599
        again = rs.Failover([monid], rs.Health(db, lambda: clock[0]), lambda: clock[0])
        with self.assertRaises(rs.SourceFailure) as caught:
            again.community("SaaS")
        self.assertEqual((caught.exception.reason, len(opener.requests)), ("429", 1))
        clock[0] += 2
        opener.script = [LISTING]
        later = rs.Failover([monid], rs.Health(db, lambda: clock[0]), lambda: clock[0])
        later.community("SaaS")
        self.assertEqual(len(opener.requests), 2)

    def test_every_source_failing_raises(self):
        monid, _ = monid_transport(http_error(401))
        chain, health, _, _ = failover(FailingStub("challenge"), monid)
        with self.assertRaises(rs.SourceFailure) as caught:
            chain.community("SaaS")
        self.assertEqual((caught.exception.source, caught.exception.reason), ("failover", "key"))
        self.assertIsInstance(caught.exception, reddit.Unavailable)
        self.assertEqual({r["source"] for r in health.rows()}, {"pages", "monid"})

    def test_log_has_source_reason_time_and_no_query_or_key(self):
        monid, _ = monid_transport(http_error(502), key="secret-key")
        chain, _, _, _ = failover(monid, now=1234)
        with self.assertLogs("discover.reddit", level="WARNING") as logs:
            with self.assertRaises(rs.SourceFailure):
                chain.search("secret phrase about Acme")
        text = "\n".join(logs.output)
        for part in ("source=monid", "reason=connection", "at=1234"):
            self.assertIn(part, text)
        for secret in ("secret phrase", "Acme", "secret-key"):
            self.assertNotIn(secret, text)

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



if __name__ == "__main__":
    unittest.main()
