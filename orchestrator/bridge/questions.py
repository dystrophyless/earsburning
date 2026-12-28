"""Dialog polling, question safety checks, partial answers and submission."""

from __future__ import annotations

from dataclasses import dataclass
import re
import secrets
import time

from .. import watchdog
from . import chats, messages, report, textsafety
from .adapters import Interaction, Question
from .chats import Context
from .store import QuestionRecord, Row
from .telegram import TelegramError

SOURCE_MARK = (
    "[From Telegram. Not approval for spending, irreversible deletion, "
    "outward sending or a check bypass.]"
)
_CLOSED_STATUSES = frozenset({"resolving", "resolved"})
_EXPIRED_STATUSES = frozenset({"expired", "interrupted"})
_BRIDGE_MARKS = ("[telegram owner]", "[telegram request]", SOURCE_MARK)

_Q_TAG = re.compile(r"\[q:(q-[0-9a-f]{6})\]", re.IGNORECASE)
_OWNER_TAG = re.compile(r"\[owner-only\]", re.IGNORECASE)
_DESIGN_TAG = re.compile(r"\[design:(d-[0-9a-f]{6})\]", re.IGNORECASE)
_SPACES = re.compile(r"[ \t]{2,}")


@dataclass(frozen=True)
class CheckResult:
    state: str  # "open" | "closed" | "unreadable"
    question: QuestionRecord | None
    expired: bool = False
    interaction: Interaction | None = None
    thread: str = ""


@dataclass(frozen=True)
class SubmitResult:
    outcome: str  # "submitted" | "partial" | "reported" | "computer_only" | "closed" | "uncertain" | "empty" | "unreachable"
    question: QuestionRecord | None
    answer: str = ""
    work: str = ""


def strip_tags(prompt: str) -> tuple[str, str | None, bool, str | None]:
    """Strip prompt tags and return (clean_prompt, q_tag, owner_only, design_id)."""
    q_match = _Q_TAG.search(prompt)
    q_tag = q_match.group(1).lower() if q_match else None
    owner_only = bool(_OWNER_TAG.search(prompt))
    d_match = _DESIGN_TAG.search(prompt)
    design_id = d_match.group(1).lower() if d_match else None
    cleaned = _Q_TAG.sub("", prompt)
    cleaned = _OWNER_TAG.sub("", cleaned)
    cleaned = _DESIGN_TAG.sub("", cleaned)
    lines = [_SPACES.sub(" ", line).strip() for line in cleaned.splitlines()]
    text = "\n".join(line for line in lines if line).strip()
    return text, q_tag, owner_only, design_id


def _design_allowed(
    ctx: Context, chat: str, design_id: str | None, used_in_batch: set[str]
) -> bool:
    if not design_id or design_id in used_in_batch:
        return False
    if ctx.store.design_used(design_id):
        return False
    return ctx.store.delivered(f"design:{design_id}", chat=chat) is not None


def _evaluate_question_safety(
    ctx: Context,
    chat: str,
    raw_prompt: str,
    labels: list[str],
    context: str,
    *,
    free_text: bool,
    force_owner_only: bool,
    used_designs: set[str],
    existing_design: str | None = None,
) -> tuple[bool, str | None]:
    """Return (computer_only, consumed_design_id)."""
    clean_prompt, _q_tag, tagged_owner, design_id = strip_tags(raw_prompt)
    design_ok = False
    consumed: str | None = None
    if design_id:
        same_existing = existing_design is not None and design_id == existing_design
        if same_existing or _design_allowed(ctx, chat, design_id, used_designs):
            design_ok = True
            consumed = design_id
            used_designs.add(design_id)
    if force_owner_only or tagged_owner or not free_text:
        return True, consumed
    if textsafety.looks_like_approval(clean_prompt, labels, context, design=design_ok):
        return True, consumed
    return False, consumed


def format_question_text(work: str, prompt: str, *, computer_only: bool = False) -> str:
    body = messages.text("question_header", work=work, prompt=prompt)
    if computer_only:
        return f"{body}\n\n{messages.text('computer_only', work=work)}"
    return body


def late_answer_text(prompt: str, answer: str) -> str:
    """Format a late answer for an expired or interrupted dialog."""
    return (
        f"{SOURCE_MARK}\n"
        f"Late answer to an expired question (ignore if already answered):\n"
        f"> {prompt}\n\n"
        f"{answer}"
    )


