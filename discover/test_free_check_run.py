import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from discover import events, fit, reddit_window, scoring
from discover.db import connect
from discover.feed import Store
from discover.fit_cache import FitCheck
from discover.fit_contract import FitCheckError, Requirement
from discover.free_check import WINDOW, FreeChecks, default_collectors
from discover.profile import ProfileStore


def post(key, epoch):
    return dict(id=f"hn:{key}", title="Can anyone recommend Calendar software?", url=f"https://example.com/{key}",
                platform="Hacker News", community="Ask HN", excerpt="", intent="request", matched_terms=[],
                posted=datetime.fromtimestamp(epoch, timezone.utc).isoformat())


class BatchFit:
    enabled = True
    provider = scoring.RuleProvider()

    def __init__(self):
        self.percentages = {}
        self.items = []

    def check_items(self, store, product, items, attempts):
        if attempts != 3:
            raise AssertionError("fit retry budget changed")
        self.items = [item["id"] for item in items]
        for item in items:
            percent = self.percentages.get(item["id"], 70)
            item["match"] = fit.unscored("no_requirements") if percent is None else {
                "state": "checked", "percentage": percent,
            }
        return {"calls": len(items)}


class FreeCheckCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "discover.sqlite"
        self.store = Store(self.path, "alice")
        self.product = "Planner"
        self.store.setup(self.product, [" Calendar ", "calendar", "meeting   notes"])
        self.profile = ProfileStore(self.path, "alice").confirm({
            "product": self.product, "description": "A shared calendar", "confirmed": True,
            "capabilities": [{"text": "Calendar", "source": "founder"}],
            "phrases": [{"text": "old phrase", "source": "founder"}],
            "communities": [{"text": "software", "source": "founder"}],
            "competitors": [{"text": name, "source": "founder"} for name in ("Other Tool", "Third Tool")],
        })
        self.now = 1_800_000_000
        self.posts = [post("one", self.now - 1)]
        self.fit = BatchFit()
        self.jobs = []
        self.checks = self.engine()
        logged = patch.object(events, "emit")
        self.events = logged.start()
        self.addCleanup(logged.stop)

    def engine(self, collectors=None, fit_check=None, runner=None, **options):
        if collectors is None:
            collectors = {"hn": lambda *_: self.posts}
        return FreeChecks(self.path, collectors, fit_check or self.fit, lambda: self.now,
                          self.jobs.append if runner is None else runner, **options)

    def finish(self, checks=None, *, store=None, profile=None):
        checks = checks or self.checks
        store = store or self.store
        profile = profile or self.profile
        checks.start(store.account, store, profile)
        self.jobs.pop(0)()
        return checks.view(store.account)


