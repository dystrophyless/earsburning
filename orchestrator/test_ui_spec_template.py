import re
import tempfile
import unittest
from pathlib import Path

from orchestrator import sdd

TEMPLATE = Path(__file__).resolve().parents[1] / "docs" / "specs" / "ui-spec-template.md"
ISSUE = {"number": 299, "labels": []}
CARDS = [{"files": ["app/src/screens/Page.tsx"]}]


def ready(text):
    with tempfile.TemporaryDirectory() as raw:
        tree = Path(raw)
        path = tree / sdd.folder(299) / "ui-spec.md"
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf8")
        return sdd.design_ready(tree, ISSUE, "UI: required", CARDS)


class UiSpecTemplateTest(unittest.TestCase):
    def setUp(self):
        self.text = TEMPLATE.read_text(encoding="utf8")

    def test_single_status_line(self):
        lines = [line for line in self.text.splitlines() if line.startswith("Status:")]
        self.assertEqual(lines, ["Status: Draft"])

    def test_approved_copy_passes_and_draft_fails(self):
        self.assertFalse(ready(self.text))
        self.assertTrue(ready(self.text.replace("Status: Draft", "Status: Approved")))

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
