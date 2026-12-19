"""Offline coverage for stop reason codes (#286)."""
import unittest

from .reasons import CODES, reason_code

MAPPED = [
    (None, "budget_exhausted", "anything", "budget_exhausted"),
    ("pm", "rejected", None, "declined"),
    ("pm", "clarify", "Request too large", "request_too_large"),
    ("pm", "clarify", "Issue changed during review", "needs_clarification"),
    ("pm", "clarify", "PM omitted an original criterion", "needs_clarification"),
    ("pm", "clarify", "Possible duplicate", "needs_clarification"),
    ("pm", "clarify", None, "needs_clarification"),
    ("dev", "await_dev", "x", "deploy_pending"),
    ("pm", "escalate", "PM output too long (9000 > 8000)", "output_overflow"),
    ("pm", "escalate", "Malformed PM reply", "malformed_reply"),
    ("pm", "escalate", "Invalid consistency review", "malformed_reply"),
    ("dev", "escalate", "dev stopped: JSONDecodeError", "malformed_reply"),
    ("pm", "escalate", "Consistency blockers need human review", "review_blocked"),
    ("qa", "escalate", "anything at qa", "qa_failed"),
    ("dev", "escalate", "CI failed on main", "qa_failed"),
    ("pm", "escalate", "PM retry limit reached", "retry_limit"),
    ("dev", "escalate", "Dev RETRY LIMIT hit", "retry_limit"),
    ("pm", "escalate", "Invalid task plan", "retry_limit"),
]

UNMAPPED = [
    "Sensitive planner output",
    "Read-only role changed the workspace",
    "Routing or metering changed",
    "Missing consistency review",
    "No runnable task",
    "A task outgrew one context window",
    "Task x changed files it does not own",
    "dev stopped: TypeError",
    None,
]


class ReasonCodeTests(unittest.TestCase):
    def test_mapped_reasons(self):
        for stage, target, reason, code in MAPPED:
            with self.subTest(target=target, reason=reason):
                self.assertEqual(reason_code(stage, target, reason), code)

    def test_unmapped_escalations_are_interrupted(self):
        for reason in UNMAPPED:
            with self.subTest(reason=reason):
                self.assertEqual(reason_code("dev", "escalate", reason), "interrupted")
                self.assertEqual(reason_code(None, "escalate", reason), "interrupted")

    def test_issue_changed_during_review(self):
        self.assertEqual(
            reason_code("pm", "clarify", "Issue changed during review"), "needs_clarification"
        )

    def test_unknown_target_is_interrupted(self):
        self.assertEqual(reason_code(None, "mystery", None), "interrupted")

    def test_every_output_is_a_code(self):
        reasons = [r for _, _, r, _ in MAPPED] + UNMAPPED
        for target in ("budget_exhausted", "rejected", "clarify", "await_dev", "escalate", "x"):
            for stage in (None, "qa", "pm"):
                for reason in reasons:
                    self.assertIn(reason_code(stage, target, reason), CODES)
        self.assertEqual(len(CODES), 11)


if __name__ == "__main__":
    unittest.main()
