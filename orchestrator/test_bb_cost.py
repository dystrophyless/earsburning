"""Per-class bb cost estimates and operator provider exclusion."""
import json
import os
import unittest
from unittest.mock import patch

from . import bb
from .test_bb import FallbackTests, exhausted

# Totals copied from real bb events.
CLAUDE = dict(totalTokens=42323, inputTokens=2, cachedInputTokens=22498, cacheReadInputTokens=22498,
              cacheWriteInputTokens=19374, outputTokens=449)
CODEX = dict(totalTokens=342809, inputTokens=342809 - 8996, cachedInputTokens=285657,
             cacheReadInputTokens=285657, cacheWriteInputTokens=0, outputTokens=8996)


class RateTests(unittest.TestCase):
    def rates(self, **env):
        keys = [k for k in os.environ if k.startswith("EB_BB_USD_PER_MTOK")]
        with patch.dict(os.environ, env):
            for key in keys:
                os.environ.pop(key, None)
            os.environ.update(env)
            return bb.planning_rate()

    def test_class_rates_default_to_the_flat_rate(self):
        flat = 4.0
        self.assertEqual(self.rates(EB_BB_USD_PER_MTOK="4"),
                         dict(input=flat, cache_read=flat, cache_write=flat, output=flat))
        self.assertEqual(self.rates(EB_BB_USD_PER_MTOK="4", EB_BB_USD_PER_MTOK_CACHE_READ="0.4",
                                    EB_BB_USD_PER_MTOK_CACHE_WRITE="5", EB_BB_USD_PER_MTOK_OUTPUT="20"),
                         dict(input=4.0, cache_read=0.4, cache_write=5.0, output=20.0))

    def test_invalid_rates_are_refused(self):
        for env in ({}, dict(EB_BB_USD_PER_MTOK="0"), dict(EB_BB_USD_PER_MTOK="x"),
                    dict(EB_BB_USD_PER_MTOK="nan"),
                    dict(EB_BB_USD_PER_MTOK="1", EB_BB_USD_PER_MTOK_OUTPUT="-1"),
                    dict(EB_BB_USD_PER_MTOK="1", EB_BB_USD_PER_MTOK_CACHE_READ="inf")):
            with self.subTest(env=env), self.assertRaises(RuntimeError):
                self.rates(**env)

    def test_classes_are_provider_neutral(self):
        self.assertEqual(bb.token_classes(CLAUDE), dict(input=2, cache_read=22498, cache_write=19374, output=449))
        self.assertEqual(bb.token_classes(CODEX), dict(input=48156, cache_read=285657, cache_write=0, output=8996))
        for total in ({}, dict(totalTokens=5), dict(CLAUDE, outputTokens="1"), dict(CLAUDE, cacheWriteInputTokens=-1),
                      dict(CLAUDE, totalTokens=10), dict(CLAUDE, cacheReadInputTokens=True), None, 7,
                      # Unknown semantics: input matches neither the Claude nor the Codex shape.
                      {k: v for k, v in CLAUDE.items() if k != "inputTokens"}, dict(CLAUDE, inputTokens=3),
                      dict(CODEX, inputTokens=342809)):
            with self.subTest(total=total):
                self.assertIsNone(bb.token_classes(total))

    def test_price_uses_class_rates_or_the_highest_rate(self):
        rates = dict(input=3.0, cache_read=0.3, cache_write=3.75, output=15.0)
        classes = dict(input=1_000_000, cache_read=10_000_000, cache_write=1_000_000, output=1_000_000)
        self.assertAlmostEqual(bb.price(13_000_000, classes, rates), 3 + 3 + 3.75 + 15)
        self.assertAlmostEqual(bb.price(2_000_000, None, rates), 30)


