import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from discover import reddit_collect, reddit_sources
from discover.db import connect
from discover.free_check import FreeCheckRefused, FreeChecks, default_collectors
from discover.reddit_sources import LISTING, MonidClient, SourceFailure
from discover.test_free_check_run import FreeCheckCase


def listing_output(key, epoch, title="Can anyone recommend Calendar software?", sub="software"):
    return {
        "data": {
            "posts": [{
                "id": key,
                "createdUtc": epoch,
                "title": title,
                "selftext": "",
                "subreddit": sub,
                "permalink": f"/r/{sub}/comments/{key}/",
            }],
            "nextCursor": None,
        }
    }


def search_output(key, epoch, title="Can anyone recommend Calendar software?", sub="software"):
    when = datetime.fromtimestamp(epoch, timezone.utc).isoformat()
    return {
        "posts": [{
            "id": f"t3_{key}",
            "link": f"https://www.reddit.com/r/{sub}/comments/{key}/",
            "published_at": when,
            "title": title,
            "subreddit": sub,
        }]
    }


def threads_output(key, epoch, text="Can anyone recommend Calendar software?"):
    return {
        "data": {
            "posts": [{
                "id": key,
                "url": f"https://www.threads.net/@alice/post/{key}",
                "createdUtc": epoch,
                "text": text,
            }]
        }
    }


