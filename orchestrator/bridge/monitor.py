"""Watch the active request between messages: limits, permission waits, checks and stalls.

Issue, PR, merge and stop discovery belong to ``reconcile``. Every message is a
fixed template, and the monitor never resolves a pending interaction.
"""

from __future__ import annotations

from .. import watchdog
from . import lifecycle, messages, report
from .adapters import REPOSITORY_URL, ThreadState
from .reconcile import Facts, reconcile
from .store import Request, Row

SETTLE_SECONDS = 60
STALL_SECONDS = 30 * 60
NOTICE = "[phone bridge notice]"


def _running(state: ThreadState) -> bool:
    if state.archived:
        return False
    return state.status in watchdog.BUSY or state.retry_queued or bool(state.queued)


class Monitor:
    """One ``tick`` per loop pass. Timers live in memory and restart with the bridge."""

    def __init__(self, ctx: lifecycle.Context):
        self.ctx = ctx
        self._checks: tuple | None = None  # (request, head SHA, result), first seen
        self._quiet: tuple | None = None  # (request, idle since)
        self._archived: set[str] = set()

    def tick(self, now: float) -> None:
        facts = reconcile(self.ctx, now)
        request = self._active()
        if request is None or not facts.ready:
            return
        halted, threads = self._guard(request)
        request = self._active()
        if request is None:  # the guard step ended the request
            return
        waiting = self._interactions(threads)
        self._report_checks(request, facts, halted, now)
        self._report_stall(request, facts, threads, halted or waiting, now)

    def _active(self) -> Request | None:
        """The request to watch, or None when there is none or it is ending."""
        request = self.ctx.store.active_request()
        return request if request and request.status == "active" else None

    def _once(self, key: str, name: str, **fields) -> None:
        self.ctx.store.queue_once(key, [Row(messages.text(name, **fields))])

    # --- guard -------------------------------------------------------------

    def _tree(self, request: Request, extra: list[str]) -> list[str]:
        """The session, its descendants and the other threads of the request."""
        found = [request.thread, *self.ctx.bb.tree(request.thread), *extra]
        return list(dict.fromkeys(found))

    def _guard(self, request: Request) -> tuple[bool, list[str]]:
        """Enforce the guard. Returns (work is halted, threads of the request)."""
        if not self.ctx.bb.plugin_running():
            return True, self._guard_down(request)
        status = self.ctx.bb.guard("status", {"token": request.token})
        self._archive(request, status.get("rejected", []))
        threads = self._tree(request, status.get("threads", []))
        halted = bool(status.get("limitHit"))
        if halted:
            self._once(f"thread_limit:{request.id}", "thread_limit")
            lifecycle.stop_work(self.ctx, request, "limit_reached", announce=False)
        return halted, threads

    def _archive(self, request: Request, rejected: list[dict]) -> None:
        for row in rejected:
            thread = row["thread"]
            # The session chat stays: a message typed there may have been refused.
            if thread == request.thread or thread in self._archived:
                continue
            try:
                self.ctx.bb.archive(thread)
            except watchdog.CALL_ERRORS:
                continue  # tried again on the next tick
            self._archived.add(thread)

    def _guard_down(self, request: Request) -> list[str]:
        """Without the guard nothing is limited, so every running thread is stopped."""
        self._once(f"guard_down:{request.id}", "guard_down")
        record = watchdog.phone_record(self.ctx.watch, request.work) or {}
        old = [entry["thread"] for entry in record.get("superseded", [])]
        for thread in list(old):
            old += self.ctx.bb.tree(thread)
        threads = self._tree(request, old)
        # Idle threads are left alone, so that they do not look stopped by hand.
        self.ctx.bb.stop_threads([t for t in threads if self._is_running(t)])
        lifecycle.stop_work(self.ctx, request, "other", announce=False)
        return threads

    def _is_running(self, thread: str) -> bool:
        try:
            return _running(self.ctx.bb.state(thread))
        except watchdog.CALL_ERRORS:
            return True  # cannot tell, so stop it

    # --- permission waits --------------------------------------------------

    def _pending(self, thread: str) -> list[tuple[str, str]]:
        try:
            return self.ctx.bb.pending(thread)
        except watchdog.CALL_ERRORS:
            return []  # one unreadable thread must not hide the others

    def _interactions(self, threads: list[str]) -> bool:
        """Announce each pending interaction once. True if any is waiting."""
        waiting = False
        for thread in threads:
            for interaction, kind in self._pending(thread):
                waiting = True
                name = "answer_on_computer" if kind == "user_question" else "approve_on_computer"
                self._once(f"interaction:{interaction}", name)
        return waiting

    # --- checks ------------------------------------------------------------

    def _report_checks(
        self, request: Request, facts: Facts, halted: bool, now: float
    ) -> None:
        pr = facts.pr
        if pr is None or pr.state != "open" or pr.checks == "pending":
            self._checks = None
            return
        seen = (request.id, pr.head_sha, pr.checks)
        if self._checks is None or self._checks[0] != seen:
            self._checks = (seen, now)
        if now - self._checks[1] < SETTLE_SECONDS:
            return
        url = f"{REPOSITORY_URL}/pull/{pr.number}"
        key = f"{request.id}:{pr.head_sha}"
        self._once(f"checks:{key}", f"checks_{pr.checks}", url=url)
        if pr.checks == "failed" and self._may_notify(facts, halted):
            self._notify_failure(request, key, url)

    def _may_notify(self, facts: Facts, halted: bool) -> bool:
        return facts.reachable and facts.stop_reason is None and not halted

    def _notify_failure(self, request: Request, key: str, url: str) -> None:
        """Tell an idle session once. A busy one is told on a later tick."""
        state = self.ctx.bb.state(request.thread)
        if state.archived or state.status != "idle" or _running(state):
            return
        if not self.ctx.store.once(f"checks_notice:{key}"):
            return  # claimed before sending, so it is never sent twice
        try:
            self.ctx.bb.tell(
                request.thread,
                f"{NOTICE} A required check failed on {url}. Fix it on the same branch "
                "and PR within the existing round limits, without bypassing any check, "
                "then report the result.",
            )
        except watchdog.CALL_ERRORS:
            self._once(f"uncertain:checks:{key}", "uncertain")

    # --- stall -------------------------------------------------------------

    def _report_stall(
        self, request: Request, facts: Facts, threads: list[str], blocked: bool, now: float
    ) -> None:
        if blocked or not self._is_quiet(request, facts, threads):
            self._quiet = None
            return
        if self._quiet is None or self._quiet[0] != request.id:
            self._quiet = (request.id, now)
        if now - self._quiet[1] >= STALL_SECONDS:
            self._once(f"stalled:{request.id}", "stalled")

    def _is_quiet(self, request: Request, facts: Facts, threads: list[str]) -> bool:
        """Nothing runs, nothing is awaited and there is nothing to show for it."""
        if request.pr is not None or facts.pr is not None or facts.stop_reason:
            return False
        if request.awaiting != "none" or report.pending(self.ctx.config.state_dir):
            return False
        return not any(self._is_running(thread) for thread in threads)
