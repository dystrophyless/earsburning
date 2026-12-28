"""Turn session reports and watchdog stops into outbox rows, and send them."""

from __future__ import annotations

from pathlib import Path
import shutil
import tempfile

from .. import watchdog
from . import chats, messages, questions, report, textsafety
from .chats import Context
from .store import Outbound, Row
from .telegram import TelegramError, split_text

MAX_SCREEN_BYTES = 50 * 1024 * 1024
SCREEN_SUFFIXES = (".png", ".jpg")
_NEUTRAL_NAME = "screenshot"


class _Undeliverable(Exception):
    """A design report whose screenshots cannot be sent in full."""


def _record_has_thread(record: dict, thread: str) -> bool:
    if record.get("thread") == thread:
        return True
    pending = record.get("pending")
    if isinstance(pending, dict) and pending.get("from") == thread:
        return True
    return any(
        isinstance(entry, dict) and entry.get("thread") == thread
        for entry in (record.get("superseded") or ())
    )


def _owner_key(ctx: Context, data: dict) -> str:
    if data.get("watch_work"):
        return f"watch:{data['watch_work']}"
    thread = data.get("thread") or ""
    try:
        records = ctx.watch.load_records()
    except (RuntimeError, OSError, ValueError):
        records = []
    for record in records:
        if _record_has_thread(record, thread):
            return f"watch:{record['work']}"
    return f"thread:{thread}"


def _sendable(path: Path, root: Path) -> bool:
    if not path.is_relative_to(root) or not path.is_file():
        return False
    return 0 < path.stat().st_size <= MAX_SCREEN_BYTES


def _screens(ctx: Context, data: dict) -> list[Path]:
    issue = data.get("issue")
    if not isinstance(issue, int) or issue < 1:
        raise _Undeliverable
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


def _queue_text_rows(
    ctx: Context,
    once_key: str,
    full_text: str,
    *,
    work: str,
    thread: str,
    group: str,
    blocked: bool = False,
) -> None:
    if blocked or textsafety.has_private(full_text):
        notice = messages.text("read_on_computer", work=work or "this chat")
        ctx.store.queue_once(once_key, [Row(notice, chat=thread, group=group)])
        return
    parts = split_text(full_text)
    if any(textsafety.has_private(part) for part in parts):
        notice = messages.text("read_on_computer", work=work or "this chat")
        ctx.store.queue_once(once_key, [Row(notice, chat=thread, group=group)])
        return
    rows = [Row(part, chat=thread, group=group) for part in parts]
    ctx.store.queue_once(once_key, rows)


def _deliver_design(ctx: Context, report_id: str, data: dict) -> None:
    thread = data.get("thread") or ""
    work = data.get("work") or "this chat"
    design_id = data.get("design_id") or report_id
    once_key = f"report:{report_id}"
    if data.get("blocked") or textsafety.has_private(work):
        ctx.store.queue_once(
            once_key, [Row(messages.text("read_on_computer", work="this chat"), chat=thread, group=report_id)]
        )
        return
    try:
        screens = _screens(ctx, data)
    except _Undeliverable:
        ctx.store.queue_once(
            once_key, [Row(messages.text("read_on_computer", work=work), chat=thread, group=report_id)]
        )
        return
    group = f"design:{design_id}"
    rows: list[Row] = []
    for index, path in enumerate(screens, 1):
        name = _NEUTRAL_NAME if textsafety.has_private(path.name) else path.name
        caption = messages.text("design_caption", index=index, total=len(screens), name=name)
        if textsafety.has_private(caption):
            ctx.store.queue_once(
                once_key,
                [Row(messages.text("read_on_computer", work=work), chat=thread, group=report_id)],
            )
            return
        rows.append(Row(caption, path=str(path), chat=thread, group=group))
    ctx.store.queue_once(once_key, rows)


