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
from .telegram import TEXT_LIMIT, TelegramError, split_text, utf16_len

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
    for idx, pair in enumerate(options):
        action_id = f"qo-{secrets.token_hex(6)}"
        ctx.store.put_action(
            action_id,
            "q_opt",
            {"question_id": question_id, "index": idx, "label": pair[1]},
            created_at=now,
        )
        option_actions.append(action_id)
    done_action = None
    if multi and options:
        done_action = f"qd-{secrets.token_hex(6)}"
        ctx.store.put_action(done_action, "q_done", {"question_id": question_id}, created_at=now)
    return {"option_actions": option_actions, "done_action": done_action}


def _invalidate_actions(ctx: Context, data: dict) -> None:
    for action_id in data.get("option_actions") or ():
        if isinstance(action_id, str):
            ctx.store.mark_action_used(action_id)
    done_action = data.get("done_action")
    if isinstance(done_action, str):
        ctx.store.mark_action_used(done_action)


def _safe_edit_buttons(
    ctx: Context, message_id: int, buttons: list[list[tuple[str, str]]] | None
) -> None:
    safe = None if textsafety.buttons_have_private(buttons) else buttons
    try:
        ctx.tg.edit_buttons(ctx.config.owner_id, message_id, safe)
    except (TelegramError, OSError):
        pass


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


def _bounded_closed_text(fragment: str) -> str:
    """Format a closure edit strictly within Telegram's UTF-16 limit."""
    suffix = messages.text("question_closed_edit", text="")
    text = messages.text("question_closed_edit", text=fragment)
    if utf16_len(text) <= TEXT_LIMIT:
        return text
    budget = TEXT_LIMIT - utf16_len(suffix)
    if budget < 2:
        return suffix.strip()
    head = split_text(fragment, budget)[0].rstrip()
    candidate = messages.text("question_closed_edit", text=head)
    while head and utf16_len(candidate) > TEXT_LIMIT:
        head = head[:-1].rstrip()
        candidate = messages.text("question_closed_edit", text=head)
    return candidate if utf16_len(candidate) <= TEXT_LIMIT else suffix.strip()


def _edit_closed(ctx: Context, q: QuestionRecord) -> None:
    if q.message_id is None:
        return
    data = q.data or {}
    fragment = data.get("last_part_text")
    if not isinstance(fragment, str) or not fragment:
        raw = data.get("display_text") or q.prompt
        fragment = split_text(raw)[-1] if raw else ""
    text = _bounded_closed_text(fragment)
    if textsafety.has_private(text):
        text = messages.text("read_on_computer", work="this chat")
    try:
        ctx.tg.edit_text(ctx.config.owner_id, q.message_id, text, buttons=None)
    except (TelegramError, OSError):
        _clear_buttons(ctx, q)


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


def _is_tag_closed(store, thread: str, tag: str) -> bool:
    if store.has_once(f"closed_tag:{tag}"):
        return True
    return bool(thread) and store.has_once(f"closed_tag:{thread}:{tag}")


def apply_closed_reports(ctx: Context) -> set[str]:
    """Apply all waiting `closed` reports and remember their tags."""
    closed_tags: set[str] = set()
    for path, data in report.pending(ctx.config.state_dir):
        if data.get("kind") != "closed":
            continue
        tag = data.get("question_tag")
        thread = (data.get("thread") or "").strip()
        if isinstance(tag, str) and tag:
            tag = tag.lower()
            closed_tags.add(tag)
            if thread:
                ctx.store.once(f"closed_tag:{thread}:{tag}")
                targets = ctx.store.find_questions_by_tag(tag, chat=thread)
            else:
                ctx.store.once(f"closed_tag:{tag}")
                targets = ctx.store.find_questions_by_tag(tag)
            for existing in targets:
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
    items = entry.get("input")
    if isinstance(items, list):
        parts = [
            item["text"]
            for item in items
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str)
        ]
        if parts:
            return "\n".join(parts)
    return ""


def _is_non_bridge_prompt_after(entry: dict, since: int) -> bool:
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


def _build_question_rows(q: QuestionRecord, work: str) -> tuple[str, list[Row]]:
    display = format_question_text(work, q.prompt, computer_only=q.computer_only)
    buttons = build_buttons(q)
    if textsafety.has_private(display) or textsafety.buttons_have_private(buttons):
        return display, [Row(messages.text("read_on_computer", work=work), chat=q.chat, group=q.id)]
    parts = split_text(display)
    if any(textsafety.has_private(part) for part in parts):
        return display, [Row(messages.text("read_on_computer", work=work), chat=q.chat, group=q.id)]
    last = len(parts) - 1
    rows = [
        Row(
            part,
            buttons=buttons if idx == last else None,
            chat=q.chat,
            question_id=q.id,
            group=q.id,
        )
        for idx, part in enumerate(parts)
    ]
    return display, rows


