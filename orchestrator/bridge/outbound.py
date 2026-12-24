"""Turn session reports into outbox rows, and send the outbox to the owner."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import shutil
import tempfile

from .. import watchdog
from . import lifecycle, messages, report, textsafety
from .lifecycle import Context
from .store import Outbound, Request, Row
from .telegram import TelegramError, split_text

MAX_SCREEN_BYTES = 50 * 1024 * 1024
SCREEN_SUFFIXES = (".png", ".jpg")
_NEUTRAL_NAME = "screenshot"


class _Undeliverable(Exception):
    """A revision that cannot reach the owner in full."""


def deliver_reports(ctx: Context) -> None:
    """Queue every pending report in id order, each exactly once."""
    for path, data in report.pending(ctx.config.state_dir):
        if not _deliver(ctx, path.stem, data):
            return  # keep the order: later reports wait for this one
        report.remove(path)


def _deliver(ctx: Context, report_id: str, data: dict) -> bool:
    """Handle one report. False: it cannot be decided yet, so its file stays."""
    if ctx.store.consumed(report_id):
        return True
    request = ctx.store.active_request()
    if request is None or request.status != "active" or data.get("work") != request.work:
        return True
    kind = data.get("kind")
    if kind in report.TEXT_KINDS or kind == "design":
        _deliver_revision(ctx, report_id, data, request)
    elif kind == "unrelated":
        ctx.store.consume_report(report_id, [Row(messages.text("unrelated"))])
    elif kind == "stopped":
        return _deliver_stop(ctx, report_id, data, request)
    return True


def _deliver_revision(ctx: Context, report_id: str, data: dict, request: Request) -> None:
    """A new version replaces the approval target; an undeliverable one clears it."""
    kind = data["kind"]
    try:
        if data.get("blocked"):
            raise _Undeliverable
        if kind == "design":
            rows = _design_rows(ctx, report_id, data, request)
        else:
            rows = _text_rows(report_id, data)
        changed = replace(request, artifact=report_id, awaiting=kind)
    except _Undeliverable:
        rows = [Row(messages.text("read_on_computer"))]
        changed = replace(request, artifact=None, awaiting="none")
    ctx.store.consume_report(report_id, rows, changed)


def _hint(report_id: str) -> Row:
    return Row(messages.text("approval_hint"), group=report_id)


def _text_rows(report_id: str, data: dict) -> list[Row]:
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise _Undeliverable
    parts = split_text(text)
    if any(map(textsafety.has_secret, (text, *parts))):
        raise _Undeliverable
    rows = [Row(part, group=report_id) for part in parts]
    if data["kind"] == "spec":
        rows.append(_hint(report_id))
    return rows


def _issue(ctx: Context, request: Request) -> int:
    if request.issue is not None:
        return request.issue
    record = watchdog.phone_record(ctx.watch, request.work)
    if not record or not record["issues"]:
        raise _Undeliverable
    return record["issues"][-1]


def _screens(ctx: Context, data: dict, request: Request) -> list[Path]:
    """Every screenshot, resolved, or nothing at all."""
    issue = _issue(ctx, request)
    checkout = Path(ctx.config.checkout)
    worktree = data.get("worktree") or Path(".worktrees") / f"issue-{issue}"
    try:
        root = (checkout / ".worktrees").resolve()
        folder = checkout / worktree / "docs" / "specs" / "features" / f"issue-{issue}"
        found = sorted(
            path for path in (folder / "design" / "screens").iterdir()
            if path.suffix.lower() in SCREEN_SUFFIXES
        )
        screens = [path.resolve(strict=True) for path in found]
        complete = screens and all(_sendable(path, root) for path in screens)
    except (OSError, ValueError, RuntimeError, TypeError):
        raise _Undeliverable from None
    if not complete:
        raise _Undeliverable
    return screens


def _sendable(path: Path, root: Path) -> bool:
    if not path.is_relative_to(root) or not path.is_file():
        return False
    return 0 < path.stat().st_size <= MAX_SCREEN_BYTES


def _design_rows(ctx: Context, report_id: str, data: dict, request: Request) -> list[Row]:
    screens = _screens(ctx, data, request)
    rows = []
    for index, path in enumerate(screens, 1):
        name = _NEUTRAL_NAME if textsafety.has_secret(path.name) else path.name
        caption = messages.text("design_caption", index=index, total=len(screens), name=name)
        if textsafety.has_secret(caption):
            raise _Undeliverable
        rows.append(Row(caption, str(path), report_id))
    rows.append(_hint(report_id))
    return rows


def _deliver_stop(ctx: Context, report_id: str, data: dict, request: Request) -> bool:
    """Announce a stop; without a PR the request starts ending in the same transaction."""
    found = lifecycle.has_pr(ctx, request)
    if found is None:
        return False
    reason = data.get("reason") or "other"
    changed = None if found else lifecycle.ending(request, reason, stop=True, ended_at=None)
    rows = [Row(messages.text("stopped", reason=reason))]
    ctx.store.consume_report(report_id, rows, changed)
    if changed is not None:
        lifecycle.drive(ctx, changed)
    return True


def drain(ctx: Context) -> None:
    """Send queued rows in order. A failed send is never repeated.

    The first failure ends this pass, so an outage does not use up the whole queue.
    """
    while (row := ctx.store.next_outbound()) is not None:
        try:
            message_id = _send(ctx, row)
        except (TelegramError, OSError):
            _send_failed(ctx, row)
            return
        ctx.store.mark_sent(row.id, message_id)


def _send(ctx: Context, row: Outbound) -> int:
    chat = ctx.config.owner_id
    if row.path is None:
        return ctx.tg.send_text(chat, row.text)
    path = Path(row.path)
    if not textsafety.has_secret(path.name):
        return ctx.tg.send_file(chat, path, row.text)
    # The file name is sent too, so send a copy under a neutral name.
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / f"{_NEUTRAL_NAME}{path.suffix.lower()}"
        shutil.copyfile(path, copy)
        return ctx.tg.send_file(chat, copy, row.text)


def _send_failed(ctx: Context, row: Outbound) -> None:
    ctx.store.mark_uncertain(row.id)
    notice = messages.text("uncertain")
    if row.text != notice:
        ctx.store.queue_once(f"uncertain:{row.group or row.id}", [Row(notice)])
