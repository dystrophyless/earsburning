"""Checks for watchdog documentation rules and model order consistency."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

PROCESS_MD = ROOT / "docs" / "agents" / "PROCESS.md"
BB_MD = ROOT / "docs" / "agents" / "BB.md"
SKILL_MD = ROOT / ".bb" / "skills" / "eb-workflow" / "SKILL.md"
AGENTS_MD = ROOT / "AGENTS.md"
WATCHDOG_MD = ROOT / "docs" / "agents" / "WATCHDOG.md"

MODEL_ORDER = (
    "`acp-antigravity/gemini-helium` (medium)",
    "`codex/gpt-6.2-sol` (low)",
    "`claude-code/claude-sonnet-5-6` (medium)",
)


class WatchdogRulesDocsTests(unittest.TestCase):
    def test_model_order_in_process_bb_and_skill(self):
        for path in (PROCESS_MD, BB_MD, SKILL_MD):
            text = path.read_text(encoding="utf8")
            positions = []
            for entry in MODEL_ORDER:
                pos = text.find(entry)
                self.assertNotEqual(pos, -1, f"{path.relative_to(ROOT)} missing {entry}")
                positions.append(pos)
            self.assertEqual(
                positions,
                sorted(positions),
                f"{path.relative_to(ROOT)} lists models out of order",
            )

    def test_watch_commands_in_process_skill_and_agents(self):
        for path in (PROCESS_MD, SKILL_MD, AGENTS_MD):
            text = path.read_text(encoding="utf8")
            for cmd in ("watch mark", "watch check", "watch done", "watch diagnose", "watch outage"):
                self.assertIn(cmd, text, f"{path.relative_to(ROOT)} missing '{cmd}'")

    def test_watchdog_guide_covers_operations(self):
        text = WATCHDOG_MD.read_text(encoding="utf8")
        for needle in (
            "bb automation create",
            "watch status",
            "bb automation list",
            "bb automation show",
            "bb automation runs",
            "bb automation pause",
            "bb automation resume",
            "bb automation delete",
            "bb automation update",
        ):
            self.assertIn(needle, text, f"WATCHDOG.md missing '{needle}'")


if __name__ == "__main__":
    unittest.main()
