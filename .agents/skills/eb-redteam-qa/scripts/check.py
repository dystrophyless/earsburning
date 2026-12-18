"""Validate a red-team report. Reads one JSON file and never runs anything it contains."""
import json
import re
import sys

CLASSES = ("IDOR", "SQLi", "XSS", "race", "rate-limit")
VERDICTS = ("PASS", "FAIL", "NOT_RUN")
SEVERITIES = ("low", "medium", "high", "critical")


def review(report, expected_sha):
    """Return a list of problems. An empty list means the evidence is complete."""
    problems = []
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    sha = report.get("sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        problems.append("sha must be 40 lowercase hex characters")
    elif sha != expected_sha:
        problems.append("sha does not match the PR head")
    if not isinstance(report.get("pr"), int) or isinstance(report.get("pr"), bool):
        problems.append("pr must be a number")
    probes = report.get("probes") if isinstance(report.get("probes"), list) else []
    findings = report.get("findings") if isinstance(report.get("findings"), list) else []
    covered, failed = set(), set()
    for probe in probes:
        if not isinstance(probe, dict) or probe.get("class") not in CLASSES:
            problems.append("probe has an unknown class")
            continue
        if probe.get("verdict") not in VERDICTS:
            problems.append(f"probe {probe.get('name')!r} has an unknown verdict")
        elif not str(probe.get("evidence") or "").strip():
            problems.append(f"probe {probe.get('name')!r} has no evidence")
        elif probe["verdict"] != "NOT_RUN":
            covered.add(probe["class"])
        if probe.get("verdict") == "FAIL":
            failed.add(probe["class"])
    for name in CLASSES:
        if name not in covered:
            problems.append(f"no executed probe for {name}")
    ids, finding_classes = set(), set()
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("class") not in CLASSES:
            problems.append("finding has an unknown class")
            continue
        if finding.get("severity") not in SEVERITIES:
            problems.append(f"finding {finding.get('id')!r} has an unknown severity")
        if not finding.get("id") or finding["id"] in ids:
            problems.append("finding ids must be present and unique")
        ids.add(finding.get("id"))
        finding_classes.add(finding["class"])
    for name in sorted(failed - finding_classes):
        problems.append(f"FAIL probe in {name} has no finding")
    for name in sorted(finding_classes - failed):
        problems.append(f"finding in {name} has no FAIL probe")
    commands = report.get("commands")
    if not isinstance(commands, list) or not commands or not all(
            isinstance(c, dict) and c.get("command") and isinstance(c.get("exit_code"), int) for c in commands):
        problems.append("commands must list each command with an integer exit_code")
    return problems


def main(argv):
    if len(argv) != 3:
        print("usage: check.py report.json EXPECTED_SHA", file=sys.stderr)
        return 2
    try:
        with open(argv[1], encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, ValueError) as error:
        print(f"unreadable report: {error}", file=sys.stderr)
        return 2
    problems = review(report, argv[2])
    for problem in problems:
        print("FAIL:", problem)
    if not problems:
        print(f"OK: {len(report['probes'])} probes, {len(report['findings'])} findings")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
