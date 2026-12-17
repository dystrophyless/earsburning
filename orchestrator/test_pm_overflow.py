"""Offline coverage for the combined PM output limit (#134)."""
import json
import tempfile
import unittest
from pathlib import Path

from .graph import PM_PLAN, Budget, Journal, run
from .test_pm_steps import CARD, PLAN, SPEC, Scripted, task_block

PADDING = "é"


class PmOverflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def prepare(self, name, length, *, budget=Budget(1000, 5), repair=False):
        directory = self.directory / name
        directory.mkdir()
        agent = Scripted(directory)
        spec = SPEC.format(criterion=agent.criterion)
        combined = spec + PM_PLAN + PLAN + "\n" + task_block([CARD])
        padded = PLAN + PADDING * (length - len(combined))
        agent.answers["plan"] = [padded, PLAN] if repair else [padded]
        journal = Journal(directory / "run.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), budget, "fixture")
        state = self.advance(journal, agent)
        self.assertEqual(state["stage"], "pm")
        return journal, agent, state

    def advance(self, journal, agent, steps=1):
        return run(journal, agent, agent, agent.checks, "fixture", max_steps=steps)

    def assert_overflow_discarded(self, journal, state):
        stored = json.dumps([state, journal.history()], ensure_ascii=False)
        self.assertNotIn(PADDING * 32, stored)

    def test_at_limit_reaches_review_with_full_plan(self):
        journal, agent, _ = self.prepare("boundary", 12000)
        state = self.advance(journal, agent, steps=2)
        self.assertEqual(state["stage"], "dev")
        self.assertEqual(state["retries"], 0)
        self.assertEqual(journal.history()[1]["target"], "consistency_review")
        self.assertIn(agent.answers["plan"][0], agent.review["outputs"]["implementation_plan"])

    def test_over_limit_preserves_spend_and_retries_with_guidance(self):
        journal, agent, before = self.prepare("repair", 12001, repair=True)
        state = self.advance(journal, agent)
        self.assertEqual((state["stage"], state["retries"]), ("pm", before["retries"] + 1))
        self.assertEqual(state["summary"], "PM output too long: 12001 > 12000 characters")
        self.assertEqual(state["tokens"], before["tokens"] + 9)
        self.assertAlmostEqual(state["cost_usd"], before["cost_usd"] + 0.03)
        self.assertIsNone(agent.review)
        guidance = state["outputs"]["implementation_plan"]
        self.assertLess(len(guidance), 500)
        self.assertIn("12001 > 12000 characters", guidance)
        self.assertIn("Keep acceptance criteria verbatim", guidance)
        self.assertIn("Never truncate", guidance)
        self.assertEqual(state["outputs"].get("pm"), before["outputs"].get("pm"))
        self.assert_overflow_discarded(journal, state)

        state = self.advance(journal, agent, steps=2)
        self.assertEqual((state["stage"], state["retries"]), ("dev", 1))
        self.assertEqual(state["plan"]["criteria"], [agent.criterion])
        self.assertEqual(state["tasks"], [CARD])
        self.assertEqual([call[0] for call in agent.pm_calls], ["specification", "plan", "tasks"] * 2)
        self.assertEqual(agent.pm_calls[3][2]["implementation_plan"], guidance)
        self.assertIn(agent.criterion, agent.review["outputs"]["pm"])
        pm_events = [event for event in journal.history() if event["stage"] == "pm"]
        self.assertEqual([(event["tokens"], event["cost_usd"]) for event in pm_events], [(9, 0.03)] * 2)
        self.assert_overflow_discarded(journal, state)

    def test_exhaustion_keeps_prior_artifacts(self):
        budget = Budget(1000, 5, retries=1)
        for name, counters, target, suffix in (
            ("retries", {"retries": 1}, "escalate", "retry limit reached"),
            ("tokens", {"tokens": budget.tokens - 9}, "budget_exhausted", "no remaining allowance"),
            ("usd", {"cost_usd": 4.96995}, "budget_exhausted", "no remaining allowance"),
        ):
            with self.subTest(name=name):
                journal, agent, state = self.prepare(name, 12001, budget=budget)
                prior = {"plan": {"criteria": [agent.criterion]}, "tasks": [CARD],
                         "review_blockers": "[]", "plan_repaired": True}
                state.update(prior, **counters)
                state["outputs"].update(pm="Prior specification", implementation_plan="Prior plan")
                prior_outputs = state["outputs"].copy()
                journal.save(state)

                after = self.advance(journal, agent)
                self.assertEqual(after["stage"], target)
                self.assertEqual(after["summary"], f"PM output too long: 12001 > 12000 characters; {suffix}")
                self.assertEqual({key: after[key] for key in prior}, prior)
                self.assertEqual(after["outputs"], prior_outputs)
                self.assertEqual(after["retries"], state["retries"])
                self.assertEqual(after["tokens"], state["tokens"] + 9)
                self.assertAlmostEqual(after["cost_usd"], state["cost_usd"] + 0.03)
                self.assertIsNone(agent.review)
                self.assert_overflow_discarded(journal, after)
