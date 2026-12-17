"""Deterministic task plans. The Architect splits a spec into small tasks that own disjoint files.

Independent tasks run in parallel waves. Each Dev sees only its own task card and may change
only the files it owns, so parallel work never conflicts and each task fits one context window.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

MAX_TASKS = 12
MAX_FILES = 8
MAX_PARALLEL = 3
# Rough budget for one Dev context: owned files plus the spec, at ~4 bytes per token.
CONTEXT_TOKENS = 120_000
KEYS = {"id", "goal", "files", "depends", "criteria", "tests"}
BLOCK = re.compile(r"```json tasks[ \t]*\r?\n(.*?)\r?\n```", re.S)
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(summary: str, criteria: list[str], tree: Path | None = None) -> list[dict]:
    """Return the validated task list from the Architect summary or raise ValueError."""
    blocks = BLOCK.findall(summary)
    require(len(blocks) == 1, "Expected exactly one ```json tasks block")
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
        require(isinstance(tid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", tid) and tid not in ids,
                "Task ids must be unique lowercase slugs")
        ids.add(tid)
        require(isinstance(task["goal"], str) and 0 < len(task["goal"].strip()) <= 2000, f"{tid}: invalid goal")
        files = task["files"]
        require(isinstance(files, list) and 1 <= len(files) <= MAX_FILES,
                f"{tid}: expected 1 to {MAX_FILES} files")
        for name in files:
            require(isinstance(name, str) and PATH.fullmatch(name) and ".." not in name.split("/"),
                    f"{tid}: invalid path {name!r}")
            key = name.casefold()
            require(key not in owners, f"{name} is owned by {owners.get(key)} and {tid}")
            owners[key] = tid
        require(isinstance(task["tests"], list) and all(isinstance(t, str) and len(t) <= 500
                                                        for t in task["tests"]), f"{tid}: invalid tests")
        require(isinstance(task["criteria"], list) and all(
            type(c) is int and 1 <= c <= len(criteria) for c in task["criteria"]),
            f"{tid}: criteria must be 1-based criterion numbers")
    for task in tasks:
        require(isinstance(task["depends"], list) and all(d in ids and d != task["id"] for d in task["depends"]),
                f"{task['id']}: unknown dependency")
    covered = {c for task in tasks for c in task["criteria"]}
    missing = [i for i in range(1, len(criteria) + 1) if i not in covered]
    require(not missing, f"No task covers criteria {missing}")
    order(tasks)
    if tree is not None:
        for task in tasks:
            size = sum((tree / name).stat().st_size for name in task["files"] if (tree / name).is_file())
            require((size + len(summary)) // 4 <= CONTEXT_TOKENS, f"{task['id']}: too large for one context")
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
    wave = [t for t in tasks if status[t["id"]] == "pending" and set(t["depends"]) <= done]
    return wave[:MAX_PARALLEL]


def outside(wave, before, after):
    """Files changed during a wave that no task in the wave owns."""
    owned = {name.casefold() for task in wave for name in task["files"]}
    changed = {name for name in set(before) | set(after) if before.get(name) != after.get(name)}
    return sorted(name for name in changed if name.casefold() not in owned)


def reopen(tasks, status, criteria, qa_summary, attempt):
    """After a QA failure, reopen only the tasks that cover failed criteria.

    When the failure cannot be mapped to criteria, for example a failed command, add one fix task
    that owns every file of the plan. Returns the ids that will run again.
    """
    failed = None
    try:
        rows = json.loads(qa_summary)
        if isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows):
            failed = {criteria.index(r["criterion"]) + 1 for r in rows
                      if r.get("verdict") != "PASS" and r.get("criterion") in criteria}
    except (ValueError, TypeError, KeyError):
        failed = None
    if failed:
        again = [t["id"] for t in tasks if set(t["criteria"]) & failed]
        for tid in again:
            status[tid] = "pending"
        return again
    fix = f"fix-{attempt}"
    files = sorted({name for task in tasks if not task["id"].startswith("fix-") for name in task["files"]})
    tasks.append(dict(id=fix, goal="Fix the QA findings and failed checks.", files=files, depends=[],
                      criteria=list(range(1, len(criteria) + 1)), tests=[]))
    status[fix] = "pending"
    return [fix]