def _save_display_text(ctx: Context, q: QuestionRecord, display: str, last_part: str) -> None:
    data = {**(q.data or {}), "display_text": display, "last_part_text": last_part}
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


def _queue_question(ctx: Context, q: QuestionRecord, work: str) -> None:
    display, rows = _build_question_rows(q, work)
    _save_display_text(ctx, q, display, rows[-1].text)
    ctx.store.queue_once(f"qsend:{q.id}", rows)


def _requeue_question(ctx: Context, q: QuestionRecord, work: str) -> None:
    ctx.store.cancel_question_outbound(q.id)
    display, rows = _build_question_rows(q, work)
    _save_display_text(ctx, q, display, rows[-1].text)
    for row in rows:
        ctx.store.queue(
            row.text,
            path=row.path,
            buttons=row.buttons,
            chat=row.chat,
            question_id=row.question_id,
            group=row.group,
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
    old_data = existing.data or {}
    old_labels = [pair[1] for pair in (old_data.get("options") or [])]
    options = [[val, label] for val, label in q.options]
    new_labels = [pair[1] for pair in options]
    merged_computer_only = existing.computer_only or computer_only
    became_computer_only = merged_computer_only and not existing.computer_only
    options_changed = old_labels != new_labels or bool(old_data.get("multi")) != q.multi
    data = {
        **old_data,
        "work": work,
        "options": options,
        "multi": q.multi,
        "free_text": q.free_text,
        "required": q.required,
    }
    if became_computer_only:
        _invalidate_actions(ctx, old_data)
        data.update(option_actions=[], done_action=None, selected=[])
    elif options_changed and not merged_computer_only:
        _invalidate_actions(ctx, old_data)
        data["selected"] = []
        data.update(_new_option_actions(ctx, existing.id, options, q.multi))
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
        if updated.message_id is not None:
            _clear_buttons(ctx, updated)
        else:
            _requeue_question(ctx, updated, work)
    elif options_changed and not merged_computer_only:
        if updated.message_id is not None:
            _safe_edit_buttons(ctx, updated.message_id, build_buttons(updated))
        else:
            _requeue_question(ctx, updated, work)
    return updated


def _norm_prompt(prompt: str) -> str:
    return " ".join(prompt.split()).casefold()


def _exact_matches(prompts: list[str], records: list[QuestionRecord]) -> dict[int, QuestionRecord]:
    """Map prompt indexes to records whose wording is unique on both sides."""
    wanted = [_norm_prompt(prompt) for prompt in prompts]
    stored = [_norm_prompt(record.prompt) for record in records]
    return {
        idx: records[stored.index(prompt)]
        for idx, prompt in enumerate(wanted)
        if wanted.count(prompt) == 1 and stored.count(prompt) == 1
    }


def _claim(
    links: list[QuestionRecord | None], idx: int, record: QuestionRecord, interaction_id: str
) -> None:
    """Link one dialog question to a record that no other question holds."""
    taken = any(link is not None and link.id == record.id for link in links)
    if links[idx] is None and not taken and record.interaction_id != interaction_id:
        links[idx] = record


def _reserve_exact(
    ctx: Context,
    thread: str,
    interaction_id: str,
    links: list[QuestionRecord | None],
    stripped: list[tuple[str, str | None]],
    tagged: dict[str, list[QuestionRecord]],
) -> None:
    """Claim exact wording matches: within each tag, and among open questions if untagged.

    A tagged question never links to a record outside its tag.
    """
    for tag, records in tagged.items():
        positions = [idx for idx, (_prompt, other) in enumerate(stripped) if other == tag]
        matches = _exact_matches([stripped[idx][0] for idx in positions], records)
        for pos, record in matches.items():
            _claim(links, positions[pos], record, interaction_id)
    open_records = [c for c in ctx.store.open_questions() if c.chat == thread]
    matches = _exact_matches([prompt for prompt, _tag in stripped], open_records)
    for idx, record in matches.items():
        if stripped[idx][1] is None:
            _claim(links, idx, record, interaction_id)


def _link_dialog(ctx: Context, thread: str, interaction: Interaction) -> list[QuestionRecord | None]:
    """Return the stored record for each dialog question, or None for a new question.

    Options are never compared: a duplicate message is acceptable, but a link to a
    different question would submit the owner's answer to it.
    """
    stripped = [strip_tags(q.prompt)[:2] for q in interaction.questions]
    own = {r.question_key: r for r in ctx.store.find_questions_by_interaction(interaction.id)}
    links = [own.get(q.key) for q in interaction.questions]
    tags = [tag for _prompt, tag in stripped]
    tagged = {
        tag: ctx.store.find_questions_by_tag(tag, chat=thread)
        for tag in tags
        if tag
    }
    # Every exact match in the whole dialog is reserved before the fallback.
    _reserve_exact(ctx, thread, interaction.id, links, stripped, tagged)
    # A tag from a one-question report names that question even when it is reworded.
    for tag, records in tagged.items():
        if tags.count(tag) == 1 and len(records) == 1 and records[0].shape == "reported":
            _claim(links, tags.index(tag), records[0], interaction.id)
    return links


def _dialog_safety(
    ctx: Context,
    thread: str,
    interaction: Interaction,
    links: list[QuestionRecord | None],
) -> tuple[bool, list[str | None]]:
    used: set[str] = set()
    any_computer_only = False
    consumed_ids: list[str | None] = []
    for q, existing in zip(interaction.questions, links):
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


def _ingest_dialog(ctx: Context, thread: str, work: str, interaction: Interaction) -> None:
    links = _link_dialog(ctx, thread, interaction)
    dialog_computer_only, consumed_ids = _dialog_safety(ctx, thread, interaction, links)
    now = int(time.time())
    for q, existing, consumed_design in zip(interaction.questions, links, consumed_ids):
        clean_prompt, q_tag, _owner, _did = strip_tags(q.prompt)
        if q_tag and _is_tag_closed(ctx.store, thread, q_tag):
            continue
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


def _persist_reported_batch(
    ctx: Context,
    thread: str,
    work: str,
    tag: str | None,
    items: list[dict],
    force_owner: bool,
) -> None:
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
    records = (
        [
            c
            for c in ctx.store.find_questions_by_tag(tag, chat=thread)
            if c.shape != "reported" and not (c.data or {}).get("from_report")
        ]
        if tag
        else []
    )
    prompts = [strip_tags(item["prompt"])[0] for item, _consumed in evaluated]
    # Items a dialog already relayed. Anything less certain is sent, even if twice.
    relayed = _exact_matches(prompts, records)
    if len(prompts) == 1 and len(records) == 1:
        relayed = {0: records[0]}
    now = int(time.time())
    for idx, (item, consumed) in enumerate(evaluated):
        if idx in relayed:
            continue
        clean_prompt = prompts[idx]
        raw_options = list(item.get("options") or [])
        qid = f"rq-{secrets.token_hex(6)}"
        options = [[label, label] for label in raw_options]
        multi = bool(item.get("multiSelect"))
        actions = {} if any_comp else _new_option_actions(ctx, qid, options, multi)
        record = QuestionRecord(
            id=qid,
            chat=thread,
            interaction_id=None,
            question_key=f"r{idx}",
            report_tag=tag,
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
                "from_report": True,
                **actions,
            },
            created_at=now,
        )
        ctx.store.save_question(record)
        _queue_question(ctx, record, work)


