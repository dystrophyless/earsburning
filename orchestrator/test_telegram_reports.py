"""Tests for bridge report CLI and outbound delivery."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest

from orchestrator import watchdog
from orchestrator.bridge import adapters, outbound, report
from orchestrator.bridge.chats import Config, Context
from orchestrator.bridge.store import Store
from orchestrator.bridge.telegram import TelegramError


class FakeTg:
    def __init__(self):
        self.next_id = 500
        self.sent: list[tuple[int, str, object]] = []
        self.files: list[tuple[int, str, str]] = []
        self.fail_on: int | None = None
        self.calls = 0

    def send_text(self, chat_id: int, text: str, buttons=None) -> int:
        self.calls += 1
        if self.fail_on == self.calls:
            raise TelegramError("network down")
        mid = self.next_id
        self.next_id += 1
        self.sent.append((mid, text, buttons))
        return mid

    def send_file(self, chat_id: int, path: Path, caption: str) -> int:
        self.calls += 1
        if self.fail_on == self.calls:
            raise TelegramError("upload failed")
        mid = self.next_id
        self.next_id += 1
        self.files.append((mid, Path(path).name, caption))
        return mid

    def edit_text(self, chat_id: int, message_id: int, text: str, buttons=None) -> None:
        pass

    def edit_buttons(self, chat_id: int, message_id: int, buttons=None) -> None:
        pass


class FakeBb:
    def __init__(self):
        self.info: dict[str, dict] = {}
        self.fail_show: set[str] = set()

    def __call__(self, *args, **kwargs):
        if args[:2] == ("thread", "show"):
            tid = args[2]
            if tid in self.fail_show:
                raise RuntimeError("cannot read thread")
            return self.info[tid]
        if args[:2] == ("provider", "list"):
            return [{"id": "codex", "capabilities": {"permissionModes": ["accept-edits", "auto", "full"]}}]
        raise AssertionError(f"unexpected call: {args}")

    def add(self, tid: str, title: str = "Feature", *, parent: str | None = None) -> None:
        self.info[tid] = {
            "thread": {
                "id": tid,
                "title": title,
                "providerId": "codex",
                "parentThreadId": parent,
            },
            "executionOptions": {"permissionMode": "auto"},
        }


class ReportsAndOutboundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.checkout = root
        self.state_dir = root / ".runtime" / "bridge"
        self.watch = watchdog.Store(root / ".runtime" / "watchdog")
        self.config = Config(
            token="tok",
            owner_id=42,
            checkout=self.checkout,
            state_dir=self.state_dir,
            project="proj_1",
        )
        self.store = Store(self.state_dir / "telegram.db")
        self.tg = FakeTg()
        self.fake_bb = FakeBb()
        self.fake_bb.add("thr_main", "Search feature")
        self.fake_bb.add("thr_rep", "Search feature [eb-w-1-abcd]")
        self.fake_bb.add("thr_child", "Dev helper", parent="thr_main")
        self.bb = adapters.Bb(self.fake_bb)
        self.ctx = Context(
            self.config, self.store, self.bb, adapters.Gh(lambda *a: []), self.tg, self.watch
        )

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _run_report(self, argv: list[str], *, thread: str = "thr_main", stdin: bytes | None = None):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = report.main(
                argv,
                state_dir=self.state_dir,
                watch_dir=self.watch.root,
                thread=thread,
                bb=self.bb,
                stdin_bytes=stdin,
            )
        return code, buf.getvalue().strip()

    def _save_watch(self, record: dict) -> None:
        self.watch.save_record(watchdog._new_record(**record))

    def test_report_caller_checks_exit_3(self):
        # Child thread
        code, _ = self._run_report(["result", "--work", "X", "--outcome", "finished"], thread="thr_child")
        self.assertEqual(code, 3)
        # Missing thread
        code, _ = self._run_report(["result", "--work", "X", "--outcome", "finished"], thread="")
        self.assertEqual(code, 3)
        # Unreadable thread
        self.fake_bb.fail_show.add("thr_main")
        code, _ = self._run_report(["result", "--work", "X", "--outcome", "finished"])
        self.assertEqual(code, 3)
        self.fake_bb.fail_show.clear()
        # Replaced thread
        self._save_watch({
            "work": "w-1",
            "project": "proj_1",
            "thread": "thr_rep",
            "superseded": [{"thread": "thr_main", "at": "2026-12-28T00:00:00Z"}],
        })
        code, _ = self._run_report(["result", "--work", "X", "--outcome", "finished"], thread="thr_main")
        self.assertEqual(code, 3)
        # Replacement still starting
        self._save_watch({
            "work": "w-2",
            "project": "proj_1",
            "thread": "thr_main",
            "pending": {"token": "t", "from": "thr_main", "at": "2026-12-28T00:00:00Z"},
        })
        code, _ = self._run_report(["result", "--work", "X", "--outcome", "finished"], thread="thr_main")
        self.assertEqual(code, 3)

    def test_report_bad_arguments_exit_1(self):
        for argv, stdin in (
            (["summary"], b"hi"),
            (["summary", "--work", "X"], b"   "),
            (["result", "--work", "X", "--outcome", "unknown"], None),
            (["question", "--work", "X"], b"not json"),
            (["question", "--work", "X"], b'{"questions":[]}'),
            (["question", "--work", "X"], b'{"questions":[{"prompt":"Hi","options":[1]}]}'),
            (["closed", "bad-id"], None),
            (["design", "--work", "X", "--issue", "0"], None),
        ):
            code, _ = self._run_report(argv, stdin=stdin)
            self.assertEqual(code, 1, f"expected 1 for {argv}")

    def test_summary_result_once_keys_across_replacement_and_message(self):
        self._save_watch({
            "work": "w-abc",
            "project": "proj_1",
            "thread": "thr_main",
            "issues": [12],
        })
        self.assertEqual(
            self._run_report(["summary", "--work", "Search"], stdin=b"Understood: search page.")[0], 0
        )
        # Same chat sends summary again -> skipped.
        self.assertEqual(
            self._run_report(["summary", "--work", "Search"], stdin=b"Understood again.")[0], 0
        )
        # Result finished once, not-live is distinct.
        self.assertEqual(
            self._run_report(["result", "--work", "Search", "--outcome", "finished"])[0], 0
        )
        self.assertEqual(
            self._run_report(["result", "--work", "Search", "--outcome", "not-live"])[0], 0
        )
        # Message without --work and with --work.
        self.assertEqual(
            self._run_report(["message"], stdin=b"Here is the answer.")[0], 0
        )
        self.assertEqual(
            self._run_report(["message", "--work", "Search"], stdin=b"Extra note.")[0], 0
        )
        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)

        # Simulate replacement chat with same watch work id sending duplicate summary & result.
        self._save_watch({
            "work": "w-abc",
            "project": "proj_1",
            "thread": "thr_rep",
            "superseded": [{"thread": "thr_main", "at": "2026-12-28T00:00:00Z"}],
            "issues": [12],
        })
        self.assertEqual(
            self._run_report(["summary", "--work", "Search"], thread="thr_rep", stdin=b"Dup summary")[0], 0
        )
        self.assertEqual(
            self._run_report(["result", "--work", "Search", "--outcome", "finished"], thread="thr_rep")[0], 0
        )
        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)

        texts = [text for _mid, text, _b in self.tg.sent]
        self.assertEqual(len(texts), 5)
        self.assertIn("Understood: search page.", texts[0])
        self.assertIn("finished", texts[1])
        self.assertIn("failed to reach the live site", texts[2])
        self.assertEqual(texts[3], "Here is the answer.")
        self.assertIn("Extra note.", texts[4])
        # Every sent message maps back to its chat.
        self.assertEqual(self.store.message_target(self.tg.sent[0][0]).chat, "thr_main")

    def test_closed_report_drops_waiting_question_and_owner_only(self):
        code, tag = self._run_report(
            ["question", "--work", "Search"],
            stdin=b'{"questions":[{"prompt":"Color?","options":["Red","Blue"]}]}',
        )
        self.assertEqual(code, 0)
        self.assertRegex(tag, r"^q-[0-9a-f]{6}$")
        self.assertEqual(self._run_report(["closed", tag])[0], 0)

        # Also queue an owner-only question that stays open.
        code2, tag2 = self._run_report(
            ["question", "--work", "Search", "--owner-only"],
            stdin=b'{"questions":[{"prompt":"Which tier?","options":["Basic","Pro"]}]}',
        )
        self.assertEqual(code2, 0)
        self.assertRegex(tag2, r"^q-[0-9a-f]{6}$")

        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertIn("only on the computer", self.tg.sent[0][1])
        self.assertIsNone(self.tg.sent[0][2])
        self.assertIsNotNone(self.store.message_target(self.tg.sent[0][0]).question_id)

    def test_design_screenshots_and_secret_name_and_missing_screens(self):
        screens_dir = (
            self.checkout / ".worktrees" / "issue-55" / "docs" / "specs"
            / "features" / "issue-55" / "design" / "screens"
        )
        screens_dir.mkdir(parents=True)
        (screens_dir / "01-home.png").write_bytes(b"pngdata1")
        (screens_dir / "sk-1234567890abcdef.png").write_bytes(b"pngdata2")

        code, design_id = self._run_report(["design", "--work", "Home", "--issue", "55"])
        self.assertEqual(code, 0)
        self.assertRegex(design_id, r"^d-[0-9a-f]{6}$")

        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.files), 2)
        self.assertEqual(self.tg.files[0][1], "01-home.png")
        self.assertEqual(self.tg.files[1][1], "screenshot.png")
        self.assertNotIn("sk-", self.tg.files[1][2])
        self.assertIsNotNone(self.store.delivered(f"design:{design_id}", chat="thr_main"))
        self.assertEqual(self.store.message_target(self.tg.files[0][0]).chat, "thr_main")

        # Missing screens sends read_on_computer and never marks delivered.
        code2, design_id2 = self._run_report(["design", "--work", "Home", "--issue", "99"])
        self.assertEqual(code2, 0)
        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)
        self.assertIn("Read it on the computer", self.tg.sent[-1][1])
        self.assertIsNone(self.store.delivered(f"design:{design_id2}", chat="thr_main"))

    def test_private_report_blocked_before_writing_and_sending(self):
        code, _ = self._run_report(
            ["message", "--work", "Search"], stdin=b"Key is C:\\Users\\bob\\.env"
        )
        self.assertEqual(code, 0)
        pending = report.pending(self.state_dir)
        self.assertTrue(pending[0][1]["blocked"])
        self.assertEqual(pending[0][1]["text"], "")

        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertNotIn("C:\\Users", self.tg.sent[0][1])
        self.assertIn("Read it on the computer", self.tg.sent[0][1])

    def test_stopped_watchdog_record_notifies_once_and_failed_drain_no_resend(self):
        self._save_watch({
            "work": "w-stop",
            "project": "proj_1",
            "thread": "thr_main",
            "issues": [77],
            "handovers": ["2026-12-28T01:00:00Z"],
            "stopped": True,
        })
        outbound.check_stopped(self.ctx)
        outbound.check_stopped(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertIn("Work stopped; recovery gave up", self.tg.sent[0][1])
        self.assertIn("#77", self.tg.sent[0][1])

        # Failed send marks uncertain, queues one notice and does not resend.
        self.store.queue("Important report", chat="thr_main", group="g-fail")
        self.tg.fail_on = self.tg.calls + 1
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 2)
        self.assertIn("may not have been delivered", self.tg.sent[1][1])
        self.assertNotIn("Important report", self.tg.sent[1][1])


if __name__ == "__main__":
    unittest.main()
