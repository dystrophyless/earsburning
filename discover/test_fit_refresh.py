import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import patch

from discover import db as database
from discover import fit, scoring, test_postgres
from discover.__main__ import refresh_all
from discover.feed import Store
from discover.fit_cache import FitCheck
from discover.fit_contract import FitCheckError, Requirement, validate_response
from discover.profile import ProfileStore
from discover.test_scoring import Fake, post, profile_data


PRODUCT = "Planner"
CAPABILITIES = ("Calendar", "Exports", "Alerts", "Analytics")
SECRET = "sentinel-api-key"


class FakeClient:
    model_id = "fake/fit"

    def __init__(self, answer=lambda *_: []):
        self.answer = answer
        self.calls = []

    def check(self, title, excerpt, facts):
        self.calls.append((title, excerpt, facts))
        return self.answer(title, excerpt, facts)


def profile_for(store, **changes):
    data = profile_data()
    data["capabilities"] = [dict(text=name, source="founder") for name in CAPABILITIES]
    data.update(changes)
    return ProfileStore(store.path, store.account).confirm(data)


def setup_store(path, account="owner", **changes):
    store = Store(path, account)
    profile_for(store, **changes)
    store.setup(PRODUCT, [account])
    return store


def support(quote, fact=None):
    return Requirement(quote, "capability", True, quote, "supported", fact or f"Capability: {quote}")


def price(quote):
    return Requirement("budget", "price", False, quote, "supported", "Plan: Pro: $29/month")


class RequestProvider(Fake):
    def score(self, profile, item):
        score = {"absent": None, "below": 0.3999, "threshold": 0.4}.get(item["id"], 0.95)
        if score is None:
            raise scoring.ScoreError("no decision")
        return scoring.Score(score, 0.1)


class FitRefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "discover.sqlite"
        self.store = setup_store(self.path)
        self.provider = RequestProvider()
        self.client = FakeClient()
        self.match = FitCheck(self.provider, self.client)

    def refresh(self, *items, store=None, **options):
        store = store or self.store
        store.refresh(PRODUCT, sources=[lambda *_: items], scorer=scoring.scorer(self.provider),
                      fit_check=self.match, **options)

    def shown(self, store=None, match=None):
        store = store or self.store
        return (match or self.match).annotate(store, store.feed(PRODUCT))["items"]

    def cache(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT account, post, summary FROM fit_matches ORDER BY account, post").fetchall()

    def test_gate_uses_request_signal_and_checks_each_id_once(self):
        posts = [dict(post(key, key), id=key) for key in ("threshold", "below", "absent")]
        self.refresh(*posts, posts[0])
        self.assertEqual([title for title, *_ in self.client.calls], ["threshold"])
        got = {item["id"]: (item["fit"]["verdict"], item["match"]["state"]) for item in self.shown()}
        self.assertEqual(got, {
            "threshold": ("no_fit", "no_requirements"),
            "below": ("no_fit", "not_checked"),
            "absent": ("unknown", "not_checked"),
        })
        self.assertEqual(len(self.cache()), 1)
        self.refresh(*posts)
        self.assertEqual(len(self.client.calls), 1)

    def test_budget_rules_survive_field_join_and_url_query_removal(self):
        cases = {
            "joined": ("   Please recommend Calendar, Exports, Alerts and Analytics within our budget",
                       "$10 per month", "budget\n\n$10", "$10",
                       "   Please recommend Calendar, Exports, Alerts and Analytics within our budget",
                       "$10 per month"),
            "hidden": ("Please recommend Calendar, Exports, Alerts and Analytics",
                       "See https://example.test/ref?cost=under$10 please", "under$10", "under$10",
                       "Please recommend Calendar, Exports, Alerts and Analytics",
                       "See https://example.test/ref please"),
            "shifted": ("Please recommend Calendar, Exports, Alerts and Analytics",
                        "See https://example.test/ref?extra=verylong under $10", "under $10", "under $10",
                        "Please recommend Calendar, Exports, Alerts and Analytics",
                        "See https://example.test/ref under $10"),
        }
        profile = ProfileStore(self.path, self.store.account).get()
        reason = "The post's budget is below the cheapest plan ($29/month)."
        for key, (title, excerpt, trigger, quote, sent_title, sent_excerpt) in cases.items():
            with self.subTest(key=key):
                item = post(key, title, excerpt)
                self.client.answer = lambda *_: [*(support(name) for name in CAPABILITIES),
                                                  price(quote), price(trigger)]
                self.refresh(item)
                finding = scoring.hard_rule_finding(profile, item)
                self.assertEqual(scoring.hard_rule(profile, item), (reason, profile["plans"][0], "plan"))
                joined = scoring.post_text(item)
                self.assertEqual((finding.start, finding.end),
                                 (joined.index(trigger), joined.index(trigger) + len(trigger)))
                self.assertEqual(joined[finding.start:finding.end], finding.post_quote)
                self.assertEqual((finding.kind, finding.post_quote, finding.fact_quote, finding.reason),
                                 ("price", trigger, "Plan: Pro: $29/month", reason))
                shown, = self.shown()
                self.assertEqual(shown["fit"]["reason"], reason)
                self.assertEqual(shown["match"],
                                 dict(state="checked", percentage=49, band="weak", confirmed=4, total=5, reason=reason))
                self.assertEqual(self.client.calls[-1], (sent_title, sent_excerpt, fit.confirmed_facts(profile)))

        changed = post("hidden", cases["hidden"][0], "See https://example.test/ref?cost=under$50 please")
        self.refresh(changed, match_targets=[])
        self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
        self.client.answer = lambda *_: [support(name) for name in CAPABILITIES]
        self.refresh(changed)
        self.assertEqual(self.client.calls[-1], self.client.calls[1])
        self.assertEqual(self.shown()[0]["match"]["percentage"], 100)
        self.assertEqual(len(self.cache()), 4)

    def test_limit_rule_retains_first_token_match_and_wins_over_budget(self):
        profile = profile_for(self.store, limits=[dict(text="not a Strasse export", source="founder")])
        item = post("limit", "Straße—EXPORT plus Calendar, Exports, Alerts and Analytics",
                    "Budget $10. Another Straße export works.")
        self.client.answer = lambda *_: [
            *(support(name) for name in CAPABILITIES),
            support("Straße—EXPORT", "Limit: not a Strasse export"),
        ]
        self.refresh(item)
        legacy_reason = "The post needs Strasse export, which the product is not or cannot do."
        self.assertEqual(scoring.hard_rule(profile, item), (legacy_reason, profile["limits"][0], "limit"))
        finding = scoring.hard_rule_finding(profile, item)
        self.assertEqual((finding.kind, finding.start, finding.end), ("limit", 0, len("Straße—EXPORT")))
        self.assertEqual(scoring.post_text(item)[finding.start:finding.end], finding.post_quote)
        self.assertEqual((finding.post_quote, finding.fact_quote, finding.reason),
                         ("Straße—EXPORT", "Limit: not a Strasse export", legacy_reason))
        self.assertEqual(self.shown()[0]["match"],
                         dict(state="checked", percentage=49, band="weak", confirmed=4, total=5, reason=legacy_reason))

    def test_shared_budget_rotates_deferred_posts_ahead_of_failures_across_accounts(self):
        setup_store(self.path, "second")
        first = [post(str(n), f"first-{n}", hours=n + 1) for n in range(22)]
        second = [post(str(n), f"second-{n}", hours=n + 1) for n in range(4)]

        def source(product, terms):
            return first if terms == ["owner"] else second

        def answer(title, *_):
            if title.startswith("first"):
                raise FitCheckError("transient_exhausted")
            return []

        self.client.answer = answer
        options = dict(sources=[source], scorer=scoring.scorer(self.provider), fit_check=self.match)
        refresh_all(self.store, PRODUCT, **options)
        self.assertEqual([title for title, *_ in self.client.calls], [f"first-{n}" for n in range(20)])
        self.assertEqual(self.cache(), [])
        refresh_all(self.store, PRODUCT, **options)
        self.assertEqual([title for title, *_ in self.client.calls[20:26]],
                         ["first-20", "first-21", "second-0", "second-1", "second-2", "second-3"])
        self.assertEqual(len(self.client.calls), 40)
        self.assertEqual(len(self.cache()), 4)

    def test_overlapping_refreshes_reuse_success_and_isolate_inflight_snapshot(self):
        started, release, second_source = Event(), Event(), Event()
        item = post("1", "Calendar")

        def answer(*_):
            started.set()
            if not release.wait(5):
                raise AssertionError("check was never released")
            return [support("Calendar")]

        def source(*_):
            second_source.set()
            return [item]

        self.client.answer = answer
        with ThreadPoolExecutor(2) as workers:
            first = workers.submit(self.refresh, item)
            try:
                self.assertTrue(started.wait(5))
                second = workers.submit(self.store.refresh, PRODUCT, sources=[source],
                                        scorer=scoring.scorer(self.provider), fit_check=self.match)
                self.assertTrue(second_source.wait(5))
                self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(self.shown()[0]["match"]["percentage"], 100)

        edited = post("1", "Calendar updated")
        release.clear()
        started.clear()
        with ThreadPoolExecutor(1) as workers:
            inflight = workers.submit(self.refresh, edited)
            try:
                self.assertTrue(started.wait(5))
                profile_for(self.store, capabilities=[dict(text="Updated calendar", source="founder")])
                self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
            finally:
                release.set()
            inflight.result(timeout=5)
        self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
        self.refresh(edited)
        self.assertEqual(self.shown()[0]["match"]["percentage"], 0)
        self.assertEqual(len(self.client.calls), 3)

    def test_failures_remain_uncached_and_retry_without_leaking_diagnostics(self):
        item = post("1", "Calendar")
        for outcome in ("timeout", "no_allowed_provider", "invalid_schema"):
            with self.subTest(outcome=outcome):
                def fail(*_):
                    if outcome == "invalid_schema":
                        return validate_response({"requirements": [{"debug": SECRET}]})
                    raise FitCheckError(f"{outcome} {SECRET}")

                self.client.answer = fail
                self.refresh(item)
                self.assertEqual(self.store.feed(PRODUCT)["state"], "ready")
                self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
                self.assertEqual(self.cache(), [])

        self.client.answer = lambda *_: [support("Calendar")]
        self.refresh(item)
        self.assertEqual(len(self.client.calls), 4)
        self.assertEqual(self.shown()[0]["match"]["percentage"], 100)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertNotIn(SECRET, "\n".join(db.iterdump()))

    def test_cache_errors_from_either_driver_defer_or_retry_without_leaking_details(self):
        item = post("1", "Calendar")
        for driver_error in database.Error:
            with self.subTest(driver=driver_error.__module__):
                original_call_count = len(self.client.calls)
                error = driver_error(SECRET)
                with (
                    patch("discover.fit_cache.connect", side_effect=error),
                    self.assertLogs("discover.fit_cache", "WARNING") as logs,
                ):
                    self.refresh(item)
                    self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
                self.assertEqual(len(self.client.calls), original_call_count)
                self.assertEqual(len(logs.output), 2)
                self.assertNotIn(SECRET, str(logs.output))

                with (
                    patch("discover.fit_cache.connect", side_effect=[database.connect(self.path), error]),
                    self.assertLogs("discover.fit_cache", "WARNING") as logs,
                ):
                    self.refresh(item)
                self.assertEqual(len(self.client.calls), original_call_count + 1)
                self.assertIn("cache write failed", logs.output[0])
                self.assertNotIn(SECRET, logs.output[0])
                self.assertEqual(self.cache(), [])

        self.refresh(item)
        self.assertEqual(self.shown()[0]["match"]["state"], "no_requirements")

    def test_model_and_evaluator_namespace_successes(self):
        item = post("1", "Calendar")
        self.refresh(item)
        self.client.model_id = "other/model"
        self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
        self.refresh(item)
        with patch.object(fit, "EVALUATOR_VERSION", "test-next-version"):
            self.assertEqual(self.shown()[0]["match"]["state"], "not_checked")
            self.refresh(item)
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual(len(self.cache()), 3)


@unittest.skipUnless(database.is_postgres(test_postgres.URL),
                     "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresFitRefreshTests(unittest.TestCase):
    def setUp(self):
        self.path = test_postgres.URL
        if not database.ping(self.path):
            self.skipTest("PostgreSQL test database unavailable")
        test_postgres.PostgresStoreTests.setUp(self)
        with closing(database.connect(self.path)) as db, db:
            db.execute("DROP TABLE IF EXISTS fit_matches")
        self.store = setup_store(self.path, "fit-cache")
        self.provider = RequestProvider()
        self.client = FakeClient(lambda *_: [support("Calendar")])
        self.match = FitCheck(self.provider, self.client)

    def refresh(self, item, **options):
        self.store.refresh(PRODUCT, sources=[lambda *_: [item]], scorer=scoring.scorer(self.provider),
                           fit_check=self.match, **options)

    def shown(self):
        item, = self.match.annotate(self.store, self.store.feed(PRODUCT))["items"]
        return item["match"]

    def test_refresh_persists_summaries_and_invalidates_changed_inputs(self):
        item = post("1", "Need Calendar", "https://example.test/?budget=under$10")
        self.refresh(item)
        self.assertEqual((self.shown()["percentage"], self.shown()["total"]), (49, 2))

        # A new coordinator on the same database must read the committed summary.
        self.match = FitCheck(self.provider, self.client)
        self.refresh(item)
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(self.shown()["state"], "checked")

        edited = {**item, "excerpt": "https://example.test/?budget=under$50"}
        self.refresh(edited, match_targets=[])
        self.assertEqual(self.shown()["state"], "not_checked")
        self.refresh(edited)
        self.assertEqual(self.client.calls[0], self.client.calls[1])
        self.assertEqual(self.shown()["percentage"], 100)

        profile_for(self.store, capabilities=[dict(text="Exports", source="founder")])
        self.assertEqual(self.shown()["state"], "not_checked")
        self.refresh(edited)
        self.assertEqual(self.shown()["percentage"], 0)
        self.assertEqual(len(self.client.calls), 3)
        with closing(database.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM fit_matches").fetchone()[0], 3)
