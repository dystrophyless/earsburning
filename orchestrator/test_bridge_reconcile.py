from pathlib import Path
import tempfile
import unittest

from orchestrator import watchdog
from orchestrator.bridge import lifecycle, messages
from orchestrator.bridge.adapters import REPOSITORY_URL, Bb, Gh
from orchestrator.bridge.reconcile import reconcile
from orchestrator.bridge.store import Store
from orchestrator.test_bridge_adapters import FakeBb, pr_row

ISSUE_URL = f"{REPOSITORY_URL}/issues/7"
PR_URL = f"{REPOSITORY_URL}/pull/4"
MANUAL_STOP = [{"type": "system/thread/interrupted", "data": {"reason": "manual-stop"}}]


class Threads(FakeBb):
    """Like bb, fails with an error for a thread that does not exist."""

    def __call__(self, *args, **options):
        try:
            return super().__call__(*args, **options)
        except KeyError:
            raise RuntimeError("not found") from None


def opened(state="OPEN", **values):
    return pr_row(4, "issue-7/x", state, **values)


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake = Threads()
        self.watch = watchdog.Store(self.root / "watch")
        self.rows: list[dict] = []
        self.gh_down = False
        self.ctx = lifecycle.Context(
            lifecycle.Config("token", 1, 3, 25, self.root, self.root, "p"),
            Store(self.root / "bridge.db"),
            Bb(self.fake),
            Gh(self.gh),
            None,
            self.watch,
        )
        self.addCleanup(lambda ctx=self.ctx: ctx.store.close())  # one per subtest
        self.fake.add("chat", queued=[])
        request = self.ctx.store.create_request("t1", "day")
        request.status, request.thread = "active", "chat"
        request.work = watchdog.mark_phone(self.watch, "p", "chat")
        request.awaiting, request.artifact = "spec", "report-1"
        self.ctx.store.save_request(request)

    def gh(self, *args):
        if self.gh_down:
            raise RuntimeError("down")
        if args[1] == "list":
            return self.rows
        return {"headRefOid": "abc", "statusCheckRollup": []}

    def record(self, **values):
        record = watchdog.phone_record(self.watch, self.request().work)
        record.update(values)
        self.watch.save_record(record)

    def request(self):
        return self.ctx.store.active_request()

    def replies(self):
        texts = []
        while (item := self.ctx.store.next_outbound()) is not None:
            texts.append(item.text)
            self.ctx.store.mark_sent(item.id, item.id)
        return texts

    def run_once(self):
        return reconcile(self.ctx, 100.0)

    def binds(self):
        return [payload for method, payload in self.fake.guard_calls if method == "bind"]

    def test_no_request_and_starting(self):
        request = self.request()
        request.status = "starting"
        self.ctx.store.save_request(request)
        self.assertFalse(self.run_once().ready)
        self.ctx.store.end_request(request.id, "start_failed")
        self.assertTrue(self.run_once().ready)
        self.assertEqual(self.fake.calls, [])

    def test_ending_is_driven(self):
        request = lifecycle.ending(self.request(), "cancelled", stop=True)
        self.ctx.store.save_request(request)
        self.assertTrue(self.run_once().ready)
        self.assertIsNone(self.request())
        self.assertEqual(self.replies(), [messages.text("cancelled")])

    def test_progress_messages_are_sent_once(self):
        self.record(issues=[7])
        self.run_once()
        self.rows.append(opened())
        for _ in range(3):
            facts = self.run_once()
        self.assertEqual((facts.ready, facts.reachable, facts.stop_reason), (True, True, None))
        self.assertEqual(facts.pr.number, 4)
        self.assertEqual(
            self.replies(),
            [
                messages.text("issue_created", url=ISSUE_URL),
                messages.text("pr_opened", url=PR_URL),
            ],
        )
        request = self.request()
        self.assertEqual((request.issue, request.pr), (7, 4))
        self.assertEqual(request.worktree, str(self.root / ".worktrees" / "issue-7"))
        self.assertEqual(len(self.binds()), 1)
        self.assertEqual(
            (self.binds()[0]["issue"], self.binds()[0]["worktree"]), (7, request.worktree)
        )

    def test_merge_and_close_while_the_bridge_was_off(self):
        for state, key, field in (
            ("MERGED", "merged", "mergedAt"), ("CLOSED", "closed", "closedAt"),
        ):
            with self.subTest(state):
                self.setUp()
                self.record(issues=[7])
                self.rows.append(opened(state, **{field: "1970-01-01T00:01:00Z"}))
                facts = self.run_once()
                self.assertEqual((facts.ready, facts.stop_reason), (True, None))
                self.assertIsNone(self.request())
                ended = self.ctx.store.last_ended()
                self.assertEqual((ended.end_reason, ended.ended_at), (key, 60))
                self.assertEqual(self.replies()[-1], messages.text(key, url=PR_URL))
                self.run_once()
                self.assertEqual(self.replies(), [])

    def test_merge_wins_over_an_archived_session(self):
        self.record(issues=[7], closed=True)
        self.fake.threads["chat"]["archivedAt"] = 1
        self.rows.append(opened("MERGED"))
        self.run_once()
        self.assertEqual(self.ctx.store.last_ended().end_reason, "merged")
        self.assertNotIn(messages.text("stopped", reason="session_stopped"), self.replies())

    def test_pending_handover_is_not_ready_then_the_replacement_is_followed(self):
        self.record(pending={"token": "x", "from": "chat"})
        self.assertFalse(self.run_once().ready)
        self.assertEqual((self.request().thread, self.binds()), ("chat", []))
        self.fake.add("next", queued=[])
        self.record(pending=None, thread="next", superseded=[{"thread": "chat"}])
        facts = self.run_once()
        self.assertTrue(facts.ready and facts.reachable)
        request = self.request()
        self.assertEqual(
            (request.thread, request.awaiting, request.artifact), ("next", "spec", "report-1")
        )
        self.assertEqual([bind["thread"] for bind in self.binds()], ["next"])
        self.assertEqual(self.replies(), [])

    def causes(self):
        return {
            "missing record": (
                lambda: next(self.watch.records_dir.glob("*.json")).unlink(),
                "session_stopped", False,
            ),
            "closed record": (lambda: self.record(closed=True), "session_stopped", False),
            "capped": (lambda: self.record(stopped=True), "recovery_stopped", False),
            "archived": (
                lambda: self.fake.threads["chat"].update(status="idle", archivedAt=1),
                "session_stopped", False,
            ),
            "deleted": (lambda: self.fake.threads.pop("chat"), "session_stopped", False),
            "manual stop": (
                lambda: (
                    self.fake.threads["chat"].update(status="idle"),
                    self.fake.events.extend(MANUAL_STOP),
                ),
                "session_stopped", True,
            ),
        }

    def test_each_stop_cause_without_a_pr_ends_the_request(self):
        for name in self.causes():
            with self.subTest(name):
                self.setUp()
                cause, reason, reachable = self.causes()[name]
                cause()
                facts = self.run_once()
                self.assertEqual((facts.stop_reason, facts.reachable), (reason, reachable))
                self.assertIsNone(self.request())
                self.assertEqual(self.replies(), [messages.text("stopped", reason=reason)])

    def test_each_stop_cause_with_a_pr_keeps_the_request(self):
        for name in self.causes():
            with self.subTest(name):
                self.setUp()
                self.record(issues=[7])
                self.rows.append(opened())
                self.run_once()
                self.replies()
                cause, reason, reachable = self.causes()[name]
                cause()
                for _ in range(2):
                    facts = self.run_once()
                self.assertEqual(
                    (facts.ready, facts.stop_reason, facts.reachable), (True, reason, reachable)
                )
                self.assertEqual(self.request().status, "active")
                self.assertEqual(self.replies(), [messages.text("stopped", reason=reason)])

    def test_error_status_is_left_to_the_watchdog(self):
        self.fake.threads["chat"]["status"] = "error"
        facts = self.run_once()
        self.assertEqual((facts.ready, facts.reachable, facts.stop_reason), (True, True, None))

    def test_failed_read_is_not_ready(self):
        with self.subTest("bb"):
            self.fake.fail = {"thread show"}
            self.assertFalse(self.run_once().ready)
        with self.subTest("gh"):
            self.fake.fail = set()
            self.record(issues=[7])
            self.gh_down = True
            self.assertFalse(self.run_once().ready)
        self.assertEqual(self.request().status, "active")

    def test_failed_bind_is_tried_again(self):
        self.record(issues=[7])
        self.fake.fail = {"guard bind"}
        self.assertFalse(self.run_once().ready)
        self.assertIsNone(self.request().issue)
        self.fake.fail = set()
        self.assertTrue(self.run_once().ready)
        self.assertEqual(len(self.binds()), 1)
        self.assertEqual(self.replies(), [messages.text("issue_created", url=ISSUE_URL)])

    def test_stopped_plugin_does_not_hide_the_request(self):
        self.record(issues=[7])
        self.fake.fail = {"guard bind"}
        self.fake._plugin_list = lambda *args: {"plugins": []}
        self.assertTrue(self.run_once().ready)
        self.assertEqual(self.request().issue, 7)


if __name__ == "__main__":
    unittest.main()
