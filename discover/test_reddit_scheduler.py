"""Scheduler behavior with a fake clock and stub transports (#187)."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.error import HTTPError

from discover import feed, reddit_collect as rc
from discover.profile import ProfileStore
from discover.reddit_sources import Budget, Failover, Health, MonidClient, MonidTransport
from discover.test_reddit_chain import NOW, Source, profile_data, raw


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


class Slow(Source):
    """A source whose every call takes `cost` seconds of the fake clock."""

    def __init__(self, clock, cost, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.clock, self.cost = clock, cost

    def _serve(self, kind, argument, token):
        self.clock.now += self.cost
        return super()._serve(kind, argument, token)


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "d.sqlite"
        self.clock, self.updates = Clock(), []
        for account in ("ann", "bob"):
            feed.Store(self.path, account=account).setup("Planner", ["scheduling tool"])
            ProfileStore(self.path, account).confirm(profile_data())

    def scheduler(self, factory=None):
        return rc.Scheduler(self.path, factory or self.factory, lambda a, p: self.updates.append((a, p)),
                            self.clock)

    def factory(self, db, clock):
        return Source("archive", [raw("a1", NOW - 5000)])

    def status(self):
        with closing(sqlite3.connect(self.path)) as db:
            rc.setup(db)
            return {p["account"]: p for p in rc._status(db, self.path)["products"]}

    def test_two_accounts_are_collected_oldest_due_first_without_opt_in(self):
        order = []

        def factory(db, clock):
            order.append(None)
            return Source("archive", [raw("a1", NOW - 5000)])
        scheduler = self.scheduler(factory)
        self.assertEqual(scheduler.step(), 2.0)
        self.clock.now += 2
        self.assertEqual(scheduler.step(), 2.0)
        self.assertEqual(len(order), 2)
        status = self.status()
        self.assertEqual((status["ann"]["started"], status["bob"]["started"]), (NOW, NOW + 2))
        self.assertEqual((status["ann"]["state"], status["bob"]["state"]), ("ready", "ready"))
        self.assertEqual(status["ann"]["duration"], 0)
        self.assertEqual(self.updates, [("ann", "Planner"), ("bob", "Planner")])

    def test_a_product_waits_for_its_interval_and_updates_fire_only_on_changes(self):
        scheduler = self.scheduler()
        scheduler.step()
        scheduler.step()
        self.updates.clear()
        self.assertEqual(scheduler.step(), 60)  # nothing due; idle caps the wait
        self.clock.now = NOW + 899
        self.assertEqual(scheduler.step(), 1)
        self.clock.now = NOW + 900
        self.assertEqual(scheduler.step(), 2.0)
        self.assertEqual(self.updates, [])  # the same posts again: nothing changed

    def test_a_slow_cycle_delays_the_next_product_but_every_start_keeps_the_interval(self):
        starts = {"ann": [], "bob": []}

        def factory(db, clock):
            return Slow(self.clock, 700, "archive", [raw("a1", NOW - 5000)])
        scheduler = self.scheduler(factory)
        while self.clock.now < NOW + 9000:
            wait = scheduler.step()
            with closing(sqlite3.connect(self.path)) as db:
                for account, started in db.execute("SELECT account, started FROM collected_status"):
                    if started not in starts[account]:
                        starts[account].append(started)
            self.clock.now += wait
        for account, moments in starts.items():
            self.assertGreaterEqual(len(moments), 2, account)
            self.assertTrue(all(b - a >= 900 for a, b in zip(moments, moments[1:])), moments)
        self.assertGreater(starts["bob"][0], starts["ann"][0])

    def test_a_failed_product_is_rescheduled_and_does_not_starve_the_next(self):
        down = Source("archive", [])
        down.fail = "connection"
        calls = []

        def factory(db, clock):
            calls.append(None)
            return down if len(calls) == 1 else Source("archive", [raw("a1", NOW - 5000)])
        scheduler = self.scheduler(factory)
        scheduler.step()
        status = self.status()
        self.assertEqual((status["ann"]["state"], status["ann"]["due"]), ("unavailable", NOW + 900))
        scheduler.step()
        self.assertEqual(self.status()["bob"]["state"], "ready")
        self.assertEqual(len(calls), 2)
        self.assertEqual(scheduler.step(), 60)
        self.assertEqual(len(calls), 2)  # neither is due again yet
        self.clock.now = NOW + 900
        scheduler.step()
        self.assertEqual(len(calls), 3)

    def chain(self, opener):
        def factory(db, clock):
            client = MonidClient(key="k", opener=opener, sleep=lambda s: None, clock=lambda: 0, jitter=lambda a, b: 0)
            return Failover([MonidTransport(client, Budget(db, clock))], Health(db, clock), clock)
        return factory

    def test_a_monid_429_back_off_spares_the_next_product_for_the_hour(self):
        sent = []

        def opener(request, timeout):
            sent.append(request.full_url)
            raise HTTPError(request.full_url, 429, "slow down", {}, None)
        scheduler = self.scheduler(self.chain(opener))
        scheduler.step()
        self.assertEqual(len(sent), 1)
        self.assertEqual(self.status()["ann"]["state"], "unavailable")
        scheduler.step()
        self.assertEqual(len(sent), 1)  # bob's cycle sent nothing to Monid
        self.clock.now = NOW + 3601
        scheduler.step()
        self.assertEqual(len(sent), 2)

    def test_the_production_shape_collects_and_records_spending(self):
        listing = {"status": "COMPLETED", "cost": {"value": 0.0003}, "output": {"data": {"nextCursor": None, "posts": [
            dict(id="a1", title="A post", selftext="", subreddit="smallbusiness",
                 permalink="/r/smallbusiness/comments/a1/x/", createdUtc=NOW - 5000, author="x")]}}}
        search = {"status": "COMPLETED", "cost": {"value": 0.00015}, "providerResponse": {"httpStatus": 200},
                  "output": {"posts": [dict(id="t3_s1", title="A scheduling tool?", subreddit="smallbusiness",
                                            link="https://www.reddit.com/r/smallbusiness/comments/s1/x/",
                                            published_at="2027-01-15T07:00:00+00:00", author="/u/x")]}}

        class Response:
            def __init__(self, body):
                self.body = json.dumps(body).encode()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, limit):
                return self.body

        def opener(request, timeout):
            return Response(search if json.loads(request.data)["provider"] == "litescrape" else listing)
        scheduler = self.scheduler(self.chain(opener))
        scheduler.step()
        scheduler.step()
        status = self.status()
        self.assertEqual((status["bob"]["source"], status["bob"]["state"]), ("monid", "ready"))
        self.assertEqual(status["ann"]["source"], "monid")
        with closing(sqlite3.connect(self.path)) as db:
            # two products, one community listing and one phrase search each
            self.assertEqual(db.execute("SELECT micro FROM collected_spend").fetchone()[0], 2 * (300 + 150))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM collected_posts WHERE id='reddit:s1'").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
