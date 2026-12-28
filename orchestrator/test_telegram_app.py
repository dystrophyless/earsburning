"""Tests for bridge startup checks, exit codes, parent heartbeat, lock and loop."""

from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from orchestrator import __main__ as cli
from orchestrator import watchdog
from orchestrator.bridge import app, messages, report, router, store as store_module
from orchestrator.bridge.adapters import Bb
from orchestrator.bridge.store import Store
from orchestrator.bridge.telegram import TelegramError

TOKEN = "123456:secret-app-token-value"
OWNER = 42


class FakeBbCall:
    def __init__(self, checkout: Path):
        self.checkout = checkout
        self.fail_project = False

    def __call__(self, *args, **options):
        if args[:2] == ("project", "list"):
            if self.fail_project:
                raise RuntimeError("bb down")
            return [{"id": "p", "sources": [{"path": str(self.checkout)}]}]
        if args[:2] == ("thread", "list"):
            return []
        if args[:2] == ("provider", "list"):
            return [{"id": "codex", "capabilities": {"permissionModes": ["auto"]}}]
        raise RuntimeError(f"unexpected {args}")


class FakeTg:
    def __init__(self):
        self.script: list = []
        self.offsets: list = []
        self.sent: list[str] = []
        self.me_error: Exception | None = None
        self.next_mid = 1

    def me(self):
        if self.me_error is not None:
            raise self.me_error
        return {"id": 999}

    def updates(self, offset, timeout):
        self.offsets.append(offset)
        if not self.script:
            raise KeyboardInterrupt
        return self.script.pop(0)()

    def send_text(self, chat_id, text, buttons=None):
        self.sent.append(text)
        mid = self.next_mid
        self.next_mid += 1
        return mid


