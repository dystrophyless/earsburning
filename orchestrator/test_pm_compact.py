"""Compact PM mode, malformed-reply repair and the PM pass cap (#286)."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from . import bb, phone
from .backend import MALFORMED, build_prompt
from .graph import Budget, Journal, pm_turns, run
from .test_pm_steps import CARD, PLAN, Scripted, task_block


class Broken(Scripted):
    """Scripted PM whose first replies for one step can be malformed in a chosen way."""

    def __init__(self, directory, step=None, faults=(), **answers):
        super().__init__(directory, **answers)
        self.step, self.faults, self.contexts = step, list(faults), []

    def __call__(self, stage, context, *args):
        if stage == "pm" and context["pm_step"] == self.step and self.faults:
            self.pm_calls.append((self.step, {}, {}))
            self.contexts.append(context)
            fault = self.faults.pop(0)
            if isinstance(fault, Exception):
                raise fault
            return dict(verdict="fail", summary=fault, tokens=4, cost_usd=0.02)
        if stage == "pm":
            self.contexts.append(context)
        return super().__call__(stage, context, *args)


def decode_error():
    return json.JSONDecodeError("bad", "{", 1)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def go(self, agent, budget=Budget(1000, 5), compact=True, name=None, **kwargs):
        name = name or f"run{len(list(self.dir.glob('run*.sqlite3')))}.sqlite3"
        journal = Journal(self.dir / name)
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), budget, "fixture")
        if compact:
            state = journal.load()
            state["compact"] = True
            journal.save(state)
        return journal, run(journal, agent, agent, agent.checks, "fixture", **kwargs)

    def steps(self, agent):
        return [call[0] for call in agent.pm_calls]


class TaskSizeTests(Base):
    def cards(self, count, **changes):
        return [dict(CARD, id=f"t{n}", files=[f"f{n}.py"], **changes) for n in range(count)]

    def test_four_cards_are_rejected_in_compact_mode(self):
        agent = Scripted(self.dir, tasks=[task_block(self.cards(4))])
        _, state = self.go(agent, Budget(1000, 5, retries=0))
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Invalid task plan"))

    def test_a_long_goal_is_rejected_in_compact_mode(self):
        agent = Scripted(self.dir, tasks=[task_block(self.cards(1, goal="x" * 1001))])
        _, state = self.go(agent, Budget(1000, 5, retries=0))
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Invalid task plan"))

    def test_three_cards_are_accepted_and_criteria_stay_verbatim(self):
        agent = Scripted(self.dir, tasks=[task_block(self.cards(3, goal="y" * 1000))])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual((state["stage"], len(state["tasks"])), ("consistency_review", 3))
        self.assertIn(agent.criterion, state["plan"]["criteria"])

    def test_one_repair_fixes_four_cards(self):
        agent = Scripted(self.dir, tasks=[task_block(self.cards(4)), task_block(self.cards(3))])
        _, state = self.go(agent, max_steps=3)
        self.assertEqual((state["stage"], len(state["tasks"])), ("consistency_review", 3))
        self.assertEqual(self.steps(agent), ["specification", "plan", "tasks", "tasks"])

    def test_non_compact_mode_still_accepts_four_cards(self):
        agent = Scripted(self.dir, tasks=[task_block(self.cards(4, goal="z" * 1500))])
        _, state = self.go(agent, compact=False, max_steps=2)
        self.assertEqual((state["stage"], len(state["tasks"])), ("consistency_review", 4))

    def test_pm_context_and_prompt_carry_compact_text(self):
        agent = Broken(self.dir)
        self.go(agent, max_steps=2)
        self.assertTrue(all(c.get("compact") is True for c in agent.contexts))
        text = build_prompt("pm", dict(agent.contexts[0]))
        self.assertIn("at most 3 task cards", text)
        self.assertIn("under 1,000 characters", text)
        self.assertNotIn("could not be parsed", text)

    def test_non_compact_context_has_no_compact_flag(self):
        agent = Broken(self.dir)
        self.go(agent, compact=False, max_steps=2)
        self.assertTrue(all("compact" not in c for c in agent.contexts))


class RepairTests(Base):
    def test_one_decode_error_is_repaired_with_two_calls(self):
        agent = Broken(self.dir, "specification", [decode_error()])
        journal, state = self.go(agent, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(agent).count("specification"), 2)
        self.assertNotIn("repair", agent.contexts[0])
        self.assertIs(agent.contexts[1]["repair"], True)
        self.assertIn("could not be parsed", build_prompt("pm", dict(agent.contexts[1])))
        pm, = [e for e in journal.history() if e["stage"] == "pm"]
        self.assertIs(pm["pm_steps"][0]["repair"], True)
        self.assertNotIn("repair", pm["pm_steps"][1])

    def test_fixed_bb_shape_errors_are_repaired(self):
        for message in ("Invalid role verdict", "Invalid summary", "Missing bb verdict"):
            with self.subTest(message):
                agent = Broken(self.dir, "plan", [RuntimeError(message)])
                _, state = self.go(agent, max_steps=2)
                self.assertEqual(state["stage"], "consistency_review")
                self.assertEqual(self.steps(agent).count("plan"), 2)

    def test_other_runtime_errors_are_not_repaired(self):
        agent = Broken(self.dir, "plan", [RuntimeError("Unverified bb role")])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "pm stopped: RuntimeError"))
        self.assertEqual(self.steps(agent).count("plan"), 1)

    def test_fixed_malformed_summary_is_repaired(self):
        agent = Broken(self.dir, "specification", [sorted(MALFORMED)[0]])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(agent).count("specification"), 2)

    def test_a_rejected_plan_is_repaired_once(self):
        agent = Scripted(self.dir, plan=["No UI line here", PLAN])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(agent), ["specification", "plan", "plan", "tasks"])

    def test_missing_task_block_is_malformed_and_repaired_once(self):
        agent = Scripted(self.dir, tasks=["No block here", task_block([CARD])])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(agent), ["specification", "plan", "tasks", "tasks"])

    def test_repeated_missing_task_block_stops_as_malformed(self):
        agent = Scripted(self.dir, tasks=["No block here"])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(self.steps(agent), ["specification", "plan", "tasks", "tasks"])

    def test_invalid_json_in_task_fence_is_malformed(self):
        bad = "```json tasks\n[{not json\n```"
        once = Scripted(self.dir, tasks=[bad, task_block([CARD])])
        _, state = self.go(once, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(once), ["specification", "plan", "tasks", "tasks"])
        twice = Scripted(self.dir, tasks=[bad])
        _, state = self.go(twice, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(self.steps(twice), ["specification", "plan", "tasks", "tasks"])

    def test_card_missing_a_required_field_is_malformed(self):
        broken = {k: v for k, v in CARD.items() if k != "goal"}
        once = Scripted(self.dir, tasks=[task_block([broken]), task_block([broken]), task_block([CARD])])
        _, state = self.go(once)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(self.steps(once), ["specification", "plan", "tasks", "tasks"])
        repaired = Scripted(self.dir, tasks=[task_block([broken]), task_block([CARD])])
        _, state = self.go(repaired, max_steps=2)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(self.steps(repaired), ["specification", "plan", "tasks", "tasks"])

    def test_empty_card_values_are_malformed(self):
        bad = {"null goal": dict(CARD, goal=None), "blank goal": dict(CARD, goal="   "),
               "empty tests": dict(CARD, tests=[]), "blank test": dict(CARD, tests=[" "]),
               "empty files": dict(CARD, files=[]), "empty criteria": dict(CARD, criteria=[]),
               "null id": dict(CARD, id=None)}
        for label, card in bad.items():
            with self.subTest(label):
                twice = Scripted(self.dir, tasks=[task_block([card]), task_block([card]), task_block([CARD])])
                _, state = self.go(twice)
                self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
                self.assertEqual(self.steps(twice), ["specification", "plan", "tasks", "tasks"])
                once = Scripted(self.dir, tasks=[task_block([card]), task_block([CARD])])
                _, state = self.go(once, max_steps=2)
                self.assertEqual(state["stage"], "consistency_review")
                self.assertEqual(self.steps(once), ["specification", "plan", "tasks", "tasks"])

    def test_missing_then_null_goal_stops_after_one_repair(self):
        missing = {k: v for k, v in CARD.items() if k != "goal"}
        agent = Scripted(self.dir, tasks=[task_block([missing]), task_block([dict(CARD, goal=None)]),
                                          task_block([CARD])])
        _, state = self.go(agent)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(self.steps(agent), ["specification", "plan", "tasks", "tasks"])

    def test_well_formed_cards_over_the_limit_keep_the_task_repair_path(self):
        cards = [dict(CARD, id=f"t{n}", files=[f"f{n}.py"]) for n in range(4)]
        agent = Scripted(self.dir, tasks=[task_block(cards)])
        _, state = self.go(agent, Budget(1000, 5, retries=0))
        self.assertEqual(state["summary"], "Invalid task plan")

    def test_overrun_by_a_malformed_reply_is_budget_exhausted(self):
        rate = {name: 2.0 for name in bb.RATE_ENV}
        state = dict(mode="bb", rate=rate, tokens=0, cost_usd=0, pending={}, compact=True, outputs={})

        def agent(stage, context, usd, tokens, seconds):
            error = decode_error()
            error.known_tokens = 7
            raise error

        agent.caps_spend = True
        stop, _, _ = pm_turns(state, agent, {}, Scripted(self.dir).read_issue(), Budget(12, 5))
        self.assertEqual(stop, ("budget_exhausted", "Provider exceeded allowance, output discarded"))
        self.assertEqual(state["tokens"], 14)
        self.assertEqual(len(state["pending"]["pm_steps"]), 2)

    def test_non_compact_missing_task_block_keeps_old_path(self):
        agent = Scripted(self.dir, tasks=["No block here"])
        _, state = self.go(agent, compact=False, budget=Budget(1000, 5, retries=0))
        self.assertEqual(state["summary"], "Invalid task plan")

    def test_two_malformed_replies_escalate_without_a_third_call(self):
        agent = Broken(self.dir, "specification", [decode_error(), decode_error(), decode_error()])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(self.steps(agent), ["specification"] * 2)

    def test_mixed_malformed_kinds_count_together(self):
        agent = Broken(self.dir, "plan", [sorted(MALFORMED)[1], RuntimeError("Invalid summary")])
        _, state = self.go(agent, max_steps=2)
        self.assertEqual(state["summary"], "Malformed PM reply")
        self.assertEqual(self.steps(agent), ["specification", "plan", "plan"])

    def test_non_compact_decode_error_still_propagates(self):
        agent = Broken(self.dir, "specification", [decode_error()])
        _, state = self.go(agent, compact=False, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "pm stopped: JSONDecodeError"))
        self.assertEqual(self.steps(agent), ["specification"])

    def test_known_tokens_are_charged_in_bb_mode(self):
        rate = {name: 2.0 for name in bb.RATE_ENV}
        state = dict(mode="bb", rate=rate, tokens=0, cost_usd=0, pending={}, compact=True, outputs={})

        def agent(stage, context, usd, tokens, seconds):
            error = decode_error()
            error.known_tokens = 7
            raise error

        agent.caps_spend = True
        stop, result, _ = pm_turns(state, agent, {}, Scripted(self.dir).read_issue(), Budget(1000, 5))
        self.assertEqual(stop, ("escalate", "Malformed PM reply"))
        self.assertEqual(state["tokens"], 14)
        self.assertAlmostEqual(state["cost_usd"], 14 * 2.0 / 1_000_000)
        self.assertIs(state["pending"]["usage_unknown"], True)
        self.assertEqual([r["tokens"] for r in state["pending"]["pm_steps"]], [7, 7])
        self.assertTrue(all(r["usage_unknown"] for r in state["pending"]["pm_steps"]))

    def test_unknown_usage_is_marked_even_without_known_tokens(self):
        state = dict(mode="fixture", tokens=0, cost_usd=0, pending={}, compact=True, outputs={})

        def agent(*args):
            raise decode_error()

        pm_turns(state, agent, {}, Scripted(self.dir).read_issue(), Budget(1000, 5))
        self.assertIs(state["pending"]["usage_unknown"], True)
        self.assertEqual(state["tokens"], 0)

    def test_budget_shows_usage_partly_unknown_after_a_repair(self):
        agent = Broken(self.dir, "specification", [decode_error()])
        journal, _ = self.go(agent, name="issue-37.sqlite3", max_steps=2)
        self.assertIs([e for e in journal.history() if e["stage"] == "pm"][0]["usage_unknown"], True)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT)")
            db.execute("INSERT INTO receipts VALUES (1, 37, 'reported')")
            with patch.object(phone, "repository", return_value="owner/repo"):
                text = phone.budget_report(db, self.dir)
        self.assertIn("PM: ", text)
        self.assertIn("usage partly unknown", text)
        self.assertIn("(incomplete)", text)

    def test_repair_stops_when_the_allowance_is_gone(self):
        agent = Broken(self.dir, "specification", [decode_error()])
        state = dict(mode="fixture", tokens=995, cost_usd=0, pending={}, compact=True, outputs={})
        stop, _, _ = pm_turns(state, agent, {}, agent.read_issue(), Budget(1000, 5, turn_tokens=10))
        self.assertEqual(stop, ("budget_exhausted", "Below the per-turn minimum"))
        self.assertEqual(agent.pm_calls, [])


class PassCapTests(Base):
    def failing(self, agent):
        original = agent.__call__

        def call(stage, context, *args):
            result = original(stage, context, *args)
            if stage == "pm" and context["pm_step"] == "plan":
                result["verdict"] = "fail"
            return result
        return call

    def test_a_third_full_pass_never_starts(self):
        agent = Scripted(self.dir)
        journal = Journal(self.dir / "cap.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), Budget(1000, 5, retries=5), "fixture")
        state = journal.load()
        state["compact"] = True
        journal.save(state)
        state = run(journal, agent, self.failing(agent), agent.checks, "fixture")
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "PM retry limit reached"))
        self.assertEqual(self.steps(agent), ["specification", "plan"] * 2)
        self.assertEqual(state["pm_passes"], 2)

    def test_non_compact_runs_keep_retrying(self):
        agent = Scripted(self.dir)
        journal = Journal(self.dir / "free.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), Budget(1000, 5, retries=2), "fixture")
        state = run(journal, agent, self.failing(agent), agent.checks, "fixture")
        self.assertEqual(state["summary"], "Retry limit reached")
        self.assertEqual(len(agent.pm_calls), 6)
        self.assertNotIn("pm_passes", state)

    def test_task_repair_is_not_a_full_pass(self):
        bad = task_block([dict(CARD, criteria=[2])])
        agent = Scripted(self.dir, tasks=[bad, task_block([CARD])])
        _, state = self.go(agent, max_steps=3)
        self.assertEqual(state["stage"], "consistency_review")
        self.assertEqual(state["pm_passes"], 1)


class ReviewReplayTests(Base):
    def test_68_replay_review_ok_reaches_dev(self):
        agent = Scripted(self.dir)
        journal, state = self.go(agent, max_steps=3)
        self.assertEqual(state["stage"], "dev")
        self.assertTrue(state["consistency_passed"])
        self.assertEqual([e["target"] for e in journal.history()], ["pm", "consistency_review", "dev"])


class IntakePromptTests(unittest.TestCase):
    def test_intake_prompt_has_the_split_and_infrastructure_rule(self):
        text = build_prompt("intake", dict(issue=dict(number=None, body=[dict(text="Add a page")])))
        for needle in ("SPLIT", "more than about 3 task cards", "cloud resources", "DNS",
                       "deployment workflows", "secrets"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
