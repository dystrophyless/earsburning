from contextlib import closing
import json
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import sdd
from .checks import SUITE, verify
from .graph import Budget, Journal, run
from .proof import Fixture, proof


BLOCKER = dict(kind="incompatible_contract", ref="decision", impact="Missing contract", fix="Define return type")


class GraphTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture = Fixture(Path(tmp.name))
        self.file = Path(tmp.name) / "run.sqlite3"
        self.journal = Journal(self.file)
        self.addCleanup(self.journal.close)

    def start(self, **kwargs):
        self.journal.start(self.fixture.read_issue(), Budget(100, 1, **kwargs), "fixture")

    def advance(self, agent=None, **kwargs):
        return run(self.journal, self.fixture, agent or self.fixture, self.fixture.checks,
                   "fixture", **kwargs)

    def test_one_planner_and_reviewed_documents(self):
        self.start()
        state = self.advance()
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual([row["stage"] for row in self.journal.history()][:4],
                         ["intake", "pm", "consistency_review", "dev"])
        tree = self.fixture.tree_path()
        folder = tree / "docs/specs/features/issue-37"
        self.assertEqual(json.loads((folder / "tasks.json").read_text()), [state["tasks"][0]])
        self.assertIn(self.fixture.criterion, (folder / "spec.md").read_text())
        self.assertIn("change decision.py", (folder / "plan.md").read_text())
        (folder / "plan.md").write_text("different plan")
        with self.assertRaises(ValueError):
            sdd.materialize(tree, state)

    def test_progress_callback_sees_each_stage_and_cannot_break_the_run(self):
        self.start()
        seen = []

        def broken(event):
            # Each notification follows a committed journal boundary.
            stored = self.journal.load()
            if event.get("target") is None:
                self.assertEqual(stored["pending"]["id"], event["id"])
            else:
                self.assertIsNone(stored["pending"])
                self.assertEqual(self.journal.history()[-1]["id"], event["id"])
            seen.append(dict(event))
            event["target"] = "escalate"  # A copy. The run must not see this change.
            raise RuntimeError("notification failure")

        state = self.advance(progress=broken)
        history = self.journal.history()
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual([e["id"] for e in seen[::2]], [e["id"] for e in history])
        self.assertEqual([e["id"] for e in seen[1::2]], [e["id"] for e in history])
        self.assertTrue(all(e.get("target") is None for e in seen[::2]))
        self.assertEqual([e["target"] for e in seen[1::2]], [e["target"] for e in history])

    def test_design_requires_approved_input(self):
        issue = self.fixture.read_issue()
        tree = self.fixture.tree_path()
        cards = [{"files": ["frontend/page.tsx"]}]
        self.assertFalse(sdd.design_ready(tree, issue, "UI: none", cards))
        self.assertFalse(sdd.design_ready(tree, issue, "UI: required", cards))
        design = tree / "docs/specs/features/issue-37/ui-spec.md"
        design.parent.mkdir(parents=True)
        design.write_text("Status: Approved")
        self.assertTrue(sdd.design_ready(tree, issue, "UI: required", cards))
        design.write_text("Status: Draft\\nStatus: Approved")
        self.assertFalse(sdd.design_ready(tree, issue, "UI: required", cards))

    def test_external_veto_and_fresh_retry(self):
        events = proof()["events"]
        qa = [e for e in events if e["stage"] == "qa"]
        self.assertEqual([e["checks"][0]["exit_code"] for e in qa], [1, 0])
        self.assertNotEqual(qa[0]["id"], qa[1]["id"])

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            self.journal.start(dict(self.fixture.read_issue(), labels=[]), Budget(1, 1), "fixture")
        self.start()
        with self.assertRaises(sqlite3.IntegrityError):
            self.start()
        with self.assertRaises(ValueError):
            run(self.journal, None, None, None, "live")

    def test_inflight_never_replayed(self):
        self.start()
        with self.assertRaises(KeyboardInterrupt):
            self.advance(lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
        with self.assertRaises(RuntimeError):
            self.advance()

    def test_operator_can_retire_only_the_inspected_node(self):
        self.start()
        with self.assertRaises(KeyboardInterrupt):
            self.advance(lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
        node_id = self.journal.load()["pending"]["id"]
        retire = self.journal.retire
        with self.assertRaises(ValueError):
            retire("old")
        retire(node_id)
        self.assertEqual(self.advance()["stage"], "escalate")
        self.assertTrue(self.journal.history()[-1]["usage_unknown"])
        with self.assertRaises(ValueError):
            retire(node_id)

    def test_resume_and_stale_writer(self):
        self.start()
        stale = self.journal.load()
        self.assertEqual(self.advance(max_steps=3)["stage"], "dev")
        with self.assertRaises(RuntimeError):
            self.journal.save(stale)
        self.journal.close()
        self.journal = Journal(self.file)
        self.addCleanup(self.journal.close)
        self.assertEqual(self.advance()["stage"], "await_dev")
        self.assertEqual(len(self.journal.history()), 8)

    def test_pm_must_keep_original_checks(self):
        public_issue = dict(self.fixture.read_issue(), body=(
            "## Description\nHandle updates\n## Acceptance criteria\n"
            "- [ ] Preserve user decisions\n- [ ] Handle edits"
        ))
        with patch.object(self.fixture, "read_issue", return_value=public_issue):
            self.start()
            state = self.advance(max_steps=2)
        self.assertEqual(state["stage"], "clarify")
        self.assertNotIn("plan", state)

    def test_issue_changed(self):
        self.start()
        self.advance(max_steps=1)
        other = dict(self.fixture.read_issue(), body="new")
        with patch.object(self.fixture, "read_issue", return_value=other):
            self.assertEqual(self.advance()["stage"], "clarify")

    def test_retry_limit(self):
        self.start(retries=0)
        self.assertEqual(self.advance()["stage"], "escalate")
        self.assertEqual(len(self.journal.history()), 5)

    def test_review_blocks_dev_until_revised_plan_passes(self):
        self.start()
        seen = []
        def review(stage, context, *args):
            result = self.fixture(stage, context, *args)
            if stage == "pm" and seen:
                result["summary"] = result["summary"].replace("Plan:", "Updated plan:")
            if stage == "consistency_review":
                seen.append(context["outputs"])
                if len(seen) == 1:
                    result.update(verdict="fail", summary=json.dumps([BLOCKER]))
            return result

        self.assertEqual(self.advance(review, max_steps=3)["stage"], "pm")
        self.assertFalse(self.fixture.path.exists())
        self.assertEqual(self.advance(review, max_steps=2)["stage"], "dev")
        self.assertIn("pm", seen[0])
        self.assertIn("Updated plan", seen[1]["implementation_plan"])
        self.assertEqual(json.loads(seen[1]["consistency_review"]), [BLOCKER])
        self.assertEqual(self.journal.load()["retries"], 0)
        self.assertEqual(self.advance()["stage"], "await_dev")

    def test_review_notes_and_blocker_limit(self):
        for kind, target, attempts in (("note", "dev", 1), ("security", "escalate", 2)):
            with self.subTest(kind=kind), closing(Journal(self.file.with_name(kind + ".db"))) as journal:
                journal.start(self.fixture.read_issue(), Budget(100, 1, retries=8), "fixture")
                def review(stage, context, *args):
                    result = self.fixture(stage, context, *args)
                    if stage == "consistency_review":
                        result.update(verdict="fail", summary=json.dumps([dict(BLOCKER, kind=kind)]))
                    return result
                state = run(journal, self.fixture, review, self.fixture.checks, "fixture", max_steps=1 + attempts*2)
                self.assertEqual(state["stage"], target)
                rows = [e for e in journal.history() if e["stage"] == "consistency_review"]
                self.assertEqual([e["attempt"] for e in rows], list(range(1, attempts+1)))
                self.assertEqual(rows[-1]["review"], "pass_with_notes" if kind == "note" else "blocked")
                self.assertFalse(self.fixture.path.exists())

    def test_review_budget_stops_before_dev(self):
        self.start(retries=0)
        def reject(stage, context, *args):
            result = self.fixture(stage, context, *args)
            if stage == "consistency_review":
                result.update(verdict="fail", summary=json.dumps([BLOCKER]))
            return result
        self.assertEqual(self.advance(reject)["stage"], "escalate")
        self.assertFalse(self.fixture.path.exists())

    def test_engineering_rework(self):
        self.start()
        def reject(stage, context, *args):
            result = self.fixture(stage, context, *args)
            if stage == "pm":
                result["verdict"] = "fail"
            return result

        self.assertEqual(self.advance(reject)["stage"], "escalate")
        self.assertFalse(self.fixture.path.exists())

    def test_budget_and_secret(self):
        self.start()
        state = self.advance(lambda *args: dict(verdict="pass", summary="token=example_private",
                                                tokens=100, cost_usd=0.2))
        self.assertEqual(state["stage"], "budget_exhausted")
        self.assertNotIn("example_private", json.dumps(state))
        self.assertEqual(state["cost_usd"], 0.2)

    def test_terminal_intake(self):
        self.start()
        state = self.advance(lambda *args: dict(verdict="reject", summary="duplicate",
                                                tokens=1, cost_usd=0))
        self.assertEqual(state["stage"], "rejected")
        self.assertFalse(self.fixture.path.exists())

    def test_valid_qa_evidence_survives_redaction(self):
        self.start()
        fixture = self.fixture

        class WithHeader:
            def __init__(self, role=fixture):
                self.role = role

            def at(self, tree):
                return WithHeader(fixture.at(tree))

            def __call__(self, stage, *args):
                result = self.role(stage, *args)
                if stage == "qa":
                    rows = json.loads(result["summary"])
                    rows[0]["evidence"] = "test sets Authorization: private_placeholder"
                    result["summary"] = json.dumps(rows)
                return result

        state = self.advance(WithHeader())
        self.assertEqual(state["stage"], "await_dev")
        self.assertNotIn("private_placeholder", json.dumps(state))
        self.assertTrue(json.loads(state["outputs"]["qa"])[0]["evidence"])

    def test_bearer_value_is_private(self):
        self.start()
        state = self.advance(lambda *args: dict(verdict="reject",
                             summary="Authorization: Bearer private_placeholder", tokens=2, cost_usd=0))
        self.assertNotIn("private_placeholder", json.dumps(state))

    def test_candidate_timeout_is_a_failed_check(self):
        import subprocess
        with patch("orchestrator.checks.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 124)):
            try:
                results = verify(Path("."), "test@sha256:" + "a" * 64, 60)
            except RuntimeError:
                results = []
        self.assertIn(124, [c["exit_code"] for c in results])

    def test_subcent_rounding_cannot_disable_cli_limit(self):
        from .backend import ClaudeCli
        cli = ClaudeCli(self.file.parent)
        with self.assertRaises(ValueError):
            cli.build_argv("dev", 0.000001)

    def test_missing_qa_evidence(self):
        self.start()
        def bad(stage, *args):
            result = self.fixture(stage, *args)
            if stage == "qa":
                result["summary"] = "[]"
            return result

        self.assertEqual(self.advance(bad)["stage"], "escalate")

    def test_human_boundary(self):
        self.start()
        with patch.object(self.fixture, "publish", return_value=dict(
                pr_url="test", dev_url="verified fixture", sha="test")):
            self.assertEqual(self.advance()["stage"], "await_human")
        self.assertEqual(self.advance()["stage"], "await_human")
        self.assertEqual(len(self.journal.history()), 8)

    def test_overrun_and_invalid_cost(self):
        self.start()
        self.assertEqual(self.advance(lambda *args: dict(verdict="pass", summary="ok",
                         tokens=1, cost_usd=1.1))["stage"], "budget_exhausted")
        for bad in [float("inf"), float("nan"), 0, -1]:
            with self.assertRaises(ValueError):
                Budget(1, bad)

    def test_preloaded_immutable_image_id(self):
        import subprocess
        with patch("orchestrator.checks.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0)):
            try:
                results = verify(Path("."), "sha256:" + "a" * 64, 60)
            except ValueError:
                results = []
        self.assertEqual([c["exit_code"] for c in results], [0] * len(SUITE))

    def test_verifier_rejects_unpinned_image(self):
        with self.assertRaises(ValueError):
            verify(Path("."), "latest", 10)
