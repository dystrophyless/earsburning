"""Pure failure classification, pool availability and recovery timing rules."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import re

WAIT_LIMIT = timedelta(minutes=30)
WAIT_ERROR = timedelta(minutes=15)

# Helper watch limits; a rule fires at exactly its limit.
HANG = timedelta(minutes=30)
STALL = timedelta(minutes=30)
UNHANDLED = timedelta(minutes=10)
FAILED = timedelta(minutes=15)

_WARNING_PREFIX = "⚠ "
_WARNING_PHRASES = ("quota reached", "usage limit reached")
_RESET_RE = re.compile(
    r"\bresets\s+in\s+"
    r"(?:(?P<h>\d+)h(?:\s*(?=\d))?)?"
    r"(?:(?P<m>\d+)m(?:\s*(?=\d))?)?"
    r"(?:(?P<s>\d+)s)?\b",
    re.IGNORECASE,
)
_POOL_PROVIDERS = {"claude": "claude-code"}

_FEATURE_RE = re.compile(r"(?:#[0-9]+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)")
_STATUS_RE = re.compile(r"STATUS [a-z0-9]+(?:-[a-z0-9]+)* issue=(?:[0-9]+|none) state=(\S+)")
_WAITING_RE = re.compile(r"waiting:(?:#[0-9]+|[a-z0-9]+(?:-[a-z0-9]+)*)")
_NEEDS_STATES = ("needs-owner", "waiting:order", "done", "cancelled", "cannot-continue")
_OWNER_END = ("Items:", "Coordination:", "Next:")
_TOKEN_RE = re.compile(r"wd-[0-9a-f]{12}")
_HEARD_LIMIT = 20


@dataclass(frozen=True)
class Failure:
    kind: str  # "limit" | "error"
    provider: str  # "claude-code" | "codex" | "acp-antigravity"
    key: str  # failed turn request id, else "seq:<n>"
    since: datetime
    reset_hint: datetime | None = None


@dataclass(frozen=True)
class Decision:
    action: str  # "wait" | "resume" | "switch"
    until: datetime | None = None


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_ms(value: object) -> datetime | None:
    if not _is_number(value):
        return None
    try:
        return datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _parse_timestamp(value: object) -> datetime | None:
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    return _parse_ms(value)


def _ordered_events(events: list[dict]) -> list[dict]:
    valid = [event for event in events if isinstance(event, dict)]
    if valid and all(_is_int(event.get("seq")) for event in valid):
        return sorted(valid, key=lambda event: event["seq"])
    return valid


def _event_data(event: dict) -> dict:
    data = event.get("data")
    return data if isinstance(data, dict) else {}


def _is_manual_stop(event: dict) -> bool:
    return (
        event.get("type") == "system/thread/interrupted"
        and _event_data(event).get("reason") == "manual-stop"
    )


def _parse_duration(text: str) -> timedelta | None:
    best: timedelta | None = None
    for match in _RESET_RE.finditer(text):
        h_raw, m_raw, s_raw = match.group("h"), match.group("m"), match.group("s")
        if h_raw is None and m_raw is None and s_raw is None:
            continue
        candidate = timedelta(
            hours=int(h_raw) if h_raw is not None else 0,
            minutes=int(m_raw) if m_raw is not None else 0,
            seconds=int(s_raw) if s_raw is not None else 0,
        )
        if best is None or candidate > best:
            best = candidate
    return best


def quota_warning(text: str) -> tuple[bool, timedelta | None]:
    """Return (is_warning_only, reset_duration) for a completed agent reply."""
    if not isinstance(text, str):
        return (False, None)
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return (False, None)
    for line in lines:
        if not line.startswith(_WARNING_PREFIX):
            return (False, None)
        lowered = line.lower()
        if not any(phrase in lowered for phrase in _WARNING_PHRASES):
            return (False, None)
    return (True, _parse_duration("\n".join(lines)))


def _classify_error(thread: dict, events: list[dict]) -> Failure | None:
    latest_error_idx = -1
    latest_error: dict | None = None
    latest_stop_idx = -1
    latest_turn_start_idx = -1

    for idx, event in enumerate(events):
        etype = event.get("type")
        if etype in ("provider/error", "system/error"):
            latest_error_idx = idx
            latest_error = event
        elif _is_manual_stop(event):
            latest_stop_idx = idx
        elif etype == "turn/started":
            latest_turn_start_idx = idx

    if latest_error is not None and latest_stop_idx > latest_error_idx:
        return None
    if latest_error is None and latest_stop_idx > latest_turn_start_idx:
        return None

    kind = "error"
    if latest_error is not None and latest_error.get("type") == "provider/error":
        error_info = _event_data(latest_error).get("errorInfo")
        if isinstance(error_info, dict) and error_info.get("category") == "rate-limit":
            kind = "limit"

    failed_turn = thread.get("failedTurn")
    req_id = failed_turn.get("turnRequestId") if isinstance(failed_turn, dict) else None
    if isinstance(req_id, str) and req_id:
        key = req_id
    elif latest_error is not None and _is_int(latest_error.get("seq")):
        key = f"seq:{latest_error['seq']}"
    else:
        key = "seq:0"

    since = _parse_ms(latest_error.get("createdAt")) if latest_error is not None else None
    if since is None:
        since = _parse_ms(thread.get("updatedAt"))
    if since is None:
        since = datetime.fromtimestamp(0, tz=timezone.utc)

    provider = thread.get("providerId")
    return Failure(
        kind=kind,
        provider=provider if isinstance(provider, str) else "",
        key=key,
        since=since,
        reset_hint=None,
    )


def _classify_gemini_idle(thread: dict, events: list[dict]) -> Failure | None:
    last_tc_idx = -1
    for idx, event in enumerate(events):
        if event.get("type") == "turn/completed":
            last_tc_idx = idx
    if last_tc_idx < 0 or any(_is_manual_stop(event) for event in events[last_tc_idx + 1 :]):
        return None

    last_tc = events[last_tc_idx]
    tc_data = _event_data(last_tc)
    if tc_data.get("status") != "completed":
        return None

    turn_start_idx = 0
    for idx in range(last_tc_idx - 1, -1, -1):
        if events[idx].get("type") in ("turn/started", "turn/completed"):
            turn_start_idx = idx + 1
            break

    tc_turn_id = tc_data.get("turnId")
    has_tc_turn_id = isinstance(tc_turn_id, str) and bool(tc_turn_id)

    last_agent_text: str | None = None
    for idx in range(last_tc_idx - 1, turn_start_idx - 1, -1):
        event = events[idx]
        if event.get("type") != "item/completed":
            continue
        data = _event_data(event)
        item_turn_id = data.get("turnId")
        if (
            has_tc_turn_id
            and isinstance(item_turn_id, str)
            and item_turn_id
            and item_turn_id != tc_turn_id
        ):
            continue
        item = data.get("item")
        if isinstance(item, dict) and item.get("type") == "agentMessage":
            text = item.get("text")
            last_agent_text = text if isinstance(text, str) else None
            break

    if last_agent_text is None:
        return None
    is_warn, duration = quota_warning(last_agent_text)
    if not is_warn:
        return None

    since = _parse_ms(last_tc.get("createdAt"))
    if since is None:
        since = _parse_ms(thread.get("updatedAt"))
    if since is None:
        since = datetime.fromtimestamp(0, tz=timezone.utc)

    tc_seq = last_tc.get("seq")
    key = f"seq:{tc_seq}" if _is_int(tc_seq) else "seq:0"
    reset_hint = since + duration if duration is not None else None
    return Failure(
        kind="limit",
        provider="acp-antigravity",
        key=key,
        since=since,
        reset_hint=reset_hint,
    )


def classify(thread: dict, events: list[dict]) -> Failure | None:
    """Classify a thread and its event log into a Failure, or None if healthy."""
    if not isinstance(thread, dict):
        return None
    ordered = _ordered_events(events if isinstance(events, list) else [])
    status = thread.get("status")
    provider = thread.get("providerId")
    if status == "error":
        return _classify_error(thread, ordered)
    if status == "idle" and provider == "acp-antigravity":
        return _classify_gemini_idle(thread, ordered)
    return None


def _account_usable_at(account: dict, now: datetime) -> datetime | None:
    if account.get("error") is not None:
        return None

    ready = now
    held_raw = account.get("heldUntil")
    if held_raw is not None:
        held_dt = _parse_timestamp(held_raw)
        if held_dt is None:
            return None
        if held_dt > ready:
            ready = held_dt

    windows = account.get("limitWindows")
    if not isinstance(windows, list):
        return None

    for window in windows:
        if not isinstance(window, dict):
            return None
        util = window.get("utilization")
        status = window.get("status")
        if status is not None and not isinstance(status, str):
            return None
        if util is not None and not _is_number(util):
            return None
        is_rejected = status == "rejected"
        if util is None and not is_rejected:
            return None

        reset_raw = window.get("resetAt")
        reset_dt: datetime | None = None
        if reset_raw is not None:
            reset_dt = _parse_ms(reset_raw)
            if reset_dt is None:
                return None

        exhausted = (util is not None and float(util) >= 1.0) or is_rejected
        if not exhausted:
            continue
        if reset_dt is None:
            return None
        if reset_dt <= now:
            continue
        if reset_dt > ready:
            ready = reset_dt

    return ready


def usable_at(pool: dict, provider: str, now: datetime) -> datetime | None:
    """Return earliest known usable UTC time for provider across enabled accounts."""
    if not isinstance(pool, dict):
        return None
    accounts = pool.get("accounts")
    if not isinstance(accounts, list):
        return None
    now_utc = now.astimezone(timezone.utc)
    target = _POOL_PROVIDERS.get(provider, provider)

    known: list[datetime] = []
    for account in accounts:
        if not isinstance(account, dict):
            continue
        raw_provider = account.get("provider")
        if not isinstance(raw_provider, str):
            continue
        if _POOL_PROVIDERS.get(raw_provider, raw_provider) != target:
            continue
        enabled = account.get("enabled")
        if enabled is False:
            continue
        if enabled is not True:
            continue
        account_time = _account_usable_at(account, now_utc)
        if account_time is not None:
            known.append(account_time)

    if not known:
        return None
    return min(known)


def decide(
    failure: Failure,
    available: dict[str, datetime | None],
    resumed_at: datetime | None,
    now: datetime,
) -> Decision:
    """Decide whether to wait, resume once, or switch away from the failed provider."""
    now_utc = now.astimezone(timezone.utc)
    if failure.kind == "error":
        deadline = failure.since.astimezone(timezone.utc) + WAIT_ERROR
        if now_utc < deadline:
            return Decision("wait", deadline)
        return Decision("switch", None)

    if resumed_at is not None:
        deadline = resumed_at.astimezone(timezone.utc) + WAIT_ERROR
        if now_utc < deadline:
            return Decision("wait", deadline)
        return Decision("switch", None)

    if failure.provider == "acp-antigravity" and failure.reset_hint is None:
        return Decision("switch", None)

    own = available.get(failure.provider) if isinstance(available, dict) else None
    if own is None:
        return Decision("switch", None)
    own_utc = own.astimezone(timezone.utc)
    if own_utc - now_utc >= WAIT_LIMIT:
        return Decision("switch", None)
    if own_utc > now_utc:
        return Decision("wait", own_utc)
    return Decision("resume", None)


@dataclass(frozen=True)
class Report:
    kind: str  # "needs" | "working" | "other"
    working: bool
    items: tuple[str, ...]


def feature_slug(title: object) -> str | None:
    """Return the slug of a feature orchestrator title, or None."""
    match = _FEATURE_RE.fullmatch(title) if isinstance(title, str) else None
    return match.group(1) if match else None


def parse_status(text: object) -> Report | None:
    """Parse the status block of a feature orchestrator reply."""
    if not isinstance(text, str):
        return None
    lines = [line.rstrip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        match = _STATUS_RE.fullmatch(line)
        if match:
            break
    else:
        return None
    state = match.group(1)
    if state not in _NEEDS_STATES and state != "working" and not _WAITING_RE.fullmatch(state):
        return None

    owner: list[str] | None = None
    in_owner = False
    items: tuple[str, ...] | None = None
    for line in lines[index + 1 :]:
        if line.startswith(_OWNER_END):
            in_owner = False
            if items is None and line.startswith("Items:"):
                items = tuple(dict.fromkeys(re.findall(r"[0-9]+", line)))
        elif owner is None and line.startswith("Owner:"):
            owner = [line[len("Owner:") :]]
            in_owner = True
        elif in_owner:
            owner.append(line)

    listed = "\n".join(owner or []).strip() not in ("", "none")
    working = state == "working"
    if state in _NEEDS_STATES or listed:
        kind = "needs"
    else:
        kind = "working" if working else "other"
    return Report(kind, working, items or ())


def queue_state(row: object) -> str:
    """Return "terminal" for a queued message bb will never send, else "live"."""
    if isinstance(row, dict):
        waiting = row.get("waitingOn")
        if row.get("state") == "failed_exhausted" or (
            isinstance(waiting, dict) and waiting.get("kind") == "superseded"
        ):
            return "terminal"
    return "live"


def tell_outcome(reply: object) -> str:
    """Classify a `thread tell` reply: "dispatched", "pending" or "uncertain"."""
    if isinstance(reply, dict):
        if reply.get("delivery") == "sent" and _is_int(reply.get("messageSequence")):
            return "dispatched"
        if reply.get("delivery") == "queued":
            return "pending"
    return "uncertain"


def _new_digest() -> dict:
    return {
        "cursor": -1,
        "turn_at": None,
        "turn_seq": -1,
        "done_at": None,
        "turn_start_seq": -1,
        "error_seq": -1,
        "stop_seq": -1,
        "active_at": None,
        "active_seq": -1,
        "report": None,
        "spans": {},
        "heard": {},
        "tokens": [],
        # The turn still open: its start time and its latest parsed reply.
        "start_at": None,
        "pending": None,
    }


def log_digest(previous: dict | None, events: list[dict]) -> dict:
    """Merge events after the previous cursor into a new digest without message text."""
    digest = _new_digest()
    digest.update(json.loads(json.dumps(previous or {})))
    cursor = digest["cursor"]
    fresh = sorted(
        (
            event
            for event in events
            if isinstance(event, dict) and _is_int(event.get("seq")) and event["seq"] > cursor
        ),
        key=lambda event: event["seq"],
    )
    for event in fresh:
        _merge_event(digest, event)
    return digest


def _merge_event(digest: dict, event: dict) -> None:
    seq = event["seq"]
    kind = event.get("type")
    data = _event_data(event)
    created = event.get("createdAt")
    at = int(created) if _is_number(created) else None
    digest["cursor"] = seq

    progress = True
    if kind == "client/turn/requested":
        target = data.get("target")
        progress = isinstance(target, dict) and target.get("kind") in ("new-turn", "thread-start")
        _merge_request(digest, data, at)
    elif kind == "turn/started":
        digest["turn_start_seq"] = seq
        digest["start_at"] = at
        digest["pending"] = None
    elif kind == "item/completed":
        item = data.get("item")
        if isinstance(item, dict) and item.get("type") == "agentMessage":
            report = parse_status(item.get("text"))
            digest["pending"] = {
                "report": None if report is None else {**asdict(report), "items": list(report.items)}
            }
    elif kind == "turn/completed":
        _complete_turn(digest, seq, at, data.get("status"))
    elif kind in ("provider/error", "system/error"):
        digest["error_seq"] = seq
    elif _is_manual_stop(event):
        digest["stop_seq"] = seq

    if progress and at is not None:
        digest["active_at"] = at
        digest["active_seq"] = seq


def _merge_request(digest: dict, data: dict, at: int | None) -> None:
    report = None
    parts = data.get("input")
    for part in parts if isinstance(parts, list) else []:
        text = part.get("text") if isinstance(part, dict) else None
        if isinstance(text, str):
            report = report or parse_status(text)
            for found in _TOKEN_RE.findall(text):
                if found not in digest["tokens"]:
                    digest["tokens"].append(found)
    sender = data.get("senderThreadId")
    if isinstance(sender, str) and sender and at is not None:
        # What the message's own status block reported: item numbers, never text.
        heard = [at, list(report.items), report.kind == "needs"] if report else [at, [], False]
        digest["heard"][sender] = [*digest["heard"].get(sender, []), heard][-_HEARD_LIMIT:]


def _complete_turn(digest: dict, seq: int, at: int | None, status: object) -> None:
    digest["turn_seq"] = seq
    if at is not None:
        digest["turn_at"] = at
        if status == "completed":
            digest["done_at"] = at
    pending, start = digest["pending"], digest["start_at"]
    digest["pending"] = digest["start_at"] = None
    if pending is None:
        return
    report = digest["report"] = pending["report"]
    if report is None:
        return
    if report["kind"] == "needs" and not report["items"]:
        report["items"] = [f"t{seq}"]
    if at is not None:
        for item in report["items"]:
            digest["spans"].setdefault(item, [at if start is None else start, at, item])


def manually_stopped(digest: dict) -> bool:
    """True when the owner stopped the thread and nothing has started or failed since."""
    return digest["stop_seq"] > max(digest["turn_start_seq"], digest["error_seq"])


def failed_episode_key(failure: Failure, digest: dict) -> str:
    """Separate retries that keep the same `Failure.key`."""
    return (
        f"{failure.key}|err:{digest['error_seq']}"
        f"|start:{digest['turn_start_seq']}|done:{digest['turn_seq']}"
    )


def token(work: str, subject: str, reason: str, key: str) -> str:
    """Return the identity of one wake-up."""
    value = json.dumps([work, subject, reason, key]).encode("utf-8")
    return f"wd-{hashlib.sha256(value).hexdigest()[:12]}"


def report_at(span: list, heard: list[list]) -> int:
    """Earliest message inside the turn span that reported the item, else the span's end.

    A message reports a numbered item only if its own status block lists it, and a
    `t<turn_seq>` item only if that block is a `needs` report.
    """
    start, end, item = span
    return min(
        (
            at
            for at, items, needs in heard
            if start <= at <= end and (needs if item.startswith("t") else item in items)
        ),
        default=end,
    )


def _reached(since_ms: int | None, limit: timedelta, now: datetime) -> bool:
    if since_ms is None:
        return False
    return now - datetime.fromtimestamp(since_ms / 1000.0, tz=timezone.utc) >= limit


def _report_field(report: Report | dict, name: str):
    """Read a Report or its JSON form from a digest."""
    return report[name] if isinstance(report, dict) else getattr(report, name)


def hung_key(row: dict, digest: dict, now: datetime) -> str | None:
    if row.get("status") not in ("active", "starting") or row.get("hasPendingInteraction"):
        return None
    if manually_stopped(digest) or not _reached(digest["active_at"], HANG, now):
        return None
    return f"seq:{digest['active_seq']}"


def failed_key(failure: Failure | None, digest: dict, usable: object, now: datetime) -> str | None:
    if failure is None or not usable or now - failure.since < FAILED:
        return None
    return failed_episode_key(failure, digest)


def unhandled_items(
    report: Report | dict | None,
    times: dict[str, int],
    done_at: int | None,
    now: datetime,
) -> list[str]:
    """Current items of a `needs` report that are old enough and not yet taken in."""
    if report is None or _report_field(report, "kind") != "needs":
        return []
    return [
        item
        for item in _report_field(report, "items")
        if _reached(times.get(item), UNHANDLED, now)
        and (done_at is None or times[item] >= done_at)
    ]


def stall_key(report: Report | dict | None, digest: dict, held: bool, now: datetime) -> str | None:
    if report is not None and not _report_field(report, "working"):
        return None
    if held or manually_stopped(digest):
        return None
    since = digest["turn_at"] if digest["turn_at"] is not None else digest["active_at"]
    if not _reached(since, STALL, now):
        return None
    if digest["turn_seq"] >= 0:
        return f"turn:{digest['turn_seq']}"
    return f"seq:{digest['active_seq']}"
