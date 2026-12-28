"""Bridge configuration, chat lookup, reachability and open work list."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from .. import watchdog
from .adapters import Bb, Gh
from .store import Store
from .telegram import Telegram

_TOKEN_TAG = re.compile(r"\s*\[eb-[^\]]+\]")
_REPLACED_PREFIX = re.compile(r"^(?:\[replaced\]\s*)+", re.IGNORECASE)
_TELEGRAM_PREFIX = re.compile(r"^telegram:\s*", re.IGNORECASE)
_ISSUE_BRANCH = re.compile(r"^refs/(?:heads|remotes/[^/]+)/issue-([1-9][0-9]*)/")
_BRIDGE_TAG = "[eb-bridge-"


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    owner_id: int
    checkout: Path
    state_dir: Path
    project: str


@dataclass
class Context:
    config: Config
    store: Store
    bb: Bb
    gh: Gh
    tg: Telegram
    watch: watchdog.Store


@dataclass(frozen=True)
class Item:
    kind: str  # "chat" | "issue"
    thread: str | None
    issue: int | None
    label: str


def _matches_record(record: dict, thread: str) -> bool:
    if record.get("thread") == thread:
        return True
    pending = record.get("pending")
    if isinstance(pending, dict) and pending.get("from") == thread:
        return True
    return any(
        isinstance(entry, dict) and entry.get("thread") == thread
        for entry in (record.get("superseded") or ())
    )


def current(records: list[dict], thread: str) -> tuple[str, bool]:
    """Follow replacement records and return ``(current_thread, being_replaced)``."""
    target = thread
    being_replaced = False
    ordered = sorted(records, key=lambda rec: bool(rec.get("closed")))
    seen: set[str] = set()
    while target not in seen:
        seen.add(target)
        matched = next((rec for rec in ordered if _matches_record(rec, target)), None)
        if matched is None:
            break
        replacement = matched.get("thread") or target
        if not matched.get("closed") and matched.get("pending"):
            being_replaced = True
        if replacement == target:
            break
        target = replacement
    return target, being_replaced


def reachable_state(bb: Bb, thread: str, modes: dict[str, list[str]]) -> bool | None:
    """True if auto-checked, False if not, or None if the chat could not be read."""
    if not isinstance(modes, dict):
        return None
    try:
        info = bb.thread_info(thread)
    except watchdog.CALL_ERRORS:
        return None
    if info.permission_mode != "auto" or not info.provider:
        return False
    supported = modes.get(info.provider)
    return isinstance(supported, list) and "auto" in supported


def reachable(bb: Bb, thread: str, modes: dict[str, list[str]]) -> bool:
    """True only when the chat uses ``auto`` and its provider offers ``auto``."""
    return reachable_state(bb, thread, modes) is True


def _clean_title(title: str) -> str:
    cleaned = _REPLACED_PREFIX.sub("", title.strip())
    cleaned = _TOKEN_TAG.sub("", cleaned)
    cleaned = _TELEGRAM_PREFIX.sub("", cleaned)
    return " ".join(cleaned.split())


def work_name(
    title: str,
    issues: list[int] | tuple[int, ...] = (),
    *,
    fallback: str = "Untitled chat",
) -> str:
    """Build a readable work name from a thread title and watchdog record Issues."""
    cleaned = _clean_title(title)
    unique_issues = list(dict.fromkeys(i for i in issues if isinstance(i, int)))
    if not cleaned:
        return ", ".join(f"#{i}" for i in unique_issues) if unique_issues else fallback
    missing = [i for i in unique_issues if f"#{i}" not in cleaned]
    if missing:
        return f"{cleaned} ({', '.join(f'#{i}' for i in missing)})"
    return cleaned


def issue_branches(checkout: Path) -> set[int]:
    """Issue numbers that have a local or remote ``issue-N/`` branch."""
    out = watchdog._git(
        checkout,
        "for-each-ref",
        "--format=%(refname)",
        "refs/heads/",
        "refs/remotes/",
    )
    if not out:
        return set()
    found: set[int] = set()
    for line in out.splitlines():
        match = _ISSUE_BRANCH.match(line.strip())
        if match:
            found.add(int(match.group(1)))
    return found


def _open_records(ctx: Context) -> list[dict]:
    project = ctx.config.project
    return [
        rec for rec in ctx.watch.load_records()
        if not rec.get("closed") and rec.get("project") in ("", project)
    ]


def _superseded_ids(records: list[dict]) -> set[str]:
    found: set[str] = set()
    for rec in records:
        owner = rec.get("thread")
        for entry in (rec.get("superseded") or ()):
            tid = entry.get("thread") if isinstance(entry, dict) else None
            if isinstance(tid, str) and tid != owner:
                found.add(tid)
    return found


def _in_project(row: dict, project: str) -> bool:
    if row.get("parentThreadId"):
        return False
    row_project = row.get("projectId")
    return row_project is None or row_project == project


def _chat_items(
    ctx: Context, records: list[dict]
) -> tuple[list[Item], set[int]]:
    record_by_thread = {rec["thread"]: rec for rec in records if rec.get("thread")}
    superseded = _superseded_ids(records)
    question_chats = {
        current(records, q.chat)[0] for q in ctx.store.open_questions()
    }
    threads = ctx.bb.project_threads(ctx.config.project, include_archived=True)
    items: list[Item] = []
    covered_issues: set[int] = set()
    for row in threads:
        tid = row.get("id")
        if not isinstance(tid, str) or not _in_project(row, ctx.config.project):
            continue
        if tid in superseded:
            continue
        title = row.get("title") or ""
        archived = bool(row.get("archivedAt") or row.get("deletedAt"))
        record = record_by_thread.get(tid)
        if record is None and (archived or (_BRIDGE_TAG not in title and tid not in question_chats)):
            continue
        issues = [i for i in (record.get("issues") or []) if isinstance(i, int)] if record else []
        covered_issues.update(issues)
        items.append(Item(
            kind="chat",
            thread=tid,
            issue=issues[0] if issues else None,
            label=work_name(title, issues, fallback=tid),
        ))
    return items, covered_issues


def _issue_items(ctx: Context, covered_issues: set[int]) -> list[Item]:
    branches = issue_branches(ctx.config.checkout)
    items: list[Item] = []
    other_count = 0
    for number, title in ctx.gh.open_issues():
        if number in covered_issues:
            continue
        if number in branches:
            items.append(Item(
                kind="issue",
                thread=None,
                issue=number,
                label=f"Issue #{number}: {title} (nobody is working on it)",
            ))
        else:
            other_count += 1
    if other_count:
        noun = "Issue" if other_count == 1 else "Issues"
        items.append(Item(
            kind="issue",
            thread=None,
            issue=None,
            label=f"{other_count} other open {noun}",
        ))
    return items


def work_list(ctx: Context) -> list[Item]:
    """List open owner-facing chats, orphaned Issue branches and a count of other open Issues."""
    records = _open_records(ctx)
    chats, covered = _chat_items(ctx, records)
    return [*chats, *_issue_items(ctx, covered)]
