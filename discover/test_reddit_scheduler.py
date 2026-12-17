"""Scheduler behavior with a fake clock and stub transports (#187)."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.error import HTTPError

from discover import feed, reddit_collect as rc, reddit_fetch
from discover.profile import ProfileStore
from discover.reddit_sources import ArcticShiftTransport, Failover, Health, JsonGetter, PageTransport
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
        return Source("arctic_shift", [raw("a1", NOW - 5000)])

    def status(self):
        with closing(sqlite3.connect(self.path)) as db:
            rc.setup(db)
            return {p["account"]: p for p in rc._status(db, self.path)["products"]}

    def test_two_accounts_are_collected_oldest_due_first_without_opt_in(self):
        order = []

        def factory(db, clock):
            order.append(None)
            return Source("arctic_shift", [raw("a1", NOW - 5000)])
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
            return Slow(self.clock, 700, "arctic_shift", [raw("a1", NOW - 5000)])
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
        down = Source("arctic_shift", [])
        down.fail = "connection"
        calls = []

        def factory(db, clock):
            calls.append(None)
            return down if len(calls) == 1 else Source("arctic_shift", [raw("a1", NOW - 5000)])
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

    def chain(self, opener, archive_posts=()):
        class Pages:
            def listings(self, phrases, communities):
                raise reddit_fetch.Unavailable("challenge", reason="challenge")

        def factory(db, clock):
            getter = JsonGetter(opener=opener, sleep=lambda s: None, clock=lambda: 0, jitter=lambda a, b: 0)
            return Failover([PageTransport(Pages()), ArcticShiftTransport(getter)], Health(db, clock), clock)
        return factory

    def test_an_archive_429_back_off_spares_the_next_product_for_the_hour(self):
        requests = []

        def opener(request, timeout):
            requests.append(request.full_url)
            raise HTTPError(request.full_url, 429, "slow down", {}, None)
        scheduler = self.scheduler(self.chain(opener))
        scheduler.step()
        self.assertEqual(len(requests), 1)
        self.assertEqual(self.status()["ann"]["state"], "unavailable")
        scheduler.step()
        self.assertEqual(len(requests), 1)  # bob's cycle sent nothing to the archive
        self.clock.now = NOW + 3601
        scheduler.step()
        self.assertEqual(len(requests), 2)

    def test_a_product_answered_only_by_the_archive_reports_that_source(self):
        body = json.dumps({"data": [dict(id="a1", title="A post", selftext="", subreddit="smallbusiness",
                                          permalink="/r/smallbusiness/comments/a1/x/", created_utc=NOW - 5000,
                                          removed_by_category=None)]}).encode()

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, limit):
                return body
        scheduler = self.scheduler(self.chain(lambda request, timeout: Response()))
        scheduler.step()
        scheduler.step()
        status = self.status()
        self.assertEqual((status["bob"]["source"], status["bob"]["state"]), ("arctic_shift", "ready"))
        self.assertEqual(status["ann"]["source"], "arctic_shift")


if __name__ == "__main__":
    unittest.main()