class FreeCheckRunTests(FreeCheckCase):
    def test_default_collectors_share_snapshot_and_cover_configured_sources(self):
        calls = []

        def plain(name):
            def collect(product, terms):
                calls.append((name, list(terms)))
                return [post("window-edge", self.now - WINDOW), post("outside", self.now - WINDOW - 1),
                        post("future", self.now + 1)] if name == "hn" else []
            return collect

        def reddit(transport, channels, since, now):
            calls.append(("reddit", channels))
            self.assertEqual((since, now), (self.now - WINDOW, self.now))
            return []

        def search(self, platform, term):
            calls.append((platform, term))
            return []

        with (patch("discover.free_check.feed.collect", side_effect=lambda p, t, f: plain("hn")(p, t)),
              patch.object(reddit_window, "read_window", side_effect=reddit),
              patch("discover.free_check.social.MonidSearch.__call__", new=search)):
            collectors = default_collectors(self.path, (
                "hn", "stackexchange", "lemmy", "reddit", "x", "threads", "linkedin", "g2",
            ), se_source=plain("stackexchange"), lemmy_source=plain("lemmy"))
            checks = self.engine(collectors)
            checks.start("alice", self.store, self.profile)
            self.store.setup(self.product, ["edited after start"])
            self.profile["competitors"].clear()
            self.jobs.pop()()
        terms = ["Calendar", "meeting notes"]
        self.assertEqual(calls[:3], [(name, terms) for name in ("hn", "stackexchange", "lemmy")])
        self.assertEqual(calls[3][1], [
            ("community:software", "community", "software"),
            ("phrase:Calendar", "search", "Calendar"),
            ("phrase:meeting notes", "search", "meeting notes"),
            ("competitor:Other Tool", "search", "alternative to Other Tool"),
            ("competitor:Third Tool", "search", "alternative to Third Tool"),
        ])
        self.assertEqual(calls[4:], [(name, term) for name in ("x", "threads", "linkedin") for term in terms]
                         + [("g2", "Other Tool"), ("g2", "Third Tool")])
        result = checks.view("alice")["result"]
        self.assertEqual(result["sources"], ["Hacker News", "Stack Exchange", "Lemmy", "Reddit",
                                             "X", "Threads", "LinkedIn", "G2"])
        self.assertEqual(result["terms"], terms)
        self.assertEqual([item["id"] for item in result["items"]], ["hn:window-edge"])
        self.assertEqual(self.store.feed(self.product)["items"], [])

    def test_top_twenty_match_then_age_and_outcome_threshold(self):
        self.posts = [post(key, self.now - key) for key in range(35)]
        self.fit.percentages = {item["id"]: 69 for item in self.posts}
        self.fit.percentages.update({"hn:30": 70, "hn:31": 80, "hn:32": 80})
        result = self.finish()["result"]
        self.assertEqual([item["id"] for item in result["items"]],
                         ["hn:31", "hn:32", "hn:30", *(f"hn:{n}" for n in range(17))])
        self.assertEqual((result["qualifying"], result["outcome"]), (3, "offer"))
        self.store.setup(self.product, ["another phrase"])
        self.fit.percentages["hn:30"] = 69
        result = self.finish()["result"]
        self.assertEqual((result["qualifying"], result["outcome"]), (2, "quiet"))

    def test_only_newest_sixty_request_candidates_are_scored(self):
        self.posts = [post(key, self.now - key) for key in reversed(range(65))]
        self.posts.append(dict(post("promotion", self.now), title="We launched Calendar"))
        result = self.finish()["result"]
        self.assertEqual(self.fit.items, [f"hn:{n}" for n in range(60)])
        self.assertEqual(len(result["items"]), 20)
        self.assertEqual(result["qualifying"], 60)

    def test_source_retry_and_scoring_failures_leave_first_check_available(self):
        errors = [OSError("unavailable"), OSError("unavailable"), OSError("try again"), self.posts]

        def source(*_):
            result = errors.pop(0)
            if isinstance(result, Exception):
                raise result
            return result

        checks = self.engine({"hn": source})
        self.assertEqual(self.finish(checks)["attempt"]["error"], "source")
        self.assertEqual(checks.summary("alice", None)["checks_used"], 0)
        self.fit.percentages = {"hn:one": None}
        self.assertEqual(self.finish(checks)["attempt"]["error"], "scoring")
        self.assertEqual(checks.summary("alice", None)["checks_used"], 0)
        self.assertEqual(errors, [])
        self.fit.percentages.clear()
        result = self.finish()["result"]
        self.assertEqual(result["seq"], 1)
        self.assertEqual(self.events.call_args.args, ("free_check_finished",))
        self.assertEqual(self.events.call_args.kwargs["cost"]["fit"], {"calls": 1})

    def test_exactly_half_checked_succeeds_and_fit_off_fails_even_when_empty(self):
        self.posts.append(post("two", self.now - 2))
        self.fit.percentages["hn:two"] = None
        result = self.finish()["result"]
        self.assertEqual((len(result["items"]), result["unscored"]), (1, 1))
        self.store.setup(self.product, ["more phrases"])
        self.posts.clear()
        self.fit.enabled = False
        self.assertEqual(self.finish()["attempt"]["error"], "scoring")
        self.fit.enabled = True
        result = self.finish()["result"]
        self.assertEqual((result["items"], result["unscored"], result["outcome"]), ([], 0, "quiet"))

    def test_real_fit_check_retries_and_reuses_cached_summary_with_confirmed_snapshot(self):
        class Model:
            model_id = "tested"
            calls = 0

            def check(self, title, excerpt, facts):
                self.calls += 1
                if self.calls < 3:
                    raise FitCheckError("unavailable")
                self_test.assertIn("Product description: A shared calendar", facts)
                return [Requirement("Calendar", "capability", True, "Calendar", "supported", "Capability: Calendar")]

        self_test = self
        model = Model()
        checks = self.engine(fit_check=FitCheck(scoring.RuleProvider(), model))
        checks.start("alice", self.store, self.profile)
        self.profile["description"] = "Changed after start"
        self.jobs.pop()()
        self.assertEqual(checks.view("alice")["result"]["items"][0]["match"]["percentage"], 100)
        self.assertEqual(model.calls, 3)
        self.profile["description"] = "A shared calendar"
        self.store.setup(self.product, ["new term"])
        self.assertEqual(self.finish(checks)["result"]["seq"], 2)
        self.assertEqual(model.calls, 3)
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM fit_matches").fetchone()[0], 1)
