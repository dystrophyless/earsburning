import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from discover import scoring
from discover.feed import Store
from discover.profile import ProfileStore

KEY = "sk-secret-key-123"


def entry(text, **extra):
    return dict(text=text, source="founder", **extra)


def profile_data():
    return dict(confirmed=True, product="Planner", description="Plans social media posts.",
                capabilities=[entry("schedule social media posts"), entry("content calendar")],
                limits=[entry("not a VPS")], plans=[dict(text="Pro", price="$29/month", source="founder")],
                audience=[entry("small agencies")], competitors=[entry("Buffer")],
                phrases=[entry("social media scheduler")], communities=[entry("socialmedia"), entry("smallbusiness"),
                entry("marketing"), entry("agency"), entry("saas")])


def post(key, title, excerpt="", hours=1):
    when = datetime.now(timezone.utc) - timedelta(hours=hours)
    return dict(id="hn:" + key, productId="Planner", title=title, excerpt=excerpt, posted=when.isoformat(),
                platform="Hacker News", community="Ask HN", url="https://example.com/" + key)


class Fake:
    """Offline provider with fixed answers; raises for titles marked FAIL."""

    name = "fake"
    usage = {"cost": 0.0002}

    def __init__(self, request=0.9, fit=0.9):
        self.answers, self.calls = (request, fit), []

    def score(self, profile, item):
        self.calls.append(item["id"])
        if "FAIL" in item["title"]:
            raise scoring.ScoreError("The scoring request failed")
        return scoring.Score(*self.answers)


class ScoringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "d.sqlite"
        self.store = Store(self.path, account="a")
        self.profile = ProfileStore(self.path, "a")
        self.profile.confirm(profile_data())
        self.confirmed = self.profile.get()

    def feed(self, items):
        return dict(items=items)

    def test_rule_provider_separates_requests_and_fit(self):
        rules = scoring.RuleProvider()
        good = rules.score(self.confirmed, post("1", "Looking for a social media scheduler for our agency"))
        off = rules.score(self.confirmed, post("2", "Looking for a database recommendation"))
        launch = rules.score(self.confirmed, post("3", "Show HN: I built a social media scheduler"))
        self.assertGreater(good.fit, 0.5)
        self.assertEqual(off.fit, 0.1)
        self.assertGreater(good.request, launch.request)
        self.assertIn(("phrase", "social media scheduler"), good.matched)

    def test_hard_rule_limit_overrides_the_model(self):
        item = post("1", "Best VPS hosting?", "I need a VPS with root access, recommend one")
        scoring.score_items(self.path, "a", [item], Fake(1.0, 1.0), self.confirmed)
        out = scoring.annotate(self.path, "a", Fake(), self.feed([item]))["items"][0]["fit"]
        self.assertEqual((out["verdict"], out["label"], out["rank"]), ("no_fit", "No fit", 0.0))
        self.assertTrue(out["hard_rule"])
        self.assertEqual(out["fact"]["name"], "not a VPS")
        self.assertEqual(out["fact"]["source"], "founder")
        self.assertRegex(out["fact"]["dated"], r"^\d{4}-\d\d-\d\d$")

    def test_hard_rule_budget_below_cheapest_plan(self):
        item = post("1", "Recommend a scheduler under $10 a month")
        out = scoring.annotate(self.path, "a", Fake(), self.feed([item]))["items"][0]["fit"]
        self.assertEqual(out["verdict"], "no_fit")
        self.assertEqual(out["fact"]["kind"], "plan")
        fine = post("2", "Recommend a scheduler under $50 a month")
        self.assertIsNone(scoring.hard_rule(self.confirmed, fine))

    def test_verdict_bands_and_fact(self):
        items = [post("1", "A"), post("2", "B"), post("3", "C")]
        for item, fit in zip(items, (0.9, 0.5, 0.1)):
            scoring.score_items(self.path, "a", [item], Fake(0.9, fit), self.confirmed)
        # One provider name, so all three scores live under "fake".
        out = scoring.annotate(self.path, "a", Fake(), self.feed(items))["items"]
        self.assertEqual([i["fit"]["label"] for i in out], ["Fits", "Partial", "No fit"])

    def test_scored_once_per_text_version_and_failure_retries(self):
        provider = Fake()
        item, bad = post("1", "Need a tool"), post("2", "FAIL tool")
        self.assertEqual(scoring.score_items(self.path, "a", [item, bad], provider, self.confirmed), (1, 1))
        self.assertEqual(scoring.score_items(self.path, "a", [item, bad], provider, self.confirmed), (0, 1))
        self.assertEqual(provider.calls, ["hn:1", "hn:2", "hn:2"])
        shown = scoring.annotate(self.path, "a", provider, self.feed([item, bad]))["items"]
        failed = next(i for i in shown if i["id"] == "hn:2")["fit"]
        self.assertEqual((failed["verdict"], failed["rank"]), ("unknown", None))
        self.assertEqual(shown[-1]["id"], "hn:2")  # unknown sorts after scored posts
        item["title"] = "Need a different tool"  # a new text version is scored again
        self.assertEqual(scoring.score_items(self.path, "a", [item], provider, self.confirmed), (1, 0))

    def test_new_profile_snapshot_rescores(self):
        provider, item = Fake(), post("1", "Need a tool")
        scoring.score_items(self.path, "a", [item], provider, self.confirmed)
        self.profile.confirm(profile_data())
        fresh = self.profile.get()
        self.assertEqual(scoring.score_items(self.path, "a", [item], provider, fresh), (1, 0))

    def test_ranking_uses_request_times_fit_with_freshness(self):
        old_great, new_good, middling = post("1", "a", hours=24 * 20), post("2", "b", hours=1), post("3", "c")
        for item, (request, fit) in ((old_great, (0.9, 0.9)), (new_good, (0.85, 0.85)), (middling, (0.5, 0.5))):
            scoring.score_items(self.path, "a", [item], Fake(request, fit), self.confirmed)
        out = scoring.annotate(self.path, "a", Fake(), self.feed([old_great, middling, new_good]))["items"]
        self.assertEqual([i["id"] for i in out], ["hn:2", "hn:1", "hn:3"])
        same = post("4", "d", hours=1), post("5", "e", hours=24 * 20)
        for item in same:
            scoring.score_items(self.path, "a", [item], Fake(0.8, 0.8), self.confirmed)
        ranked = scoring.annotate(self.path, "a", Fake(), self.feed(list(reversed(same))))["items"]
        self.assertEqual(ranked[0]["id"], "hn:4")

    def test_no_profile_shows_unknown(self):
        empty = Store(Path(self.path).with_name("e.sqlite"), account="b")
        out = scoring.annotate(empty.path, "b", Fake(), self.feed([post("1", "x")]))["items"][0]["fit"]
        self.assertEqual(out["verdict"], "unknown")

    def test_refresh_hook_scores_and_survives_failures(self):
        self.store.setup("Planner", ["scheduler"])
        provider = Fake()
        def hit(term):
            return [dict(objectID="1", title="Looking for a social media scheduler", story_text="",
                         created_at_i=int(datetime.now(timezone.utc).timestamp()))]
        self.store.refresh("Planner", hit, scorer=scoring.scorer(provider))
        self.assertEqual(provider.calls, ["hn:1"])
        self.store.refresh("Planner", hit, scorer=scoring.scorer(provider))
        self.assertEqual(provider.calls, ["hn:1"])
        self.store.refresh("Planner", hit, scorer=lambda *a: (_ for _ in ()).throw(ValueError()))
        self.assertEqual(self.store.feed("Planner")["state"], "ready")

    def test_cost_log_has_no_post_text(self):
        item = post("1", "Secret title words", "Secret body words")
        with self.assertLogs("discover.scoring", "INFO") as logs:
            scoring.score_items(self.path, "a", [item], Fake(), self.confirmed)
            scoring.score_items(self.path, "a", [post("2", "FAIL Secret")], Fake(), self.confirmed)
        text = "\n".join(logs.output)
        self.assertIn("cost=0.0002", text)
        self.assertNotIn("Secret", text)

    def test_at_most_100_posts_per_call(self):
        items = [post(str(n), f"t{n}") for n in range(120)]
        self.assertEqual(scoring.score_items(self.path, "a", items, Fake(), self.confirmed), (100, 0))


