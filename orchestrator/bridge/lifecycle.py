"""Configuration, context and the verified ending of a phone request."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
import time

from .. import watchdog
from . import messages
from .adapters import Bb, Gh
from .store import Request, Row, Store
from .telegram import Telegram

STUCK_SECONDS = 300
# Reasons for which the role threads finished their work and are not cancelled.
FINISHED = ("merged", "closed")
# The reply that commits together with the terminal state.
_ENDING_REPLIES = {"cancelled": "cancelled", "start_failed": "start_unconfirmed"}


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    owner_id: int
    requests_per_day: int
    role_threads: int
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


def _issues(ctx: Context, request: Request) -> list[int]:
    if request.issue is not None:
        return [request.issue]
    record = watchdog.phone_record(ctx.watch, request.work) if request.work else None
    return record["issues"] if record else []


def has_pr(ctx: Context, request: Request) -> bool | None:
    """Whether the request has a PR, or None when that cannot be told."""
    if request.pr is not None:
        return True
    try:
        return any(ctx.gh.find_pr(issue) is not None for issue in _issues(ctx, request))
    except watchdog.CALL_ERRORS:
        return None


def ending(
    request: Request, reason: str, *, stop: bool, ended_at: int | None = None
) -> Request:
    """An ending copy of the request. The caller saves it."""
    now = int(time.time())
    return replace(
        request,
        status="ending",
        end_reason=reason,
        stop=stop,
        ended_at=now if ended_at is None else ended_at,
        ending_since=now,
    )


def finish(
    ctx: Context, request: Request, reason: str, *, stop: bool, ended_at: int | None = None
) -> bool:
    """Persist the ending, then try to complete it. True once ended."""
    if request.status != "ending":
        request = ending(request, reason, stop=stop, ended_at=ended_at)
        ctx.store.save_request(request)
    return drive(ctx, request)


def drive(ctx: Context, request: Request, now: float | None = None) -> bool:
    """Run and verify the ending steps. Never raises; True once ended."""
    try:
        current = ctx.store.active_request()
        if current is None or current.id != request.id:
            return True
        if current.status != "ending":
            return False
        if _complete(ctx, current):
            return True
    except Exception:  # any failure leaves the request ending, to be driven again
        current = request
    _report_stuck(ctx, current, time.time() if now is None else now)
    return False


def _report_stuck(ctx: Context, request: Request, now: float) -> None:
    if not request.ending_since or now - request.ending_since < STUCK_SECONDS:
        return
    try:
        ctx.store.queue_once(f"cancel_stuck:{request.id}", [Row(messages.text("cancel_stuck"))])
    except Exception:  # the next call tries again
        return


def _guard_end(ctx: Context, request: Request, *, released: bool) -> None:
    ctx.bb.guard("end", {
        "token": request.token,
        "cancelled": request.end_reason not in FINISHED,
        "released": released,
    })


def _records(ctx: Context, request: Request, titled: str | None) -> list[dict]:
    """The phone records of this request, also when its work id was never saved."""
    seeds = {request.thread, titled} - {"", None}
    return [
        record for record in ctx.watch.load_records()
        if record.get("phone")
        and (record["work"] == request.work or record["thread"] in seeds)
    ]


def _close_records(ctx: Context, records: list[dict]) -> bool:
    for record in records:
        watchdog.close_phone(ctx.watch, record["work"])
    return all(
        (watchdog.phone_record(ctx.watch, record["work"]) or {"closed": True})["closed"]
        for record in records
    )


def _chats(record: dict) -> list[str]:
    old = [entry["thread"] for entry in record["superseded"]]
    pending = record["pending"] or {}
    return [record["thread"], pending.get("from"), *old]


def _threads(
    ctx: Context, request: Request, records: list[dict], titled: str | None
) -> list[str]:
    """Every thread that belongs to the request."""
    status = ctx.bb.guard("status", {"token": request.token})
    found = [request.thread, titled, *status.get("threads", [])]
    found += [row["thread"] for row in status.get("rejected", [])]
    for record in records:
        found += _chats(record)
    roots = list(dict.fromkeys(thread for thread in found if thread))
    for root in list(roots):
        roots += ctx.bb.tree(root)
    return list(dict.fromkeys(roots))


def _is_stopped(ctx: Context, thread: str) -> bool:
    state = ctx.bb.state(thread)
    if state.archived:
        return True
    return state.status not in watchdog.BUSY and not state.retry_queued and not state.queued


def _complete(ctx: Context, request: Request) -> bool:
    """One pass over the ending steps. False or an error means not verified."""
    # The guard goes first, so that child notifications cannot wake the chat.
    _guard_end(ctx, request, released=False)
    titled = ctx.bb.find_by_title(ctx.config.project, request.token)
    records = _records(ctx, request, titled)
    if not _close_records(ctx, records):
        return False
    if request.stop:
        # Read again: a replacement may have been adopted before the record closed.
        threads = _threads(ctx, request, _records(ctx, request, titled), titled)
        ctx.bb.stop_threads(threads)
        if not all([_is_stopped(ctx, thread) for thread in threads]):
            return False
    if request.end_reason not in FINISHED:
        _guard_end(ctx, request, released=True)
    key = _ENDING_REPLIES.get(request.end_reason)
    rows = [Row(messages.text(key))] if key else []
    ctx.store.end_request(request.id, request.end_reason, rows)
    return True


def stop_work(ctx: Context, request: Request, reason: str, *, announce: bool = True) -> bool:
    """Stop for a reason; end the request only without a PR. False: PR state unknown."""
    if announce:
        ctx.store.queue_once(
            f"stopped:{request.id}:{reason}",
            [Row(messages.text("stopped", reason=reason))],
        )
    found = has_pr(ctx, request)
    if found is None:
        return False
    if not found:
        finish(ctx, request, reason, stop=True)
    return True
