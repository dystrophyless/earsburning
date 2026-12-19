from contextlib import closing
from unittest.mock import patch

from discover import reddit_collect
from discover.db import connect
from discover.reddit import Unavailable
from discover.reddit_sources import MonidClient
from discover.reddit_window import WindowFailed, read_window
from discover.test_free_check_run import FreeCheckCase


def raw(key, epoch, body=""):
    return dict(id=key, title="Can anyone recommend Calendar software?", created_utc=epoch,
                selftext=body, subreddit="software", permalink=f"/r/software/comments/{key}/")


class Pages:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def _read(self, name, token):
        self.calls.append((name, token))
        answer = self.pages[name, token]
        if isinstance(answer, Exception):
            raise answer
        return answer

    community = search = _read


class RedditWindowTests(FreeCheckCase):
    def setUp(self):
        super().setUp()
        self.since = self.now - 30 * 86400
        self.channels = [("community:software", "community", "software"), ("phrase:Calendar", "search", "Calendar")]

    def polling_rows(self):
        with closing(connect(self.path)) as db:
            return [line for line in db.iterdump() if "collected_" in line and "collected_spend" not in line]

    def seed(self):
        pages = Pages({("software", None): ([raw("saved", self.now - 1)], None)})
        profile = dict(self.profile, phrases=[], competitors=[])
        with closing(connect(self.path)) as db:
            reddit_collect.setup(db)
            reddit_collect.collect(db, "alice", profile, pages, lambda: self.now)

    def test_window_pages_to_boundary_deduplicates_and_keeps_polling_tables(self):
        self.seed()
        before = self.polling_rows()
        pages = Pages({
            ("software", None): ([raw("future", self.now + 1), raw("one", self.now)], "page2"),
            ("software", "page2"): ([raw("edge", self.since), raw("tooearly", self.since - 1)], "skip"),
            ("Calendar", None): ([raw("one", self.now, "Useful excerpt")], None),
        })
        rows = read_window(pages, self.channels, self.since, self.now)
        self.assertEqual([r["id"] for r in rows], ["reddit:one", "reddit:edge"])
        self.assertEqual(rows[0]["channels"], ["community:software", "phrase:Calendar"])
        self.assertEqual(rows[0]["excerpt"], "Useful excerpt")
        self.assertEqual(pages.calls, [("software", None), ("software", "page2"), ("Calendar", None)])
        self.assertEqual(before, self.polling_rows())
        self.assertTrue(any("saved" in line for line in before))

    def test_first_and_partial_failure_abort_the_window_without_writes(self):
        self.seed()
        before = self.polling_rows()
        for name, pages in {
            "first": {("software", None): ([raw("one", self.now)], None),
                      ("Calendar", None): Unavailable("provider failure")},
            "partial": {("software", None): ([raw("one", self.now)], "again"),
                        ("software", "again"): Unavailable("provider failure")},
            "loop": {("software", None): ([raw("one", self.now)], "again"),
                     ("software", "again"): ([raw("one", self.now)], "again")},
        }.items():
            with self.subTest(name=name), self.assertRaises(WindowFailed):
                read_window(Pages(pages), self.channels, self.since, self.now)
        self.assertEqual(before, self.polling_rows())

    def test_default_transport_uses_shared_budget_and_logs_attempt_cost(self):
        from discover.free_check import default_collectors

        self.seed()
        before = self.polling_rows()

        def answer(client, provider, endpoint, given, price, *, retry_post):
            self.assertFalse(retry_post)
            output = {"posts": []} if provider == "litescrape" else {"data": {"posts": []}}
            return output, 100

        with patch.object(MonidClient, "run", answer):
            result = self.finish(self.engine(default_collectors(self.path, ["reddit"])))["result"]
        self.assertEqual(result["sources"], ["Reddit"])
        self.assertEqual(before, self.polling_rows())
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT micro FROM collected_spend").fetchone()[0], 500)
        self.assertEqual(self.events.call_args.kwargs["cost"]["monid"], {"reddit": {"calls": 5, "micro_usd": 500}})