class CostTests(unittest.TestCase):
    def setUp(self):
        FallbackTests.setUp(self)
        self.enterContext(patch.dict(os.environ, EB_BB_USD_PER_MTOK="3", EB_BB_USD_PER_MTOK_CACHE_READ="0.5",
                                      EB_BB_USD_PER_MTOK_OUTPUT="15"))
        self.agent = bb.BbAgent(self.tree, command=self.host)
        self.qa = bb.candidates(bb.routes()["qa"])
        self.rates = dict(input=3.0, cache_read=0.5, cache_write=3.0, output=15.0)

    def usage(self, total):
        self.host.events = [(k, dict(tokenUsage=dict(total=total)) if k == "thread/tokenUsage/updated" else d)
                            for k, d in self.host.events]

    def run_pm(self):
        return self.agent("pm", {}, 5, 1_000_000, 30)

    def answer(self, text):
        for kind, data in self.host.events:
            if kind == "item/completed" and data["item"]["type"] == "agentMessage":
                data["item"]["text"] = text

    def test_pm_plain_progress_before_one_verdict(self):
        self.answer('Checking `example.py`.\r\n\r\n{"verdict":"pass","summary":"nested {value}"}')
        self.assertEqual(self.run_pm()["summary"], "nested {value}")

    def test_only_unambiguous_pm_progress_is_allowed(self):
        answer = '{"verdict":"pass","summary":"ok"}'
        for stage, text in [("pm", answer + "\n" + answer), ("pm", "Progress\n" + answer + " extra"),
                            ("pm", "broken {\n" + answer), ("pm", "Progress\n[]\n" + answer),
                            ("pm", "Progress\n" + answer[:-1]), ("dev", "Progress\n" + answer)]:
            with self.subTest(stage=stage, text=text), self.assertRaises(json.JSONDecodeError):
                self.answer(text)
                self.agent(stage, {}, 5, 1_000_000, 30)

    def test_failed_verdict_preserves_class_prices_in_journal(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "failed.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100_000, 5), "bb")
        self.usage(CLAUDE)
        self.answer("bad verdict")
        state = run(ledger, fixture, self.agent, fixture.checks, "bb", max_steps=1)
        self.assertEqual(state["stage"], "escalate")
        self.assertEqual(state["tokens"], 42323)
        self.assertAlmostEqual(state["cost_usd"], (6 + 11249 + 58122 + 6735) / 1_000_000)
        self.assertEqual(ledger.history()[0]["failed_usage"], [
            dict(tokens=42323, token_classes=bb.token_classes(CLAUDE))])

    def test_partial_failure_prices_only_unclassified_tokens_high(self):
        self.host.limited.add("thr_test")
        self.usage(CLAUDE)
        self.answer("bad verdict")
        with self.assertRaises(json.JSONDecodeError) as caught:
            self.run_pm()
        self.assertEqual(caught.exception.known_tokens, 42330)
        self.assertEqual(bb.failed_usage(caught.exception), [
            dict(tokens=7, token_classes=None),
            dict(tokens=42323, token_classes=bb.token_classes(CLAUDE))])

    def test_known_breakdown_is_priced_per_class(self):
        self.usage(CLAUDE)
        result = self.run_pm()
        expected = (2 * 3 + 22498 * 0.5 + 19374 * 3 + 449 * 15) / 1_000_000
        self.assertEqual(result["tokens"], 42323)
        self.assertAlmostEqual(result["cost_usd"], expected)
        self.assertEqual(result["token_classes"], bb.token_classes(CLAUDE))
        self.assertLess(result["cost_usd"], 42323 * 15 / 1_000_000)

    def test_missing_breakdown_costs_the_highest_rate(self):
        result = self.run_pm()
        self.assertEqual(result["tokens"], 24)
        self.assertIsNone(result["token_classes"])
        self.assertAlmostEqual(result["cost_usd"], 24 * 15 / 1_000_000)

    def test_flat_rate_stays_the_default(self):
        with patch.dict(os.environ):
            for key in [k for k in os.environ if k.startswith("EB_BB_USD_PER_MTOK_")]:
                del os.environ[key]
            agent = bb.BbAgent(self.tree, command=self.host)
        self.usage(CLAUDE)
        self.assertAlmostEqual(agent("pm", {}, 5, 1_000_000, 30)["cost_usd"], 42323 * 3 / 1_000_000)

    def test_limit_switch_adds_the_measured_turn_at_the_highest_rate(self):
        self.host.limited.add("thr_test")
        self.usage(CLAUDE)
        result = self.agent("qa", {}, 5, 1_000_000, 30)
        self.assertEqual(result["tokens"], 7 + 42323)
        self.assertIsNone(result["token_classes"])  # the limited turn had no breakdown
        expected = (7 * 15 + 2 * 3 + 22498 * 0.5 + 19374 * 3 + 449 * 15) / 1_000_000
        self.assertAlmostEqual(result["cost_usd"], expected)

    def test_unexplained_tokens_never_get_a_cheaper_class(self):
        # Reasoning or other tokens outside the known shape cost the highest rate.
        self.usage(dict(CLAUDE, totalTokens=CLAUDE["totalTokens"] + 1000))
        result = self.run_pm()
        self.assertIsNone(result["token_classes"])
        self.assertAlmostEqual(result["cost_usd"], 43323 * 15 / 1_000_000)

    def test_limit_switch_stops_when_the_measured_turn_used_the_dollars(self):
        self.host.limited.add("thr_test")
        with self.assertRaises(bb.ProviderLimit) as caught:
            self.agent("qa", {}, 7 * 15 / 1_000_000, 1_000_000, 30)
        self.assertEqual(caught.exception.known_tokens, 7)
        self.assertEqual(len([c for c in self.host.calls if c[:2] == ("thread", "spawn")]), 1)

    def test_graph_records_rates_and_classes_and_prices_exceptions_high(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "cost.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100_000, 5), "bb")
        self.assertEqual(ledger.load()["rate"], self.rates)
        spec = bb.candidates(bb.routes()["intake"])[0]
        classes = bb.token_classes(CLAUDE)

        def agent(*args):
            return dict(verdict="pass", summary="ok", estimated=True, tokens=42323, cost_usd=0.1,
                        token_classes=classes, execution=dict(spec, thread="thr_intake", route="primary"))
        run(ledger, fixture, agent, fixture.checks, "bb", max_steps=1)
        event = ledger.history()[0]
        self.assertEqual((event["rate"], event["token_classes"]), (self.rates, classes))

        def failing(*args):
            error = RuntimeError("limit")
            error.known_tokens = 1_000_000
            raise error
        before = ledger.load()["cost_usd"]
        state = run(ledger, fixture, failing, fixture.checks, "bb", max_steps=1)
        self.assertAlmostEqual(state["cost_usd"] - before, 15.0)


class ExclusionTests(unittest.TestCase):
    def setUp(self):
        FallbackTests.setUp(self)
        self.roles = bb.routes()

    spawned = FallbackTests.spawned

    def agent_without(self, *providers):
        return bb.BbAgent(self.tree, command=self.host, excluded=list(providers))

    def test_env_is_validated_and_normalised(self):
        for raw, expected in (("", []), ("codex", ["codex"]), (" codex , claude ", ["claude-code", "codex"]),
                              ("claude-code,claude-code", ["claude-code"])):
            with self.subTest(raw=raw), patch.dict(os.environ, EB_BB_EXCLUDE_PROVIDERS=raw):
                self.assertEqual(bb.excluded_providers(), expected)
        for raw in ("gpt", "codex;claude", "openai"):
            with self.subTest(raw=raw), patch.dict(os.environ, EB_BB_EXCLUDE_PROVIDERS=raw), \
                    self.assertRaises(RuntimeError):
                bb.excluded_providers()
        with patch.dict(os.environ):
            os.environ.pop("EB_BB_EXCLUDE_PROVIDERS", None)
            self.assertEqual(bb.excluded_providers(), [])

    def test_excluded_primary_runs_the_declared_fallback(self):
        for role, entry in self.roles.items():
            primary, fallback = bb.candidates(entry)
            with self.subTest(role=role):
                self.assertEqual(bb.choose(entry, self.host, [primary["provider"]]), (fallback, "fallback"))
                self.assertEqual(bb.choose(entry, self.host, [fallback["provider"]]), (primary, "primary"))
        # No pool lookup is needed for an excluded primary.
        self.host.pool = RuntimeError("no pool")
        entry = self.roles["qa"]
        self.assertEqual(bb.choose(entry, self.host, ["codex"])[1], "fallback")

    def test_both_excluded_never_spawns(self):
        with self.assertRaises(RuntimeError):
            bb.choose(self.roles["qa"], self.host, ["claude-code", "codex"])
        agent = self.agent_without("claude-code", "codex")
        with self.assertRaises(RuntimeError):
            agent("qa", {}, 1, 100, 30)
        self.assertEqual(self.spawned(), [])

    def test_fallback_is_the_only_route_when_the_pool_blocks_the_other(self):
        self.host.pool["accounts"] = [exhausted("claude"), self.host.pool["accounts"][1]]
        with self.assertRaises(RuntimeError):
            self.agent_without("codex")("qa", {}, 1, 100, 30)  # qa fallback is claude, which is exhausted
        self.assertEqual(self.spawned(), [])

    def test_agent_runs_only_the_fallback_and_records_the_route(self):
        result = self.agent_without("codex")("qa", {}, 1, 100, 30)
        qa = bb.candidates(self.roles["qa"])
        (spawn,) = self.spawned()
        self.assertEqual((spawn["--provider"], spawn["--model"]), (qa[1]["provider"], qa[1]["model"]))
        self.assertEqual(result["execution"]["route"], "fallback")

    def test_limit_never_switches_to_an_excluded_provider(self):
        self.host.limited.add("thr_test")
        with self.assertRaises(RuntimeError) as caught:
            self.agent_without("claude-code")("qa", {}, 1, 100, 30)  # qa primary codex, fallback excluded
        self.assertEqual(len(self.spawned()), 1)
        self.assertEqual(caught.exception.known_tokens, 7)

    def test_graph_stops_when_rates_or_exclusions_change(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        for name, env in (("rate", dict(EB_BB_USD_PER_MTOK_OUTPUT="40")),
                          ("excluded", dict(EB_BB_EXCLUDE_PROVIDERS="codex")), ("same", {})):
            with self.subTest(name):
                ledger = Journal(self.tree / f"{name}.db")
                self.addCleanup(ledger.close)
                ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
                self.assertEqual(ledger.load()["excluded"], [])
                called = []
                with patch.dict(os.environ, env):
                    state = run(ledger, fixture, lambda *a: called.append(a) or 1 / 0,
                                fixture.checks, "bb", max_steps=1)
                if env:
                    self.assertEqual((state["stage"], state["summary"]), ("escalate", "Routing or metering changed"))
                    self.assertFalse(called)
                else:
                    self.assertEqual(len(called), 1)

    def test_phone_handoff_requires_the_same_rates_and_exclusions(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        spec = bb.candidates(self.roles["intake"])[0]
        ledger = Journal(self.tree / "phone.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
        run(ledger, fixture, lambda *a: dict(verdict="pass", summary="ok", estimated=True, tokens=10, cost_usd=0.01,
                                              execution=dict(spec, thread="thr_intake", route="primary")),
            fixture.checks, "bb", max_steps=1)
        handoff = (ledger.load(), ledger.history())
        for name, env in (("rate", dict(EB_BB_USD_PER_MTOK_CACHE_READ="0.1")),
                          ("excluded", dict(EB_BB_EXCLUDE_PROVIDERS="codex")), ("same", {})):
            with self.subTest(name), patch.dict(os.environ, env):
                other = Journal(self.tree / f"phone-{name}.db")
                self.addCleanup(other.close)
                if env:
                    with self.assertRaisesRegex(ValueError, "Invalid phone Intake handoff"):
                        other.start(fixture.read_issue(), Budget(100, 5), "bb", intake=handoff)
                else:
                    other.start(fixture.read_issue(), Budget(100, 5), "bb", intake=handoff)

    def test_ledger_without_recorded_exclusions_stops(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "old.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
        state = ledger.load()
        del state["excluded"]
        with ledger.db:
            ledger.db.execute("UPDATE run SET data=? WHERE id=1", (json.dumps(state),))
        called = []
        state = run(ledger, fixture, lambda *a: called.append(a), fixture.checks, "bb", max_steps=1)
        self.assertEqual((state["stage"], state["summary"], called), ("escalate", "Routing or metering changed", []))

    def test_graph_rejects_a_result_from_an_excluded_provider(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "excluded-result.db")
        self.addCleanup(ledger.close)
        with patch.dict(os.environ, EB_BB_EXCLUDE_PROVIDERS="claude-code"):
            ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
            wrong = bb.candidates(self.roles["intake"])[0]  # claude-code is the intake primary
            state = run(ledger, fixture, lambda *a: dict(
                verdict="pass", summary="ok", estimated=True, tokens=10, cost_usd=0.01,
                execution=dict(wrong, thread="thr_intake", route="primary")), fixture.checks, "bb", max_steps=1)
        self.assertEqual(state["stage"], "escalate")
