"""Offline regressions for the Monid reservation shared by Reddit and social."""
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from discover import db, social
from discover.__main__ import SOURCES, main, tagged
from discover.feed import Store
from discover.reddit_sources import Budget, MonidClient, MonidTransport, SourceFailure
from discover.social_schedule import Scheduler


NOW = datetime(2026, 12, 18, 23, 59, tzinfo=timezone.utc).timestamp()


class SharedBudgetTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.sqlite"
        self.now = NOW
        self.log = self.enterContext(redirect_stderr(StringIO()))

    def budget(self, conn, limit=0.0035):
        budget = Budget(conn, clock=lambda: self.now, limit_usd=limit)
        with conn:
            budget.setup()
        return budget

    def test_reddit_reserves_before_requests_and_social_waits_for_settlement(self):
        entered, release = Event(), Event()
        errors = []

        def reply(*args):
            entered.set()
            if not release.wait(5):
                raise TimeoutError
            return {"data": {"posts": []}}, 0

        def collect_reddit():
            try:
                with closing(db.connect(self.path)) as conn:
                    MonidTransport(Mock(run=reply), self.budget(conn)).community("saas")
            except Exception as error:
                errors.append(error)

        with closing(db.connect(self.path)) as conn:
            budget = self.budget(conn)
            paid = Mock()
            paid.run.return_value = {"data": {"posts": []}}, 1200
            worker = Thread(target=collect_reddit)
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(budget.spent(), 350)
                with self.assertRaises(SourceFailure) as denied:
                    social.search("threads", "CRM", paid, budget)
                self.assertEqual(denied.exception.reason, "budget")
                paid.run.assert_not_called()
            finally:
                release.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(budget.spent(), 0)
            social.search("threads", "CRM", paid, budget)
            self.assertEqual(budget.spent(), 1200)

    def test_settlement_uses_reservation_day_and_exhaustion_blocks_free_x(self):
        with closing(db.connect(self.path)) as conn:
            budget = self.budget(conn, limit=0.00035)
            day = budget.reserve(350)
            client = Mock()
            with self.assertRaises(SourceFailure) as denied:
                social.search("x", "CRM", client, budget)
            self.assertEqual(denied.exception.reason, "budget")
            client.run.assert_not_called()
            self.now += 120
            budget.settle(day, 350, 320)
            self.assertEqual(budget.spent(), 0)
            self.now -= 120
            self.assertEqual(budget.spent(), 320)

    def test_ambiguous_post_failure_keeps_reservation_and_sends_only_one_post(self):
        opener = Mock(side_effect=HTTPError("https://api.monid.ai/v1/run", 503, "Unavailable", {}, None))
        with closing(db.connect(self.path)) as conn:
            budget = self.budget(conn)
            transport = MonidTransport(MonidClient(key="fixture", opener=opener), budget)
            with self.assertRaises(SourceFailure) as failed:
                transport.community("saas")
            self.assertEqual(failed.exception.reason, "connection")
            self.assertEqual(budget.spent(), 350)
        opener.assert_called_once()

    def test_alert_is_shared_between_reddit_and_social_connections_and_resets(self):
        with closing(db.connect(self.path)) as conn:
            reddit = MonidTransport(Mock(), self.budget(conn, limit=0))
            with self.assertRaises(SourceFailure):
                reddit.community("saas")
        social.report_failure(self.path, "x", "budget", lambda: self.now)
        self.now += 120
        social.report_failure(self.path, "threads", "budget", lambda: self.now)
        alerts = [json.loads(line) for line in self.log.getvalue().splitlines()]
        self.assertEqual([(e["source"], e["day"]) for e in alerts],
                         [("reddit", "2026-12-18"), ("threads", "2026-12-19")])

    def test_missing_reddit_key_refunds_reservation_and_emits_event(self):
        opener = Mock()
        with closing(db.connect(self.path)) as conn:
            budget = self.budget(conn)
            reddit = MonidTransport(MonidClient(key="", opener=opener), budget)
            with self.assertRaises(SourceFailure) as denied:
                reddit.community("saas")
            self.assertEqual(denied.exception.reason, "key")
            self.assertEqual(budget.spent(), 0)
        opener.assert_not_called()
        entry = json.loads(self.log.getvalue())
        self.assertEqual((entry["eb_event"], entry["source"]), ("monid_key_rejected", "reddit"))


class CommandBudgetTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.sqlite"
        self.out = self.enterContext(redirect_stdout(StringIO()))
        self.log = self.enterContext(redirect_stderr(StringIO()))

    def invoke(self, *args):
        with patch("sys.argv", ["discover", "demo", "CRM", "--db", str(self.path), *args]):
            main()

    def test_once_respects_zero_dollar_limit_for_free_route(self):
        with patch.dict(os.environ, {"MONID_API_KEY": "fixture", "MONID_DAILY_USD": "0"}, clear=True), \
             patch("discover.social.MonidClient") as client:
            self.invoke("--sources", "x", "--once")
        client.return_value.run.assert_not_called()
        self.assertEqual(json.loads(self.out.getvalue())["items"], [])
        self.assertIn('"monid_daily_budget_reached"', self.log.getvalue())

    def test_initial_server_refresh_uses_schedule_and_respects_zero_dollar_limit(self):
        with patch.dict(os.environ, {"MONID_API_KEY": "fixture", "MONID_DAILY_USD": "0"}, clear=True), \
             patch("discover.social.MonidClient") as client, patch("discover.__main__.Thread"), \
             patch("discover.__main__.ThreadingHTTPServer"):
            self.invoke("--sources", "x")
        client.return_value.run.assert_not_called()
        with closing(db.connect(self.path)) as conn:
            self.assertEqual(conn.execute("SELECT phrase FROM social_phrases").fetchall(), [("CRM",)])
        self.assertIn('"monid_daily_budget_reached"', self.log.getvalue())

    def test_once_missing_key_keeps_social_items_and_refreshes_hn(self):
        store = Store(self.path)
        store.configure("demo", ["CRM"])
        old = dict(id="x:1", posted="2026-12-18T06:00:00+00:00", title="Old")
        new = dict(id="hn:2", posted="2026-12-18T07:00:00+00:00", title="New")
        store.refresh("demo", sources=[tagged(lambda p, t: [old], "x")])
        with patch.dict(os.environ, {}, clear=True), patch.dict(SOURCES, hn=lambda p, t: [new]):
            self.invoke("--sources", "x,hn", "--once")
        result = json.loads(self.out.getvalue())
        self.assertEqual([item["id"] for item in result["items"]], ["hn:2", "x:1"])
        self.assertIn('"monid_key_rejected"', self.log.getvalue())

    def test_initial_server_failure_keeps_items_from_an_earlier_one_shot_refresh(self):
        store = Store(self.path)
        store.configure("demo", ["CRM"])
        old = dict(id="x:1", posted="2026-12-18T06:00:00+00:00", title="Old")
        new = dict(id="hn:2", posted="2026-12-18T07:00:00+00:00", title="New")
        store.refresh("demo", sources=[tagged(lambda p, t: [old], "x")])
        with patch.dict(os.environ, {}, clear=True), patch.dict(SOURCES, hn=lambda p, t: [new]), \
             patch("discover.__main__.Thread"), patch("discover.__main__.ThreadingHTTPServer"):
            self.invoke("--sources", "x,hn")
        self.assertEqual([item["id"] for item in store.feed("demo")["items"]], ["hn:2", "x:1"])


class PartialRefreshTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.sqlite"
        self.log = self.enterContext(redirect_stderr(StringIO()))
        self.store = Store(self.path, account="ann")
        self.store.setup("demo", ["CRM", "ERP", "Billing"])
        items = [
            dict(id="x:1", posted="2026-12-18T05:00:00+00:00", matched_terms=["CRM"]),
            dict(id="x:2", posted="2026-12-18T06:00:00+00:00", matched_terms=["CRM", "ERP"]),
            dict(id="x:3", posted="2026-12-18T07:00:00+00:00", matched_terms=["Billing"]),
        ]
        self.store.refresh("demo", sources=[tagged(lambda p, t: items, "x")])

    def check_partial_refresh(self, source):
        hn = dict(id="hn:1", posted="2026-12-18T08:00:00+00:00")
        self.store.refresh("demo", sources=[tagged(source, "x"), tagged(lambda p, t: [hn], "hn")])
        items = self.store.feed("demo")["items"]
        self.assertEqual([(i["id"], i.get("matched_terms")) for i in items],
                         [("hn:1", None), ("x:3", ["Billing"]), ("x:2", ["ERP"])])
        self.assertIn('"monid_key_rejected"', self.log.getvalue())

    def test_scheduled_empty_phrase_replaces_old_matches_and_failed_phrase_keeps_its_matches(self):
        lookup = Mock(side_effect=[[], SourceFailure("monid", "key")])
        self.check_partial_refresh(Scheduler(self.path, "x", search=lookup).source())
        self.assertEqual([call.args for call in lookup.call_args_list], [("x", "CRM"), ("x", "ERP")])
        reader = Scheduler(self.path, "x", search=Mock(side_effect=AssertionError))
        self.assertEqual({i["id"] for i in reader.cached_feed("demo", ["CRM", "ERP", "Billing"], "ann")},
                         {"x:2", "x:3"})

    def test_once_empty_phrase_replaces_old_matches_and_failed_phrase_keeps_its_matches(self):
        run = Mock(side_effect=[({"posts": []}, 0), SourceFailure("monid", "key", billed=0)])
        with patch.dict(os.environ, {"MONID_DAILY_USD": "2"}), \
             patch("discover.social.MonidClient", return_value=Mock(run=run)):
            self.check_partial_refresh(social.source("x", self.path))
        self.assertEqual([call.args[2]["body"]["query"] for call in run.call_args_list], ["CRM", "ERP"])