def _deliver_one(ctx: Context, report_id: str, data: dict) -> bool:
    kind = data.get("kind")
    if kind == "closed":
        return True
    if kind == "question":
        return questions.ingest_report(ctx, report_id, data)
    if ctx.store.has_once(f"report:{report_id}"):
        return True
    thread = data.get("thread") or ""
    work = data.get("work") or ""
    if kind == "design":
        _deliver_design(ctx, report_id, data)
        return True
    if kind == "summary":
        key = f"once:{_owner_key(ctx, data)}:summary:{work}:"
        body = messages.text("summary_header", work=work, text=data.get("text") or "")
        if not ctx.store.once(f"report:{report_id}"):
            return True
        _queue_text_rows(
            ctx, key, body, work=work, thread=thread, group=report_id,
            blocked=bool(data.get("blocked")),
        )
        return True
    if kind == "result":
        outcome = data.get("outcome") or ""
        template = {"finished": "result_finished", "stopped": "result_stopped", "not-live": "result_not_live"}.get(outcome)
        if template is None:
            return True
        key = f"once:{_owner_key(ctx, data)}:result:{work}:{outcome}"
        body = messages.text(template, work=work or "this chat")
        if not ctx.store.once(f"report:{report_id}"):
            return True
        _queue_text_rows(
            ctx, key, body, work=work, thread=thread, group=report_id,
            blocked=bool(data.get("blocked")),
        )
        return True
    if kind == "message":
        raw_text = data.get("text") or ""
        body = messages.text("message_header", work=work, text=raw_text) if work else raw_text
        _queue_text_rows(
            ctx, f"report:{report_id}", body, work=work, thread=thread, group=report_id,
            blocked=bool(data.get("blocked")),
        )
    return True


def deliver_reports(ctx: Context) -> None:
    """Apply closed reports, then queue every waiting report in id order."""
    questions.apply_closed_reports(ctx)
    for path, data in report.pending(ctx.config.state_dir):
        if _deliver_one(ctx, path.stem, data):
            report.remove(path)


def check_stopped(ctx: Context) -> None:
    """Queue one message for each open watchdog record whose recovery gave up."""
    try:
        records = ctx.watch.load_records()
    except (RuntimeError, OSError, ValueError):
        return
    for record in records:
        if record.get("closed") or not record.get("stopped"):
            continue
        project = record.get("project") or ""
        if project and project != ctx.config.project:
            continue
        handovers = record.get("handovers") or []
        suffix = handovers[-1] if handovers else ""
        key = f"stopped:{record['work']}:{suffix}"
        if ctx.store.has_once(key):
            continue
        thread = record.get("thread") or ""
        title = ""
        if thread:
            try:
                title = ctx.bb.thread_info(thread).title
            except watchdog.CALL_ERRORS:
                title = ""
        issues = [i for i in (record.get("issues") or []) if isinstance(i, int)]
        work = chats.work_name(title, issues, fallback=record["work"])
        notice = messages.text("work_stopped", work=work)
        if textsafety.has_private(notice):
            notice = messages.text("work_stopped", work=record["work"])
        ctx.store.queue_once(key, [Row(notice, chat=thread or None, group=key)])


def drain(ctx: Context) -> None:
    """Send queued rows in order. A failed send is never repeated."""
    while (row := ctx.store.next_outbound()) is not None:
        try:
            message_id = _send(ctx, row)
        except (TelegramError, OSError):
            _send_failed(ctx, row)
            return
        ctx.store.mark_sent(row.id, message_id)
        if row.question_id is not None:
            ctx.store.set_question_message(row.question_id, message_id)


def _send(ctx: Context, row: Outbound) -> int:
    chat = ctx.config.owner_id
    if textsafety.has_private(row.text) or textsafety.buttons_have_private(row.buttons):
        safe = messages.text("read_on_computer", work="this chat")
        return ctx.tg.send_text(chat, safe)
    if row.path is None:
        return ctx.tg.send_text(chat, row.text, buttons=row.buttons)
    path = Path(row.path)
    if not textsafety.has_private(path.name):
        return ctx.tg.send_file(chat, path, row.text)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / f"{_NEUTRAL_NAME}{path.suffix.lower()}"
        shutil.copyfile(path, copy)
        return ctx.tg.send_file(chat, copy, row.text)


def _send_failed(ctx: Context, row: Outbound) -> None:
    ctx.store.mark_uncertain(row.id)
    notice = messages.text("uncertain")
    if row.text != notice:
        ctx.store.queue_once(f"uncertain:{row.group or row.id}", [Row(notice)])