class _ControlledStream:
    """Line stream fed from tests; empty string signals EOF."""

    def __init__(self):
        self._items: list[bytes] = []
        self._cond = threading.Condition()

    def push(self, data: bytes) -> None:
        with self._cond:
            self._items.append(data)
            self._cond.notify()

    def readline(self) -> bytes:
        with self._cond:
            while not self._items:
                self._cond.wait()
            return self._items.pop(0)


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / ".runtime" / "bridge"
        self.fake_bb = FakeBbCall(self.root)
        self.tg = FakeTg()
        self.env = {"EB_TELEGRAM_BOT_TOKEN": TOKEN, "EB_TELEGRAM_OWNER_ID": str(OWNER)}
        for target, name, value in (
            (app, "Telegram", lambda token: self.tg),
            (app, "Bb", lambda: Bb(self.fake_bb)),
            (watchdog, "main_checkout", lambda cwd=None: self.root),
            (time, "sleep", lambda seconds: None),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_bridge(self, *steps, argv=("run",)):
        self.tg.script = list(steps)
        output = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(output):
                code = app.main(list(argv))
        return code, output.getvalue()

    def message(self, text: str, update_id: int) -> dict:
        return {
            "update_id": update_id,
            "message": {
                "message_id": update_id,
                "date": int(time.time()),
                "from": {"id": OWNER},
                "chat": {"id": OWNER, "type": "private"},
                "text": text,
            },
        }

    def test_config_errors_exit_2_and_runtime_errors_exit_1(self):
        # Missing token -> 2
        del self.env["EB_TELEGRAM_BOT_TOKEN"]
        self.assertEqual(self.run_bridge(), (2, "bridge: check failed: telegram_token\n"))

        # Rejected token (401 definite, no retry_after) -> 2
        self.env["EB_TELEGRAM_BOT_TOKEN"] = TOKEN
        self.tg.me_error = TelegramError("rejected", definite=True)
        self.assertEqual(self.run_bridge(), (2, "bridge: check failed: telegram_token\n"))

        # Unreachable Telegram (not definite) -> 1
        self.tg.me_error = TelegramError("network down", definite=False)
        self.assertEqual(self.run_bridge(), (1, "bridge: check failed: telegram_unreachable\n"))

        # Rate limited (429 with retry_after) -> 1
        self.tg.me_error = TelegramError("rate limited", definite=True, retry_after=10)
        self.assertEqual(self.run_bridge(), (1, "bridge: check failed: telegram_unreachable\n"))
        self.tg.me_error = None

        # Bad owner id -> 2
        for bad in ("", "0", "-5", "abc"):
            with self.subTest(bad=bad):
                self.env["EB_TELEGRAM_OWNER_ID"] = bad
                self.assertEqual(self.run_bridge(), (2, "bridge: check failed: allowed_account\n"))
        self.env["EB_TELEGRAM_OWNER_ID"] = str(OWNER)

        # bb connection failure -> 1
        self.fake_bb.fail_project = True
        self.assertEqual(self.run_bridge(), (1, "bridge: check failed: bb_connection\n"))
        self.fake_bb.fail_project = False

        # single_instance lock busy -> 1
        with mock.patch.object(watchdog, "_exclusive", side_effect=watchdog.LockBusyError):
            self.assertEqual(self.run_bridge(), (1, "bridge: check failed: single_instance\n"))

    def test_old_limit_flags_removed_and_report_delegates(self):
        for flag in ("--requests-per-day", "--role-threads"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                app.main(["run", flag, "5"])
        with mock.patch.object(report, "main", return_value=3) as mocked:
            self.assertEqual(cli.main(["bridge", "report", "result", "--work", "x"]), 3)
        mocked.assert_called_once_with(["result", "--work", "x"])

    def test_parent_eof_exits_zero(self):
        stream = _ControlledStream()
        exited = threading.Event()
        codes: list[int] = []

        def fake_exit(code: int):
            codes.append(code)
            exited.set()

        stop = app._watch_parent(stream, timeout=10.0, exit_fn=fake_exit, check_interval=0.05)
        try:
            stream.push(b"\n")
            self.assertFalse(exited.wait(0.08))
            stream.push(b"")
            self.assertTrue(exited.wait(1.0))
            self.assertEqual(codes, [0])
        finally:
            stop.set()

    def test_parent_silence_exits_zero(self):
        stream = _ControlledStream()
        exited = threading.Event()
        codes: list[int] = []

        def fake_exit(code: int):
            codes.append(code)
            exited.set()

        stop = app._watch_parent(stream, timeout=0.15, exit_fn=fake_exit, check_interval=0.03)
        try:
            self.assertTrue(exited.wait(1.0))
            self.assertEqual(codes, [0])
        finally:
            stop.set()

    def test_token_never_printed_and_thread_env_cleared(self):
        self.env.update(BB_THREAD_ID="thr_parent", BB_THREAD_TOKEN="secret-thr")
        seen_env: list[str] = []

        def poll_step():
            seen_env.extend(k for k in ("BB_THREAD_ID", "BB_THREAD_TOKEN") if k in os.environ)
            raise RuntimeError(f"https://api.telegram.org/bot{TOKEN}/getUpdates")

        with mock.patch.object(router, "handle", side_effect=ValueError(f"boom {TOKEN}")):
            code, output = self.run_bridge(
                poll_step,
                lambda: [self.message("hello", 1)],
            )
        self.assertEqual(code, 0)
        self.assertEqual(seen_env, [])
        self.assertNotIn(TOKEN, output)
        self.assertIn("bridge: poll failed", output)
        self.assertIn("bridge: update failed", output)

    def test_uses_telegram_db_and_restart_does_not_replay(self):
        update = self.message("hi", 10)
        with mock.patch.object(router, "handle", side_effect=KeyboardInterrupt):
            self.assertEqual(self.run_bridge(lambda: [update])[0], 0)
        self.assertTrue((self.state / store_module.DB_NAME).exists())
        self.assertFalse((self.state / "bridge.db").exists())

        self.tg.offsets.clear()
        with mock.patch.object(router, "handle", return_value="chat_started") as mocked:
            self.assertEqual(self.run_bridge(lambda: [update])[0], 0)
        self.assertEqual(self.tg.offsets[0], 11)
        self.assertIn(messages.text("interrupted"), self.tg.sent)
        mocked.assert_not_called()

    def test_outage_keeps_outbox_queued_until_polling_recovers(self):
        def queue_then_fail():
            db = Store(self.state / store_module.DB_NAME)
            db.queue("first")
            db.queue("second")
            db.close()
            raise TelegramError("offline")

        seen_during: list[str] = []

        def recovered():
            seen_during.extend(self.tg.sent)
            return []

        code, output = self.run_bridge(queue_then_fail, recovered)
        self.assertEqual(code, 0)
        self.assertIn("bridge: poll failed", output)
        self.assertEqual(seen_during, [])
        self.assertEqual(self.tg.sent, ["first", "second"])


if __name__ == "__main__":
    unittest.main()
