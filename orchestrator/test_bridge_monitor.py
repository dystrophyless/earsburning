from pathlib import Path
import tempfile
import unittest

from orchestrator import watchdog
from orchestrator.bridge import lifecycle, messages
from orchestrator.bridge.adapters import REPOSITORY_URL, Bb, Gh
from orchestrator.bridge.monitor import NOTICE, Monitor
from orchestrator.bridge.store import Store
from orchestrator.test_bridge_adapters import FakeBb, pr_row

PR_URL = f"{REPOSITORY_URL}/pull/4"
PASSED = {"status": "COMPLETED", "conclusion": "SUCCESS"}
FAILED = {"status": "COMPLETED", "conclusion": "FAILURE"}


class Threads(FakeBb):
    """Adds a guard status, a removable plugin and per-thread interactions."""

    def __init__(self):
        super().__init__()
        self.status = {"threads": ["role"], "rejected": [], "limitHit": False}
        self.plugin = True
        self.waits: dict[str, list[dict]] = {}

    def __call__(self, *args, **options):
        try:
            return super().__call__(*args, **options)
        except KeyError:
            raise RuntimeError("not found") from None

    def _guard(self, method, payload):
        if not self.plugin:
            raise RuntimeError("not running")
        super()._guard(method, payload)
        return self.status if method == "status" else {}

    def _plugin_list(self, *args):
        return super()._plugin_list() if self.plugin else {"plugins": []}

    def _thread_interactions(self, *args):
        return self.waits.get(args[3], [])


class MonitorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake = Threads()
        self.watch = watchdog.Store(self.root / "watch")
        self.rows: list[dict] = []
        self.rollup: list[dict] = []
        self.sha = "sha1"
        self.ctx = lifecycle.Context(
            lifecycle.Config("token", 1, 3, 25, self.root, self.root, "p"),
            Store(self.root / "bridge.db"),
            Bb(self.fake),
            Gh(self.gh),
            None,
            self.watch,
        )
        self.addCleanup(lambda ctx=self.ctx: ctx.store.close())  # one per subtest
        self.fake.add("chat", status="idle", queued=[])
        self.fake.add("role", status="idle", queued=[], parentThreadId="chat")
        request = self.ctx.store.create_request("t1", "day")
        request.status, request.thread = "active", "chat"
        request.work = watchdog.mark_phone(self.watch, "p", "chat")
        self.ctx.store.save_request(request)
        self.monitor = Monitor(self.ctx)

    def gh(self, *args):
        if args[1] == "list":
            return self.rows
        return {"headRefOid": self.sha, "statusCheckRollup": self.rollup}

    def open_pr(self, *rollup):
        record = watchdog.phone_record(self.watch, self.request().work)
        record["issues"] = [7]
        self.watch.save_record(record)
        self.rows.append(pr_row(4, "issue-7/x"))
        self.rollup = list(rollup)

    def request(self):
        return self.ctx.store.active_request()

    def replies(self):
        texts = []
        while (item := self.ctx.store.next_outbound()) is not None:
            texts.append(item.text)
            self.ctx.store.mark_sent(item.id, item.id)
        return texts

    def ticks(self, *times):
        for now in times:
            self.monitor.tick(float(now))
        return self.replies()

    def called(self, *prefix):
        return [args for args in self.fake.calls if args[: len(prefix)] == prefix]

    def checks_messages(self, texts):
        return [text for text in texts if text.startswith("Checks")]

    def test_failed_check_is_reported_and_sent_to_the_session_once_per_sha(self):
        self.open_pr(FAILED)
        self.assertEqual(self.checks_messages(self.ticks(0, 59)), [])
        self.assertEqual(self.fake.prompts, [])
        failed = [messages.text("checks_failed", url=PR_URL)]
        self.assertEqual(self.checks_messages(self.ticks(60, 120, 180)), failed)
        self.assertEqual(len(self.fake.prompts), 1)
        self.assertTrue(self.fake.prompts[0].startswith(NOTICE))
        self.assertIn(PR_URL, self.fake.prompts[0])
        self.sha = "sha2"
        self.assertEqual(self.checks_messages(self.ticks(200, 260)), failed)
        self.assertEqual(len(self.fake.prompts), 2)

    def test_busy_session_is_told_when_idle(self):
        self.open_pr(FAILED)
        self.fake.threads["chat"]["status"] = "active"
        self.ticks(0, 60)
        self.assertEqual(self.fake.prompts, [])
        self.fake.threads["chat"]["status"] = "idle"
        self.ticks(120, 180)
        self.assertEqual(len(self.fake.prompts), 1)

    def test_passed_after_two_equal_results(self):
        self.open_pr({"status": "IN_PROGRESS"})
        self.ticks(0, 100)
        self.rollup = [PASSED]
        self.assertEqual(self.checks_messages(self.ticks(200)), [])
        self.assertEqual(
            self.checks_messages(self.ticks(260, 320)),
            [messages.text("checks_passed", url=PR_URL)],
        )
        self.assertEqual(self.fake.prompts, [])

    def test_limit_before_a_pr_ends_the_request(self):
        self.fake.status["limitHit"] = True
        self.assertEqual(self.ticks(0), [messages.text("thread_limit")])
        self.assertIsNone(self.request())
        self.assertEqual(self.ctx.store.last_ended().end_reason, "limit_reached")

    def test_limit_with_a_pr_keeps_the_request_and_sends_no_fix_notice(self):
        self.fake.status["limitHit"] = True
        self.open_pr(FAILED)
        texts = self.ticks(0, 60, 120)
        self.assertEqual(texts.count(messages.text("thread_limit")), 1)
        self.assertEqual(self.request().status, "active")
        self.assertEqual(self.fake.prompts, [])

    def test_missing_plugin_before_a_pr_stops_the_tree(self):
        self.fake.plugin = False
        self.fake.threads["role"]["status"] = "active"
        self.assertEqual(self.ticks(0, 60), [messages.text("guard_down")])
        self.assertEqual([args[2] for args in self.called("thread", "stop")][:1], ["role"])
        # The ending cannot be verified without the plugin.
        self.assertEqual(self.request().status, "ending")
        self.assertEqual(self.request().end_reason, "other")

    def test_missing_plugin_with_a_pr_stops_the_tree_and_keeps_the_request(self):
        self.open_pr()
        self.fake.plugin = False
        self.fake.threads["role"]["status"] = "active"
        texts = self.ticks(0, 60)
        self.assertEqual(texts.count(messages.text("guard_down")), 1)
        self.assertEqual(self.called("thread", "stop"), [("thread", "stop", "role")])
        self.assertEqual(self.request().status, "active")

    def test_rejected_threads_are_archived_once_but_not_the_session(self):
        self.fake.status["rejected"] = [
            {"thread": "extra", "reason": "limit"}, {"thread": "chat", "reason": "mode"},
        ]
        self.ticks(0, 10)
        self.assertEqual(self.called("thread", "archive"), [("thread", "archive", "extra")])

    def test_one_notice_per_interaction_and_none_resolved(self):
        self.fake.waits = {
            "chat": [{"id": "i1", "status": "pending", "payload": {"kind": "user_question"}}],
            "role": [{"id": "i2", "status": "pending", "payload": {"kind": "approval"}}],
        }
        self.assertEqual(
            self.ticks(0, 10, 4000),
            [messages.text("answer_on_computer"), messages.text("approve_on_computer")],
        )
        interactions = self.called("thread", "interactions")
        self.assertEqual({args[2] for args in interactions}, {"list"})

    def test_stall_needs_thirty_idle_minutes(self):
        self.assertEqual(self.ticks(0, 1799), [])
        self.fake.threads["role"]["status"] = "active"
        self.assertEqual(self.ticks(1800), [])
        self.fake.threads["role"]["status"] = "idle"
        self.assertEqual(self.ticks(1900, 3699), [])
        self.assertEqual(self.ticks(3700, 9000), [messages.text("stalled")])

    def test_no_stall_while_an_answer_is_awaited(self):
        request = self.request()
        request.awaiting = "spec"
        self.ctx.store.save_request(request)
        self.assertEqual(self.ticks(0, 4000), [])

    def test_nothing_while_ending_or_not_ready(self):
        self.fake.status["limitHit"] = True
        self.fake.fail = {"thread show"}
        self.assertEqual(self.ticks(0), [])
        self.assertEqual(self.called("thread", "interactions"), [])
        self.fake.fail = {"guard release"}
        request = lifecycle.ending(self.request(), "cancelled", stop=True)
        request.ending_since = 0
        self.ctx.store.save_request(request)
        self.assertEqual(self.ticks(10), [])
        self.assertEqual(self.called("thread", "interactions"), [])


if __name__ == "__main__":
    unittest.main()