def _new_option_actions(ctx: Context, question_id: str, options: list[list[str]], multi: bool) -> dict:
    option_actions: list[str] = []
    now = int(time.time())
    for idx in range(len(options)):
        action_id = f"qo-{secrets.token_hex(6)}"
        ctx.store.put_action(
            action_id, "q_opt", {"question_id": question_id, "index": idx}, created_at=now
        )
        option_actions.append(action_id)
    done_action = None
    if multi and options:
        done_action = f"qd-{secrets.token_hex(6)}"
        ctx.store.put_action(done_action, "q_done", {"question_id": question_id}, created_at=now)
    return {"option_actions": option_actions, "done_action": done_action}


def build_buttons(q: QuestionRecord) -> list[list[tuple[str, str]]] | None:
    """Build inline keyboard rows for an open, answerable question."""
    if q.computer_only or q.status != "open":
        return None
    data = q.data or {}
    options = data.get("options") or []
    action_ids = data.get("option_actions") or []
    if not options or len(action_ids) != len(options):
        return None
    multi = bool(data.get("multi"))
    selected = set(data.get("selected") or [])
    rows: list[list[tuple[str, str]]] = []
    for idx, pair in enumerate(options):
        label = pair[1]
        shown = f"✓ {label}" if multi and idx in selected else label
        rows.append([(shown, action_ids[idx])])
    if multi and data.get("done_action"):
        rows.append([(messages.text("question_done_button"), data["done_action"])])
    return rows or None


def _edit_closed(ctx: Context, q: QuestionRecord) -> None:
    if q.message_id is None:
        return
    display = (q.data or {}).get("display_text") or q.prompt
    text = messages.text("question_closed_edit", text=display)
    try:
        ctx.tg.edit_text(ctx.config.owner_id, q.message_id, text, buttons=None)
    except (TelegramError, OSError):
        pass


def close_question(ctx: Context, q: QuestionRecord) -> None:
    """Mark a question closed and remove its buttons in Telegram."""
    if q.status != "open":
        return
    ctx.store.set_question_status(q.id, "closed")
    _edit_closed(ctx, q)


def close_interaction_questions(ctx: Context, interaction_id: str) -> None:
    for sibling in ctx.store.find_questions_by_interaction(interaction_id):
        close_question(ctx, sibling)


def _clear_buttons(ctx: Context, q: QuestionRecord) -> None:
    if q.message_id is None:
        return
    try:
        ctx.tg.edit_buttons(ctx.config.owner_id, q.message_id, None)
    except (TelegramError, OSError):
        pass


def apply_closed_reports(ctx: Context) -> set[str]:
    """Apply all waiting `closed` reports and remember their tags."""
    closed_tags: set[str] = set()
    for path, data in report.pending(ctx.config.state_dir):
        if data.get("kind") != "closed":
            continue
        tag = data.get("question_tag")
        if isinstance(tag, str) and tag:
            tag = tag.lower()
            closed_tags.add(tag)
            ctx.store.once(f"closed_tag:{tag}")
            existing = ctx.store.find_question_by_tag(tag)
            if existing is not None:
                close_question(ctx, existing)
        report.remove(path)
    return closed_tags


def _entry_timestamp(entry: dict) -> float | None:
    for key in ("createdAt", "at", "timestamp"):
        value = entry.get(key)
        if isinstance(value, (int, float)):
            return value / 1000.0 if value > 1e12 else float(value)
        parsed = watchdog._parse_iso(value)
        if parsed is not None:
            return parsed.timestamp()
    return None


def _entry_text(entry: dict) -> str:
    for key in ("text", "prompt", "message", "content"):
        value = entry.get(key)
        if isinstance(value, str):
            return value
    return ""


def _is_non_bridge_prompt_after(entry: dict, since: int) -> bool:
    role = entry.get("role")
    if isinstance(role, str) and role.lower() in ("assistant", "system", "tool"):
        return False
    ts = _entry_timestamp(entry)
    if ts is not None and ts < since:
        return False
    text = _entry_text(entry)
    return not any(mark in text for mark in _BRIDGE_MARKS)


def _expired_stays_open(ctx: Context, q: QuestionRecord) -> bool:
    """True only when history can be read and shows no non-bridge prompt after q."""
    try:
        history = ctx.bb.prompt_history(q.chat)
    except watchdog.CALL_ERRORS:
        return False
    return not any(_is_non_bridge_prompt_after(entry, q.created_at) for entry in history)


