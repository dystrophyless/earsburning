import re
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "docs" / "specs" / "ui-spec-template.md"


class UiSpecTemplateTest(unittest.TestCase):
    def setUp(self):
        self.text = TEMPLATE.read_text(encoding="utf8")

    def test_single_status_line(self):
        lines = [line for line in self.text.splitlines() if line.startswith("Status:")]
        self.assertEqual(lines, ["Status: Draft"])

    def test_no_rationale_heading(self):
        for line in self.text.splitlines():
            if line.startswith("#"):
                self.assertIsNone(
                    re.search(r"rationale|reason|why|justification", line, re.I), line)

    def test_revision_log_has_four_columns(self):
        lines = self.text.splitlines()
        header = lines[lines.index("## Revision log") + 2]
        cells = [cell.strip() for cell in header.strip().strip("|").split("|")]
        self.assertEqual(cells, ["Round", "Date", "Owner feedback", "Change made"])


if __name__ == "__main__":
    unittest.main()
