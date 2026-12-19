"""Per-turn spend guards: refuse a turn the allowance cannot cover (#286)."""
import copy
import tempfile
import unittest
from pathlib import Path

from .backend import ClaudeCli
from .graph import Budget, Journal, run, turn_refused
from .proof import Fixture
from .test_pm_steps import CARD, Scripted, task_block


class Counting(Fixture):
    """Fixture agent that counts calls and can be told to spend a lot."""

    def __init__(self, directory, spend=None, caps_spend=True):
        super().__init__(directory)
        self.calls, self.spend = [], dict(spend or {})
        self.caps_spend = caps_spend

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        self.calls.append((stage, remaining_usd, remaining_tokens))
        result = super().__call__(stage, context, remaining_usd, remaining_tokens, timeout)
        result["tokens"], result["cost_usd"] = self.spend.get(stage, (result["tokens"], result["cost_usd"]))
        return result


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def go(self, agent, budget, *, tokens=0, usd=0.0, **kwargs):
        journal = Journal(self.dir / "run.db")
        self.addCleanup(journal.close)
        journal.start(agent.read_issue(), budget, "fixture")
        if tokens or usd:
            state = journal.load()
            state.update(tokens=tokens, cost_usd=usd)
            journal.save(state)
        return journal, run(journal, agent, agent, agent.checks, "fixture", **kwargs)


class BeforeTheTurnTests(Base):
    def test_below_the_minimum_in_tokens_never_calls_the_agent(self):
        agent = Counting(self.dir)
        _, state = self.go(agent, Budget(1000, 5, turn_tokens=100), tokens=950)
        self.assertEqual((state["stage"], state["summary"]), ("budget_exhausted", "Below the per-turn minimum"))
        self.assertEqual(agent.calls, [])

    def test_below_the_minimum_in_dollars_never_calls_the_agent(self):
        agent = Counting(self.dir)
        _, state = self.go(agent, Budget(1000, 5, turn_usd=0.5), usd=4.8)
        self.assertEqual((state["stage"], state["summary"]), ("budget_exhausted", "Below the per-turn minimum"))
        self.assertEqual(agent.calls, [])

    def test_enough_allowance_still_runs(self):
        agent = Counting(self.dir)
        _, state = self.go(agent, Budget(1000, 5, turn_tokens=100, turn_usd=0.5), max_steps=1)
        self.assertEqual(state["stage"], "pm")
        self.assertEqual(len(agent.calls), 1)

    def test_old_limits_refuse_only_an_empty_allowance(self):
        agent = Counting(self.dir)
        self.assertIsNone(turn_refused(Budget(100, 1), agent, 1, 0.0001))
        self.assertEqual(turn_refused(Budget(100, 1), agent, 0, 1), "Below the per-turn minimum")
        self.assertEqual(turn_refused(Budget(100, 1), agent, 1, 0.00001), "Below the per-turn minimum")

    def test_pm_steps_are_checked_before_each_call(self):
        agent = Scripted(self.dir)
        agent.spend = {"specification": (90, 0.01)}
        _, state = self.go(agent, Budget(100, 5, turn_tokens=20), max_steps=2)
        self.assertEqual((state["stage"], state["summary"]), ("budget_exhausted", "Below the per-turn minimum"))
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification"])

    def test_cli_cap_is_never_above_the_allowance(self):
        cli = ClaudeCli(self.dir)
        self.assertTrue(cli.caps_spend)
        for remaining in (0.12349, 0.0001, 3.0, 4.99999):
            argv = cli.build_argv("pm", remaining)
            cap = float(argv[argv.index("--max-budget-usd") + 1])
            self.assertLessEqual(cap, remaining)


