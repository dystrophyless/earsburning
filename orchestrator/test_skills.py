"""Exercise the project skills through their published offline CLI."""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest


SKILLS = Path(__file__).resolve().parents[1] / ".agents" / "skills"
SHA = "abcde12345" * 4
groom = runpy.run_path(str(SKILLS / "eb-groom-issue/scripts/check.py"))["groom"]
review = runpy.run_path(str(SKILLS / "eb-qa-evidence/scripts/check.py"))["review"]


class SkillsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.issue = {
            "number": 42,
            "state": "OPEN",
            "labels": [{"name": "ai-agent"}],
            "body": (
                "## Description\nReplay approval events\n## Goal\nAvoid duplicate alerts\n"
                "## Acceptance criteria\n- [ ] Alert once\n- [ ] Ignore repeats\n"
                "## Out of scope\nBilling\n## Constraints\nUse the event ID"
            ),
        }
        self.plan = {"issue": 42, "criteria": ["Alert once", "Ignore repeats"]}
        self.report = {
            "issue": 42,
            "sha": SHA,
            "checks": [
                {
                    "criterion": "Alert once",
                    "verdict": "PASS",
                    "evidence": "1 alert on submit",
                },
                {
                    "criterion": "Ignore repeats",
                    "verdict": "PASS",
                    "evidence": "1 alert after replay",
                },
            ],
            "tests": [{"command": "python -m unittest", "exit_code": 0}],
        }

    def invoke(self, skill, *args):
        command = [sys.executable, str(SKILLS / skill / "scripts" / "check.py")]
        for i, arg in enumerate(args):
            if isinstance(arg, dict):
                path = self.root / f"{i}.json"
                path.write_text(json.dumps(arg), encoding="utf-8")
                arg = str(path)
            command.append(arg)
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_groom_then_review(self):
        result = self.invoke("eb-groom-issue", self.issue)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.plan)
        result = self.invoke("eb-qa-evidence", self.plan, self.report, SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["criteria"], 2)

    def test_reject_ineligible_or_ambiguous_issue(self):
        body = self.issue["body"]
        for change in (
            {"labels": []},
            {"state": "CLOSED"},
            {"pull_request": {}},
            {"body": body.replace("Ignore repeats", "Alert once")},
            {"body": body.replace("## Goal", "## Notes")},
            {"body": body.replace("- [ ] Ignore", "Ignore")},
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    groom(self.issue | change)

    def test_worktree_digest(self):
        digest = "c4" * 32
        report = self.report | {"sha": digest}
        self.assertEqual(review(self.plan, report, digest)["sha"], digest)
        for changed in ("f" * 64, digest.upper(), digest[:-1]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                review(self.plan, report, changed)
        with self.assertRaises(ValueError):
            review(self.plan, report | {"sha": digest[:-1]}, digest[:-1])

    def test_cli_rejects_failed_check(self):
        self.report["checks"][0]["verdict"] = "FAIL"
        result = self.invoke("eb-qa-evidence", self.plan, self.report, SHA)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Failed criteria [1]", result.stderr)

    def test_reject_partial_failed_or_stale_report(self):
        first, second = self.report["checks"]
        for change in (
            {"issue": 43},
            {"sha": "0" * 40},
            {"checks": [first]},
            {"checks": [first, first]},
            {"checks": [first, second | {"evidence": ""}]},
            {"checks": [first, second | {"verdict": "FAIL"}]},
            {"tests": []},
            {"tests": [{"command": "test", "exit_code": 1}]},
            {"tests": [{"command": "test", "exit_code": False}]},
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    review(self.plan, self.report | change, SHA)
