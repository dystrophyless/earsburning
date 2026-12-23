"""Reddit scheduler pause and key-fault behavior on SQLite (#350). No request leaves the process."""
from contextlib import closing
import io
import json
import logging
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

from discover import __main__ as server, db as database, feed, reddit_collect as rc, reddit_sources, worker
from discover.profile import ProfileStore
from discover.reddit_sources import Budget, Failover, Health, Hold, MonidClient, MonidTransport
from discover.test_reddit_chain import NOW, profile_data

MIDNIGHT = (NOW // 86400 + 1) * 86400
ACCOUNTS = ("ann", "bob", "cat")
PAUSED = "reddit provider paused reason=%s at=%d"
FAULT = "reddit provider key fault reason=%s at=%d"
RESUMED = "reddit provider resumed previous=%s at=%d"
CLAIM = "monid key alert claim failed error=OperationalError"


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


class Provider:
    """Stand-in for the Monid API; ``mode`` picks how it answers."""

    def __init__(self):
        self.mode, self.sent = "ok", 0

    def __call__(self, request, timeout):
        self.sent += 1
        if self.mode in ("401", "402", "429"):
            raise HTTPError(request.full_url, int(self.mode), "no", {}, None)
        if self.mode == "timeout":
            raise TimeoutError()
        if self.mode == "connection":
            raise URLError("down")
        if self.mode == "unreadable":
            return io.BytesIO(b"nope")
        output = {"posts": []}
        if json.loads(request.data)["provider"] == "anyapi":
            output = {"data": {"posts": [{
                "id": "a1", "createdUtc": NOW - 5000, "title": "Planner", "selftext": "",
                "subreddit": "saas", "permalink": "/r/saas/comments/a1/planner/"}]}}
        return io.BytesIO(json.dumps({"status": "COMPLETED", "output": output}).encode())


class Capture(logging.Handler):
    """Warnings from every logger, plus the info lines of ``discover.reddit``."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        if record.levelno >= logging.WARNING or record.name == "discover.reddit":
            self.lines.append(record.getMessage())


class RedditPauseTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "d.sqlite"
        self.enterContext(mock.patch.dict(os.environ))
        for name in ("MONID_API_KEY", "MONID_SECRET_ID", "MONID_DAILY_USD", "EB_MANAGED_SCHEMA", "QUEUE_URL",
                     "STRIPE_SECRET_KEY", "OPENROUTER_API_KEY"):
            os.environ.pop(name, None)
        self.events = []
        self.enterContext(mock.patch("discover.events.emit",
                                     lambda name, **fields: self.events.append(name)))
        self.log = Capture()
        root, reddit = logging.getLogger(), logging.getLogger("discover.reddit")
        level = reddit.level
        reddit.setLevel(logging.INFO)
        root.addHandler(self.log)
        self.addCleanup(root.removeHandler, self.log)
        self.addCleanup(reddit.setLevel, level)
        reddit_sources._KEYS.clear()
        self.addCleanup(reddit_sources._KEYS.clear)
        self.clock, self.provider, self.key = Clock(), Provider(), "k"
        for account in ACCOUNTS:
            feed.Store(self.path, account=account).setup("Planner", ["scheduling tool"])
            ProfileStore(self.path, account).confirm(profile_data())

    def factory(self, db, clock):
        client = MonidClient(key=self.key, opener=self.provider, sleep=lambda s: None, jitter=lambda a, b: 0)
        return Failover([MonidTransport(client, Budget(db, clock))], Health(db, clock), clock)

    def step(self):
        """One step of a new scheduler, as after a restart."""
        return rc.Scheduler(self.path, self.factory, None, self.clock).step()

    def run_for(self, seconds, every=60):
        for _ in range(seconds // every):
            self.step()
            self.clock.now += every

    def hold(self):
        with closing(database.connect(self.path)) as db:
            return Hold(db, self.clock).current()

    def stored(self, account):
        with closing(database.connect(self.path)) as db:
            return [p["id"] for p in rc.posts(db, account, "Planner")]

    def key_events(self):
        return self.events.count("monid_key_rejected")

    def test_a_zero_limit_sends_nothing_and_says_so_once(self):
        os.environ["MONID_DAILY_USD"] = "0"
        built = []
        scheduler = rc.Scheduler(self.path, lambda *a: built.append(a), None, self.clock)
        self.assertEqual(scheduler.step(), 60)
        self.run_for(7200)
        self.assertEqual((built, self.provider.sent, self.events), ([], 0, []))
        self.assertEqual(self.log.lines, [PAUSED % ("limit_zero", NOW)])

    def test_a_reached_limit_waits_for_the_next_utc_day(self):
        os.environ["MONID_DAILY_USD"] = "0.0006"
        self.step()
        self.step()
        sent = self.provider.sent
        self.run_for(MIDNIGHT - self.clock.now, every=600)
        self.assertEqual(self.provider.sent, sent)
        self.assertEqual(self.log.lines, [PAUSED % ("daily_limit", NOW)])
        self.clock.now = MIDNIGHT
        self.step()
        self.assertGreater(self.provider.sent, sent)
        self.assertEqual(self.log.lines[1:], [RESUMED % ("daily_limit", MIDNIGHT)])
        self.assertEqual(self.events, ["monid_daily_budget_reached"])

    def test_a_raised_limit_resumes_the_same_day(self):
        os.environ["MONID_DAILY_USD"] = "0.0006"
        self.step()
        self.step()
        sent = self.provider.sent
        os.environ["MONID_DAILY_USD"] = "2"
        self.clock.now += 60
        self.step()
        self.assertGreater(self.provider.sent, sent)
        self.assertEqual(self.log.lines, [PAUSED % ("daily_limit", NOW), RESUMED % ("daily_limit", NOW + 60)])
        self.assertIsNone(self.hold())

    def test_an_empty_wallet_is_checked_hourly_and_keeps_posts(self):
        self.step()
        self.assertEqual(self.stored("ann"), ["reddit:a1"])
        self.provider.mode, self.provider.sent = "402", 0
        self.clock.now += 60
        paused = self.clock.now
        self.run_for(3 * 3600)
        self.assertEqual(self.provider.sent, 3)
        self.assertEqual(self.log.lines, [PAUSED % ("wallet_empty", paused)])
        self.assertEqual(self.stored("ann"), ["reddit:a1"])
        self.provider.mode = "ok"
        resumed = self.clock.now
        self.run_for(180)
        self.assertEqual(self.log.lines[1:], [RESUMED % ("wallet_empty", resumed)])
        for account in ACCOUNTS:
            self.assertEqual(self.stored(account), ["reddit:a1"])

    def test_a_step_waits_until_the_next_check(self):
        self.provider.mode = "402"
        self.step()
        self.clock.now += 3590
        self.assertEqual(self.step(), 10)

    def test_a_rejected_key_warns_once_and_alarms_once_a_day(self):
        self.provider.mode = "401"
        times = range(NOW, NOW + 48 * 3600, 3600)
        self.run_for(48 * 3600, every=600)
        self.assertEqual(self.provider.sent, len(times))
        self.assertEqual(self.key_events(), len({t // 86400 for t in times}))
        self.assertEqual(self.log.lines, [FAULT % ("key_rejected", NOW)])

    def test_each_change_of_cause_logs_one_line(self):
        self.provider.mode = "402"
        self.step()
        os.environ["MONID_DAILY_USD"] = "0"
        self.clock.now += 60
        self.run_for(60)
        del os.environ["MONID_DAILY_USD"]
        self.key = ""
        fault = self.clock.now
        self.run_for(120)
        self.key, self.provider.mode = "k", "ok"
        self.clock.now = fault + 3600
        self.run_for(120)
        self.assertEqual(self.log.lines, [
            PAUSED % ("wallet_empty", NOW), PAUSED % ("limit_zero", NOW + 60),
            FAULT % ("key_missing", fault), RESUMED % ("key_missing", fault + 3600)])

    def test_transient_failures_warn_without_a_hold(self):
        for mode in ("timeout", "connection", "429", "unreadable"):
            with self.subTest(mode=mode):
                self.provider.mode, self.log.lines = mode, []
                self.step()
                self.assertIsNone(self.hold())
                self.assertTrue(any("reddit request failed" in line for line in self.log.lines))
                self.assertTrue(any("reddit cycle failed" in line for line in self.log.lines))
                self.assertFalse(any("reddit provider" in line for line in self.log.lines))
                self.clock.now += 3600

    def test_a_transient_failure_during_a_check_keeps_the_hold(self):
        self.provider.mode = "402"
        self.step()
        for mode in ("timeout", "connection", "429", "unreadable"):
            with self.subTest(mode=mode):
                self.clock.now += 3600
                self.provider.mode, self.provider.sent, self.log.lines = mode, 0, []
                self.step()
                self.assertEqual(self.provider.sent, 1)
                self.assertEqual(self.hold(), ("wallet_empty", self.clock.now + 3600, 2_000_000))
                self.assertTrue(any("reddit request failed" in line for line in self.log.lines))
                self.assertFalse(any("reddit provider" in line for line in self.log.lines))

    def missing_secret(self):
        os.environ["MONID_SECRET_ID"] = "secret"
        self.enterContext(mock.patch("discover.aws_secrets.Client", side_effect=RuntimeError("no aws")))
        return self.enterContext(mock.patch("urllib.request.OpenerDirector.open",
                                            side_effect=AssertionError("a request was sent")))

    def start_worker(self):
        os.environ.update(EB_DATABASE_URL=str(self.path), QUEUE_URL="queue", EB_COLLECTION_SOURCES="reddit")
        stopped = worker.Event()
        stopped.set()
        with mock.patch("sys.argv", ["worker"]), mock.patch.object(worker.WorkQueue, "connect"), \
                mock.patch.object(worker, "Event", return_value=stopped), \
                mock.patch.object(worker.signal, "signal"), mock.patch.object(worker, "start_reddit"):
            worker.main()
        del os.environ["QUEUE_URL"]

    def start_server(self):
        argv = ["discover", "--db", str(self.path), "--auth", "--sources", "reddit", "--port", "0"]
        with mock.patch("sys.argv", argv), mock.patch.object(server, "ThreadingHTTPServer") as http, \
                mock.patch.object(server, "Thread"), mock.patch.dict(server.SOURCES), \
                mock.patch("sys.stdout", io.StringIO()):
            http.return_value.__enter__.return_value.server_port = 1
            server.main()

    def test_a_missing_key_across_startups_warns_once_and_alarms_once_a_day(self):
        opened = self.missing_secret()
        with mock.patch("time.time", self.clock):
            for day, start in enumerate((self.start_worker, self.start_server, self.start_worker,
                                         self.start_server)):
                self.clock.now = NOW if day < 2 else MIDNIGHT + 60
                reddit_sources._KEYS.clear()
                start()
                scheduler = rc.Scheduler(self.path, clock=self.clock)
                scheduler.step()
                self.clock.now += 3600
                scheduler.step()
                self.assertEqual(self.key_events(), day // 2 + 1)
        opened.assert_not_called()
        self.assertEqual(self.log.lines, [FAULT % ("key_missing", NOW)])
        self.assertEqual(self.events.count("source_secret_missing"), 4)

    def failing_claim(self):
        return mock.patch.object(Budget, "claim", side_effect=sqlite3.OperationalError("private detail"))

    def test_a_failed_claim_at_startup_delays_the_alarm(self):
        self.missing_secret()
        with self.failing_claim():
            server.check_tokens(["reddit"], os.environ, self.path)
        self.assertEqual((self.key_events(), self.log.lines), (0, [CLAIM]))
        server.check_tokens(["reddit"], os.environ, self.path)
        server.check_tokens(["reddit"], os.environ, self.path)
        self.assertEqual(self.key_events(), 1)

    def test_a_failed_claim_during_collection_delays_the_alarm(self):
        self.key = ""
        with self.failing_claim():
            self.step()
        self.assertEqual(self.key_events(), 0)
        self.assertEqual(self.log.lines, [CLAIM, FAULT % ("key_missing", NOW)])
        for _ in range(2):
            self.clock.now += 3600
            self.step()
        self.assertEqual(self.key_events(), 1)
        self.assertEqual(len(self.log.lines), 2)


if __name__ == "__main__":
    unittest.main()
