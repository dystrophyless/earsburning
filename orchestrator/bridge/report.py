"""Session report command: the chat's only way to send text or pictures to Telegram."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

from .. import watchdog
from . import chats, textsafety
from .adapters import Bb

KINDS = ("summary", "result", "message", "question", "closed", "design")
OUTCOMES = ("finished", "stopped", "not-live")
NOT_ALLOWED = 3
_QUESTION_ID = re.compile(r"q-[0-9a-f]{6}")


class _BadArguments(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):
        raise _BadArguments


def _positive_int(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise argparse.ArgumentTypeError("positive integer expected")
    return int(value)


def _question_tag(value: str) -> str:
    if not _QUESTION_ID.fullmatch(value):
        raise argparse.ArgumentTypeError("expected q-xxxxxx")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m orchestrator bridge report", description=__doc__)
    sub = parser.add_subparsers(dest="kind", required=True)

    summary = sub.add_parser("summary")
    summary.add_argument("--work", required=True)

    result = sub.add_parser("result")
    result.add_argument("--work", required=True)
    result.add_argument("--outcome", required=True, choices=OUTCOMES)

    message = sub.add_parser("message")
    message.add_argument("--work", default="")

    question = sub.add_parser("question")
    question.add_argument("--work", required=True)
    question.add_argument("--owner-only", action="store_true")

    closed = sub.add_parser("closed")
    closed.add_argument("question_id", type=_question_tag)

    design = sub.add_parser("design")
    design.add_argument("--work", required=True)
    design.add_argument("--issue", required=True, type=_positive_int)
    design.add_argument("--worktree")
    return parser


def _parse(argv: list[str]) -> argparse.Namespace:
    try:
        return _build_parser().parse_args(argv)
    except SystemExit as exc:
        raise _BadArguments from exc


def _fail(code: int, why: str) -> int:
    print(f"bridge report: {why}", file=sys.stderr)
    return code


def _is_replaced_in(record: dict, thread: str) -> bool:
    pending = record.get("pending")
    if not record.get("closed"):
        if record.get("thread") == thread and pending:
            return True
        if isinstance(pending, dict) and pending.get("from") == thread:
            return True
    return any(
        isinstance(entry, dict) and entry.get("thread") == thread
        for entry in (record.get("superseded") or ())
    )


def _check_caller(thread: str, bb: Bb, watch: watchdog.Store) -> tuple[str | None, str]:
    """Return (error_reason_or_None, watch_work_id)."""
    if not thread:
        return "BB_THREAD_ID is required", ""
    try:
        info = bb.thread_info(thread)
    except watchdog.CALL_ERRORS:
        return "could not verify caller thread", ""
    if info.parent:
        return "helper and child chats cannot report", ""
    try:
        records = watch.load_records()
    except (RuntimeError, OSError, ValueError):
        return "could not check watchdog records", ""
    for record in records:
        if _is_replaced_in(record, thread):
            return "this chat has been replaced", ""
        work = record.get("work") or ""
        if work and record.get("thread") != thread and f"[eb-{work}-" in info.title:
            return "this chat has been replaced", ""
    target, being_replaced = chats.current(records, thread)
    if target != thread or being_replaced:
        return "this chat has been replaced", ""
    for record in records:
        if not record.get("closed") and record.get("thread") == thread:
            return None, record.get("work") or ""
    return None, ""


def _read_stdin(stdin_bytes: bytes | None) -> bytes | None:
    if stdin_bytes is not None:
        return stdin_bytes
    try:
        return sys.stdin.buffer.read()
    except OSError:
        return None


def _read_text(stdin_bytes: bytes | None) -> str | None:
    raw = _read_stdin(stdin_bytes)
    if raw is None:
        return None
    try:
        text = raw.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        return None
    return text or None


def _parse_question_item(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    prompt = item.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    options = item.get("options", [])
    if not isinstance(options, list) or not all(isinstance(opt, str) for opt in options):
        return None
    multi = item.get("multiSelect", False)
    if not isinstance(multi, bool):
        return None
    return {
        "prompt": prompt.strip(),
        "options": [opt.strip() for opt in options if opt.strip()],
        "multiSelect": multi,
    }


def _parse_questions_json(stdin_bytes: bytes | None) -> list[dict] | None:
    raw = _read_stdin(stdin_bytes)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    items = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return None
    parsed = [_parse_question_item(item) for item in items]
    return None if any(item is None for item in parsed) else parsed


def _question_private(items: list[dict]) -> bool:
    for item in items:
        if textsafety.has_private(item["prompt"]):
            return True
        if any(textsafety.has_private(opt) for opt in item["options"]):
            return True
    return False


def _base_payload(
    report_id: str, kind: str, work: str, thread: str, watch_work: str
) -> dict:
    return {
        "id": report_id,
        "kind": kind,
        "work": work,
        "thread": thread,
        "watch_work": watch_work,
        "blocked": False,
        "at": int(time.time()),
    }


def _build_payload(
    args: argparse.Namespace,
    thread: str,
    watch_work: str,
    stdin_bytes: bytes | None,
) -> tuple[dict | None, str]:
    """Return (payload, stdout_line) or (None, error_message)."""
    report_id = f"{time.time_ns()}-{secrets.token_hex(4)}"
    work = getattr(args, "work", "") or ""
    if work and textsafety.has_private(work):
        payload = _base_payload(report_id, args.kind, "", thread, watch_work)
        payload["blocked"] = True
        return payload, "bridge report: recorded"

    payload = _base_payload(report_id, args.kind, work, thread, watch_work)
    if args.kind in ("summary", "message"):
        text = _read_text(stdin_bytes)
        if text is None:
            return None, "UTF-8 text on stdin is required"
        blocked = textsafety.has_private(text)
        payload.update(text="" if blocked else text, blocked=blocked)
        return payload, "bridge report: recorded"

    if args.kind == "result":
        payload["outcome"] = args.outcome
        return payload, "bridge report: recorded"

    if args.kind == "closed":
        payload["question_tag"] = args.question_id
        return payload, "bridge report: recorded"

    if args.kind == "design":
        design_id = f"d-{secrets.token_hex(3)}"
        payload.update(design_id=design_id, issue=args.issue, worktree=args.worktree)
        return payload, design_id

    questions = _parse_questions_json(stdin_bytes)
    if questions is None:
        return None, "valid questions JSON on stdin is required"
    tag = f"q-{secrets.token_hex(3)}"
    blocked = _question_private(questions)
    payload.update(
        question_tag=tag,
        owner_only=bool(args.owner_only),
        questions=[] if blocked else questions,
        blocked=blocked,
    )
    return payload, tag


def main(
    argv: list[str],
    *,
    state_dir: Path | None = None,
    watch_dir: Path | None = None,
    thread: str | None = None,
    bb: Bb | None = None,
    stdin_bytes: bytes | None = None,
) -> int:
    try:
        args = _parse(argv)
    except _BadArguments:
        return _fail(1, "bad arguments")
    caller = (thread if thread is not None else os.environ.get("BB_THREAD_ID", "")).strip()
    watch = watchdog.Store(watch_dir or watchdog.default_state_dir())
    error, watch_work = _check_caller(caller, bb or Bb(), watch)
    if error is not None:
        return _fail(NOT_ALLOWED, error)
    payload, out = _build_payload(args, caller, watch_work, stdin_bytes)
    if payload is None:
        return _fail(1, out)
    target_dir = Path(state_dir or watchdog.main_checkout() / ".runtime" / "bridge")
    watchdog._write_json(target_dir / "reports" / f"{payload['id']}.json", payload)
    print(out)
    return 0


def pending(state_dir: Path) -> list[tuple[Path, dict]]:
    """Return reports not yet removed, in id order."""
    paths = sorted((Path(state_dir) / "reports").glob("*.json"), key=lambda path: path.stem)
    reports = ((path, watchdog._read_dict(path)) for path in paths)
    return [(path, data) for path, data in reports if data]


def remove(path: Path) -> None:
    Path(path).unlink(missing_ok=True)
