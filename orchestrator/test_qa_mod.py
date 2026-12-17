"""Offline regression tests for the publication and Issue feedback boundaries."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import evidence, feedback
from .delivery import Delivery
from .graph import Budget, Journal, failed_qa


CRITERIA = ["Retried work must be reviewed again.", "Verify the candidate before publishing."]
DIGEST = "a" * 64
ISSUE = dict(number=129, title="Managed QA", body="Issue criteria", labels=["ai-agent"])


def candidate():
    return dict(mode="bb", issue=129, issue_hash="i", qa_round=1, retries=0, digest=DIGEST,
                original_criteria=CRITERIA.copy(), consistency_passed=True,
                outputs=dict(pm="Approved specification", implementation_plan="Implementation plan",
                             consistency_review="OK"),
                checks=[dict(command="ruff check orchestrator", exit_code=0)],
                plan=dict(criteria=CRITERIA.copy()),
                tasks=[dict(id="work", depends=[], criteria=[1, 2], files=["orchestrator/evidence.py"])],
                task_status={"work": "done"}, threads=["thr_dev", "thr_qa", "thr_next"])


def verdicts():
    return [dict(criterion=text, verdict="PASS", evidence="Checked the expected outcome") for text in CRITERIA]


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.state = candidate()
        evidence.record_intake(self.state)
        evidence.record_dev(self.state, ["thr_dev"])

    def test_gate_binds_round_checks_and_candidate(self):
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))
        evidence.record_qa(self.state, "thr_qa", verdicts())
        self.assertIsNone(evidence.gate(self.state, DIGEST))
        self.assertIsNotNone(evidence.gate(self.state, "b" * 64))
        self.state["qa_round"] += 1
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))
        self.state["qa_round"] -= 1
        self.state["checks"].clear()
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))

    def test_later_dev_or_incomplete_task_blocks(self):
        evidence.record_qa(self.state, "thr_qa", verdicts())
        self.state["task_status"]["work"] = "pending"
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))
        self.state["task_status"]["work"] = "done"
        evidence.record_dev(self.state, ["thr_next"])
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))

    def test_missing_implementation_plan_blocks_publication(self):
        evidence.record_qa(self.state, "thr_qa", verdicts())
        self.assertIsNone(evidence.gate(self.state, DIGEST))
        for missing_plan in (None, ""):
            self.state["outputs"]["implementation_plan"] = missing_plan
            self.state["evidence"]["approval"]["implementation"] = missing_plan
            with self.subTest(implementation_plan=missing_plan):
                self.assertIsNotNone(evidence.gate(self.state, DIGEST))

    def test_reject_missing_shared_and_unverified_sessions(self):
        for session in (None, "thr_dev", "thr_unknown", "offline:qa"):
            with self.subTest(session=session), self.assertRaises(ValueError):
                evidence.record_qa(self.state, session, verdicts())
        evidence.record_qa(self.state, "thr_qa", verdicts())
        with self.assertRaises(ValueError):
            evidence.record_dev(self.state, ["thr_qa"])
        with self.assertRaises(ValueError):
            evidence.record_qa(self.state, "thr_qa", verdicts())

    def test_live_gate_requires_provider_session_identifiers(self):
        state = candidate()
        state.update(mode="live", pending={"id": "event123"})
        evidence.record_intake(state)
        for session in ("offline:dev", "event123"):
            with self.subTest(session=session), self.assertRaises(ValueError):
                evidence.record_dev(state, [session])
        evidence.record_dev(state, ["provider-dev"])
        evidence.record_qa(state, "provider-qa", verdicts())
        self.assertIsNone(evidence.gate(state, DIGEST))

    def test_reject_empty_checks_and_missing_criterion(self):
        with self.assertRaises(ValueError):
            evidence.record_qa(self.state, "thr_qa", verdicts()[:1])
        self.state["checks"] = []
        with self.assertRaises(ValueError):
            evidence.record_qa(self.state, "thr_next", verdicts())
        self.assertIsNotNone(evidence.gate(self.state, DIGEST))


class FakeGitHub(feedback.LocalTransport):
    issue = 129

    def __init__(self):
        super().__init__()
        self.outcome = "success"
        self.posts = 0
        self.list_fails = False

    def issue_comments(self):
        if self.list_fails:
            raise RuntimeError("list unavailable")
        return super().issue_comments()

    def post_issue_comment(self, body):
        self.posts += 1
        if self.outcome == "reject":
            raise feedback.DefiniteRejection("explicit rejection")
        if self.outcome == "unknown":
            raise TimeoutError("before result")
        if self.outcome == "bad-receipt":
            return dict(id=1, body="different comment")
        receipt = super().post_issue_comment(body)
        if self.outcome == "timeout-after-send":
            raise TimeoutError("after send")
        return receipt


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.journal = Journal(Path(directory.name) / "journal.sqlite")
        self.addCleanup(self.journal.close)
        self.journal.start(ISSUE, Budget(100, 1), "live")
        self.state = self.journal.load()
        self.state.update(candidate(), mode="live")
        self.github = FakeGitHub()

    def prepare(self, action="retry", category="check"):
        feedback.prepare(self.state, category=category, criteria=[1, 2],
                         checks=[dict(command="ruff check /private/file", exit_code=1)], next_action=action)
        self.journal.save(self.state)

    def deliver(self):
        return feedback.deliver(self.journal, self.journal.load(), self.github)

    def test_phone_failure_uses_intake_number_and_keeps_details_internal(self):
        self.state["original_criteria"] = []
        evidence.record_intake(self.state, CRITERIA)
        self.state["pending"] = dict(qa_round=1, digest=DIGEST)
        rows = [dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost on restart", extra="private")]
        failed_qa(self.state, self.github, ISSUE, Budget(100, 1, 1), "verdict", rows=rows, can_retry=True)
        self.state["pending"] = None
        self.journal.save(self.state)

        state = self.deliver()
        self.assertEqual(state["stage"], "dev")
        self.assertEqual(state["feedback"]["criteria"], [2])
        self.assertEqual(state["qa_report"], [dict(criterion=CRITERIA[1], verdict="FAIL",
                                                   evidence="lost on restart")])
        body = self.github.comments[0]["body"]
        self.assertIn("Failed criteria: 2.", body)
        self.assertNotIn(CRITERIA[1], body)
        self.assertNotIn("lost on restart", body)
        self.assertEqual(self.github.posts, 1)

    def test_comment_sanitizes_criteria_and_check_arguments(self):
        self.state["original_criteria"][1] = "Verify authorization: private-value"
        self.state["outputs"]["qa"] = "private QA log"
        self.prepare()
        state = self.deliver()
        body = self.github.comments[0]["body"]
        for private in ("private-value", "/private/file", "private QA log"):
            self.assertNotIn(private, body)
        self.assertIn(CRITERIA[0], body)
        self.assertIn("Ruff FAIL", body)
        self.assertIn("Next action: Return to Dev", body)
        self.assertTrue(body.endswith(feedback.marker(state["feedback"])))
        self.assertLessEqual(len(body), feedback.COMMENT_LIMIT)
        self.assertEqual((state["stage"], state["retries"], state["task_status"]["fix-1"]), ("dev", 1, "pending"))

    def test_timeout_after_send_reconciles_without_duplicate(self):
        self.prepare(category="verdict")
        self.github.outcome = "timeout-after-send"
        blocked = self.deliver()
        self.assertEqual((blocked["stage"], blocked["retries"], blocked["task_status"]["work"]),
                         ("blocked", 0, "done"))
        resumed = self.deliver()
        self.assertEqual((resumed["stage"], resumed["retries"], resumed["feedback"]["status"]), ("dev", 1, "sent"))
        self.assertEqual(resumed["task_status"]["work"], "pending")
        self.assertEqual(self.deliver()["retries"], 1)
        self.assertEqual(self.github.posts, 1)

    def test_missing_or_ambiguous_marker_keeps_uncertain_round_blocked(self):
        self.prepare()
        self.github.outcome = "bad-receipt"
        self.assertEqual(self.deliver()["stage"], "blocked")
        self.assertEqual(self.deliver()["stage"], "blocked")
        body = feedback.render(self.journal.load())
        self.github.comments = [dict(id=index, body=body) for index in (1, 2)]
        self.assertEqual(self.deliver()["stage"], "blocked")
        self.assertEqual(self.github.posts, 1)

    def test_failed_listing_prevents_post_and_rejection_permits_one_retry(self):
        self.prepare(action="escalate", category="budget")
        self.github.list_fails = True
        self.assertEqual(self.deliver()["feedback"]["status"], "ready")
        self.assertEqual(self.github.posts, 0)
        self.github.list_fails = False
        self.github.outcome = "reject"
        self.assertEqual(self.deliver()["feedback"]["status"], "rejected")
        self.github.outcome = "success"
        state = self.deliver()
        self.assertEqual((state["stage"], state["retries"], len(self.github.comments)), ("escalate", 0, 1))
        self.assertEqual(self.github.posts, 2)

    def test_two_definite_rejections_stop_without_a_third_post(self):
        self.prepare()
        self.github.outcome = "reject"
        self.assertEqual(self.deliver()["feedback"]["status"], "rejected")
        self.assertEqual(self.deliver()["stage"], "blocked")
        self.assertEqual(self.deliver()["stage"], "blocked")
        self.assertEqual(self.github.posts, 2)

    def test_revision_guard_blocks_stale_retry_before_post(self):
        self.prepare()
        stale = self.journal.load()
        self.github.outcome = "unknown"
        self.deliver()
        with self.assertRaisesRegex(RuntimeError, "Another runner advanced"):
            feedback.deliver(self.journal, stale, self.github)
        self.assertEqual(self.github.posts, 1)


class CommentTransportTests(unittest.TestCase):
    def test_reads_only_the_verified_publisher_and_checks_post_receipt(self):
        delivery = Delivery(Path.cwd(), 129)
        record = dict(run_id="a" * 32, round=1)
        body = feedback.marker(record)
        row = dict(id=7, body=body, user=dict(login="owner"))
        pages = [[dict(row, user=dict(login="other"))], [row]]
        with (patch.object(delivery, "read_issue", return_value=ISSUE),
              patch.object(delivery, "_api", return_value=pages) as api,
              patch("orchestrator.delivery.trusted_identity", return_value=("owner", "identity")),
              patch("orchestrator.delivery.command", return_value="HTTP/2 201 Created\n\n" + json.dumps(row))
              as command):
            self.assertEqual(delivery.issue_comments(), [dict(id=7, body=body)])
            api.assert_called_once_with("issues/129/comments?per_page=100", "--paginate", "--slurp")
            self.assertEqual(delivery.post_issue_comment(body), dict(id=7, body=body))
            self.assertIn(f"repos/{delivery.repo}/issues/129/comments", command.call_args.args)
            self.assertEqual(json.loads(command.call_args.kwargs["data"]), dict(body=body))


if __name__ == "__main__":
    unittest.main()
