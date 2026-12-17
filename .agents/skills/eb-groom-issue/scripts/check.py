"""Validate a PM's GitHub Issue export and emit its ordered checklist."""

import json
import re
import sys
from pathlib import Path


def groom(issue):
    if not isinstance(issue, dict) or issue.get("pull_request") is not None:
        raise ValueError("Expected a GitHub Issue")
    number = issue.get("number")
    if (
        type(number) is not int
        or number < 1
        or issue.get("state") not in ("OPEN", "open")
    ):
        raise ValueError("Expected an open numbered Issue")
    labels = issue.get("labels")
    if not isinstance(labels, list) or not any(
        isinstance(label, dict)
        and isinstance(label.get("name"), str)
        and label["name"].strip()
        for label in labels
    ):
        raise ValueError("Missing Issue label")
    body = issue.get("body")
    if not isinstance(body, str):
        raise ValueError("Missing body")
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    parts = re.split(r"^#{1,6}[ \t]+([^\n]+)$", body, flags=re.M)
    sections = {}
    for heading, content in zip(parts[1::2], parts[2::2]):
        key = heading.strip().casefold()
        if key in sections:
            raise ValueError("Repeated heading")
        sections[key] = content.strip()
    for key in (
        "description",
        "goal",
        "acceptance criteria",
        "out of scope",
        "constraints",
    ):
        if sections.get(key, "").casefold() in ("", "_no response_", "tbd", "todo"):
            raise ValueError("Missing section " + key)
    criteria = []
    for line in sections["acceptance criteria"].splitlines():
        if line.strip():
            match = re.fullmatch(r"[-*] \[[ xX]\]\s+(.+)", line.strip())
            if not match:
                raise ValueError("Put each criterion on its own checkbox line")
            criteria.append(match[1])
    if len(set(c.casefold() for c in criteria)) != len(criteria):
        raise ValueError("Repeated criterion")
    return {"issue": number, "criteria": criteria}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check.py ISSUE.json")
    try:
        print(
            json.dumps(
                groom(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
            )
        )
    except (ValueError, OSError) as error:
        sys.exit(str(error))
