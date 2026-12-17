"""Deterministic task plans. The planner splits a spec into small tasks that own disjoint files.

Independent tasks run in parallel waves. Each Dev sees only its own task card and may change
only the files it owns, so parallel work never conflicts and each task fits one context window.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from .delivery import EXISTING_TEST, PRIVATE, PROTECTED, command

MAX_TASKS = 12
MAX_FILES = 8
MAX_PARALLEL = 3
MAX_GOAL = 2000
MAX_TEST = 500
# Rough budget for one Dev context: owned files plus the spec, at ~4 bytes per token.
CONTEXT_TOKENS = 120_000
KEYS = {"id", "goal", "files", "depends", "criteria", "tests"}
BLOCK = re.compile(r"```json tasks[ \t]*\r?\n(.*?)\r?\n```", re.S)
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


MISSING = object()
# The QA report a Dev may receive on a retry is capped at this many characters.
QA_CHARS = 12000


def shared_sections(spec):
    """Extract shared PM context without forwarding the original checklist."""
    parts = re.split(r"(?m)^#{1,6}[ \t]+([^\n]+)$", spec.replace("\r\n", "\n"))
    headings = ["Goal", "Acceptance criteria", "Out of scope", "Constraints"]
    require(not parts[0].strip() and parts[1::2] == headings and all(s.strip() for s in parts[2::2]),
            "Expected four ordered PM sections")
    return "\n".join(f"## {name}\n{body.strip()}" for name, body in zip(headings, parts[2::2])
                     if name != "Acceptance criteria")


def safe_path(name, tree=None, *, candidate_addition=False):
    require(isinstance(name, str) and PATH.fullmatch(name) and ".." not in name.split("/"),
            f"Invalid path {name!r}")
    require(not PROTECTED.search(name) and not PRIVATE.search(name), f"Protected or private path {name}")
    if tree is not None:
        root = tree.resolve()
        path = tree
        for depth, part in enumerate(name.split("/"), 1):
            path = path / part
            if path.parent.is_dir() and path.exists():
                require(part in os.listdir(path.parent), f"{name} differs in case from the existing path")
            linked = path.is_symlink() or getattr(path, "is_junction", lambda: False)()
            require(not linked and path.resolve().is_relative_to(root), f"Linked path {name}")
            last = depth == len(name.split("/"))
            require(not path.exists() or (path.is_file() if last else path.is_dir()),
                    f"{name} collides with an existing file or directory")
        require(candidate_addition or not (path.exists() and EXISTING_TEST.search(name)),
                f"Existing test {name} is read-only")


def dev_sources(tree, names, changes):
    """Read only owned files in this task copy, including additions on a QA retry."""
    tracked = set(command(tree, "git", "ls-files", "-z").split("\0"))
    sources = {}
    remaining = 96_000
    for name in names:
        sources[name] = "[omitted: unavailable or restricted]"
        added = name not in tracked and changes.get(name) is not None
        if name not in tracked and not added:
            continue
        try:
            safe_path(name, tree, candidate_addition=added)
            path = tree / name
            if not path.is_file() or path.stat().st_nlink != 1:
                continue
            with path.open("rb") as stream:
                data = stream.read(remaining + 1)
            if len(data) > remaining or b"\0" in data:
                sources[name] = "[omitted: binary or size limit]"
                continue
            sources[name] = data.decode("utf-8")
            remaining -= len(data)
        except (OSError, ValueError, RuntimeError):
            continue
    return sources


def size(task, tree, fixed_chars):
    """Estimated tokens a Dev reads: its files, the spec and Issue, its card and a capped QA report."""
    owned = sum((tree / name).stat().st_size for name in task["files"] if (tree / name).is_file())
    return (owned + fixed_chars + len(json.dumps(task)) + QA_CHARS) // 4


def parse(summary: str, criteria: list[str], tree: Path | None = None, fixed_chars: int = 0) -> list[dict]:
    """Return the validated task list from the planner summary or raise ValueError."""
    blocks = BLOCK.findall(summary)
    require(len(blocks) == 1, "Expected exactly one ```json tasks block")
    require(BLOCK.sub("", summary).strip(), "Missing technical plan")
    try:
        tasks = json.loads(blocks[0])
    except json.JSONDecodeError as exc:
        raise ValueError("Task block is not valid JSON") from exc
    require(isinstance(tasks, list) and 1 <= len(tasks) <= MAX_TASKS,
            f"Expected 1 to {MAX_TASKS} tasks")
    ids, owners = set(), {}
    for task in tasks:
        require(isinstance(task, dict) and set(task) == KEYS, "Each task needs exactly " + ", ".join(sorted(KEYS)))
        tid = task["id"]
        require(isinstance(tid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", tid) and tid not in ids
                and not tid.startswith("fix-"), "Task ids must be unique lowercase slugs not starting with fix-")
        ids.add(tid)
        goal = task["goal"]
        require(isinstance(goal, str) and goal.strip(), f"{tid}: goal must be a non-empty string")
        require(len(goal) <= MAX_GOAL, f"{tid}: goal has {len(goal)} characters, max {MAX_GOAL}")
        files = task["files"]
        require(isinstance(files, list) and 1 <= len(files) <= MAX_FILES,
                f"{tid}: expected 1 to {MAX_FILES} files")
        for name in files:
            safe_path(name, tree)
            require(not name.casefold().startswith("docs/specs/features/"), "Reserved feature artifact")
            key = name.casefold()
            require(key not in owners, f"{name} is owned by {owners.get(key)} and {tid}")
            owners[key] = tid
        tests = task["tests"]
        require(isinstance(tests, list) and tests, f"{tid}: tests must be a non-empty list")
        for number, test in enumerate(tests, 1):
            require(isinstance(test, str) and test.strip(), f"{tid}: test {number} must be a non-empty string")
            require(len(test) <= MAX_TEST,
                    f"{tid}: test {number} has {len(test)} characters, max {MAX_TEST}. Describe the test, not its code")
        require(isinstance(task["criteria"], list) and task["criteria"] and all(
            type(c) is int and 1 <= c <= len(criteria) for c in task["criteria"]),
            f"{tid}: criteria must be 1-based criterion numbers")
    for task in tasks:
        require(isinstance(task["depends"], list) and all(
            isinstance(d, str) and d in ids and d != task["id"] for d in task["depends"]),
                f"{task['id']}: unknown dependency")
    for key in owners:
        require(not any(other.startswith(key + "/") for other in owners), f"{key} is both a file and a directory")
    covered = {c for task in tasks for c in task["criteria"]}
    missing = [i for i in range(1, len(criteria) + 1) if i not in covered]
    require(not missing, f"No task covers criteria {missing}")
    order(tasks)
    if tree is not None:
        for task in tasks:
            require(size(task, tree, fixed_chars) <= CONTEXT_TOKENS, f"{task['id']}: too large for one context")
    return tasks


def order(tasks):
    """Topological order. Raises on a dependency cycle."""
    left = {t["id"]: set(t["depends"]) for t in tasks}
    result = []
    while left:
        free = [tid for tid, deps in left.items() if not deps]
        require(free, "Task dependencies form a cycle")
        for tid in free:
            result.append(tid)
            del left[tid]
        for deps in left.values():
            deps.difference_update(free)
    return result


def ready(tasks, status):
    """The next wave: pending tasks whose dependencies are done, in plan order, at most MAX_PARALLEL."""
    done = {tid for tid, value in status.items() if value == "done"}
    wave, taken = [], set()
    for task in tasks:
        files = {name.casefold() for name in task["files"]}
        if status[task["id"]] == "pending" and set(task["depends"]) <= done and not files & taken:
            wave.append(task)
            taken |= files
    return wave[:MAX_PARALLEL]


def delta(before, after, read=None):
    """The changes a task made in its own copy, including deletions and restorations.

    before and after list files that differ from the base commit. A file that leaves the list was
    restored to its base contents, so read() returns the actual bytes (None only if it is absent).
    """
    names = [name for name in set(before) | set(after) if before.get(name, MISSING) != after.get(name, MISSING)]
    return {name: (after[name] if name in after else read(name) if read else None) for name in names}


def outside(task, changes):
    """Changed files the task does not own."""
    owned = set(task["files"])
    return sorted(name for name in changes if name not in owned)


def rows(qa_summary, criteria):
    """QA rows when the report has exactly one well-formed row with evidence per criterion, else None."""
    try:
        data = json.loads(qa_summary) if qa_summary is not None else None
    except (ValueError, TypeError):
        return None
    if not (isinstance(data, list) and len(data) == len(criteria) and all(
            isinstance(r, dict) and r.get("verdict") in ("PASS", "FAIL")
            and isinstance(r.get("criterion"), str) and isinstance(r.get("evidence"), str)
            and r["evidence"].strip() for r in data)):
        return None
    return data if sorted(r["criterion"] for r in data) == sorted(criteria) else None


def fit(items, limit, criteria=None):
    """JSON for rows with an "evidence" field, shortening evidence evenly to stay within limit.

    If even empty evidence does not fit, list the failed and passed row keys instead. When the
    keys are long criterion texts, criteria turns them into short 1-based criterion numbers.
    """
    full = [item["evidence"] for item in items]
    keep = max((len(e) for e in full), default=0)
    while True:
        rows = [dict(item, evidence=e[:keep]) for item, e in zip(items, full)]
        text = json.dumps(rows, ensure_ascii=False)
        if len(text) <= limit:
            return text
        if keep == 0:
            break
        keep = keep * 3 // 4 if keep > 8 else 0
    note = "Evidence omitted to fit the size limit. Fix every failed criterion."
    keys = [lambda key: key] + ([lambda key: criteria.index(key) + 1] if criteria else [])
    for name in keys:
        # Rows without a verdict are findings, so all of them failed.
        record = {"failed": [name(i["criterion"]) for i in items if i.get("verdict", "FAIL") == "FAIL"],
                  "passed": [name(i["criterion"]) for i in items if i.get("verdict") == "PASS"], "note": note}
        text = json.dumps(record, ensure_ascii=False)
        if len(text) <= limit:
            return text
    return json.dumps({"note": note})


def findings(report, criteria, task, limit=QA_CHARS):
    """The failed QA rows behind one task's criteria, each shortened to fit the Dev prompt."""
    mine = [r for r in report if r["verdict"] == "FAIL" and criteria.index(r["criterion"]) + 1 in task["criteria"]]
    # The criterion number matches the task card and the PM spec, and keeps the size bounded.
    return fit([dict(criterion=criteria.index(r["criterion"]) + 1, evidence=r["evidence"]) for r in mine], limit)


def reopen(tasks, status, criteria, qa_summary, attempt, fits=lambda task: True):
    """After a QA failure, reopen only the tasks that cover failed criteria.

    qa_summary is None when an automated check failed. A report without exactly one well-formed row
    with evidence per criterion adds one fix task over the plan's files when that fits one context,
    or else reopens every planned task. Returns the ids that will run again.
    """
    planned = [t for t in tasks if not t["id"].startswith("fix-")]
    report = rows(qa_summary, criteria)
    failed = {criteria.index(r["criterion"]) + 1 for r in report if r["verdict"] == "FAIL"} if report else set()
    if failed:
        again = [t["id"] for t in planned if set(t["criteria"]) & failed]
    else:
        fix = dict(id=f"fix-{attempt}", goal="Fix the QA findings and failed checks.",
                   files=sorted({name for t in planned for name in t["files"]}), depends=[],
                   criteria=list(range(1, len(criteria) + 1)), tests=[])
        if fits(fix):
            tasks.append(fix)
            again = [fix["id"]]
        else:
            again = [t["id"] for t in planned]
    for tid in again:
        status[tid] = "pending"
    return again