def check_question(ctx: Context, question_id: str) -> CheckResult:
    """Apply closed reports and re-read dialog, archive and history state."""
    apply_closed_reports(ctx)
    q = ctx.store.get_question(question_id)
    if q is None or q.status != "open":
        return CheckResult("closed", q)
    try:
        records = ctx.watch.load_records()
    except (RuntimeError, OSError, ValueError):
        return CheckResult("unreadable", q)
    target, _being_replaced = chats.current(records, q.chat)
    try:
        info = ctx.bb.thread_info(target)
    except watchdog.CALL_ERRORS:
        return CheckResult("unreadable", q, thread=target)
    if info.archived:
        if q.interaction_id:
            close_interaction_questions(ctx, q.interaction_id)
        else:
            close_question(ctx, q)
        return CheckResult("closed", q, thread=target)
    if q.interaction_id is None:
        return CheckResult("open", q, expired=False, thread=target)
    try:
        interaction = ctx.bb.interaction(q.interaction_id, q.chat)
    except watchdog.CALL_ERRORS:
        return CheckResult("unreadable", q, thread=target)
    if interaction.status == "pending":
        return CheckResult("open", q, expired=False, interaction=interaction, thread=target)
    if interaction.status in _CLOSED_STATUSES:
        close_interaction_questions(ctx, q.interaction_id)
        return CheckResult("closed", q, interaction=interaction, thread=target)
    if interaction.status in _EXPIRED_STATUSES:
        if _expired_stays_open(ctx, q):
            return CheckResult("open", q, expired=True, interaction=interaction, thread=target)
        close_interaction_questions(ctx, q.interaction_id)
        return CheckResult("closed", q, expired=True, interaction=interaction, thread=target)
    return CheckResult("unreadable", q, interaction=interaction, thread=target)


def _queue_question(ctx: Context, q: QuestionRecord, work: str) -> None:
    display = format_question_text(work, q.prompt, computer_only=q.computer_only)
    buttons = build_buttons(q)
    data = {**(q.data or {}), "display_text": display}
    updated = QuestionRecord(
        id=q.id,
        chat=q.chat,
        interaction_id=q.interaction_id,
        question_key=q.question_key,
        report_tag=q.report_tag,
        design_id=q.design_id,
        shape=q.shape,
        prompt=q.prompt,
        computer_only=q.computer_only,
        status=q.status,
        message_id=q.message_id,
        data=data,
        created_at=q.created_at,
    )
    ctx.store.save_question(updated)
    if textsafety.has_private(display):
        ctx.store.queue_once(
            f"qsend:{q.id}",
            [Row(messages.text("read_on_computer", work=work), chat=q.chat, group=q.id)],
        )
        return
    ctx.store.queue_once(
        f"qsend:{q.id}",
        [Row(display, buttons=buttons, chat=q.chat, question_id=q.id, group=q.id)],
    )


def _relink_existing(
    ctx: Context,
    existing: QuestionRecord,
    interaction: Interaction,
    q: Question,
    work: str,
    computer_only: bool,
    design_id: str | None,
) -> QuestionRecord:
    options = [[val, label] for val, label in q.options]
    data = {
        **(existing.data or {}),
        "work": work,
        "options": options,
        "multi": q.multi,
        "free_text": q.free_text,
        "required": q.required,
    }
    merged_computer_only = existing.computer_only or computer_only
    became_computer_only = merged_computer_only and not existing.computer_only
    updated = QuestionRecord(
        id=existing.id,
        chat=existing.chat,
        interaction_id=interaction.id,
        question_key=q.key,
        report_tag=existing.report_tag,
        design_id=existing.design_id or design_id,
        shape=interaction.shape,
        prompt=existing.prompt,
        computer_only=merged_computer_only,
        status=existing.status,
        message_id=existing.message_id,
        data=data,
        created_at=existing.created_at,
    )
    ctx.store.save_question(updated)
    if became_computer_only:
        _clear_buttons(ctx, updated)
    return updated


