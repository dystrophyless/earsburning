"""The phone session's report command: its only way to send text to the owner."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import secrets
import sys
import time

from .. import watchdog
from . import messages, textsafety

TEXT_KINDS = ("questions", "spec", "question")
KINDS = (*TEXT_KINDS, "design", "unrelated", "stopped")
NOT_OWNER = 3


class _BadArguments(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):
        raise _BadArguments


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = _Parser(prog="python -m orchestrator bridge report", description=__doc__)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("--reason", choices=tuple(messages.STOP_REASONS))
    parser.add_argument("--worktree")
    args = parser.parse_args(argv)
    if (args.kind == "stopped") != (args.reason is not None):
        raise _BadArguments
    return args


def _read_text(kind: str) -> str | None:
    """Return the text of this kind of report, or None when it is missing or unreadable."""
    if kind not in TEXT_KINDS:
        return ""
    try:
        text = sys.stdin.buffer.read().decode("utf-8-sig").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return text or None


def _fail(code: int, why: str) -> int:
    print(f"bridge report: {why}", file=sys.stderr)
    return code


def _write(state_dir: Path, args: argparse.Namespace, work: str, thread: str, text: str) -> None:
    report_id = f"{time.time_ns()}-{secrets.token_hex(4)}"
    blocked = textsafety.has_secret(text)
    watchdog._write_json(state_dir / "reports" / f"{report_id}.json", {
        "id": report_id,
        "work": work,
        "thread": thread,
        "kind": args.kind,
        "text": "" if blocked else text,
        "reason": args.reason or "",
        "worktree": args.worktree,
        "blocked": blocked,
        "at": int(time.time()),
    })


def main(
    argv: list[str],
    *,
    state_dir: Path | None = None,
    watch_dir: Path | None = None,
    thread: str | None = None,
) -> int:
    try:
        args = _parse(argv)
    except _BadArguments:
        return _fail(1, "bad arguments")
    thread = thread or os.environ.get("BB_THREAD_ID", "")
    store = watchdog.Store(watch_dir or watchdog.default_state_dir())
    work = watchdog.phone_owner(store, thread) if thread else None
    if work is None:
        return _fail(NOT_OWNER, "this chat is not the current phone session")
    text = _read_text(args.kind)
    if text is None:
        return _fail(1, "UTF-8 text on stdin is required")
    state_dir = Path(state_dir or watchdog.main_checkout() / ".runtime" / "bridge")
    _write(state_dir, args, work, thread, text)
    print("bridge report: recorded")
    return 0


def pending(state_dir: Path) -> list[tuple[Path, dict]]:
    """The reports not yet removed, in id order."""
    paths = sorted((Path(state_dir) / "reports").glob("*.json"), key=lambda path: path.stem)
    reports = ((path, watchdog._read_dict(path)) for path in paths)
    return [(path, report) for path, report in reports if report]


def remove(path: Path) -> None:
    Path(path).unlink(missing_ok=True)
