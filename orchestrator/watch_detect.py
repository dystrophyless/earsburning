"""Pure failure classification, pool availability and recovery timing rules."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import re

WAIT_LIMIT = timedelta(minutes=30)
WAIT_ERROR = timedelta(minutes=15)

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