class OpenRouterTests(unittest.TestCase):
    profile = dict(product="Planner", description="Plans posts.", capabilities=[entry("schedule")],
                   limits=[entry("not a VPS")], audience=[], competitors=[])

    def provider(self, reply=None, error=None):
        sent = []

        def post_(url, headers, body, timeout):
            sent.append((url, headers, body))
            if error:
                raise error
            return reply
        return scoring.OpenRouterProvider(KEY, post=post_), sent

    def test_success_sends_only_public_text_and_header_key(self):
        reply = dict(answers=dict(request=dict(probabilities=dict(request=0.8, other=0.2)), fit=dict(noul=0.7)),
                     usage=dict(cost=0.001))
        provider, sent = self.provider(reply)
        result = provider.score(self.profile, post("1", "Need a scheduler", "details"))
        self.assertEqual((result.request, result.fit), (0.8, 0.7))
        url, headers, body = sent[0]
        self.assertEqual(headers["Authorization"], "Bearer " + KEY)
        self.assertNotIn(KEY, json.dumps(body))
        self.assertEqual(body["model"], scoring.OPENROUTER_MODEL)
        self.assertIn("Need a scheduler", body["state"]["post"])
        self.assertIn("not a VPS", body["state"]["product"])
        self.assertNotIn("https://example.com", json.dumps(body))
        self.assertNotIn(KEY, repr(provider))

    def test_failures_become_fixed_errors_without_key(self):
        for provider in (self.provider(error=OSError(KEY))[0], self.provider(dict(answers={}))[0],
                         self.provider(dict(answers=dict(request=dict(probabilities=dict(request=2)),
                                                         fit=dict(noul=0.5))))[0]):
            with self.assertRaises(scoring.ScoreError) as raised:
                provider.score(self.profile, post("1", "x"))
            self.assertNotIn(KEY, str(raised.exception))

    def test_selection_by_configuration(self):
        self.assertIsInstance(scoring.provider_from_env({}), scoring.RuleProvider)
        self.assertIsInstance(scoring.provider_from_env({"OPENROUTER_API_KEY": KEY}), scoring.RuleProvider)
        self.assertIsInstance(scoring.provider_from_env({"EB_SCORER": "openrouter"}), scoring.RuleProvider)
        chosen = scoring.provider_from_env({"EB_SCORER": "openrouter", "OPENROUTER_API_KEY": KEY,
                                            "EB_SCORER_MODEL": "other/model"})
        self.assertEqual(chosen.name, "openrouter:other/model")

    def test_key_never_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.sqlite"
            ProfileStore(path, "a").confirm(profile_data())
            reply = dict(answers=dict(request=dict(probabilities=dict(request=0.8)), fit=dict(noul=0.7)))
            provider, _ = self.provider(reply)
            scoring.score_items(path, "a", [post("1", "x")], provider, ProfileStore(path, "a").get())
            with closing(sqlite3.connect(path)) as db:
                dump = "\n".join(db.iterdump())
            self.assertNotIn(KEY, dump)
            self.assertEqual(os.path.basename(path), "d.sqlite")


if __name__ == "__main__":
    unittest.main()
