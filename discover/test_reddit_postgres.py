"""Reddit provider health and pause state on PostgreSQL (#350).

Skipped unless EB_TEST_DATABASE_URL names a disposable database. No request leaves the process.
"""
from contextlib import closing
import io
import json
from threading import Event, Thread
import time
import unittest
from urllib.error import HTTPError

from discover import db as database, feed, reddit_collect as rc
from discover.profile import ProfileStore
from discover.reddit_sources import Failover, Health, MonidClient, MonidTransport, Budget
from discover.test_postgres import close_idle_connections
from discover.test_reddit_chain import NOW, profile_data
from discover.test_signup_slots import postgres_path


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


class Provider:
    """Stand-in for the Monid API: an empty wallet until ``paid`` is set."""

    def __init__(self):
        self.paid, self.sent = False, 0

    def __call__(self, request, timeout):
        self.sent += 1
        if not self.paid:
            raise HTTPError(request.full_url, 402, "payment required", {}, None)
        output = {"posts": []}
        if json.loads(request.data)["provider"] == "anyapi":
            output = {"data": {"posts": [{
                "id": "a1", "createdUtc": NOW - 5000, "title": "Planner", "selftext": "",
                "subreddit": "saas", "permalink": "/r/saas/comments/a1/planner/"}]}}
        return io.BytesIO(json.dumps({"status": "COMPLETED", "output": output}).encode())


class Held:
    """A connection whose transaction stays open until ``release`` is set."""

    def __init__(self, db):
        self.db, self.inside, self.release = db, Event(), Event()

    def execute(self, sql, params=()):
        return self.db.execute(sql, params)

    def __enter__(self):
        self.db.__enter__()
        return self

    def __exit__(self, *error):
        self.inside.set()
        self.release.wait(10)
        return self.db.__exit__(*error)


class RedditPostgresTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(close_idle_connections)
        close_idle_connections()
        self.path = postgres_path(self)
        self.clock = Clock()

    def connect(self, **options):
        db = database.connect(self.path, **options)
        self.addCleanup(db.close)
        return db

    def health(self):
        db = self.connect()
        health = Health(db, self.clock)
        health.setup()
        db.commit()
        return db, health

    def test_two_failures_are_counted_with_the_latest_reason(self):
        _, health = self.health()
        health.failed("monid", "429")
        self.clock.now += 5
        health.failed("monid", "key")
        row, = health.rows()
        self.assertEqual((row["failures"], row["reason"], row["failure"], row["backoff_until"]),
                         (2, "key", NOW + 5, NOW + 3600))

    def test_a_scheduler_step_survives_an_empty_wallet_and_collects_after_it(self):
        feed.Store(self.path, account="ann").setup("Planner", ["scheduling tool"])
        ProfileStore(self.path, "ann").confirm(profile_data())
        provider = Provider()

        def factory(db, clock):
            client = MonidClient(key="k", opener=provider, sleep=lambda s: None, jitter=lambda a, b: 0)
            return Failover([MonidTransport(client, Budget(db, clock))], Health(db, clock), clock)

        scheduler = rc.Scheduler(self.path, factory, None, self.clock)
        scheduler.step()
        self.assertGreater(provider.sent, 0)
        provider.paid = True
        self.clock.now += 3700
        scheduler.step()
        with closing(database.connect(self.path)) as db:
            self.assertEqual([p["id"] for p in rc.posts(db, "ann", "Planner")], ["reddit:a1"])

    def race(self, operation):
        """Run ``operation(db)`` on two connections, the second while the first is still uncommitted."""
        first, second = Held(self.connect()), self.connect()
        watcher = self.connect(isolation_level=None)
        pid = second.execute("SELECT pg_backend_pid()").fetchone()[0]
        second.commit()
        results = [None, None]

        def run(index, db):
            results[index] = operation(db)

        threads = [Thread(target=run, args=(0, first), daemon=True), Thread(target=run, args=(1, second), daemon=True)]
        threads[0].start()
        try:
            self.assertTrue(first.inside.wait(10))
            threads[1].start()
            deadline = time.monotonic() + 8
            while watcher.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid=?",
                                  (pid,)).fetchone()[0] != "Lock":
                self.assertLess(time.monotonic(), deadline, "the second writer never waited")
                time.sleep(0.02)
        finally:
            first.release.set()
            for thread in threads:
                if thread.ident is not None:
                    thread.join(10)
        return results

    def test_two_writers_log_each_transition_once(self):
        from discover.reddit_sources import Hold
        db, _ = self.health()
        steps = (
            (lambda c: Hold(c, self.clock).enter("wallet_empty", NOW + 3600, 5),
             "INFO:discover.reddit:reddit provider paused reason=wallet_empty at=%d" % NOW),
            (lambda c: Hold(c, self.clock).enter("key_missing", NOW + 3600, 5),
             "WARNING:discover.reddit:reddit provider key fault reason=key_missing at=%d" % NOW),
            (lambda c: Hold(c, self.clock).clear("key_missing"),
             "INFO:discover.reddit:reddit provider resumed previous=key_missing at=%d" % NOW),
        )
        for operation, line in steps:
            with self.subTest(line=line), self.assertLogs("discover.reddit", "DEBUG") as log:
                self.race(operation)
                self.assertEqual(log.output, [line])
        self.assertIsNone(Hold(db, self.clock).current())

    def test_claim_succeeds_once_when_due(self):
        from discover.reddit_sources import Hold
        db, _ = self.health()
        hold = Hold(db, self.clock)
        with self.assertLogs("discover.reddit", "INFO"):
            hold.enter("wallet_empty", NOW + 3600, 5)
        self.assertFalse(hold.claim())
        self.clock.now = NOW + 3600
        self.assertEqual(self.race(lambda c: Hold(c, self.clock).claim()), [True, False])
        self.assertEqual(hold.current(), ("wallet_empty", NOW + 7200, 5))
        self.assertFalse(hold.claim())


if __name__ == "__main__":
    unittest.main()
