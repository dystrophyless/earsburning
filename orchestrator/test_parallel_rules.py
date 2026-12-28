"""Tests for parallel-feature orchestration rules and supporting watchdog behavior."""
from __future__ import annotations

from pathlib import Path
import unittest

from orchestrator import test_watchdog

ROOT = Path(__file__).resolve().parents[1]

PROCESS_MD = ROOT / "docs" / "agents" / "PROCESS.md"
AGENTS_MD = ROOT / "AGENTS.md"
BB_AGENTS_MD = ROOT / ".bb" / "AGENTS.md"
SKILL_MD = ROOT / ".bb" / "skills" / "eb-workflow" / "SKILL.md"
BB_MD = ROOT / "docs" / "agents" / "BB.md"
WATCHDOG_MD = ROOT / "docs" / "agents" / "WATCHDOG.md"


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _section(text: str, heading: str, next_heading: str) -> str:
    start = text.index(heading)
    end = text.index(next_heading, start)
    return text[start:end]


class ParallelRulesTests(unittest.TestCase):
    def test_parallel_features_rules_and_references(self):
        process = PROCESS_MD.read_text(encoding="utf8")
        parallel = _section(process, "## Parallel features", "## Phone requests")
        for needle in (
            "--parent-notifications stuck",
            "--level muted",
            "--send-at",
            "STATUS <slug> issue=<N|none> state=",
            "Owner:",
            "Coordination:",
            "Next:",
            "waiting:<order|slug|#N>",
            "ORDER <slug>",
            "OWNER ANSWER",
            ".runtime/features/",
            "open questions",
            "waiting:order",
            "queued",
            "working",
            "blocking question dialog",
            "needs-owner",
            "cannot-continue",
        ):
            self.assertIn(needle, parallel, f"PROCESS.md Parallel features missing {needle!r}")

        starting_a_role = _section(
            process, "### Starting a role", "### Recovery, marking and supersession"
        )
        self.assertNotIn("bb thread wait", starting_a_role)

        recovery = _section(
            process, "### Recovery, marking and supersession", "## Lifecycle"
        )
        self.assertIn("Feature orchestrators", recovery)
        self.assertNotIn("Background orchestrators", recovery)

        bb_agents = BB_AGENTS_MD.read_text(encoding="utf8")
        self.assertIn("Parallel features", bb_agents)
        self.assertIn("feature orchestrator", bb_agents)

        skill = SKILL_MD.read_text(encoding="utf8")
        self.assertIn("Parallel features", skill)
        self.assertIn("feature orchestrator", skill)
        self.assertNotIn("bb thread wait", skill)

        agents = _collapse_ws(AGENTS_MD.read_text(encoding="utf8"))
        self.assertIn("receiving chat", agents)
        self.assertIn("feature orchestrator", agents)
        self.assertIn("role threads", agents)
        self.assertIn("#parallel-features", agents)

        bb_doc = _collapse_ws(BB_MD.read_text(encoding="utf8"))
        self.assertIn("Feature orchestrators", bb_doc)
        self.assertNotIn("Background orchestrators", bb_doc)

        watchdog_doc = _collapse_ws(WATCHDOG_MD.read_text(encoding="utf8"))
        self.assertIn("feature orchestrators", watchdog_doc)
        self.assertNotIn("background orchestrators", watchdog_doc)
        self.assertIn("feature list", watchdog_doc)
        self.assertIn(".runtime/features/", watchdog_doc)


class ParallelWatchdogTests(test_watchdog.Base):
    def test_child_thread_check_exits_four(self):
        self.mark(issue=383)
        self.bb.add("thr_feature", parentThreadId="thr_main")
        self.assertEqual(self.run_cli("check", thread="thr_feature"), 4)

    def test_record_with_two_issues_stays_open_after_done_issue(self):
        self.mark(issue=383)
        self.assertEqual(self.run_cli("mark", "--issue", "384"), 0)
        self.assertEqual(sorted(self.record()["issues"]), [383, 384])

        self.assertEqual(self.run_cli("done", "--issue", "383"), 0)
        record = self.record()
        self.assertFalse(record["closed"])
        self.assertEqual(record["issues"], [384])

        self.assertEqual(self.run_cli("done", "--issue", "384"), 0)
        record = self.record()
        self.assertFalse(record["closed"])
        self.assertEqual(record["issues"], [])

        self.assertEqual(self.run_cli("done"), 0)
        self.assertTrue(self.record()["closed"])


if __name__ == "__main__":
    unittest.main()
