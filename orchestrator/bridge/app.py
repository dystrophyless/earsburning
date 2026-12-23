"""Start the phone bridge, run its loop and delegate the session report command.

Printed lines are fixed text: no message content, token or exception detail.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
import os
from pathlib import Path
import re
import time

from .. import watchdog
from . import lifecycle, messages, outbound, report, router
from .adapters import Bb, Gh
from .monitor import Monitor
from .reconcile import reconcile
from .store import Store
from .telegram import Telegram

REQUESTS_PER_DAY = 3
ROLE_THREADS = 25
POLL_SECONDS = 20
PAUSE_SECONDS = 5
CHECK_FAILED = 2


class _CheckFailed(Exception):
    """A startup check failed; the only argument is its name."""


def _say(line: str) -> None:
    print(f"bridge: {line}", flush=True)


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m orchestrator bridge", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Poll Telegram and drive phone requests")
    run.add_argument("--requests-per-day")
    run.add_argument("--role-threads")
    commands.add_parser("report", help="Send text from the phone session to the owner")
    return parser.parse_args(argv)


# --- startup checks ----------------------------------------------------------


def _positive(value: str, check: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise _CheckFailed(check)
    return int(value)


def _limit(flag: str | None, env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name, str(default)) if flag is None else flag
    return _positive(value, "limits")


def _telegram(token: str) -> Telegram:
    if not token:
        raise _CheckFailed("telegram_token")
    tg = Telegram(token)
    try:
        tg.me()
    except watchdog.CALL_ERRORS:
        raise _CheckFailed("telegram_token") from None
    return tg


def _same_path(left: str | Path, right: str | Path) -> bool:
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def _project(bb: Bb, checkout: Path) -> str:
    """The bb project whose source is the checkout."""
    try:
        for project in bb.call("project", "list"):
            if any(_same_path(source["path"], checkout) for source in project["sources"]):
                return project["id"]
    except (*watchdog.CALL_ERRORS, KeyError, TypeError):
        pass
    raise _CheckFailed("bb_connection")


def _check(args: argparse.Namespace, env: Mapping[str, str]):
    """Run the startup checks in order and return (config, telegram, bb, gh)."""
    requests = _limit(args.requests_per_day, env, "EB_BRIDGE_REQUESTS_PER_DAY", REQUESTS_PER_DAY)
    threads = _limit(args.role_threads, env, "EB_BRIDGE_ROLE_THREADS", ROLE_THREADS)
    token = env.get("EB_TELEGRAM_BOT_TOKEN", "").strip()
    tg = _telegram(token)
    owner = _positive(env.get("EB_TELEGRAM_OWNER_ID", "").strip(), "allowed_account")
    checkout = watchdog.main_checkout()
    bb = Bb()
    project = _project(bb, checkout)
    gh = Gh()
    if not gh.authenticated():
        raise _CheckFailed("github")
    state_dir = checkout / ".runtime" / "bridge"
    config = lifecycle.Config(token, owner, requests, threads, checkout, state_dir, project)
    return config, tg, bb, gh


def _warn_without_guard(bb: Bb) -> None:
    try:
        running = bb.plugin_running()
    except watchdog.CALL_ERRORS:
        running = False
    if not running:
        _say("warning: the guard plugin is not running, so no request will be accepted")


# --- loop --------------------------------------------------------------------


def _step(name: str, action: Callable[[], object]) -> bool:
    """Run one part of startup or of the loop. A failure never ends the bridge."""
    try:
        action()
    except Exception:  # the exception text may hold message content or the token
        _say(f"{name} failed")
        return False
    return True


def _recover(ctx: lifecycle.Context) -> None:
    """Report interrupted work. It is never replayed."""
    if ctx.store.recover():
        ctx.store.queue(messages.text("interrupted"))


def _resume(ctx: lifecycle.Context) -> None:
    """Bring the state up to date before the first poll."""
    _step("recovery", lambda: _recover(ctx))
    _step("start recovery", lambda: router.recover_start(ctx))
    _step("reconcile", lambda: reconcile(ctx, time.time()))


def _handle(ctx: lifecycle.Context, update: dict, started_at: float) -> bool:
    """Handle one update at most once. False if handling it failed."""
    update_id = update["update_id"]
    # A failed claim leaves the loop, so that no later update moves the offset past it.
    if not ctx.store.claim_update(update_id):
        return True
    outcome = []
    done = _step(
        "update", lambda: outcome.append(router.handle(ctx, update, started_at=started_at))
    )
    if not done:
        _step("update notice", lambda: ctx.store.queue(messages.text("uncertain")))
    ctx.store.finish_update(update_id, outcome[0] if done else "failed")
    return done


def _poll(ctx: lifecycle.Context, started_at: float) -> None:
    updates = ctx.tg.updates(ctx.store.next_offset(), POLL_SECONDS)
    if not all([_handle(ctx, update, started_at) for update in updates]):
        time.sleep(PAUSE_SECONDS)


def _loop(ctx: lifecycle.Context, started_at: float) -> None:
    monitor = Monitor(ctx)
    # Updates come first, so that a queued old reply cannot approve a new report.
    steps = (
        ("monitor", lambda: monitor.tick(time.time())),
        ("reports", lambda: outbound.deliver_reports(ctx)),
    )
    while True:
        polled = _step("poll", lambda: _poll(ctx, started_at))
        results = [polled, *(_step(name, action) for name, action in steps)]
        # Telegram is unreachable after a failed poll, and a failed send is never repeated.
        if polled:
            results.append(_step("send", lambda: outbound.drain(ctx)))
        if not all(results):
            time.sleep(PAUSE_SECONDS)


def _serve(config: lifecycle.Config, tg: Telegram, bb: Bb, gh: Gh) -> None:
    started_at = int(time.time())
    store = Store(config.state_dir / "bridge.db")
    try:
        watch = watchdog.Store(watchdog.default_state_dir(config.checkout))
        ctx = lifecycle.Context(config, store, bb, gh, tg, watch)
        _warn_without_guard(bb)
        _resume(ctx)
        _say("running")
        _loop(ctx, started_at)
    finally:
        store.close()


def _run(args: argparse.Namespace) -> int:
    # Spawns made by the bridge must not look like they come from a chat.
    for name in ("BB_THREAD_ID", "BB_THREAD_TOKEN"):
        os.environ.pop(name, None)
    try:
        config, tg, bb, gh = _check(args, os.environ)
    except _CheckFailed as failed:
        _say(f"check failed: {failed}")
        return CHECK_FAILED
    config.state_dir.mkdir(parents=True, exist_ok=True)
    try:
        with watchdog._exclusive(config.state_dir / "bridge.lock"):
            _serve(config, tg, bb, gh)
    except watchdog.LockBusyError:
        _say("check failed: single_instance")
        return CHECK_FAILED
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["report"]:
        return report.main(argv[1:])
    args = _parse(argv)
    try:
        return _run(args)
    except KeyboardInterrupt:
        _say("stopped")
        return 0
