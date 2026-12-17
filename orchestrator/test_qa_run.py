"""Exercise managed QA transitions with an in-process Issue transport."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .feedback import DefiniteRejection
from .graph import Budget, Journal, run
from .proof import Fixture


class Scenario(Fixture):
    issue = 37

    def __init__(self, directory, scenario=None):
        super().__init__(directory)
        self.scenario = self if scenario is None else scenario
        self.comments = []
        self.posts = 0
        self.publications = 0
        self.check_calls = 0
        self.calls = {"dev": 0, "qa": 0}
        self.fault = "verdict"
        self.post_fault = None
        self.change_on_retry = True
        self.hide_comments = False

    def at(self, tree):
        return Scenario(tree, self.scenario)

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        scenario = self.scenario
        if stage in scenario.calls:
            scenario.calls[stage] += 1
        count = scenario.calls.get(stage, 1)
        if stage == "dev" and count > 1 and not scenario.change_on_retry:
            result = dict(verdict="pass", summary="Candidate unchanged", tokens=0, cost_usd=0)
        else:
            result = super().__call__(stage, context, remaining_usd, remaining_tokens, timeout)
        result["session_id"] = f"{stage}-{count}"
        if stage != "qa":
            return result
        if scenario.fault == "missing-session":
            result.pop("session_id")
        elif scenario.fault == "reused-session":
            result["session_id"] = "dev-1"
        elif scenario.fault == "exception":
            raise RuntimeError("private invocation output")
        elif scenario.fault == "provider":
            result["fatal"] = True
        elif scenario.fault == "budget":
            result["tokens"] = remaining_tokens + 1
        elif scenario.fault == "always-fail" or (scenario.fault == "verdict" and count == 1):
            result.update(verdict="fail", summary=json.dumps([
                dict(criterion=self.criterion, verdict="FAIL", evidence="private QA output")
            ]))
        return result

    def checks(self):
        self.check_calls += 1
        if self.fault == "empty-checks":
            return []
        return [dict(command="python private-argument", exit_code=int(
            self.fault == "check" and self.check_calls == 1
        ))]

    def issue_comments(self):
        return [] if self.hide_comments else self.comments.copy()

    def post_issue_comment(self, body):
        self.posts += 1
        if self.post_fault == "rejection":
            self.post_fault = None
            raise DefiniteRejection("rejected")
        if self.post_fault == "timeout-before-send":
            raise TimeoutError("no receipt")
        receipt = dict(id=self.posts, body=body)
        self.comments.append(receipt)
        if self.post_fault == "timeout-after-send":
            raise TimeoutError("no receipt")
        return receipt

    def publish(self, summary, expected_digest):
        self.publications += 1
        return super().publish(summary, expected_digest)


class ManagedQATest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def start(self, *, retries=2):
        self.fixture = Scenario(self.root)
        self.journal = Journal(self.root / "run.sqlite3")
        self.addCleanup(self.journal.close)
        self.journal.start(self.fixture.read_issue(), Budget(100, 1, retries), "live")

    def advance(self, count=None):
        return run(self.journal, self.fixture, self.fixture, self.fixture.checks, "live", max_steps=count)

    def test_failed_criterion_returns_to_dev_then_publishes_fresh_pass(self):
        self.start()
        state = self.advance()
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual(state["retries"], 1)
        self.assertEqual(self.fixture.calls, {"dev": 2, "qa": 2})
        self.assertEqual(self.fixture.publications, 1)
        self.assertEqual(self.fixture.posts, 1)
        body = self.fixture.comments[0]["body"]
        self.assertIn("QA round 1 failed", body)
        self.assertIn(self.fixture.criterion, body)
        self.assertIn("Return to Dev and run fresh QA", body)
        self.assertNotIn("private", body)
        self.assertNotEqual(state["digest"], state["feedback"]["digest"])
        self.assertEqual(state["evidence"]["qa"]["session"], "qa-2")

    def test_check_failure_reopens_fix_task_and_is_reported_when_exhausted(self):
        for retries, stage in ((1, "dev"), (0, "escalate")):
            with self.subTest(retries=retries), TemporaryDirectory() as directory:
                self.root = Path(directory)
                self.start(retries=retries)
                self.fixture.fault = "check"
                state = self.advance(5)
                self.assertEqual(state["stage"], stage)
                self.assertEqual(state["task_status"].get("fix-1"), "pending" if retries else None)
                self.assertEqual(self.fixture.posts, 1)
                body = self.fixture.comments[0]["body"]
                self.assertIn("Python FAIL", body)
                self.assertNotIn("private", body)
                self.assertEqual(self.fixture.publications, 0)
                self.journal.close()

    def test_each_failed_round_has_its_own_marker(self):
        self.start(retries=1)
        self.fixture.fault = "always-fail"
        state = self.advance()
        self.assertEqual(state["stage"], "escalate")
        self.assertEqual(state["retries"], 1)
        self.assertEqual(self.fixture.posts, 2)
        self.assertEqual(self.fixture.publications, 0)
        first, second = (row["body"] for row in self.fixture.comments)
        self.assertIn(f"<!-- earsburning-qa:{state['run_id']}:1 -->", first)
        self.assertIn(f"<!-- earsburning-qa:{state['run_id']}:2 -->", second)
        self.assertIn("Stop the run for human review", second)
        self.advance()
        self.assertEqual(self.fixture.posts, 2)

    def test_uncertain_post_holds_retry_until_marker_is_visible(self):
        self.start()
        self.fixture.post_fault = "timeout-after-send"
        state = self.advance()
        self.assertEqual(state["stage"], "blocked")
        self.assertEqual(state["feedback"]["status"], "blocked")
        self.assertEqual(state["task_status"], {"decision": "done"})
        self.assertEqual(state["retries"], 0)
        self.assertEqual(self.fixture.publications, 0)
        self.fixture.hide_comments = True
        self.assertEqual(self.advance()["stage"], "blocked")
        self.assertEqual(self.fixture.posts, 1)
        self.fixture.hide_comments = False
        state = self.advance(0)
        self.assertEqual(state["stage"], "dev")
        self.assertEqual(state["task_status"], {"decision": "pending"})
        self.assertEqual(state["retries"], 1)
        self.assertEqual(self.advance(0)["retries"], 1)
        self.assertEqual(self.advance()["stage"], "await_dev")
        self.assertEqual(self.fixture.posts, 1)

    def test_unknown_outcome_without_marker_stays_blocked(self):
        self.start()
        self.fixture.post_fault = "timeout-before-send"
        self.assertEqual(self.advance()["stage"], "blocked")
        self.assertEqual(self.advance()["stage"], "blocked")
        self.assertEqual(self.fixture.posts, 1)
        self.assertEqual(self.fixture.calls, {"dev": 1, "qa": 1})

    def test_verified_rejection_allows_one_more_post(self):
        self.start()
        self.fixture.post_fault = "rejection"
        state = self.advance()
        self.assertEqual(state["feedback"]["status"], "rejected")
        self.assertEqual(state["retries"], 0)
        self.assertEqual(self.advance()["stage"], "await_dev")
        self.assertEqual(self.fixture.posts, 2)
        self.assertEqual(len(self.fixture.comments), 1)

    def test_failed_rounds_without_approval_report_before_escalating(self):
        for fault in ("budget", "provider", "exception", "missing-session", "reused-session", "empty-checks"):
            with self.subTest(fault=fault), TemporaryDirectory() as directory:
                self.root = Path(directory)
                self.start(retries=0)
                self.fixture.fault = fault
                state = self.advance()
                self.assertEqual(state["stage"], "escalate")
                self.assertEqual(state["feedback"]["status"], "sent")
                self.assertEqual(self.fixture.posts, 1)
                self.assertEqual(self.fixture.publications, 0)
                self.assertNotIn("private", self.fixture.comments[0]["body"])
                self.journal.close()

    def test_unchanged_retry_stops_before_checks_and_qa(self):
        self.start()
        self.fixture.change_on_retry = False
        self.assertEqual(self.advance()["stage"], "escalate")
        self.assertEqual(self.fixture.check_calls, 1)
        self.assertEqual(self.fixture.calls, {"dev": 2, "qa": 1})
        self.assertEqual(self.fixture.posts, 1)
        self.assertEqual(self.fixture.publications, 0)

    def test_missing_or_stale_evidence_blocks_publication(self):
        for fault in ("missing", "stale"):
            with self.subTest(fault=fault), TemporaryDirectory() as directory:
                self.root = Path(directory)
                self.start()
                self.fixture.fault = None
                state = self.advance(5)
                self.assertEqual(state["stage"], "deploy_dev")
                if fault == "missing":
                    state["evidence"].pop("qa")
                    self.journal.save(state)
                else:
                    self.fixture.path.write_text("# changed after QA\n", encoding="utf-8")
                self.assertEqual(self.advance()["stage"], "escalate")
                self.assertEqual(self.fixture.publications, 0)
                self.journal.close()

    def test_retired_qa_reports_on_resume_without_reopening(self):
        self.start()
        state = self.advance(4)
        self.assertEqual(state["stage"], "qa")
        state["pending"] = dict(id="interrupted", stage="qa")
        self.journal.save(state)
        self.journal.retire("interrupted")
        self.assertEqual(self.fixture.posts, 0)
        state = self.advance()
        self.assertEqual(state["stage"], "escalate")
        self.assertEqual(state["retries"], 0)
        self.assertEqual(self.fixture.posts, 1)
        self.assertEqual(self.fixture.publications, 0)