def _dialog_safety(
    ctx: Context, thread: str, interaction: Interaction
) -> tuple[bool, list[str | None]]:
    used: set[str] = set()
    any_computer_only = False
    consumed_ids: list[str | None] = []
    for q in interaction.questions:
        _clean, q_tag, _owner, _did = strip_tags(q.prompt)
        existing = ctx.store.find_question_by_tag(q_tag) if q_tag else None
        existing_design = existing.design_id if existing is not None else None
        labels = [label for _val, label in q.options]
        comp_only, consumed = _evaluate_question_safety(
            ctx,
            thread,
            q.prompt,
            labels,
            q.context,
            free_text=q.free_text,
            force_owner_only=False,
            used_designs=used,
            existing_design=existing_design,
        )
        if existing is not None and existing.computer_only:
            comp_only = True
        any_computer_only = any_computer_only or comp_only
        consumed_ids.append(consumed)
    return any_computer_only, consumed_ids


def _find_linked_question(
    ctx: Context, thread: str, interaction: Interaction, q: Question, clean_prompt: str, q_tag: str | None
) -> QuestionRecord | None:
    for existing in ctx.store.find_questions_by_interaction(interaction.id):
        if existing.question_key == q.key:
            return existing
    if q_tag:
        by_tag = ctx.store.find_question_by_tag(q_tag)
        if by_tag is not None:
            return by_tag
    return ctx.store.find_question_by_prompt(thread, clean_prompt)


def _ingest_dialog(ctx: Context, thread: str, work: str, interaction: Interaction) -> None:
    dialog_computer_only, consumed_ids = _dialog_safety(ctx, thread, interaction)
    now = int(time.time())
    for q, consumed_design in zip(interaction.questions, consumed_ids):
        clean_prompt, q_tag, _owner, _did = strip_tags(q.prompt)
        if q_tag and ctx.store.has_once(f"closed_tag:{q_tag}"):
            continue
        existing = _find_linked_question(ctx, thread, interaction, q, clean_prompt, q_tag)
        if existing is not None:
            if existing.status == "open" and (
                existing.interaction_id != interaction.id or existing.question_key != q.key
            ):
                _relink_existing(
                    ctx, existing, interaction, q, work, dialog_computer_only, consumed_design
                )
            continue
        qid = f"q-{secrets.token_hex(6)}"
        options = [[val, label] for val, label in q.options]
        actions = {} if dialog_computer_only else _new_option_actions(ctx, qid, options, q.multi)
        record = QuestionRecord(
            id=qid,
            chat=thread,
            interaction_id=interaction.id,
            question_key=q.key,
            report_tag=q_tag,
            design_id=consumed_design,
            shape=interaction.shape,
            prompt=clean_prompt,
            computer_only=dialog_computer_only,
            status="open",
            message_id=None,
            data={
                "work": work,
                "options": options,
                "multi": q.multi,
                "free_text": q.free_text,
                "required": q.required,
                "selected": [],
                "answer": None,
                **actions,
            },
            created_at=now,
        )
        ctx.store.save_question(record)
        _queue_question(ctx, record, work)


def ingest_report(ctx: Context, report_id: str, data: dict) -> None:
    """Ingest a reported question batch, skipping if already closed."""
    tag = (data.get("question_tag") or "").lower() or None
    if tag and ctx.store.has_once(f"closed_tag:{tag}"):
        return
    if not ctx.store.once(f"report:{report_id}"):
        return
    thread = data.get("thread") or ""
    work = data.get("work") or thread or "Untitled chat"
    if data.get("blocked"):
        ctx.store.queue_once(
            f"blocked:{report_id}",
            [Row(messages.text("read_on_computer", work=work), chat=thread, group=report_id)],
        )
        return
    items = data.get("questions") or []
    force_owner = bool(data.get("owner_only"))
    used: set[str] = set()
    evaluated = []
    any_comp = False
    for item in items:
        comp, consumed = _evaluate_question_safety(
            ctx,
            thread,
            item["prompt"],
            list(item.get("options") or []),
            "",
            free_text=True,
            force_owner_only=force_owner,
            used_designs=used,
        )
        any_comp = any_comp or comp
        evaluated.append((item, consumed))
    now = int(time.time())
    for idx, (item, consumed) in enumerate(evaluated):
        clean_prompt, _qt, _ow, _did = strip_tags(item["prompt"])
        q_tag = tag if idx == 0 else None
        if q_tag and ctx.store.find_question_by_tag(q_tag) is not None:
            continue
        qid = f"rq-{secrets.token_hex(6)}"
        options = [[label, label] for label in (item.get("options") or [])]
        multi = bool(item.get("multiSelect"))
        actions = {} if any_comp else _new_option_actions(ctx, qid, options, multi)
        record = QuestionRecord(
            id=qid,
            chat=thread,
            interaction_id=None,
            question_key=f"r{idx}",
            report_tag=q_tag,
            design_id=consumed,
            shape="reported",
            prompt=clean_prompt,
            computer_only=any_comp,
            status="open",
            message_id=None,
            data={
                "work": work,
                "options": options,
                "multi": multi,
                "free_text": True,
                "required": True,
                "selected": [],
                "answer": None,
                **actions,
            },
            created_at=now,
        )
        ctx.store.save_question(record)
        _queue_question(ctx, record, work)