def ingest_report(ctx: Context, report_id: str, data: dict) -> bool:
    """Ingest a reported question batch. Returns False to defer on unreadable bb state."""
    thread = (data.get("thread") or "").strip()
    tag = (data.get("question_tag") or "").lower() or None
    if tag and _is_tag_closed(ctx.store, thread, tag):
        return True
    if ctx.store.has_once(f"report:{report_id}"):
        return True
    work = data.get("work") or thread or "Untitled chat"
    try:
        modes = ctx.bb.provider_modes()
    except watchdog.CALL_ERRORS:
        return False
    reach = chats.reachable_state(ctx.bb, thread, modes)
    if reach is None:
        return False
    with ctx.store.transaction():
        if not ctx.store.once(f"report:{report_id}"):
            return True
        if reach is False:
            ctx.store.queue_once(
                f"full_access:{report_id}",
                [Row(messages.text("full_access", work=work), chat=thread, group=f"full:{report_id}")],
            )
            return True
        if data.get("blocked"):
            ctx.store.queue_once(
                f"blocked:{report_id}",
                [Row(messages.text("read_on_computer", work=work), chat=thread, group=report_id)],
            )
            return True
        _persist_reported_batch(
            ctx,
            thread,
            work,
            tag,
            data.get("questions") or [],
            bool(data.get("owner_only")),
        )
    return True


