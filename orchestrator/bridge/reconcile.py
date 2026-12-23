"""Bring the request up to date with the watchdog, bb and GitHub before acting on it.

This is the only place that discovers the Issue, the PR, a merge or close, a
replaced session and a stopped session. Every fact is read from its source, never
from agent text.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import watchdog
from . import lifecycle, messages
from .adapters import REPOSITORY_URL, Pr
from .store import Request, Row


@dataclass(frozen=True)
class Facts:
    ready: bool  # False: a message must not be routed yet
    reachable: bool  # the session can still receive messages
    stop_reason: str | None = None
    pr: Pr | None = None


def reconcile(ctx: lifecycle.Context, now: float) -> Facts:
    """Update the active request. A failed read gives ``ready=False``."""
    request = ctx.store.active_request()
    if request is None:
        return Facts(True, False)
    if request.status == "starting":
        return Facts(False, False)
    if request.status == "ending":
        lifecycle.drive(ctx, request, now)
        return Facts(True, False)
    try:
        return _update(ctx, request)
    except watchdog.CALL_ERRORS:
        return Facts(False, False)


def _update(ctx: lifecycle.Context, request: Request) -> Facts:
    record = watchdog.phone_record(ctx.watch, request.work)
    if record and record["issues"] and request.issue is None:
        _adopt_issue(ctx, request, record["issues"][-1])
    pr = None if request.issue is None else ctx.gh.find_pr(request.issue)
    if pr is not None:
        _note_pr(ctx, request, pr)
        if pr.state != "open":  # before any stop check
            return _finish_pr(ctx, request, pr)
    if record is None or record["closed"]:
        return _stop(ctx, request, "session_stopped", False, pr)
    if record["stopped"]:
        return _stop(ctx, request, "recovery_stopped", False, pr)
    if record["pending"]:
        return Facts(False, False, pr=pr)
    if record["thread"] != request.thread:
        _follow(ctx, request, record["thread"])
    return _session(ctx, request, pr)


def _bind(ctx: lifecycle.Context, request: Request) -> None:
    try:
        ctx.bb.guard("bind", {
            "token": request.token,
            "work": request.work,
            "thread": request.thread,
            "issue": request.issue,
            "worktree": request.worktree,
        })
    except watchdog.CALL_ERRORS:
        # A stopped plugin must not hide the request from the monitor, which
        # stops all work when the plugin is not running.
        if ctx.bb.plugin_running():
            raise


def _announce(ctx: lifecycle.Context, key: str, name: str, url: str) -> None:
    ctx.store.queue_once(key, [Row(messages.text(name, url=url))])


def _adopt_issue(ctx: lifecycle.Context, request: Request, issue: int) -> None:
    request.issue = issue
    request.worktree = str(ctx.config.checkout / ".worktrees" / f"issue-{issue}")
    _announce(
        ctx, f"issue_created:{request.id}", "issue_created", f"{REPOSITORY_URL}/issues/{issue}"
    )
    # Saved only after the guard knows the Issue, so that a failure is tried again.
    _bind(ctx, request)
    ctx.store.save_request(request)


def _follow(ctx: lifecycle.Context, request: Request, thread: str) -> None:
    """Follow a replaced session. What is awaited from the owner stays."""
    request.thread = thread
    _bind(ctx, request)
    ctx.store.save_request(request)


def _pr_url(number: int) -> str:
    return f"{REPOSITORY_URL}/pull/{number}"


def _note_pr(ctx: lifecycle.Context, request: Request, pr: Pr) -> None:
    _announce(ctx, f"pr_opened:{request.id}:{pr.number}", "pr_opened", _pr_url(pr.number))
    if request.pr != pr.number:
        request.pr = pr.number
        ctx.store.save_request(request)


def _finish_pr(ctx: lifecycle.Context, request: Request, pr: Pr) -> Facts:
    """End the request whose PR was merged or closed."""
    _announce(ctx, f"{pr.state}:{request.id}", pr.state, _pr_url(pr.number))
    lifecycle.finish(ctx, request, pr.state, stop=False, ended_at=pr.ended_at or None)
    return Facts(True, False, pr=pr)


def _stop(
    ctx: lifecycle.Context, request: Request, reason: str, reachable: bool, pr: Pr | None
) -> Facts:
    known = lifecycle.stop_work(ctx, request, reason)
    return Facts(known, reachable, reason, pr)


def _session(ctx: lifecycle.Context, request: Request, pr: Pr | None) -> Facts:
    state = ctx.bb.state(request.thread)
    if state.archived:  # also a deleted thread
        return _stop(ctx, request, "session_stopped", False, pr)
    if state.manually_stopped:
        return _stop(ctx, request, "session_stopped", True, pr)
    # An error status is left to the watchdog.
    return Facts(True, True, pr=pr)