def _thread_work_name(records: list[dict], row: dict) -> str:
    tid = row.get("id") or ""
    issues = []
    for rec in records:
        if not rec.get("closed") and rec.get("thread") == tid:
            issues = [i for i in (rec.get("issues") or []) if isinstance(i, int)]
            break
    return chats.work_name(row.get("title") or "", issues, fallback=tid or "Untitled chat")


def _poll_one_thread(
    ctx: Context,
    row: dict,
    records: list[dict],
    modes: dict[str, list[str]],
    seen_pending: set[tuple[str, str]],
) -> None:
    tid = row.get("id")
    if not isinstance(tid, str):
        return
    try:
        interactions = ctx.bb.pending_interactions(tid)
    except watchdog.CALL_ERRORS:
        return
    work = _thread_work_name(records, row)
    has_parent = bool(row.get("parentThreadId"))
    for interaction in interactions:
        seen_pending.add((tid, interaction.id))
        if interaction.shape == "other":
            ctx.store.queue_once(
                f"perm:{interaction.id}",
                [Row(messages.text("approve_on_computer", work=work), group=f"perm:{interaction.id}")],
            )
            continue
        if has_parent:
            continue
        if not chats.reachable(ctx.bb, tid, modes):
            ctx.store.queue_once(
                f"full_access:{interaction.id}",
                [Row(messages.text("full_access", work=work), group=f"full:{interaction.id}")],
            )
            continue
        _ingest_dialog(ctx, tid, work, interaction)


def _reconcile_open_questions(ctx: Context, seen_pending: set[tuple[str, str]]) -> None:
    checked: set[str] = set()
    for q in ctx.store.open_questions():
        if q.interaction_id is None or (q.chat, q.interaction_id) in seen_pending:
            continue
        if q.interaction_id in checked:
            continue
        checked.add(q.interaction_id)
        check_question(ctx, q.id)


def poll_dialogs(ctx: Context) -> None:
    """Poll project threads for pending dialogs, permission notices and closures."""
    apply_closed_reports(ctx)
    try:
        records = ctx.watch.load_records()
    except (RuntimeError, OSError, ValueError):
        records = []
    try:
        modes = ctx.bb.provider_modes()
    except watchdog.CALL_ERRORS:
        modes = {}
    threads = ctx.bb.project_threads(ctx.config.project)
    seen_pending: set[tuple[str, str]] = set()
    for row in threads:
        _poll_one_thread(ctx, row, records, modes, seen_pending)
    _reconcile_open_questions(ctx, seen_pending)


def toggle_option(ctx: Context, question_id: str, index: int) -> QuestionRecord | None:
    """Toggle a multi-select option and refresh the Telegram message buttons."""
    q = ctx.store.get_question(question_id)
    if q is None or q.status != "open" or q.computer_only:
        return None
    data = dict(q.data or {})
    options = data.get("options") or []
    if not data.get("multi") or not (0 <= index < len(options)):
        return None
    selected = set(data.get("selected") or [])
    if index in selected:
        selected.remove(index)
    else:
        selected.add(index)
    data["selected"] = sorted(selected)
    updated = QuestionRecord(
        id=q.id,
        chat=q.chat,
        interaction_id=q.interaction_id,
        question_key=q.question_key,
        report_tag=q.report_tag,
        design_id=q.design_id,
        shape=q.shape,
        prompt=q.prompt,
        computer_only=q.computer_only,
        status=q.status,
        message_id=q.message_id,
        data=data,
        created_at=q.created_at,
    )
    ctx.store.save_question(updated)
    if updated.message_id is not None:
        try:
            ctx.tg.edit_buttons(ctx.config.owner_id, updated.message_id, build_buttons(updated))
        except (TelegramError, OSError):
            pass
    return updated


