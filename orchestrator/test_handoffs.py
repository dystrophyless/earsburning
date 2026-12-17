"""Regression coverage for role handoffs in #138."""
from contextlib import closing, nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from . import graph, tasks
from .backend import build_prompt
from .delivery import Delivery
from .test_pm_steps import Scripted


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_plan_orders(self):
        heading = "## Implementation plan"
        for ui in ("UI: none", "UI: required"):
            for lines in ([ui], [heading, ui], [ui, heading]):
                text = "\r\n\r\n".join([*lines, "Line one\nLine two"])
                self.assertEqual(graph.accept_plan(text), ui + "\nLine one\nLine two")
        for bad in [heading + "\nPlan", "UI: none\n" + heading,
                    "UI: none\n" + heading + "\nUI: required\nPlan",
                    "UI: none\nPlan\nUI: none", "UI: none\n" + heading + "\n" + heading + "\nPlan"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                graph.accept_plan(bad)

    def test_first_review_after_pm_retry_and_real_correction(self):
        agent = Scripted(self.root, plan=["UI: none\n\n## Implementation plan\n\nCheck revisions"])
        seen = []
        blocker = dict(kind="missing_requirement", ref="criterion 1", impact="Missing", fix="Check")
        def answer(stage, context, *args):
            result = agent(stage, context, *args)
            if stage == "consistency_review":
                seen.append(context)
                if len(seen) == 1:
                    result.update(verdict="fail", summary=json.dumps([blocker]))
            return result

        with closing(graph.Journal(self.root / "run.db")) as journal:
            journal.start(agent.read_issue(), graph.Budget(1000, 5), "fixture")
            state = graph.run(journal, agent, answer, agent.checks, "fixture", max_steps=1)
            state["retries"] = 1
            journal.save(state)
            state = graph.run(journal, agent, answer, agent.checks, "fixture", max_steps=4)
            events = [e for e in journal.history() if e["stage"] == "consistency_review"]
        self.assertEqual((state["stage"], state["retries"]), ("dev", 1))
        self.assertEqual([e["attempt"] for e in events], [1, 2])
        self.assertEqual([ctx["attempt"] for ctx in seen], [1, 2])
        self.assertNotIn("consistency_review", seen[0]["outputs"])
        self.assertEqual(json.loads(seen[1]["outputs"]["consistency_review"]), [blocker])

    def test_bb_dev_wave_supplies_isolated_candidate(self):
        agent = Scripted(self.root)
        with closing(graph.Journal(self.root / "run.db")) as journal:
            journal.start(agent.read_issue(), graph.Budget(1000, 5), "fixture")
            state = graph.run(journal, agent, agent, agent.checks, "fixture", max_steps=3)
        state.update(mode="bb", pending={}, rate={})
        copy = self.root / "copy"
        copy.mkdir()
        (copy / "decision.py").write_text("revision = 4\npassword = 'hidden-value'")
        (copy / "unrelated.py").write_text("other-product")
        delivery = Mock(spec=Delivery)
        delivery.tree_path.return_value = self.root
        delivery.isolate.return_value = nullcontext(copy)
        delivery.changes.return_value = {}
        dev = Mock()
        dev.at.return_value.return_value = dict(verdict="pass", summary="ok", tokens=1, cost_usd=0)
        with patch("orchestrator.tasks.command", return_value="decision.py\0unrelated.py\0"), \
                patch.object(graph, "verify_bb", return_value={}):
            graph.wave(state, delivery, dev, agent.read_issue(), graph.Budget(1000, 5), 900, 4)
        context = dev.at.return_value.call_args.args[1]
        prompt = build_prompt("dev", context)
        self.assertIn("revision = 4", prompt)
        self.assertIn("[redacted]", prompt)
        self.assertNotIn("hidden-value", prompt)
        self.assertNotIn("other-product", prompt)
        self.assertNotIn("revision = 4", build_prompt("pm", context))

    def test_retry_and_denials(self):
        files = {"docs.md": b"documentation", "new_test.py": b"candidate", "test_old.py": b"baseline",
                 ".env": b"secret", "AGENTS.md": b"policy", "binary": b"a\0b", "bad": b"\xff",
                 "big": b"z" * 96000, "ignored": b"ignored", "test_added.py": b"retry"}
        for name, data in files.items():
            (self.root / name).write_bytes(data)
        additions = {"test_added.py": b"retry"}
        tracked = set(files) - {"ignored", "test_added.py"}
        with patch("orchestrator.tasks.command", return_value="\0".join(tracked)):
            refs = tasks.dev_sources(self.root, [*files, "missing.py"], additions)
        self.assertEqual(refs["docs.md"], "documentation")
        self.assertEqual(refs["test_added.py"], "retry")
        with self.assertRaises(ValueError):
            tasks.safe_path("test_added.py", self.root)
        for name in ("test_old.py", ".env", "AGENTS.md", "binary", "bad", "big", "ignored", "missing.py"):
            self.assertTrue(refs[name].startswith("[omitted"), name)

    def test_link_is_omitted(self):
        (self.root / "target").write_text("private")
        try:
            (self.root / "link").symlink_to("target")
        except OSError:
            self.skipTest("Symlinks unavailable")
        with patch("orchestrator.tasks.command", return_value="link\0"):
            self.assertTrue(tasks.dev_sources(self.root, ["link"], {})["link"].startswith("[omitted"))
