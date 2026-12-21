from contextlib import closing
import unittest

from discover import reddit_collect
from discover.db import connect
from discover.reddit import Unavailable
from discover.reddit_sources import SourceFailure
from discover.reddit_window import (
    NO_RETRY,
    PAGE_RETRIES,
    RETRY_WAITS,
    PageRetry,
    WindowFailed,
    read_window,
    retry_page,
)
from discover.test_free_check_run import FreeCheckCase


def raw(key, epoch, body="", removed=None):
    post = dict(
        id=key,
        title="Can anyone recommend Calendar software?",
        created_utc=epoch,
        selftext=body,
        subreddit="software",
        permalink=f"/r/software/comments/{key}/",
    )
    if removed is not None:
        post["removed_by_category"] = removed
    return post


class ScriptedTransport:
    name = "monid"
    supports_search = True
    lagging = False

    def __init__(self, script):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls = []
        self.last_source = "anyapi"
        self.last_lagging = False

    def _read(self, name, token):
        self.calls.append((name, token))
        outcomes = self.script[name, token]
        outcome = outcomes.pop(0) if len(outcomes) > 1 else outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    community = search = _read


class RedditWindowRetryTests(FreeCheckCase):
    def setUp(self):
        super().setUp()
        self.since = self.now - 30 * 86400
        self.channels = [
            ("community:software", "community", "software"),
            ("phrase:Calendar", "search", "Calendar"),
        ]

    def polling_and_feeds(self):
        with closing(connect(self.path)) as db:
            return [
                line for line in db.iterdump()
                if ("collected_" in line and "collected_spend" not in line) or "feeds" in line
            ]

    def seed(self):
        inner = ScriptedTransport({("software", None): [([raw("saved", self.now - 1)], None)]})
        profile = dict(self.profile, phrases=[], competitors=[])
        with closing(connect(self.path)) as db:
            reddit_collect.setup(db)
            reddit_collect.collect(db, "alice", profile, inner, lambda: self.now)

    def test_constants_match_contract(self):
        self.assertEqual(RETRY_WAITS, (2.0, 5.0))
        self.assertEqual(PAGE_RETRIES, 2)
        self.assertEqual(NO_RETRY, frozenset({"budget", "key"}))

    def test_page_fails_once_then_succeeds_without_rereading_earlier_pages(self):
        inner = ScriptedTransport({
            ("software", None): [([raw("p1", self.now - 1)], "page2")],
            ("software", "page2"): [
                SourceFailure("monid", "timeout"),
                ([raw("p2", self.now - 2)], "page3"),
            ],
            ("software", "page3"): [([raw("p3", self.now - 3)], None)],
            ("Calendar", None): [([raw("c1", self.now - 4)], None)],
        })
        waits = []
        transport = PageRetry(inner, sleep=waits.append, clock=lambda: 0.0, deadline=100.0)
        rows = read_window(transport, self.channels, self.since, self.now)

        self.assertEqual(
            inner.calls,
            [
                ("software", None),
                ("software", "page2"),
                ("software", "page2"),
                ("software", "page3"),
                ("Calendar", None),
            ],
        )
        self.assertEqual(waits, [2.0])
        self.assertEqual(transport.failed, [])
        self.assertEqual([r["id"] for r in rows], ["reddit:p1", "reddit:p2", "reddit:p3", "reddit:c1"])

    def test_page_fails_three_times_records_channel_and_keeps_other_channel(self):
        self.seed()
        before = self.polling_and_feeds()
        inner = ScriptedTransport({
            ("software", None): [([raw("p1", self.now - 1)], "page2")],
            ("software", "page2"): [
                Unavailable("down 1"),
                SourceFailure("monid", "connection"),
                SourceFailure("monid", "timeout"),
            ],
            ("Calendar", None): [([raw("c1", self.now - 2)], None)],
        })
        waits = []
        transport = PageRetry(inner, sleep=waits.append, clock=lambda: 0.0, deadline=100.0)
        rows = read_window(transport, self.channels, self.since, self.now)

        self.assertEqual(
            inner.calls,
            [
                ("software", None),
                ("software", "page2"),
                ("software", "page2"),
                ("software", "page2"),
                ("Calendar", None),
            ],
        )
        self.assertEqual(waits, [2.0, 5.0])
        self.assertEqual(transport.failed, ["community:software"])
        self.assertEqual([r["id"] for r in rows], ["reddit:c1"])
        self.assertEqual(before, self.polling_and_feeds())

    def test_budget_and_key_failures_do_not_retry(self):
        for reason in ("budget", "key"):
            with self.subTest(reason=reason):
                calls = []
                waits = []

                def fail():
                    calls.append(1)
                    raise SourceFailure("monid", reason)

                with self.assertRaises(SourceFailure) as ctx:
                    retry_page(fail, sleep=waits.append, clock=lambda: 0.0, deadline=100.0)
                self.assertEqual(ctx.exception.reason, reason)
                self.assertEqual(len(calls), 1)
                self.assertEqual(waits, [])

    def test_non_oserror_passes_through_without_retry(self):
        calls = []
        waits = []

        def fail():
            calls.append(1)
            raise ValueError("bad payload")

        with self.assertRaises(ValueError):
            retry_page(fail, sleep=waits.append, clock=lambda: 0.0, deadline=100.0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(waits, [])

    def test_deadline_reached_stops_retry_immediately(self):
        calls = []
        waits = []

        def fail():
            calls.append(1)
            raise Unavailable("slow")

        with self.assertRaises(Unavailable):
            retry_page(fail, sleep=waits.append, clock=lambda: 98.0, deadline=100.0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(waits, [])

    def test_deadline_stops_second_retry_after_first_wait(self):
        calls = []
        waits = []
        times = iter([90.0, 95.0])

        def fail():
            calls.append(1)
            raise Unavailable("slow")

        with self.assertRaises(Unavailable):
            retry_page(fail, sleep=waits.append, clock=lambda: next(times), deadline=100.0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(waits, [2.0])

    def test_all_channels_failed_in_partial_mode_raises_with_all_ids(self):
        inner = ScriptedTransport({
            ("software", None): [SourceFailure("monid", "budget")],
            ("Calendar", None): [SourceFailure("monid", "key")],
        })
        waits = []
        transport = PageRetry(inner, sleep=waits.append, clock=lambda: 0.0, deadline=100.0)
        with self.assertRaises(WindowFailed) as ctx:
            read_window(transport, self.channels, self.since, self.now)

        self.assertEqual(str(ctx.exception), "every Reddit channel failed")
        self.assertEqual(transport.failed, ["community:software", "phrase:Calendar"])
        self.assertEqual(waits, [])

    def test_empty_channels_in_partial_mode_returns_empty(self):
        transport = PageRetry(ScriptedTransport({}), sleep=lambda _: None)
        self.assertEqual(read_window(transport, [], self.since, self.now), [])
        self.assertEqual(transport.failed, [])

    def test_transport_without_failed_stays_strict(self):
        inner = ScriptedTransport({
            ("software", None): [Unavailable("down")],
            ("Calendar", None): [([raw("c1", self.now - 1)], None)],
        })
        with self.assertRaises(WindowFailed):
            read_window(inner, self.channels, self.since, self.now)
        self.assertEqual(inner.calls, [("software", None)])

    def test_gone_applies_across_completed_channels_and_ignores_failed_channel(self):
        inner = ScriptedTransport({
            ("software", None): [([raw("keep", self.now - 1), raw("drop", self.now - 2)], None)],
            ("Calendar", None): [([raw("drop", self.now - 2, removed="moderator")], None)],
            ("Other", None): [([raw("keep", self.now - 1, removed="moderator")], "p2")],
            ("Other", "p2"): [SourceFailure("monid", "key")],
        })
        channels = [*self.channels, ("competitor:Other", "search", "Other")]
        transport = PageRetry(inner, sleep=lambda _: None)
        rows = read_window(transport, channels, self.since, self.now)

        self.assertEqual([r["id"] for r in rows], ["reddit:keep"])
        self.assertEqual(transport.failed, ["competitor:Other"])

    def test_token_loop_in_partial_mode_marks_channel_failed(self):
        inner = ScriptedTransport({
            ("software", None): [([raw("p1", self.now - 1)], "loop")],
            ("software", "loop"): [([raw("p1", self.now - 1)], "loop")],
            ("Calendar", None): [([raw("c1", self.now - 2)], None)],
        })
        transport = PageRetry(inner, sleep=lambda _: None)
        rows = read_window(transport, self.channels, self.since, self.now)

        self.assertEqual(transport.failed, ["community:software"])
        self.assertEqual([r["id"] for r in rows], ["reddit:c1"])

    def test_page_retry_forwards_transport_attributes(self):
        inner = ScriptedTransport({})
        transport = PageRetry(inner)
        self.assertEqual(transport.name, "monid")
        self.assertEqual(transport.last_source, "anyapi")
        self.assertFalse(transport.lagging)
        self.assertFalse(transport.last_lagging)
        self.assertTrue(transport.supports_search)
        inner.last_source = "litescrape"
        inner.last_lagging = True
        self.assertEqual(transport.last_source, "litescrape")
        self.assertTrue(transport.last_lagging)


if __name__ == "__main__":
    unittest.main()