def _thread_work_name(records: list[dict], row: dict) -> str:
    tid = row.get("id") or ""
    issues = []
    for rec in records:
        if not rec.get("closed") and rec.get("thread") == tid:
            issues = [i for i in (rec.get("issues") or []) if isinstance(i, int)]
            break
    return chats.work_name(row.get("title") or "", issues, fallback=tid or "Untitled chat")


def _notice_chat(tid: str, row: dict, by_id: dict[str, dict]) -> str:
    """Return the root owner-facing chat id for a notice about ``tid``."""
    current_id = tid
    current_row = row
    seen: set[str] = {current_id}
    while True:
        parent = current_row.get("parentThreadId")
        if not isinstance(parent, str) or not parent or parent in seen:
            return current_id
        seen.add(parent)
        parent_row = by_id.get(parent)
        if parent_row is None:
            return parent
        current_id = parent
        current_row = parent_row


def _poll_one_thread(
    ctx: Context,
    row: dict,
    records: list[dict],
    modes: dict[str, list[str]] | None,
    seen_pending: set[tuple[str, str]],
    by_id: dict[str, dict] | None = None,
) -> None:
    tid = row.get("id")
    if not isinstance(tid, str):
        return
    if row.get("hasPendingInteraction") is False:
        return
    try:
        interactions = ctx.bb.pending_interactions(tid)
    except watchdog.CALL_ERRORS:
        return
    work = _thread_work_name(records, row)
    has_parent = bool(row.get("parentThreadId"))
    notice_chat = _notice_chat(tid, row, by_id or {})
    for interaction in interactions:
        seen_pending.add((tid, interaction.id))
        if interaction.shape == "other":
            ctx.store.queue_once(
                f"perm:{interaction.id}",
                [Row(messages.text("approve_on_computer", work=work), chat=notice_chat, group=f"perm:{interaction.id}")],
            )
            continue
        if has_parent or modes is None:
            continue
        reach = chats.reachable_state(ctx.bb, tid, modes)
        if reach is None:
            continue
        if reach is False:
            ctx.store.queue_once(
                f"full_access:{interaction.id}",
                [Row(messages.text("full_access", work=work), chat=tid, group=f"full:{interaction.id}")],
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
        modes = None
    threads = ctx.bb.project_threads(ctx.config.project)
    by_id = {row["id"]: row for row in threads if isinstance(row.get("id"), str)}
    seen_pending: set[tuple[str, str]] = set()
    for row in threads:
        _poll_one_thread(ctx, row, records, modes, seen_pending, by_id)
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
        _safe_edit_buttons(ctx, updated.message_id, build_buttons(updated))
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
        try:
            modes = ctx.bb.provider_modes()
        except watchdog.CALL_ERRORS:
            return SubmitResult("unreadable", q, work=work)
        reach = chats.reachable_state(ctx.bb, q.chat, modes)
        if reach is None:
            return SubmitResult("unreadable", q, work=work)
        if reach is False:
            return SubmitResult("unreachable", q, work=work)
        updated = _save_partial(ctx, q, answer_text)
        ctx.store.set_question_status(q.id, "answered")
        _clear_buttons(ctx, updated)
        return SubmitResult("reported", updated, answer=f"{SOURCE_MARK}\n{answer_text}", work=work)

    siblings = [s for s in ctx.store.find_questions_by_interaction(q.interaction_id) if s.status == "open"]
    if any(s.computer_only for s in siblings):
        return SubmitResult("computer_only", q, work=work)

    missing = [
        s for s in siblings
        if s.id != q.id and bool((s.data or {}).get("required", True)) and not (s.data or {}).get("answer")
    ]
    if missing:
        updated = _save_partial(ctx, q, answer_text)
        _clear_buttons(ctx, updated)
        return SubmitResult("partial", updated, answer=answer_text, work=work)

    try:
        modes = ctx.bb.provider_modes()
    except watchdog.CALL_ERRORS:
        return SubmitResult("unreadable", q, work=work)
    reach = chats.reachable_state(ctx.bb, q.chat, modes)
    if reach is None:
        return SubmitResult("unreadable", q, work=work)
    if reach is False:
        return SubmitResult("unreachable", q, work=work)

    updated = _save_partial(ctx, q, answer_text)
    siblings = [updated if s.id == updated.id else s for s in siblings]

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
