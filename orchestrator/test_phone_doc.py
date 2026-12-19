"""Offline checks for the phone operator guide."""

from pathlib import Path
import re
import unittest

from . import delivery


ROOT = Path(__file__).resolve().parents[1]


class PhoneDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide = (ROOT / "docs/agents/PHONE.md").read_text(encoding="utf-8")

    def section(self, heading, level=2):
        title = f"{'#' * level} {heading}\n"
        self.assertIn(title, self.guide)
        body = self.guide.split(title, 1)[1]
        return re.split(rf"\n#{{1,{level}}} ", body, maxsplit=1)[0]

    def test_quick_start_and_checklist_cover_preflight_and_receipt_recovery(self):
        for heading in ("Quick start", "Live acceptance checklist"):
            with self.subTest(section=heading):
                section = self.section(heading)
                self.assertRegex(
                    section,
                    r"GitHub API account and the SSH transport account must be "
                    r"the authorized AI workflow account accepted by the standing DEV gate",
                )
                self.assertIn("The product HTTPS transport is unsupported", section)
                self.assertRegex(section, r"dirty runner checkout (?:also )?stops Intake in bb mode")
                self.assertRegex(section, r"startup[^.\n]*before each Issue")
                self.assertRegex(
                    section,
                    r"(?is)after the environment is fixed[^\n]*inspect the receipt[^\n]*"
                    r"`phone-update-<id>`[^\n]*`python -m orchestrator resume ISSUE`",
                )

    def test_receipt_reason_table_has_all_nine_codes(self):
        codes = re.findall(r"^\| `([a-z_]+)` \|", self.section("Receipt reason codes", level=3), re.M)
        self.assertCountEqual(codes, (
            "invalid_update", "unsafe_text", "voice_failed", "intake_conflict", "intake_failed",
            "preflight_failed", "github_failed", "issue_unverified", "dispatch_halted",
        ))

    def test_guide_contains_no_account_names_or_absolute_local_paths(self):
        gate = (ROOT / "infra/standing/deploy.py").read_text(encoding="utf-8")
        gate_logins = re.findall(r'''\["creator"\]\["login"\]\s*!=\s*"([\w-]+)"''', gate)
        self.assertTrue(gate_logins, "Read the authorized login from the standing DEV gate")
        delivery_logins = (delivery.REPO.split("/", 1)[0], delivery.PRODUCT_LOGIN)
        for login in (*delivery_logins, *gate_logins):
            self.assertNotIn(login.casefold(), self.guide.casefold(), "Use GitHub role names only")
        self.assertNotRegex(
            self.guide,
            r"(?i)\b[a-z]:[/\\]|(?<!\w)~[/\\]|/(?:home|users|root)/|\\\\[^\s\\]+\\",
        )