class UncappedTests(Base):
    def test_uncapped_agent_below_one_turn_is_never_called(self):
        agent = Counting(self.dir, caps_spend=False)
        budget = Budget(1000, 5, turn_max_tokens=500)
        _, state = self.go(agent, budget, tokens=600)
        self.assertEqual((state["stage"], state["summary"]), ("budget_exhausted", "Below one uncapped turn"))
        self.assertEqual(agent.calls, [])

    def test_uncapped_agent_below_one_turn_in_dollars(self):
        agent = Counting(self.dir, caps_spend=False)
        _, state = self.go(agent, Budget(1000, 5, turn_max_usd=1.0), usd=4.5)
        self.assertEqual(state["summary"], "Below one uncapped turn")
        self.assertEqual(agent.calls, [])

    def test_capped_agent_runs_below_the_turn_maximum(self):
        agent = Counting(self.dir, caps_spend=True)
        _, state = self.go(agent, Budget(1000, 5, turn_max_tokens=500), tokens=600, max_steps=1)
        self.assertEqual(len(agent.calls), 1)

    def test_wave_is_cut_to_the_tasks_one_turn_each_can_cover(self):
        class Multi(Scripted):
            caps_spend = False

            def at(self, tree):
                clone = copy.copy(self)
                clone.path = Path(tree) / "decision.py"
                return clone

            def changes(self, tree=None):
                tree = Path(tree or self.path.parent)
                return {f.name: f.read_bytes() for f in tree.glob("*.py")}

            def __call__(self, stage, context, *args):
                if stage == "dev":
                    self.dev.append(context["task"]["id"])
                    (self.path.parent / context["task"]["files"][0]).write_text("x = 1\n", encoding="utf8")
                    return dict(verdict="pass", summary="done", tokens=3, cost_usd=0.01)
                return super().__call__(stage, context, *args)

        cards = [dict(CARD, id=name, files=[f"{name}.py"]) for name in ("a", "b", "c")]
        agent = Multi(self.dir, tasks=[task_block(cards)])
        agent.dev = []
        _, state = self.go(agent, Budget(1000, 5, turn_max_tokens=400), max_steps=4)
        self.assertEqual(state["stage"], "dev")
        self.assertCountEqual(agent.dev, ["a", "b"])  # a wave runs its tasks in parallel threads
        self.assertEqual(state["task_status"], {"a": "done", "b": "done", "c": "pending"})

    def test_wave_with_no_covered_task_stops(self):
        agent = Scripted(self.dir)
        agent.caps_spend = False
        _, state = self.go(agent, Budget(1000, 5, turn_max_tokens=995), max_steps=4)
        self.assertEqual(state["stage"], "budget_exhausted")
        self.assertEqual(state["summary"], "Below one uncapped turn")


class OverrunTests(Base):
    def test_overrun_turn_ends_the_run_and_keeps_real_amounts(self):
        agent = Counting(self.dir, spend={"intake": (5000, 9.5)})
        journal, state = self.go(agent, Budget(1000, 5, turn_tokens=10, turn_usd=0.1))
        self.assertEqual((state["stage"], state["summary"]),
                         ("budget_exhausted", "Provider exceeded allowance, output discarded"))
        self.assertNotIn("intake", state["outputs"])
        self.assertEqual(len(agent.calls), 1)
        event = journal.history()[0]
        self.assertEqual((event["tokens"], event["cost_usd"]), (5000, 9.5))

    def test_88_replay_pm_spends_past_the_limit_then_stops(self):
        agent = Scripted(self.dir)
        agent.spend = {"specification": (400, 7.83)}
        journal, state = self.go(agent, Budget(1000, 3, turn_tokens=10, turn_usd=0.25))
        self.assertEqual(state["stage"], "budget_exhausted")
        self.assertEqual([c[0] for c in agent.pm_calls], ["specification"])
        self.assertEqual(journal.history()[-1]["cost_usd"], 7.83)


class BudgetLimitTests(unittest.TestCase):
    def test_turn_values_above_the_run_limits_are_rejected(self):
        for changes in (dict(turn_tokens=101), dict(turn_max_tokens=101),
                        dict(turn_usd=1.5), dict(turn_max_usd=1.5)):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, "Invalid run limits"):
                Budget(100, 1, **changes)

    def test_bad_turn_values_are_rejected(self):
        for changes in (dict(turn_tokens=-1), dict(turn_usd=-0.1), dict(turn_usd=float("nan")),
                        dict(turn_max_usd=float("inf")), dict(turn_tokens=1.5), dict(turn_max_tokens="5"),
                        dict(turn_usd="1"), dict(turn_tokens=True)):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, "Invalid run limits"):
                Budget(100, 1, **changes)

    def test_values_equal_to_the_run_limits_are_valid(self):
        budget = Budget(100, 1, turn_tokens=100, turn_usd=1, turn_max_tokens=100, turn_max_usd=1.0)
        self.assertEqual(budget.turn_tokens, 100)

    def test_old_ledger_limits_load_with_defaults(self):
        old = dict(tokens=100, usd=1, retries=2, seconds=300)
        self.assertEqual(Budget(**old).turn_max_usd, 0.0)


if __name__ == "__main__":
    unittest.main()
