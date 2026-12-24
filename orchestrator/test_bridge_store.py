import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.bridge import report
from orchestrator.bridge.store import ActiveRequest, PendingVoice, Row, Store


def failing_rows():
    yield Row("first")
    raise RuntimeError("boom")


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state" / "bridge.db"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())

    def reopen(self):
        self.store.close()
        self.store = Store(self.path)

    def drain(self):
        texts = []
        while (item := self.store.next_outbound()) is not None:
            texts.append(item.text)
            self.store.mark_sent(item.id, item.id)
        return texts

    def test_duplicate_update_ignored_after_reopen(self):
        self.assertIsNone(self.store.next_offset())
        self.assertTrue(self.store.claim_update(7))
        self.store.finish_update(7, "forwarded")
        self.reopen()
        self.assertFalse(self.store.claim_update(7))
        self.assertEqual(self.store.next_offset(), 8)
        self.assertEqual(self.store.recover(), 0)

    def test_interrupted_claim_and_send_are_never_replayed(self):
        self.store.claim_update(1)
        self.store.queue("hello", group="g")
        self.assertEqual(self.store.next_outbound().text, "hello")
        self.reopen()
        self.assertEqual(self.store.recover(), 2)
        self.assertFalse(self.store.claim_update(1))
        self.assertIsNone(self.store.next_outbound())
        self.assertIsNone(self.store.delivered("g"))
        self.assertEqual(self.store.recover(), 0)

    def test_delivered_only_when_the_whole_group_is_sent(self):
        self.store.queue("a", group="g")
        self.store.queue("b", path="shot.png", group="g")
        self.assertIsNone(self.store.delivered("missing"))
        first = self.store.next_outbound()
        self.store.mark_sent(first.id, 10)
        self.assertIsNone(self.store.delivered("g"))
        second = self.store.next_outbound()
        self.assertEqual(second.path, "shot.png")
        self.store.mark_sent(second.id, 11)
        self.assertEqual(self.store.delivered("g"), 11)

    def test_uncertain_row_keeps_group_undelivered(self):
        self.store.queue("a", group="g")
        self.store.mark_uncertain(self.store.next_outbound().id)
        self.assertIsNone(self.store.delivered("g"))
        self.assertIsNone(self.store.next_outbound())

    def test_second_active_request_is_refused_including_while_ending(self):
        first = self.store.create_request("t1", "2026-12-23")
        for status in ("starting", "active", "ending"):
            first.status = status
            self.store.save_request(first)
            with self.assertRaises(ActiveRequest):
                self.store.create_request("t2", "2026-12-23")
        self.store.end_request(first.id, "merged")
        second = self.store.create_request("t2", "2026-12-23")
        self.assertEqual(self.store.requests_on("2026-12-23"), 2)
        self.assertEqual(self.store.requests_on("2026-12-24"), 0)
        self.assertEqual(self.store.last_request_id(), second.id)
        self.assertEqual(self.store.last_ended().id, first.id)

    def test_request_fields_survive_reopen(self):
        request = self.store.create_request("t", "d")
        request.status, request.stop, request.issue, request.artifact = "ending", True, 5, "r1"
        self.store.save_request(request)
        self.reopen()
        self.assertEqual(self.store.active_request(), request)
        self.assertIs(self.store.active_request().stop, True)

    def test_consume_report_is_all_or_nothing(self):
        request = self.store.create_request("t", "d")
        request.awaiting = "spec"
        with self.assertRaises(RuntimeError):
            self.store.consume_report("r1", failing_rows(), request)
        self.assertFalse(self.store.consumed("r1"))
        self.assertEqual(self.store.active_request().awaiting, "none")
        self.assertIsNone(self.store.next_outbound())

    def test_repeated_report_id_changes_nothing(self):
        request = self.store.create_request("t", "d")
        request.awaiting = "spec"
        self.assertTrue(self.store.consume_report("r1", [Row("a")], request))
        self.reopen()
        request.awaiting = "design"
        self.assertFalse(self.store.consume_report("r1", [Row("b")], request))
        self.assertTrue(self.store.consumed("r1"))
        self.assertEqual(self.store.active_request().awaiting, "spec")
        self.assertEqual(self.drain(), ["a"])

    def test_end_request_is_all_or_nothing_and_replies_once(self):
        request = self.store.create_request("t", "d")
        with self.assertRaises(RuntimeError):
            self.store.end_request(request.id, "cancelled", failing_rows())
        self.assertEqual(self.store.active_request().status, "starting")
        self.assertIsNone(self.store.next_outbound())
        self.store.end_request(request.id, "cancelled", [Row("bye")])
        self.store.end_request(request.id, "merged", [Row("again")])
        self.store.save_request(request)
        self.assertIsNone(self.store.active_request())
        self.assertEqual(self.store.last_ended().end_reason, "cancelled")
        self.assertEqual(self.drain(), ["bye"])

    def test_queue_once(self):
        with self.assertRaises(RuntimeError):
            self.store.queue_once("k", failing_rows())
        self.assertTrue(self.store.queue_once("k", [Row("a")]))
        self.reopen()
        self.assertFalse(self.store.queue_once("k", [Row("b")]))
        self.assertFalse(self.store.once("k"))
        self.assertTrue(self.store.once("other"))
        self.assertEqual(self.drain(), ["a"])

    def test_pending_voice_is_replaced_and_dropped(self):
        self.store.set_voice(PendingVoice(1, "one", "g1", "c"))
        self.store.set_voice(PendingVoice(2, "two", "g2", "c"))
        self.reopen()
        self.assertEqual(self.store.get_voice(), PendingVoice(2, "two", "g2", "c"))
        self.store.drop_voice()
        self.assertIsNone(self.store.get_voice())


class ReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.state, self.watch = root / "bridge", root / "watch"
        self.records = watchdog.Store(self.watch)
        self.work = watchdog.mark_phone(self.records, "project", "thr_phone")

    def run_report(self, *argv, data=b"", thread="thr_phone"):
        stdin = io.TextIOWrapper(io.BytesIO(data), encoding="ascii")
        quiet = io.StringIO()
        with mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(quiet), \
                contextlib.redirect_stderr(quiet):
            return report.main(
                list(argv), state_dir=self.state, watch_dir=self.watch, thread=thread
            )

    def reports(self):
        return [data for _, data in report.pending(self.state)]

    def test_text_report_is_read_as_utf8(self):
        self.assertEqual(self.run_report("spec", data="Цель: ok\n".encode("utf-8-sig")), 0)
        (path, data), = report.pending(self.state)
        self.assertEqual(path.stem, data["id"])
        self.assertEqual(
            (data["work"], data["thread"], data["kind"], data["text"], data["blocked"]),
            (self.work, "thr_phone", "spec", "Цель: ok", False),
        )
        report.remove(path)
        report.remove(path)
        self.assertEqual(report.pending(self.state), [])

    def test_reports_are_listed_in_id_order(self):
        with mock.patch("time.time_ns", side_effect=[2 * 10**18, 10**18]):
            self.run_report("unrelated")
            self.run_report("stopped", "--reason", "qa_failed")
        self.assertEqual([r["kind"] for r in self.reports()], ["stopped", "unrelated"])
        self.assertEqual(self.reports()[0]["reason"], "qa_failed")

    def test_design_keeps_the_worktree(self):
        self.assertEqual(self.run_report("design", "--worktree", "wt"), 0)
        self.assertEqual(self.reports()[0]["worktree"], "wt")

    def test_bad_arguments_and_missing_text(self):
        for argv in (
            (), ("other",), ("stopped",), ("stopped", "--reason", "nope"),
            ("unrelated", "--reason", "other"), ("design", "--extra"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_report(*argv), 1)
        self.assertEqual(self.run_report("question", data=b"  \n"), 1)
        self.assertEqual(self.run_report("questions", data=b"\xff\xfe"), 1)
        self.assertEqual(self.reports(), [])

    def test_secret_text_never_reaches_disk(self):
        secret = "ghp_abcdefghijklmnop1234"
        self.assertEqual(self.run_report("spec", data=f"use {secret}".encode()), 0)
        data, = self.reports()
        self.assertEqual((data["text"], data["blocked"]), ("", True))
        for path in self.state.parent.rglob("*"):
            if path.is_file():
                self.assertNotIn(secret.encode(), path.read_bytes())

    def test_non_owner_is_refused(self):
        self.assertEqual(self.run_report("unrelated", thread="thr_other"), 3)
        record = watchdog.phone_record(self.records, self.work)
        record["pending"] = {"token": "x"}
        self.records.save_record(record)
        self.assertEqual(self.run_report("unrelated"), 3)
        watchdog.close_phone(self.records, self.work)
        self.assertEqual(self.run_report("unrelated"), 3)
        self.assertEqual(self.reports(), [])


if __name__ == "__main__":
    unittest.main()
