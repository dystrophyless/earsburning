import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.bridge import lifecycle, messages, outbound, report
from orchestrator.bridge.store import Store
from orchestrator.bridge.telegram import TelegramError

SECRET = "ghp_abcdefgh12345678"


class FakeTelegram:
    def __init__(self):
        self.sent: list[tuple] = []
        self.failures: list[int] = []
        self.calls = 0

    def _record(self, entry):
        self.calls += 1
        if self.calls in self.failures:
            raise TelegramError("telegram request failed")
        self.sent.append(entry)
        return self.calls

    def send_text(self, chat_id, text):
        return self._record((chat_id, text))

    def send_file(self, chat_id, path, caption):
        return self._record((chat_id, caption, path.name, path.read_bytes()))


class FakeGh:
    def __init__(self):
        self.pr = None
        self.fail = False

    def find_pr(self, issue):
        if self.fail:
            raise RuntimeError("failed")
        return self.pr


class OutboundTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.state = self.root / "checkout" / ".runtime" / "bridge"
        config = lifecycle.Config(
            "token", 7, 3, 25, self.root / "checkout", self.state, "proj"
        )
        self.tg = FakeTelegram()
        self.gh = FakeGh()
        self.ctx = lifecycle.Context(
            config, self._open(), None, self.gh, self.tg,
            watchdog.Store(self.root / "watch"),
        )
        request = self.ctx.store.create_request("tok", "2026-01-01")
        request.status, request.work, request.thread = "active", "w1", "thr"
        request.issue = 5
        self.ctx.store.save_request(request)
        self.count = 0

    def _open(self):
        store = Store(self.state / "state.db")
        self.addCleanup(store.close)
        return store

    def report(self, kind, text="", **values):
        self.count += 1
        report_id = f"{1000 + self.count}-aa"
        data = {
            "id": report_id, "work": "w1", "thread": "thr", "kind": kind, "text": text,
            "reason": "", "worktree": None, "blocked": False, "at": 1, **values,
        }
        path = self.state / "reports" / f"{report_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), "utf-8")
        return report_id

    def screens(self, *names, base=None):
        base = base or self.root / "checkout" / ".worktrees" / "issue-5"
        folder = base / "docs" / "specs" / "features" / "issue-5" / "design" / "screens"
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            (folder / name).write_bytes(name.encode())
        return folder

    def run_once(self):
        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)

    def texts(self):
        return [entry[1] for entry in self.tg.sent]

    def request(self):
        return self.ctx.store.active_request()

    def pending(self):
        return report.pending(self.state)

    def test_crash_before_transaction_delivers_once_after_restart(self):
        self.report("question", "Which one?")
        with mock.patch.object(self.ctx.store, "consume_report", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                outbound.deliver_reports(self.ctx)
        self.ctx.store = self._open()
        self.run_once()
        self.run_once()
        self.assertEqual(self.texts(), ["Which one?"])
        self.assertEqual(self.pending(), [])

    def test_crash_before_file_removal_adds_nothing(self):
        self.report("question", "Which one?")
        with mock.patch.object(report, "remove", side_effect=OSError):
            with self.assertRaises(OSError):
                outbound.deliver_reports(self.ctx)
        self.ctx.store = self._open()
        self.run_once()
        self.assertEqual(self.texts(), ["Which one?"])
        self.assertEqual(self.pending(), [])

    def test_long_specification_arrives_in_order_and_ends_with_hint(self):
        text = "".join(f"line {number}\n" for number in range(1500)).strip()
        report_id = self.report("spec", text)
        self.run_once()
        self.assertGreater(len(self.tg.sent), 2)
        self.assertEqual("".join(self.texts()[:-1]), text)
        self.assertEqual(self.texts()[-1], messages.text("approval_hint"))
        self.assertEqual((self.request().artifact, self.request().awaiting), (report_id, "spec"))
        self.assertEqual(self.ctx.store.delivered(report_id), len(self.tg.sent))

    def test_partial_delivery_is_not_approvable_and_not_repeated(self):
        report_id = self.report("spec", "x" * 9000)
        self.tg.failures = [2]
        outbound.deliver_reports(self.ctx)
        for _ in range(3):
            outbound.drain(self.ctx)
        self.assertIsNone(self.ctx.store.delivered(report_id))
        self.assertEqual(self.tg.calls, 5)  # three parts, the hint and one notice
        self.assertEqual(self.texts().count(messages.text("uncertain")), 1)

    def test_failed_uncertain_notice_queues_nothing(self):
        self.ctx.store.queue("hello")
        self.tg.failures = [1, 2]
        for _ in range(4):
            outbound.drain(self.ctx)
        self.assertEqual((self.tg.calls, self.tg.sent), (2, []))

    def test_all_screenshots_are_sent_and_a_revision_replaces_the_target(self):
        folder = self.screens("b.jpg", "a.png", "notes.txt")
        first = self.report("design")
        self.run_once()
        self.assertEqual(
            [entry[2] for entry in self.tg.sent[:-1]], ["a.png", "b.jpg"]
        )
        self.assertEqual(self.texts()[0], "Design 1/2: a.png")
        self.assertEqual(self.texts()[-1], messages.text("approval_hint"))
        self.assertEqual(self.request().artifact, first)
        (folder / "c.png").write_bytes(b"c")
        second = self.report("design")
        self.run_once()
        self.assertEqual((self.request().artifact, self.request().awaiting), (second, "design"))
        self.assertIsNotNone(self.ctx.store.delivered(second))

    def test_secret_file_name_is_not_sent(self):
        self.screens(f"{SECRET}.png")
        self.report("design")
        self.run_once()
        self.assertEqual(self.tg.sent[0][1:3], ("Design 1/1: screenshot", "screenshot.png"))

    def assert_cleared(self, kind, text="", **values):
        self.screens("ok.png")
        self.report("design")
        self.run_once()
        self.assertIsNotNone(self.request().artifact)
        self.tg.sent.clear()
        self.report(kind, text, **values)
        self.run_once()
        self.assertEqual(self.texts(), [messages.text("read_on_computer")])
        self.assertEqual((self.request().artifact, self.request().awaiting), (None, "none"))
        self.assertEqual(self.pending(), [])

    def test_blocked_revision_clears_the_target(self):
        self.assert_cleared("spec", blocked=True)

    def test_secret_text_is_not_sent(self):
        self.assert_cleared("questions", f"use {SECRET}")

    def test_empty_text_clears_the_target(self):
        self.assert_cleared("question")

    def test_path_outside_worktrees_is_refused(self):
        outside = self.root / "elsewhere"
        self.screens("a.png", base=outside)
        self.assert_cleared("design", worktree=str(outside))

    def test_empty_screenshot_set_clears_the_target(self):
        (self.root / "checkout" / ".worktrees" / "other").mkdir(parents=True)
        self.assert_cleared("design", worktree=".worktrees/other")

    def test_incomplete_screenshot_set_clears_the_target(self):
        base = self.root / "checkout" / ".worktrees" / "other"
        (self.screens("a.png", base=base) / "b.png").mkdir()
        self.assert_cleared("design", worktree=str(base))

    def test_oversized_screenshot_clears_the_target(self):
        base = self.root / "checkout" / ".worktrees" / "other"
        self.screens("too-large.png", base=base)
        with mock.patch.object(outbound, "MAX_SCREEN_BYTES", 8):
            self.assert_cleared("design", worktree=str(base))

    def test_other_work_and_inactive_requests_send_nothing(self):
        self.report("question", "old", work="w0")
        self.run_once()
        request = self.request()
        request.status = "ending"
        self.ctx.store.save_request(request)
        self.report("question", "late")
        self.run_once()
        self.assertEqual((self.tg.sent, self.pending()), ([], []))

    def test_unrelated_sends_the_fixed_reply(self):
        self.report("unrelated")
        self.run_once()
        self.assertEqual(self.texts(), [messages.text("unrelated")])

    def test_stopped_with_unknown_pr_state_is_kept(self):
        self.gh.fail = True
        self.report("stopped", reason="qa_failed")
        self.report("question", "after")
        self.run_once()
        self.assertEqual((self.tg.sent, len(self.pending())), ([], 2))
        self.assertEqual(self.request().status, "active")

    def test_stopped_without_pr_ends_in_the_same_transaction(self):
        self.report("stopped", reason="qa_failed")
        with mock.patch.object(lifecycle, "drive") as drive:
            self.run_once()
        drive.assert_called_once()
        self.assertEqual(self.texts(), [messages.text("stopped", reason="qa_failed")])
        self.assertEqual(
            (self.request().status, self.request().end_reason, self.request().stop),
            ("ending", "qa_failed", True),
        )

    def test_stopped_with_open_pr_stays_active(self):
        self.gh.pr = object()
        self.report("stopped", reason="qa_failed")
        with mock.patch.object(lifecycle, "drive") as drive:
            self.run_once()
        drive.assert_not_called()
        self.assertEqual(self.request().status, "active")
        self.assertEqual(len(self.tg.sent), 1)


if __name__ == "__main__":
    unittest.main()
