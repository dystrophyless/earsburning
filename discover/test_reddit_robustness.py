"""Truncated bodies must not kill the scheduler; live-check sends a real request per line (#187)."""
from http.client import IncompleteRead
from pathlib import Path
import tempfile
import threading
import time
import unittest

from discover import feed, reddit_collect as rc, reddit_fetch
from discover.profile import ProfileStore
from discover.reddit_sources import ArcticShiftTransport, Failover, Health, JsonGetter, PageTransport
from discover.test_reddit_chain import NOW, profile_data


class Truncated:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit):
        raise IncompleteRead(b'{"data": [')


class Challenged:
    def listings(self, phrases, communities):
        raise reddit_fetch.Unavailable("challenge", reason="challenge")


class RobustnessTests(unittest.TestCase):
    def test_scheduler_survives_a_truncated_archive_body(self):
        path = str(Path(self.enterContext(tempfile.TemporaryDirectory())) / "d.sqlite")
        feed.Store(path, account="ann").setup("Planner", ["scheduling tool"])
        ProfileStore(path, "ann").confirm(profile_data())

        def factory(db, clock):
            getter = JsonGetter(opener=lambda request, timeout: Truncated(), sleep=lambda s: None,
                                clock=lambda: 0, jitter=lambda a, b: 0)
            return Failover([PageTransport(Challenged()), ArcticShiftTransport(getter)], Health(db, clock), clock)
        scheduler = rc.Scheduler(path, factory, clock=lambda: NOW, idle=0.01, gap=0.01)
        stop = threading.Event()
        thread = threading.Thread(target=scheduler.run, args=(stop,), daemon=True)
        with self.assertLogs("discover.reddit", "WARNING"):
            thread.start()
            time.sleep(0.5)
            self.assertTrue(thread.is_alive())
            stop.set()
            thread.join(2)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT state, due, started FROM collected_status").fetchone(),
                             ("unavailable", NOW + 900, NOW))

    def test_a_step_error_does_not_end_run(self):
        scheduler = rc.Scheduler("x", idle=0.01, clock=lambda: NOW)
        calls, stop = [], threading.Event()

        def step():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            stop.set()
            return 0
        scheduler.step = step
        with self.assertLogs("discover.reddit", "WARNING") as logs:
            scheduler.run(stop)
        self.assertEqual(len(calls), 2)
        self.assertIn("RuntimeError", logs.output[0])

    def test_live_check_sends_a_real_request_for_every_line(self):
        sent = []

        class Pages:
            def listings(self, phrases, communities):
                sent.append(1)
                raise reddit_fetch.Unavailable("challenge", reason="challenge")
        lines = rc.live_check("saas", "crm", [lambda: PageTransport(Pages()), lambda: ArcticShiftTransport(
            JsonGetter(opener=lambda r, timeout: Truncated(), sleep=lambda s: None, clock=lambda: 0,
                       jitter=lambda a, b: 0))])
        self.assertEqual(len(sent), 2)
        self.assertEqual([(line["source"], line["page"], line["reason"]) for line in lines], [
            ("pages", "community", "challenge"), ("pages", "search", "challenge"),
            ("arctic_shift", "community", "connection"), ("arctic_shift", "search", "connection")])

    def test_live_check_with_default_classes_makes_real_requests(self):
        from unittest import mock
        sent = []

        class Pages:
            def listings(self, phrases, communities):
                sent.append("pages")
                raise reddit_fetch.Unavailable("challenge", reason="challenge")

        def opener(request, timeout):
            sent.append("archive")
            return Truncated()
        getter = lambda: JsonGetter(opener=opener, sleep=lambda s: None, clock=lambda: 0,  # noqa: E731
                                    jitter=lambda a, b: 0)
        with mock.patch.object(rc, "PageTransport", lambda: PageTransport(Pages())), \
                mock.patch.object(rc, "ArcticShiftTransport", type("A", (ArcticShiftTransport,), {
                    "__init__": lambda self: ArcticShiftTransport.__init__(self, getter())})):
            lines = rc.live_check("saas", "crm")
        self.assertEqual(len(sent), 2 + 2 * 2)  # two page requests, two archive lines with one retry each
        self.assertFalse(any(str(line["reason"]).startswith("error:") for line in lines))
        self.assertEqual([line["reason"] for line in lines], ["challenge", "challenge", "connection", "connection"])

    def test_a_non_network_error_reports_its_own_reason(self):
        class Broken:
            name = "broken"

            def community(self, name, token=None):
                raise TypeError("bug")
            search = community
        lines = rc.live_check("a", "b", [Broken()])
        self.assertEqual({line["reason"] for line in lines}, {"error:TypeError"})


if __name__ == "__main__":
    unittest.main()
