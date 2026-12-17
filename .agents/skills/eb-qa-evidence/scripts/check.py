"""Reject incomplete or stale QA reports for a specific EarsBurning Issue."""

import json
import re
import sys
from pathlib import Path


def populated(value):
    return isinstance(value, str) and value.strip().casefold() not in (
        "",
        "tbd",
        "todo",
    )


def review(plan, report, sha):
    if not isinstance(plan, dict) or not isinstance(report, dict):
        raise ValueError("Expected checklist and report objects")
    issue = plan.get("issue")
    if (
        type(issue) is not int
        or issue < 1
        or type(report.get("issue")) is not int
        or report["issue"] != issue
    ):
        raise ValueError("Issue mismatch")
    if (
        not isinstance(sha, str)
        or not re.fullmatch("[0-9a-f]{40}([0-9a-f]{24})?", sha)
        or report.get("sha") != sha
    ):
        raise ValueError("Report does not cover the expected revision")
    criteria = plan.get("criteria")
    if (
        not isinstance(criteria, list)
        or not criteria
        or not all(map(populated, criteria))
    ):
        raise ValueError("Missing acceptance criteria")
    remaining = set(criteria)
    checks = report.get("checks")
    if len(remaining) != len(criteria) or not isinstance(checks, list):
        raise ValueError("Invalid checklist or checks")
    failed = []
    for row in checks:
        if (
            not isinstance(row, dict)
            or not populated(row.get("criterion"))
            or row["criterion"] not in remaining
        ):
            raise ValueError("Unknown or repeated criterion")
        remaining.remove(row["criterion"])
        if row.get("verdict") not in ("PASS", "FAIL") or not populated(
            row.get("evidence")
        ):
            raise ValueError("Missing verdict or supporting evidence")
        if row["verdict"] == "FAIL":
            failed.append(criteria.index(row["criterion"]) + 1)
    if remaining:
        raise ValueError("Unreviewed acceptance criteria")
    tests = report.get("tests")
    if not isinstance(tests, list) or not tests:
        raise ValueError("No test runs")
    for row in tests:
        if (
            not isinstance(row, dict)
            or not populated(row.get("command"))
            or type(row.get("exit_code")) is not int
        ):
            raise ValueError("Invalid test record")
    if failed or any(row["exit_code"] for row in tests):
        raise ValueError(f"Failed criteria {failed} or nonzero test exit")
    return {"issue": issue, "sha": sha, "criteria": len(criteria), "tests": len(tests)}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: check.py GROOMED.json REPORT.json EXPECTED_SHA")
    try:
        plan, report = [
            json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:3]
        ]
        print(json.dumps(review(plan, report, sys.argv[3])))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