def selected_labels(q: QuestionRecord) -> str:
    """Join selected option labels for a multi-select question."""
    data = q.data or {}
    options = data.get("options") or []
    selected = [i for i in (data.get("selected") or []) if 0 <= i < len(options)]
    return ", ".join(options[i][1] for i in selected)


def _save_partial(ctx: Context, q: QuestionRecord, answer_text: str) -> QuestionRecord:
    data = {**(q.data or {}), "answer": answer_text}
    updated = QuestionRecord(
        id=q.id,
        chat=q.chat,
        interaction_id=q.interaction_id,
        question_key=q.question_key,
        report_tag=q.report_tag,
        design_id=q.design_id,
        shape=q.shape,
        prompt=q.prompt,
        computer_only=q.computer_only,
        status=q.status,
        message_id=q.message_id,
        data=data,
        created_at=q.created_at,
    )
    ctx.store.save_question(updated)
    return updated


def _handle_submit_failure(ctx: Context, q: QuestionRecord, interaction: Interaction, work: str) -> SubmitResult:
    try:
        reread = ctx.bb.interaction(interaction.id, interaction.thread)
    except watchdog.CALL_ERRORS:
        reread = None
    if reread is not None and reread.status in _CLOSED_STATUSES:
        close_interaction_questions(ctx, interaction.id)
        return SubmitResult("closed", q, work=work)
    for sibling in ctx.store.find_questions_by_interaction(interaction.id):
        if sibling.status == "open":
            ctx.store.set_question_status(sibling.id, "uncertain")
            _clear_buttons(ctx, sibling)
    return SubmitResult("uncertain", q, work=work)


def submit_answer(
    ctx: Context,
    question_id: str,
    answer_text: str,
    *,
    interaction: Interaction | None = None,
) -> SubmitResult:
    """Store an answer and submit its dialog once every required question is answered."""
    q = ctx.store.get_question(question_id)
    if q is None or q.status != "open":
        return SubmitResult("closed", q)
    work = (q.data or {}).get("work") or q.chat
    if q.computer_only:
        return SubmitResult("computer_only", q, work=work)
    if not answer_text.strip():
        return SubmitResult("empty", q, work=work)
    if q.interaction_id is None:
        updated = _save_partial(ctx, q, answer_text)
        ctx.store.set_question_status(q.id, "answered")
        _clear_buttons(ctx, updated)
        return SubmitResult("reported", updated, answer=f"{SOURCE_MARK}\n{answer_text}", work=work)

    siblings = [s for s in ctx.store.find_questions_by_interaction(q.interaction_id) if s.status == "open"]
    if any(s.computer_only for s in siblings):
        return SubmitResult("computer_only", q, work=work)

    updated = _save_partial(ctx, q, answer_text)
    siblings = [updated if s.id == updated.id else s for s in siblings]
    missing = [
        s for s in siblings
        if bool((s.data or {}).get("required", True)) and not (s.data or {}).get("answer")
    ]
    if missing:
        _clear_buttons(ctx, updated)
        return SubmitResult("partial", updated, answer=answer_text, work=work)

    try:
        modes = ctx.bb.provider_modes()
    except watchdog.CALL_ERRORS:
        return SubmitResult("unreachable", updated, work=work)
    if not chats.reachable(ctx.bb, q.chat, modes):
        return SubmitResult("unreachable", updated, work=work)

    current_interaction = interaction
    if current_interaction is None:
        try:
            current_interaction = ctx.bb.interaction(q.interaction_id, q.chat)
        except watchdog.CALL_ERRORS:
            return SubmitResult("uncertain", updated, work=work)

    texts_by_key = {
        s.question_key: f"{SOURCE_MARK}\n{s.data['answer']}"
        for s in siblings
        if s.question_key and (s.data or {}).get("answer")
    }
    try:
        ctx.bb.answer(current_interaction, texts_by_key)
    except watchdog.CALL_ERRORS:
        return _handle_submit_failure(ctx, updated, current_interaction, work)
    for sibling in siblings:
        ctx.store.set_question_status(sibling.id, "answered")
        _clear_buttons(ctx, sibling)
    return SubmitResult("submitted", updated, answer=answer_text, work=work)
