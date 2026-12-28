"""Start the Telegram bridge, run its loop and delegate the session report command.

Printed lines are fixed text: no message content, token or exception detail.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
import os
from pathlib import Path
import re
import sys
import threading
import time

from .. import watchdog
from . import messages, outbound, questions, report, router, store as store_module
from .adapters import Bb, Gh
from .chats import Config, Context
from .store import Store
from .telegram import Telegram, TelegramError

POLL_SECONDS = 20
PAUSE_SECONDS = 5
HEARTBEAT_TIMEOUT = 45.0
HEARTBEAT_CHECK_INTERVAL = 1.0
RUNTIME_FAILED = 1
CONFIG_FAILED = 2


class _CheckFailed(Exception):
    """A startup check failed; ``code`` is 2 for config errors and 1 otherwise."""

    def __init__(self, name: str, code: int = RUNTIME_FAILED):
        super().__init__(name)
        self.code = code


def _say(line: str) -> None:
    print(f"bridge: {line}", flush=True)


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m orchestrator bridge", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Poll Telegram and relay between chats and the owner")
    run.add_argument("--supervised", action="store_true", help="Exit on stdin EOF or silence")
    commands.add_parser("report", help="Send text or pictures from a chat to the owner")
    return parser.parse_args(argv)


# --- startup checks ----------------------------------------------------------


def _positive(value: str, check: str, *, code: int = CONFIG_FAILED) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise _CheckFailed(check, code)
    return int(value)


def _telegram(token: str) -> Telegram:
    if not token:
        raise _CheckFailed("telegram_token", CONFIG_FAILED)
    tg = Telegram(token)
    try:
        tg.me()
    except TelegramError as error:
        if error.definite and error.retry_after is None:
            raise _CheckFailed("telegram_token", CONFIG_FAILED) from None
        raise _CheckFailed("telegram_unreachable", RUNTIME_FAILED) from None
    except OSError:
        raise _CheckFailed("telegram_unreachable", RUNTIME_FAILED) from None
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
    raise _CheckFailed("bb_connection", RUNTIME_FAILED)


def _check(env: Mapping[str, str]) -> tuple[Config, Telegram, Bb]:
    """Run startup checks and return ``(config, telegram, bb)``."""
    token = env.get("EB_TELEGRAM_BOT_TOKEN", "").strip()
    tg = _telegram(token)
    owner = _positive(env.get("EB_TELEGRAM_OWNER_ID", "").strip(), "allowed_account")
    checkout = watchdog.main_checkout()
    bb = Bb()
    project = _project(bb, checkout)
    state_dir = checkout / ".runtime" / "bridge"
    config = Config(token, owner, checkout, state_dir, project)
    return config, tg, bb


# --- parent watchdog ---------------------------------------------------------


def _watch_parent(
    stream,
    *,
    timeout: float = HEARTBEAT_TIMEOUT,
    exit_fn: Callable[[int], object] = os._exit,
    clock: Callable[[], float] = time.monotonic,
    check_interval: float = HEARTBEAT_CHECK_INTERVAL,
) -> threading.Event:
    """Exit on stdin EOF or after ``timeout`` seconds without a line."""
    last = [clock()]
    done = threading.Event()
    stopped = threading.Event()

    def reader() -> None:
        try:
            while not stopped.is_set():
                line = stream.readline()
                if not line:
                    if not stopped.is_set():
                        done.set()
                        exit_fn(0)
                    return
                last[0] = clock()
        except (OSError, ValueError):
            if not stopped.is_set():
                done.set()
                exit_fn(0)

    def timer() -> None:
        while not stopped.wait(check_interval):
            if done.is_set():
                return
            if clock() - last[0] >= timeout:
                done.set()
                exit_fn(0)
                return

    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=timer, daemon=True).start()
    return stopped


# --- loop --------------------------------------------------------------------


def _step(name: str, action: Callable[[], object]) -> bool:
    """Run one part of startup or of the loop. A failure never ends the bridge."""
    try:
        action()
    except Exception:  # the exception text may hold message content or the token
        _say(f"{name} failed")
        return False
    return True


def _recover(ctx: Context) -> None:
    """Mark interrupted sends and claims uncertain; never replay them."""
    if ctx.store.recover():
        ctx.store.queue(messages.text("interrupted"))


def _handle(ctx: Context, update: dict) -> bool:
    """Handle one update at most once. False if handling it failed."""
    update_id = update["update_id"]
    if not ctx.store.claim_update(update_id):
        return True
    outcome: list[str] = []
    done = _step("update", lambda: outcome.append(router.handle(ctx, update)))
    if not done:
        _step("update notice", lambda: ctx.store.queue(messages.text("uncertain")))
    ctx.store.finish_update(update_id, outcome[0] if done else "failed")
    return done


def _poll(ctx: Context) -> None:
    updates = ctx.tg.updates(ctx.store.next_offset(), POLL_SECONDS)
    if not all([_handle(ctx, update) for update in updates]):
        time.sleep(PAUSE_SECONDS)


def _loop(ctx: Context) -> None:
    # Updates run first so queued answers are handled before new reports/questions go out.
    steps = (
        ("questions", lambda: questions.poll_dialogs(ctx)),
        ("reports", lambda: outbound.deliver_reports(ctx)),
        ("stopped", lambda: outbound.check_stopped(ctx)),
        ("queued", lambda: router.check_queued_replacements(ctx)),
    )
    while True:
        polled = _step("poll", lambda: _poll(ctx))
        results = [polled, *(_step(name, action) for name, action in steps)]
        if polled:
            results.append(_step("send", lambda: outbound.drain(ctx)))
        if not all(results):
            time.sleep(PAUSE_SECONDS)


def _serve(config: Config, tg: Telegram, bb: Bb) -> None:
    store = Store(config.state_dir / store_module.DB_NAME)
    try:
        watch = watchdog.Store(watchdog.default_state_dir(config.checkout))
        ctx = Context(config, store, bb, Gh(), tg, watch)
        _step("recovery", lambda: _recover(ctx))
        _say("running")
        _loop(ctx)
    finally:
        store.close()


def _run(args: argparse.Namespace) -> int:
    for name in ("BB_THREAD_ID", "BB_THREAD_TOKEN"):
        os.environ.pop(name, None)
    try:
        config, tg, bb = _check(os.environ)
    except _CheckFailed as failed:
        _say(f"check failed: {failed}")
        return failed.code
    config.state_dir.mkdir(parents=True, exist_ok=True)
    try:
        with watchdog._exclusive(config.state_dir / "bridge.lock", wait=0):
            stop_watch = _watch_parent(sys.stdin.buffer) if args.supervised else None
            try:
                _serve(config, tg, bb)
            finally:
                if stop_watch is not None:
                    stop_watch.set()
    except watchdog.LockBusyError:
        _say("check failed: single_instance")
        return RUNTIME_FAILED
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