class FreeCheckResilienceTests(FreeCheckCase):
    def setUp(self):
        super().setUp()
        self.all_channels = [
            "community:software",
            "phrase:Calendar",
            "phrase:meeting notes",
            "competitor:Other Tool",
            "competitor:Third Tool",
        ]

    def row(self, check_id):
        with closing(connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return dict(db.execute("SELECT * FROM free_checks WHERE id=?", (check_id,)).fetchone())

    def polling_and_feeds(self):
        with closing(connect(self.path)) as db:
            return [
                line for line in db.iterdump()
                if ("collected_" in line and "collected_spend" not in line) or "feeds" in line
            ]

    def total_spend(self):
        with closing(connect(self.path)) as db:
            return db.execute("SELECT COALESCE(SUM(micro), 0) FROM collected_spend").fetchone()[0]

    def test_hn_succeeds_and_lemmy_fails_twice(self):
        lemmy_calls = []

        def lemmy_fail(*_):
            lemmy_calls.append(1)
            raise OSError("lemmy down")

        checks = self.engine({"hn": lambda *_: self.posts, "lemmy": lemmy_fail})
        view = self.finish(checks)

        self.assertEqual(len(lemmy_calls), 2)
        self.assertEqual(view["attempt"]["state"], "done")
        self.assertIsNone(view["attempt"]["error"])
        self.assertEqual(view["result"]["sources"], ["Hacker News"])
        self.assertEqual(view["result"]["failed_sources"], ["Lemmy"])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], ["Lemmy"])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], [])

    def test_default_reddit_page_retry_meters_both_tries_and_settles_spend(self):
        waits = []
        calls = []

        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            calls.append((endpoint, given))
            if endpoint == LISTING and len([c for c in calls if c[0] == LISTING]) == 1:
                raise SourceFailure("monid", "timeout", billed=300)
            if endpoint == LISTING:
                return listing_output("r1", self.now - 1), 350
            return {"posts": []}, 200

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("reddit",), sleep=waits.append, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Reddit"])
        self.assertEqual(view["result"]["failed_sources"], [])
        self.assertEqual([item["id"] for item in view["result"]["items"]], ["reddit:r1"])
        self.assertEqual(waits, [2.0])
        # 1 failed listing (300) + 1 succeeded listing (350) + 4 search channels (4 * 200 = 800) = 1450
        expected_calls = 6
        expected_micro = 300 + 350 + 4 * 200
        self.assertEqual(len(calls), expected_calls)
        reddit_cost = self.events.call_args.kwargs["cost"]["monid"]["reddit"]
        self.assertEqual(reddit_cost, {"calls": expected_calls, "micro_usd": expected_micro})
        self.assertEqual(self.total_spend(), expected_micro)
        stored_cost = json.loads(self.row(view["attempt"]["check_id"])["cost"])
        self.assertEqual(stored_cost["monid"]["reddit"], {"calls": expected_calls, "micro_usd": expected_micro})

    def test_reddit_one_channel_down_keeps_reddit_in_sources_and_uses_other_channel(self):
        self.profile["competitors"].clear()
        self.store.setup(self.product, ["Calendar"])

        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            if endpoint == LISTING:
                raise SourceFailure("monid", "timeout", billed=300)
            return search_output("fromphrase", self.now - 2), 200

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("reddit",), sleep=lambda _: None, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Reddit"])
        self.assertEqual(view["result"]["failed_sources"], [])
        self.assertEqual([item["id"] for item in view["result"]["items"]], ["reddit:fromphrase"])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], [])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], ["community:software"])

    def test_every_reddit_channel_down_while_hn_succeeds(self):
        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            raise SourceFailure("monid", "timeout", billed=100)

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("hn", "reddit"), sleep=lambda _: None, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            with patch("discover.free_check.feed.collect", return_value=self.posts):
                view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Hacker News"])
        self.assertEqual(view["result"]["failed_sources"], ["Reddit"])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], ["Reddit"])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], self.all_channels)
        self.assertEqual(json.loads(self.row(view["attempt"]["check_id"])["failed_sources"]), ["Reddit"])

    def test_every_reddit_channel_down_and_hn_down(self):
        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            raise SourceFailure("monid", "key", billed=0)

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("hn", "reddit"), sleep=lambda _: None, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            with patch("discover.free_check.feed.collect", side_effect=OSError("hn down")):
                view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "failed")
        self.assertEqual(view["attempt"]["error"], "source")
        self.assertIsNone(view["result"])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], ["Hacker News", "Reddit"])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], self.all_channels)
        self.assertEqual(json.loads(self.row(view["attempt"]["check_id"])["failed_sources"]), ["Hacker News", "Reddit"])

    def test_all_collectors_fail_skips_fit_logs_cost_and_keeps_prior_result(self):
        # First check succeeds so we can verify an earlier result stays visible on rerun failure.
        checks = self.engine({"hn": lambda *_: self.posts})
        prior = self.finish(checks)["result"]
        self.assertEqual(prior["seq"], 1)

        fit_calls = []

        class SpyFit:
            enabled = True
            provider = self.fit.provider

            def check_items(self, *args, **kwargs):
                fit_calls.append(1)
                return self.provider

        def fail_with_cost(product, settings, since, now, usage):
            usage["calls"] += 1
            usage["micro_usd"] += 500
            raise OSError("down")

        # Separate account with no prior result checks checks_used == 0.
        from discover.feed import Store
        from discover.profile import ProfileStore

        bob_store = Store(self.path, "bob")
        bob_store.setup(self.product, ["Calendar"])
        bob_profile = ProfileStore(self.path, "bob").confirm({
            "product": self.product, "description": "A shared calendar", "confirmed": True,
            "capabilities": [{"text": "Calendar", "source": "founder"}],
            "phrases": [{"text": "Calendar", "source": "founder"}],
            "communities": [{"text": "software", "source": "founder"}],
            "competitors": [],
        })
        failing = self.engine({"hn": fail_with_cost, "lemmy": fail_with_cost}, fit_check=SpyFit())
        bob_view = self.finish(failing, store=bob_store, profile=bob_profile)

        self.assertEqual(bob_view["attempt"]["state"], "failed")
        self.assertEqual(bob_view["attempt"]["error"], "source")
        self.assertEqual(fit_calls, [])
        self.assertEqual(failing.summary("bob", None)["checks_used"], 0)
        expected_cost = {"calls": 2, "micro_usd": 1000}
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], ["Hacker News", "Lemmy"])
        self.assertEqual(self.events.call_args.kwargs["cost"]["monid"]["hn"], expected_cost)
        self.assertEqual(self.events.call_args.kwargs["cost"]["monid"]["lemmy"], expected_cost)
        stored = self.row(bob_view["attempt"]["check_id"])
        self.assertEqual(json.loads(stored["cost"])["monid"]["hn"], expected_cost)
        self.assertEqual(json.loads(stored["failed_sources"]), ["Hacker News", "Lemmy"])

        # Now alice reruns with a changed term and all collectors fail; prior result stays shown.
        self.store.setup(self.product, ["changed term"])
        alice_view = self.finish(failing)
        self.assertEqual(alice_view["attempt"]["state"], "failed")
        self.assertEqual(alice_view["attempt"]["error"], "source")
        self.assertEqual(fit_calls, [])
        self.assertEqual(alice_view["result"]["check_id"], prior["check_id"])
        self.assertEqual(alice_view["result"]["sources"], ["Hacker News"])
        self.assertEqual(alice_view["result"]["failed_sources"], [])
        self.assertEqual(failing.summary("alice", None)["checks_used"], 1)

    def test_partial_success_uses_check_and_follows_rerun_rules(self):
        checks = self.engine({
            "hn": lambda *_: self.posts,
            "lemmy": lambda *_: (_ for _ in ()).throw(OSError("down")),
        })
        first = self.finish(checks)
        self.assertEqual(first["attempt"]["state"], "done")
        from discover.free_check import digest, snapshot

        same_digest = digest(snapshot(self.store, self.profile))
        self.assertEqual(checks.summary("alice", same_digest)["checks_used"], 1)
        self.assertEqual(checks.summary("alice", same_digest)["rerun"], "unavailable")
        with self.assertRaises(FreeCheckRefused) as ctx:
            checks.start("alice", self.store, self.profile)
        self.assertEqual(ctx.exception.code, "rerun_unavailable")

        self.store.setup(self.product, ["another phrase"])
        new_digest = digest(snapshot(self.store, self.profile))
        self.assertEqual(checks.summary("alice", new_digest)["rerun"], "available")
        second = self.finish(checks)
        self.assertEqual(second["result"]["seq"], 2)
        self.assertEqual(checks.summary("alice", new_digest)["checks_used"], 2)
        self.assertEqual(checks.summary("alice", new_digest)["rerun"], "used")
        with self.assertRaises(FreeCheckRefused) as ctx:
            checks.start("alice", self.store, self.profile)
        self.assertEqual(ctx.exception.code, "checks_used")

    def test_scoring_failure_logs_collection_cost(self):
        def collect_with_cost(product, settings, since, now, usage):
            usage["calls"] += 1
            usage["micro_usd"] += 250
            return self.posts

        self.fit.percentages = {"hn:one": None}
        checks = self.engine({"hn": collect_with_cost})
        view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "failed")
        self.assertEqual(view["attempt"]["error"], "scoring")
        expected = {"calls": 1, "micro_usd": 250}
        self.assertEqual(self.events.call_args.kwargs["cost"]["monid"]["hn"], expected)
        self.assertEqual(self.events.call_args.kwargs["cost"]["fit"], {"calls": 1})
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], [])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], [])
        stored = json.loads(self.row(view["attempt"]["check_id"])["cost"])
        self.assertEqual(stored["monid"]["hn"], expected)
        self.assertEqual(stored["fit"], {"calls": 1})

    def test_full_success_has_empty_failed_lists(self):
        checks = self.engine({"hn": lambda *_: self.posts, "lemmy": lambda *_: []})
        view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Hacker News", "Lemmy"])
        self.assertEqual(view["result"]["failed_sources"], [])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], [])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], [])

    def test_sqlite_migration_adds_failed_sources_once_on_construction(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy_path = Path(tmp) / "legacy.sqlite"
            with closing(connect(legacy_path)) as db, db:
                db.execute("""CREATE TABLE free_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL,
                    seq INTEGER NOT NULL CHECK (seq IN (1, 2)),
                    product TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, error TEXT,
                    started TEXT NOT NULL, finished TEXT, window_start TEXT, window_end TEXT,
                    sources TEXT, terms TEXT, items TEXT, qualifying INTEGER, unscored INTEGER,
                    outcome TEXT, drafts_used INTEGER NOT NULL DEFAULT 0, cost TEXT, UNIQUE(account, seq)
                )""")
                db.execute("""INSERT INTO free_checks
                    (account, seq, product, digest, state, started, finished, window_start, window_end,
                     sources, terms, items, qualifying, unscored, outcome)
                    VALUES ('alice', 1, 'Planner', 'abc', 'done', '2026-01-01T00:00:00+00:00',
                            '2026-01-01T00:01:00+00:00', '2025-12-02T00:00:00+00:00',
                            '2026-01-01T00:00:00+00:00', '["Hacker News"]', '["Calendar"]',
                            '[]', 0, 0, 'quiet')""")
            FreeChecks(legacy_path, {}, self.fit, lambda: self.now, self.jobs.append)
            checks = FreeChecks(legacy_path, {}, self.fit, lambda: self.now, self.jobs.append)
            with closing(connect(legacy_path)) as db:
                columns = [row[1] for row in db.execute("PRAGMA table_info(free_checks)")]
            self.assertIn("failed_sources", columns)
            self.assertEqual(checks.view("alice")["result"]["failed_sources"], [])

    def test_start_resets_failed_sources_before_no_report_failure(self):
        checks = self.engine({"hn": lambda *_: (_ for _ in ()).throw(OSError("down"))})
        first = self.finish(checks)
        self.assertEqual(first["attempt"]["error"], "source")
        self.assertEqual(json.loads(self.row(first["attempt"]["check_id"])["failed_sources"]), ["Hacker News"])

        self.fit.enabled = False
        second = self.finish(checks)
        self.assertEqual(second["attempt"]["check_id"], first["attempt"]["check_id"])
        self.assertEqual(second["attempt"]["error"], "scoring")
        self.assertIsNone(self.row(second["attempt"]["check_id"])["failed_sources"])
        self.assertEqual(self.events.call_args.kwargs["failed_sources"], [])
        self.assertEqual(self.events.call_args.kwargs["failed_channels"], [])

    def test_partial_check_leaves_polling_tables_and_feeds_unchanged(self):
        seed_transport = reddit_sources.MonidTransport()
        profile = dict(self.profile, phrases=[], competitors=[])
        with (patch.object(seed_transport, "community", return_value=([
                dict(id="saved", title="Saved post", selftext="", subreddit="software",
                     permalink="/r/software/comments/saved/", created_utc=self.now - 1,
                     removed_by_category=None),
            ], None)),
              closing(connect(self.path)) as db):
            reddit_collect.setup(db)
            reddit_collect.collect(db, "alice", profile, seed_transport, lambda: self.now)

        before = self.polling_and_feeds()

        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            if endpoint == LISTING:
                raise SourceFailure("monid", "timeout", billed=300)
            return search_output("p1", self.now - 1), 200

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("reddit", "lemmy"),
                lemmy_source=lambda *_: (_ for _ in ()).throw(OSError("down")),
                sleep=lambda _: None, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            view = self.finish(checks)

        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Reddit"])
        self.assertEqual(view["result"]["failed_sources"], ["Lemmy"])
        self.assertEqual(before, self.polling_and_feeds())

    def test_social_term_retries_without_whole_collector_retry(self):
        waits = []
        calls = []

        def fake_run(self_client, provider, endpoint, given, max_cost, *, retry_post=True):
            term = given["body"]["query"]
            calls.append(term)
            if term == "Calendar" and calls.count("Calendar") == 1:
                raise SourceFailure("monid", "timeout", billed=100)
            if term == "Calendar":
                return threads_output("123", self.now - 1), 350
            raise SourceFailure("monid", "timeout", billed=100)

        with patch.object(MonidClient, "run", new=fake_run):
            collectors = default_collectors(
                self.path, ("hn", "threads"), sleep=waits.append, clock=lambda: self.now,
            )
            checks = self.engine(collectors)
            with patch("discover.free_check.feed.collect", return_value=self.posts):
                view = self.finish(checks)

        # Term 1 ("Calendar"): 1 fail + 1 success (wait 2.0)
        # Term 2 ("meeting notes"): 3 tries (waits 2.0, 5.0), no whole-collector retry
        self.assertEqual(calls, ["Calendar", "Calendar", "meeting notes", "meeting notes", "meeting notes"])
        self.assertEqual(waits, [2.0, 2.0, 5.0])
        self.assertEqual(view["attempt"]["state"], "done")
        self.assertEqual(view["result"]["sources"], ["Hacker News"])
        self.assertEqual(view["result"]["failed_sources"], ["Threads"])
        threads_cost = self.events.call_args.kwargs["cost"]["monid"]["threads"]
        self.assertEqual(threads_cost, {"calls": 5, "micro_usd": 750})
        self.assertEqual(self.total_spend(), 750)


if __name__ == "__main__":
    unittest.main()
