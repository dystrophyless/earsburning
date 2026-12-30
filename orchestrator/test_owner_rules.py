"""Regression tests for #382 owner-decision, quiet-notification, and spending rules."""
from __future__ import annotations

import contextlib
from datetime import timedelta
import io
from pathlib import Path
import unittest

from orchestrator import __main__ as cli
from orchestrator import test_watchdog, watchdog

ROOT = Path(__file__).resolve().parents[1]

INSTRUCTION_FILES = (
    "AGENTS.md",
    "README.md",
    "CONTRIBUTING.md",
    ".bb/AGENTS.md",
    ".bb/skills/eb-workflow/SKILL.md",
    "docs/agents/PROCESS.md",
    "docs/agents/PARALLEL.md",
    "docs/agents/DESIGN.md",
    "docs/agents/VERIFICATION.md",
    "docs/agents/design-checklist.md",
    "docs/agents/BB.md",
    "docs/agents/PHONE.md",
    "docs/agents/WATCHDOG.md",
    "docs/agents/PAID_SERVICES.md",
    "docs/specs/README.md",
    "docs/specs/ui-spec-template.md",
    "docs/PROJECT.md",
    "docs/HANDOFF.md",
)

BANNED_PHRASES = (
    "merge without the owner",
    "never merge without",
    "owner approves",
    "approval of the specification",
    "approving the specification",
    "approving `spec.md`",
    "approve a specification",
    "after specification approval",
    "owner's approval confirms",
    "before `approval: yes` on the specification",
    "owner reviews and merges",
    "owner review and merge",
    "owner reviews [pr",
    "owner reviews pr",
    "after owner approval",
    "owner's separate approval",
    "waits on the owner",
    "record owner approval",
    "owner merge",
    "a human merges",
    "owner decides",
    "owner approval before assigning",
    "needs owner approval",
    "owner-approved custom component",
    "the owner did not approve",
    "paid-keys",
    "0.50 USD",
    "at its cap",
)


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def _scanned_files() -> list[Path]:
    team_dir = ROOT / "docs/agents/team"
    files = [ROOT / rel for rel in INSTRUCTION_FILES]
    files.extend(sorted(p for p in team_dir.iterdir() if p.is_file()))
    return files


class NotificationRuleTests(test_watchdog.Base):
    def test_handover_sends_no_notification(self):
        self.mark()
        self.bb.error("thr_main")
        self.tick()
        self.assertEqual(self.bb.spawned, 1)
        self.assertEqual(self.bb.notifications, [])

    def test_full_outage_sends_no_notification(self):
        self.mark()
        later = test_watchdog.NOW + timedelta(hours=3)
        self.bb.pool = {
            "accounts": [
                test_watchdog.account("codex", spent=True),
                test_watchdog.account("claude", spent=True),
            ]
        }
        self.store.save_providers(
            {"gemini_until": watchdog._iso(later), "outage_notified": False}
        )
        self.bb.error("thr_main", limit=True)
        self.tick()
        self.assertTrue(self.store.load_providers()["outage_notified"])
        self.assertEqual(self.bb.notifications, [])

    def test_handover_cap_sends_one_actionable_notification(self):
        self.mark()
        for number in range(3):
            self.bb.error(self.record()["thread"], key=f"req{number}")
            self.tick(number)
        self.bb.error("thr_new3")
        self.tick(5)
        self.assertTrue(self.record()["stopped"])
        self.assertEqual(len(self.bb.notifications), 1)
        args = self.bb.notifications[0]
        body = args[args.index("--body") + 1]
        self.assertLessEqual(len(body), 180)
        self.assertIn("Options:", body)
        self.assertIn("Recommended:", body)


class InstructionWordingTests(unittest.TestCase):
    def test_instruction_files_drop_removed_approval_and_limit_phrases(self):
        files = _scanned_files()
        self.assertTrue(files)
        found: list[str] = []
        for path in files:
            self.assertTrue(path.is_file(), f"Missing instruction file: {path}")
            normalized = _normalize(path.read_text(encoding="utf8"))
            rel = path.relative_to(ROOT).as_posix()
            for phrase in BANNED_PHRASES:
                if phrase.casefold() in normalized:
                    found.append(f"{rel}: {phrase!r}")
        self.assertEqual(found, [])

    def test_process_doc_includes_merge_command_with_match_head_commit(self):
        text = _normalize((ROOT / "docs/agents/PROCESS.md").read_text(encoding="utf8"))
        self.assertIn("gh pr merge", text)
        self.assertIn("--match-head-commit", text)


class PaidKeysRemovedTests(unittest.TestCase):
    def test_paid_keys_module_is_absent(self):
        self.assertFalse((ROOT / "orchestrator/paid_keys.py").exists())

    def test_cli_rejects_paid_keys(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with self.assertRaises(SystemExit) as caught:
                cli.main(["paid-keys"])
        self.assertNotEqual(caught.exception.code, 0)
        self.assertIn("invalid choice", out.getvalue())


if __name__ == "__main__":
    unittest.main()
