import contextlib
import io
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from orchestrator import __main__ as cli
from orchestrator import watchdog
from orchestrator.bridge import app, messages, report, router
from orchestrator.bridge.adapters import Bb, Gh
from orchestrator.bridge.store import Store
from orchestrator.bridge.telegram import TelegramError
from orchestrator.test_bridge_adapters import pr_row
from orchestrator.test_bridge_router import OWNER, SPEC, Threads

TOKEN = "123456:app-test-token"


class Project(Threads):
    checkout: Path

    def _project_list(self, *args):
        return [{"id": "p", "sources": [{"path": str(self.checkout)}]}]


class FakeTg:
    """Each poll runs the next script step; an empty script is Ctrl+C."""

    def __init__(self):
        self.script: list = []
        self.offsets: list = []
        self.sent: list[str] = []
        self.message_id = 0
        self.me_fails = False

    def next_id(self):
        self.message_id += 1
        return self.message_id

    def me(self):
        if self.me_fails:
            raise TelegramError("telegram request failed")
        return {}

    def updates(self, offset, timeout):
        self.offsets.append(offset)
        if not self.script:
            raise KeyboardInterrupt
        return self.script.pop(0)()

    def send_text(self, chat_id, text):
        self.sent.append(text)
        return self.next_id()


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / ".runtime" / "bridge"
        self.watch_dir = self.root / ".runtime" / "watchdog"
        self.fake = Project()
        self.fake.checkout = self.root
        self.tg = FakeTg()
        self.rows: list[dict] = []
        self.logged_in = True
        self.env = {"EB_TELEGRAM_BOT_TOKEN": TOKEN, "EB_TELEGRAM_OWNER_ID": str(OWNER)}
        for target, name, value in (
            (app, "Telegram", lambda token: self.tg),
            (app, "Bb", lambda: Bb(self.fake)),
            (app, "Gh", lambda: Gh(self.gh)),
            (watchdog, "main_checkout", lambda cwd=None: self.root),
            (time, "sleep", lambda seconds: None),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def gh(self, *args):
        if args[0] == "repo":
            return {"name": "earsburning"} if self.logged_in else {}
        return self.rows if args[1] == "list" else {"headRefOid": "abc"}

    def run_bridge(self, *steps, flags=()):
        self.tg.script = list(steps)
        output = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(output):
                code = app.main(["run", *flags])
        return code, output.getvalue()

    def message(self, text, *, sent_at=None):
        message_id = self.tg.next_id()
        return {"update_id": message_id, "message": {
            "message_id": message_id,
            "date": int(time.time()) if sent_at is None else sent_at,
            "from": {"id": OWNER},
            "chat": {"id": OWNER, "type": "private"},
            "text": text,
        }}

    def incoming(self, text, **values):
        return lambda: [self.message(text, **values)]

    def open(self):
        self.assertEqual(self.run_bridge(self.incoming(SPEC))[0], 0)
        self.fake.threads["chat1"]["status"] = "idle"

    def report_step(self, kind, text):
        """A poll during which the session reports."""
        def step():
            self.fake.threads["chat1"]["status"] = "idle"
            stdin = SimpleNamespace(buffer=io.BytesIO(text.encode()))
            with mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(io.StringIO()):
                code = report.main(
                    [kind], state_dir=self.state, watch_dir=self.watch_dir, thread="chat1"
                )
            self.assertEqual(code, 0)
            return []

        return step

    def request(self):
        store = Store(self.state / "bridge.db")
        try:
            return store.active_request()
        finally:
            store.close()

    def told(self):
        return [args[2] for args in self.fake.of("tell")]

    def assert_check(self, name, *, flags=()):
        code, output = self.run_bridge(flags=flags)
        self.assertEqual((code, output), (2, f"bridge: check failed: {name}\n"))
        self.assertEqual(self.tg.offsets, [])

    def test_invalid_limits_exit_before_polling(self):
        for value in ("0", "-1", "abc", "", "1.5", " 2"):
            for flag in ("--requests-per-day", "--role-threads"):
                with self.subTest(flag=flag, value=value):
                    self.assert_check("limits", flags=(f"{flag}={value}",))
            for name in ("EB_BRIDGE_REQUESTS_PER_DAY", "EB_BRIDGE_ROLE_THREADS"):
                with self.subTest(name=name, value=value):
                    self.env[name] = value
                    self.assert_check("limits")
                    del self.env[name]

    def test_each_failed_check_exits_before_polling(self):
        self.tg.me_fails = True
        self.assert_check("telegram_token")
        self.tg.me_fails = False
        del self.env["EB_TELEGRAM_BOT_TOKEN"]
        self.assert_check("telegram_token")
        self.env["EB_TELEGRAM_BOT_TOKEN"] = TOKEN
        for value in ("", "0", "-5", "me"):
            self.env["EB_TELEGRAM_OWNER_ID"] = value
            self.assert_check("allowed_account")
        self.env["EB_TELEGRAM_OWNER_ID"] = str(OWNER)
        self.fake.checkout = self.root / "elsewhere"
        self.assert_check("bb_connection")
        self.fake.checkout = self.root
        self.fake.fail = {"project list"}
        self.assert_check("bb_connection")
        self.fake.fail = set()
        self.logged_in = False
        self.assert_check("github")

    def test_a_second_bridge_is_refused(self):
        with mock.patch.object(watchdog, "_exclusive", side_effect=watchdog.LockBusyError):
            self.assert_check("single_instance")

    def test_limits_reach_the_config_and_thread_identity_is_removed(self):
        self.env.update(BB_THREAD_ID="chat0", BB_THREAD_TOKEN="x")
        seen = []

        def step():
            seen.extend(name for name in ("BB_THREAD_ID", "BB_THREAD_TOKEN") if name in os.environ)
            return [self.message(SPEC)]

        self.run_bridge(step, flags=("--role-threads", "7"))
        self.assertEqual(seen, [])
        self.assertEqual(self.fake.guard_calls[0][1]["limit"], 7)

    def test_a_missing_guard_plugin_is_warned_about(self):
        self.fake.fail = {"plugin list"}
        code, output = self.run_bridge()
        self.assertEqual(code, 0)
        self.assertIn("warning: the guard plugin is not running", output)

    def test_merge_while_off_keeps_queued_messages_from_the_session(self):
        self.open()
        record = watchdog.phone_record(watchdog.Store(self.watch_dir), self.request().work)
        record["issues"] = [7]
        watchdog.Store(self.watch_dir).save_record(record)
        merged = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.rows[:] = [pr_row(4, "issue-7/x", "MERGED", mergedAt=merged)]
        earlier = int(time.time()) - 600
        self.tg.sent.clear()
        self.run_bridge(lambda: [
            self.message("make it blue", sent_at=earlier),
            self.message("and bigger", sent_at=earlier),
        ])
        self.assertIsNone(self.request())
        self.assertEqual((self.told(), len(self.fake.of("spawn"))), ([], 1))
        self.assertEqual(self.tg.sent.count(messages.text("request_ended")), 2)

    def test_replacement_while_off_receives_the_queued_reply(self):
        self.open()
        self.run_bridge(self.report_step("questions", "Which colour?"))
        watch = watchdog.Store(self.watch_dir)
        record = watchdog.phone_record(watch, self.request().work)
        record["thread"] = "chat2"
        watch.save_record(record)
        self.fake.add("chat2", status="idle", queued=[])
        self.run_bridge(self.incoming("blue"))
        self.assertEqual(self.told(), ["chat2"])

    def test_approval_after_an_undeliverable_revision_approves_nothing(self):
        self.open()
        self.run_bridge(self.report_step("spec", "The first version"))
        self.assertIn("The first version", self.tg.sent)
        self.run_bridge(self.report_step("spec", "password=hunter2"))
        self.assertIn(messages.text("read_on_computer"), self.tg.sent)
        self.assertIsNone(self.request().artifact)
        self.run_bridge(self.incoming("approve"))
        self.assertNotIn("approval: yes", "".join(self.fake.prompts))
        self.assertEqual(self.told(), [])

    def test_updates_are_handled_once_in_order_and_before_reports(self):
        self.open()
        self.tg.sent.clear()

        def step():
            self.report_step("question", "Which one?")()
            first = self.message("first")
            return [first, self.message("/help"), first]

        self.run_bridge(step)
        self.assertEqual(
            self.tg.sent, [messages.text("in_progress"), messages.text("help"), "Which one?"]
        )

    def test_restart_does_not_replay(self):
        update = self.message(SPEC)
        with mock.patch.object(router, "handle", side_effect=KeyboardInterrupt):
            self.assertEqual(self.run_bridge(lambda: [update])[0], 0)
        self.tg.offsets.clear()
        self.run_bridge(lambda: [update])
        self.assertEqual(self.tg.offsets[0], update["update_id"] + 1)
        self.assertEqual(self.tg.sent, [messages.text("interrupted")])
        self.assertEqual(self.fake.of("spawn"), [])

    def test_failures_print_fixed_lines_and_the_loop_goes_on(self):
        def poll_fails():
            raise RuntimeError(f"https://api.telegram.org/bot{TOKEN}/getUpdates")

        with mock.patch.object(router, "handle", side_effect=ValueError(f"{SPEC} {TOKEN}")):
            code, output = self.run_bridge(poll_fails, self.incoming(SPEC), lambda: [])
        self.assertEqual(code, 0)
        self.assertEqual(
            output,
            "bridge: running\nbridge: poll failed\nbridge: update failed\nbridge: stopped\n",
        )
        self.assertEqual(self.tg.sent, [messages.text("uncertain")])

    def test_an_outage_keeps_the_queue_until_polling_recovers(self):
        queued = ["first", "second", "third"]
        during = []

        def fails():
            raise TelegramError("telegram request failed")

        def queue_then_fail():
            store = Store(self.state / "bridge.db")
            for text in queued:
                store.queue(text)
            store.close()
            fails()

        def recovered():
            during.extend(self.tg.sent)
            return []

        code, output = self.run_bridge(queue_then_fail, fails, fails, recovered)
        self.assertEqual(code, 0)
        self.assertEqual(output.count("bridge: poll failed"), 3)
        self.assertNotIn("send failed", output)
        self.assertEqual(during, [])
        self.assertEqual(self.tg.sent, queued)

    def test_cli_delegates_to_the_bridge_and_the_report_command(self):
        with mock.patch.object(report, "main", return_value=3) as recorded:
            self.assertEqual(cli.main(["bridge", "report", "stopped", "--reason", "other"]), 3)
        recorded.assert_called_once_with(["stopped", "--reason", "other"])


if __name__ == "__main__":
    unittest.main()
