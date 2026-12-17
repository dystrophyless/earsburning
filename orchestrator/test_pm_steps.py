"""PM writes the specification, plan and task cards in three validated turns (#110)."""
import json
import tempfile
import unittest
from pathlib import Path

from .backend import build_prompt
from .graph import Budget, Journal, run
from .proof import Fixture

SPEC = ("## Goal\nSurface changes once\n## Acceptance criteria\n- [ ] {criterion}"
        "\n## Out of scope\nIngestion\n## Constraints\nNo external calls")
PLAN = "UI: none\nPlan: change decision.py"
CARD = dict(id="decision", goal="Compare revisions strictly", files=["decision.py"],
            depends=[], criteria=[1], tests=["repeated revision does not reopen"])


def task_block(cards):
    return "```json tasks\n" + json.dumps(cards) + "\n```"


class Scripted(Fixture):
    """Answers each PM turn with only its own artifact unless a test overrides it."""

    def __init__(self, directory, **answers):
        super().__init__(directory)
        self.answers = {"specification": [SPEC.format(criterion=self.criterion)], "plan": [PLAN],
                        "tasks": [task_block([CARD])]}
        self.answers.update({k: list(v) for k, v in answers.items()})
        self.pm_calls, self.review = [], None
        self.spend = {}

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        if stage == "consistency_review":
            self.review = context
        if stage != "pm":
            return super().__call__(stage, context, remaining_usd, remaining_tokens, timeout)
        step = context["pm_step"]
        self.pm_calls.append((step, dict(context.get("accepted") or {}), dict(context["outputs"])))
        queue = self.answers[step]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        tokens, cost = self.spend.get(step, (3, 0.01))
        return dict(verdict="pass", summary=answer, tokens=tokens, cost_usd=cost)


class PmStepTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_graph(self, agent, budget=Budget(1000, 5), **kwargs):
        journal = Journal(self.dir / f"run{len(list(self.dir.glob('*.db')))}.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), budget, "fixture")
        return journal, run(journal, agent, agent, agent.checks, "fixture", **kwargs)

    def test_three_turns_feed_review_the_same_artifacts(self):
        agent = Scripted(self.dir)
        journal, state = self.run_graph(agent, max_steps=3)
        self.assertEqual(state["stage"], "dev")
        steps = [call[0] for call in agent.pm_calls]
        self.assertEqual(steps, ["specification", "plan", "tasks"])
        spec = SPEC.format(criterion=agent.criterion)
        self.assertEqual(agent.pm_calls[0][1], {})
        self.assertEqual(agent.pm_calls[1][1], {"specification": spec})
        self.assertEqual(agent.pm_calls[2][1], {"specification": spec, "plan": PLAN})
        # Review gets exactly what the single combined PM turn produced before.
        other = self.dir / "combined"
        other.mkdir()
        combined = Fixture(other)
        seen = {}

        def single(stage, context, *args):
            if stage == "consistency_review":
                seen.update(context["outputs"])
            return combined(stage, context, *args)
        old = Journal(other / "old.db")
        self.addCleanup(old.close)
        old.start(combined.read_issue(), Budget(1000, 5), "fixture")
        # The fixture answers every PM turn with the full combined text.
        run(old, combined, single, combined.checks, "fixture", max_steps=3)
        self.assertEqual(agent.review["outputs"]["pm"], seen["pm"])
        self.assertEqual(agent.review["outputs"]["implementation_plan"], seen["implementation_plan"])
        self.assertEqual(state["technical_plan"], "Plan: change decision.py")
        self.assertEqual(state["tasks"], [CARD])

    def test_each_turn_is_traced_and_charged(self):
        agent = Scripted(self.dir)
        agent.spend = {"specification": (5, 0.01), "plan": (7, 0.02), "tasks": (11, 0.04)}
        journal, state = self.run_graph(agent, max_steps=2)
        pm, = [e for e in journal.history() if e["stage"] == "pm"]
        self.assertEqual([(s["step"], s["tokens"], s["cost_usd"]) for s in pm["pm_steps"]],
                         [("specification", 5, 0.01), ("plan", 7, 0.02), ("tasks", 11, 0.04)])
        for row in pm["pm_steps"]:
            self.assertLessEqual(row["started"], row["ended"])
            self.assertTrue(row["accepted"])
        self.assertEqual((pm["tokens"], pm["cost_usd"]), (23, 0.07))
        self.assertEqual((state["tokens"], state["cost_usd"]), (23, 0.07))

    def test_budget_spent_by_a_turn_stops_the_next_turn(self):
        agent = Scripted(self.dir)
        agent.spend = {"specification": (60, 0.01)}
        _, state = self.run_graph(agent, budget=Budget(50, 5), max_steps=2)
        self.assertEqual(state["stage"], "budget_exhausted")
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification"])

    def test_spec_without_original_criterion_stops_before_planning(self):
        agent = Scripted(self.dir, specification=[SPEC.format(criterion="Something else entirely.")])
        _, state = self.run_graph(agent, max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("clarify", "PM omitted an original criterion"))
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification"])

    def test_malformed_spec_and_plan_stop_the_run(self):
        for step, answer, calls in (("specification", "## Goal\nOnly a goal", 1),
                                    ("plan", "Plan without a UI line", 2)):
            with self.subTest(step):
                agent = Scripted(self.dir, **{step: [answer]})
                _, state = self.run_graph(agent, max_steps=2)
                self.assertEqual((state["stage"], state["summary"]), ("escalate", f"Malformed PM {step}"))
                self.assertEqual(len(agent.pm_calls), calls)

    def test_failed_turn_retries_within_budget(self):
        agent = Scripted(self.dir)
        original = agent.__call__

        def failing(stage, context, *args):
            result = original(stage, context, *args)
            if stage == "pm" and context["pm_step"] == "plan":
                result["verdict"] = "fail"
            return result
        journal = Journal(self.dir / "fail.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), Budget(1000, 5, retries=1), "fixture")
        state = run(journal, agent, failing, agent.checks, "fixture")
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Retry limit reached"))
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification", "plan"] * 2)

    def test_invalid_tasks_repeat_only_the_task_turn(self):
        bad = task_block([dict(CARD, criteria=[2])])
        agent = Scripted(self.dir, tasks=[bad, task_block([CARD])])
        journal, state = self.run_graph(agent, max_steps=4)
        self.assertEqual(state["stage"], "dev")
        self.assertEqual(state["retries"], 0)
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification", "plan", "tasks", "tasks"])
        spec = SPEC.format(criterion=agent.criterion)
        self.assertEqual(agent.pm_calls[3][1], {"specification": spec, "plan": PLAN})
        self.assertIn("Your task plan was rejected", agent.pm_calls[3][2]["implementation_plan"])
        self.assertNotIn("pm_accepted", state)
        self.assertEqual([e["target"] for e in journal.history()][:3], ["pm", "pm", "consistency_review"])

    def test_invalid_tasks_exhaust_the_retry_budget(self):
        agent = Scripted(self.dir, tasks=["no block"])
        journal = Journal(self.dir / "tasks.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), Budget(1000, 5, retries=1), "fixture")
        state = run(journal, agent, agent, agent.checks, "fixture")
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Invalid task plan"))
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification", "plan", "tasks", "tasks", "tasks"])

    def test_each_turn_has_its_own_prompt_with_accepted_inputs(self):
        issue = {"number": 1, "title": "t"}
        first = build_prompt("pm", dict(issue=issue, pm_step="specification"))
        plan = build_prompt("pm", dict(issue=issue, pm_step="plan", accepted={"specification": "SPEC-X"}))
        cards = build_prompt("pm", dict(issue=issue, pm_step="tasks",
                                        accepted={"specification": "SPEC-X", "plan": "PLAN-Y"}))
        self.assertIn("PM STEP: specification.", first)
        self.assertNotIn("ACCEPTED", first)
        self.assertIn("PM STEP: plan.", plan)
        self.assertIn("<<<ACCEPTED_SPECIFICATION\nSPEC-X\nACCEPTED_SPECIFICATION>>>", plan)
        self.assertNotIn("PLAN-Y", plan)
        self.assertIn("PM STEP: tasks.", cards)
        self.assertIn("<<<ACCEPTED_PLAN\nPLAN-Y\nACCEPTED_PLAN>>>", cards)
        self.assertEqual(len({first, plan, cards}), 3)


if __name__ == "__main__":
    unittest.main()
