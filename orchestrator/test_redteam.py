"""Exercise the eb-redteam-qa validator through its published CLI and function."""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "eb-redteam-qa"
SHA = "abcde12345" * 4
review = runpy.run_path(str(SKILL / "scripts/check.py"))["review"]
CLASSES = ("IDOR", "SQLi", "XSS", "race", "rate-limit")


def report(**changes):
    value = {
        "pr": 240, "sha": SHA,
        "probes": [{"class": name, "name": name, "verdict": "PASS", "evidence": "status 401"} for name in CLASSES],
        "findings": [],
        "commands": [{"command": "probe", "exit_code": 0}],
    }
    value.update(changes)
    return value


class RedTeamTest(unittest.TestCase):
    def test_complete_report_passes(self):
        self.assertEqual(review(report(), SHA), [])

    def test_wrong_or_missing_sha(self):
        self.assertIn("sha does not match the PR head", review(report(), "0" * 40))
        self.assertIn("sha must be 40 lowercase hex characters", review(report(sha="abc"), SHA))

    def test_every_class_needs_an_executed_probe(self):
        probes = [p for p in report()["probes"] if p["class"] != "race"]
        probes.append({"class": "race", "name": "x", "verdict": "NOT_RUN", "evidence": "no harness"})
        self.assertEqual(review(report(probes=probes), SHA), ["no executed probe for race"])

    def test_fail_needs_a_finding_and_back(self):
        probes = report()["probes"]
        probes[2]["verdict"] = "FAIL"
        self.assertEqual(review(report(probes=probes), SHA), ["FAIL probe in XSS has no finding"])
        finding = {"id": "RT-1", "class": "XSS", "severity": "high", "summary": "s"}
        self.assertEqual(review(report(probes=probes, findings=[finding]), SHA), [])
        self.assertEqual(review(report(findings=[finding]), SHA), ["finding in XSS has no FAIL probe"])

    def test_rejects_bad_verdict_severity_and_commands(self):
        probes = report()["probes"]
        probes[0]["verdict"] = "MAYBE"
        self.assertTrue(review(report(probes=probes), SHA))
        self.assertTrue(review(report(commands=[]), SHA))
        self.assertTrue(review(report(commands=[{"command": "x", "exit_code": "0"}]), SHA))
        self.assertEqual(review([], SHA), ["report must be a JSON object"])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report()), encoding="utf8")

            def run(sha):
                return subprocess.run([sys.executable, "-I", str(SKILL / "scripts/check.py"), str(path), sha],
                                      capture_output=True, text=True)

            self.assertEqual(run(SHA).returncode, 0)
            self.assertEqual(run("1" * 40).returncode, 1)


if __name__ == "__main__":
    unittest.main()
