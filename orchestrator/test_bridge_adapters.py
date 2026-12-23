import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.bridge import lifecycle, messages
from orchestrator.bridge.adapters import REPOSITORY_URL, Bb, Gh, ThreadState
from orchestrator.bridge.store import ActiveRequest, Store


class FakeBb:
    """An in-memory bb command line."""

    def __init__(self):
        self.threads: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.prompts: list[str] = []
        self.guard_calls: list[tuple[str, dict]] = []
        self.fail: set[str] = set()
        self.modes = {"codex": ["auto"], "claude-code": ["auto"], "acp-antigravity": ["full"]}
        self.accounts = ["codex", "claude-code"]
        self.events: list[dict] = []
        self.interactions: list[dict] = []

    def add(self, thread, **values):
        self.threads[thread] = {
            "id": thread, "status": "active", "queued": ["m1"], "archivedAt": None,
            "title": "", "parentThreadId": None, **values,
        }

    def __call__(self, *args, prompt=None, timeout=30):
        self.calls.append(args)
        if prompt is not None:
            self.prompts.append(prompt)
        name = " ".join(args[:3] if args[1] in ("queue", "rpc") else args[:2])
        if name == "plugin rpc call":
            return self._guard(args[4], json.loads(Path(args[6]).read_text("utf8")))
        if name in self.fail:
            raise RuntimeError("failed")
        return getattr(self, "_" + name.replace(" ", "_").replace("-", "_"))(*args)

    def _guard(self, method, payload):
        kind = "release" if payload.get("released") else method
        if f"guard {kind}" in self.fail:
            raise RuntimeError("failed")
        self.guard_calls.append((method, payload))
        return {"threads": ["role"], "rejected": []} if method == "status" else {}

    def _thread_list(self, *args):
        rows = list(self.threads.values())
        for flag, key in (("--parent-thread", "parentThreadId"), ("--thread", "id")):
            if flag in args:
                rows = [r for r in rows if r[key] == args[args.index(flag) + 1]]
        return rows

    def _thread_show(self, *args):
        row = self.threads[args[2]] if args[2] in self.threads else None
        if row is None:
            raise RuntimeError("not found")
        return {"thread": {**row, "queuedMessageCount": len(row["queued"])}}

    def _thread_stop(self, *args):
        self.threads[args[2]]["status"] = "idle"

    def _thread_queue_list(self, *args):
        return [{"id": row} for row in self.threads[args[3]]["queued"]]

    def _thread_queue_delete(self, *args):
        self.threads[args[3]]["queued"].remove(args[4])

    def _provider_retry_cancel(self, *args):
        return {}

    def _thread_log(self, *args):
        return self.events

    def _thread_tell(self, *args):
        return {}

    def _thread_spawn(self, *args):
        return {"id": "new"}

    def _thread_archive(self, *args):
        return {}

    def _thread_interactions(self, *args):
        return self.interactions

    def _voice_transcribe(self, *args):
        return {"text": "  as\nreturned "}

    def _plugin_list(self, *args):
        return {"plugins": [{"id": "eb-bridge-guard", "status": "running"}]}

    def _provider_list(self, *args):
        return [
            {"id": name, "capabilities": {"permissionModes": modes}}
            for name, modes in self.modes.items()
        ]

    def _pool_status(self, *args):
        return {"accounts": [{"provider": p, "enabled": True, "limitWindows": []} for p in self.accounts]}


class BbTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBb()
        self.bb = Bb(self.fake)

    def test_prompts_and_messages_go_on_stdin(self):
        spec = ("codex", "model", "low")
        self.assertEqual(self.bb.spawn_session("p", Path("."), spec, "t", "secret idea"), "new")
        self.bb.tell("a", "hello")
        self.assertEqual(self.fake.prompts, ["secret idea", "hello"])
        self.assertNotIn("secret idea", str(self.fake.calls))
        self.assertIn("auto", self.fake.calls[0])

    def test_state(self):
        self.fake.add("a", status="idle", queued=[], failedTurn={"retryQueued": True})
        self.fake.events = [
            {"type": "system/thread/interrupted", "data": {"reason": "manual-stop"}},
            {"type": "turn/completed"},
        ]
        self.assertEqual(self.bb.state("a"), ThreadState("idle", False, True, True, 0))
        self.fake.events.append({"type": "turn/started"})
        self.assertFalse(self.bb.state("a").manually_stopped)
        self.assertTrue(self.bb.state("gone").archived)
        self.fake.fail = {"thread show"}
        with self.assertRaises(RuntimeError):
            self.bb.state("a")

    def test_tree_pending_title_transcript_and_plugin(self):
        self.fake.add("a", title="phone request [eb-bridge-tok]")
        self.fake.add("b", parentThreadId="a")
        self.fake.add("c", parentThreadId="b")
        self.fake.interactions = [
            {"id": "i1", "status": "pending", "payload": {"kind": "approval"}},
            {"id": "i2", "status": "resolved", "payload": {"kind": "approval"}},
        ]
        self.assertEqual(self.bb.tree("a"), ["b", "c"])
        self.assertEqual(self.bb.pending("a"), [("i1", "approval")])
        self.assertEqual(self.bb.find_by_title("p", "tok"), "a")
        self.assertIsNone(self.bb.find_by_title("p", "other"))
        self.assertEqual(self.bb.transcribe(Path("v.ogg")), "  as\nreturned ")
        self.assertTrue(self.bb.plugin_running())

    def test_session_spec_skips_providers_without_auto(self):
        self.assertEqual(self.bb.session_spec()[0], "codex")
        self.fake.modes["codex"] = ["full"]
        self.assertEqual(self.bb.session_spec()[0], "claude-code")
        self.fake.accounts = []
        self.assertIsNone(self.bb.session_spec())


def pr_row(number, branch, state="OPEN", base="main", **values):
    return {
        "number": number, "headRefName": branch, "state": state, "baseRefName": base,
        "isCrossRepository": False, "mergedAt": None, "closedAt": None, **values,
    }


def fake_gh(rows, rollup=()):
    def call(*args):
        if args[1] == "list":
            return rows
        return {"headRefOid": "abc", "statusCheckRollup": list(rollup)}

    return Gh(call)


class GhTest(unittest.TestCase):
    def test_pr_matched_only_for_issue_branch_onto_main(self):
        rows = [
            pr_row(1, "issue-70/other"),
            pr_row(2, "issue-7/x", base="dev"),
            pr_row(3, "issue-7/fork", isCrossRepository=True),
        ]
        self.assertIsNone(fake_gh(rows).find_pr(7))
        rows.append(pr_row(4, "issue-7/x", "MERGED", mergedAt="1970-01-01T00:01:00Z"))
        pr = fake_gh(rows).find_pr(7)
        self.assertEqual((pr.number, pr.state, pr.ended_at), (4, "merged", 60))
        self.assertEqual(REPOSITORY_URL, "https://github.com/dystrophyless/earsburning")

    def test_checks(self):
        done = {"status": "COMPLETED", "conclusion": "SUCCESS"}
        cases = {
            "pending": [done, {"status": "IN_PROGRESS"}],
            "passed": [done, {"state": "SUCCESS"}],
            "failed": [done, {"state": "ERROR"}],
        }
        for expected, rollup in cases.items():
            pr = fake_gh([pr_row(1, "issue-7/x")], rollup).find_pr(7)
            self.assertEqual(pr.checks, expected)
        self.assertEqual(fake_gh([pr_row(1, "issue-7/x")]).find_pr(7).checks, "pending")

    def test_failed_read_is_not_an_answer(self):
        def call(*args):
            raise RuntimeError("down")

        self.assertFalse(Gh(call).authenticated())
        with self.assertRaises(RuntimeError):
            Gh(call).find_pr(7)


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake = FakeBb()
        self.watch = watchdog.Store(self.root / "watch")
        self.rows: list[dict] = []
        self.ctx = lifecycle.Context(
            lifecycle.Config("tok-secret", 1, 3, 25, self.root, self.root, "p"),
            Store(self.root / "bridge.db"),
            Bb(self.fake),
            fake_gh(self.rows),
            None,
            self.watch,
        )
        self.addCleanup(lambda ctx=self.ctx: ctx.store.close())  # one per subtest
        self.fake.add("chat", title="phone request [eb-bridge-t1]")
        self.fake.add("role", parentThreadId="chat")
        self.request = self.ctx.store.create_request("t1", "day")
        self.request.status, self.request.thread = "active", "chat"
        self.request.work = watchdog.mark_phone(self.watch, "p", "chat")
        self.ctx.store.save_request(self.request)

    def reopen(self):
        self.ctx.store.close()
        self.ctx.store = Store(self.root / "bridge.db")

    def replies(self):
        texts = []
        while (item := self.ctx.store.next_outbound()) is not None:
            texts.append(item.text)
            self.ctx.store.mark_sent(item.id, item.id)
        return texts

    def assert_ending(self):
        self.assertEqual(self.ctx.store.active_request().status, "ending")
        with self.assertRaises(ActiveRequest):
            self.ctx.store.create_request("t2", "day")
        self.assertEqual(self.replies(), [])

    def assert_ended_once(self, key="cancelled"):
        current = self.ctx.store.active_request()
        self.assertTrue(current is None or lifecycle.drive(self.ctx, current))
        self.assertIsNone(self.ctx.store.active_request())
        self.assertTrue(lifecycle.drive(self.ctx, self.request))
        self.assertEqual(self.replies(), [messages.text(key)])

    def cancel(self):
        return lifecycle.finish(self.ctx, self.request, "cancelled", stop=True, ended_at=5)

    def test_config_hides_token(self):
        self.assertNotIn("tok-secret", repr(self.ctx.config))

    def test_cancel_stops_every_thread_and_releases(self):
        self.assertTrue(self.cancel())
        for row in self.fake.threads.values():
            self.assertEqual((row["status"], row["queued"]), ("idle", []))
        self.assertTrue(watchdog.phone_record(self.watch, self.request.work)["closed"])
        ends = [p["released"] for m, p in self.fake.guard_calls if m == "end"]
        self.assertEqual(ends, [False, True])
        self.assertEqual(self.ctx.store.last_ended().ended_at, 5)
        self.assert_ended_once()

    def test_failure_at_each_bb_step(self):
        for step in (
            "guard end", "thread stop", "thread queue delete", "thread show", "guard release",
        ):
            with self.subTest(step):
                self.setUp()
                self.fake.fail = {step, "thread list"} if step == "thread show" else {step}
                self.assertFalse(self.cancel())
                self.assert_ending()
                self.fake.fail = set()
                self.assert_ended_once()

    def test_failure_at_watchdog_close(self):
        for effect in (RuntimeError("busy"), None):  # raises, or does not close
            with self.subTest(effect=effect):
                self.setUp()
                with mock.patch.object(watchdog, "close_phone", side_effect=effect):
                    self.assertFalse(self.cancel())
                self.assert_ending()
                self.assert_ended_once()

    def test_crash_around_the_terminal_transaction_replies_once(self):
        for reason, key in (("cancelled", "cancelled"), ("start_failed", "start_unconfirmed")):
            for after in (False, True):
                with self.subTest(reason=reason, after=after):
                    self.setUp()
                    real = self.ctx.store.end_request

                    def crash(*args):
                        if after:
                            real(*args)
                        raise KeyboardInterrupt

                    with mock.patch.object(self.ctx.store, "end_request", crash):
                        with self.assertRaises(KeyboardInterrupt):
                            lifecycle.finish(self.ctx, self.request, reason, stop=True)
                    self.reopen()
                    self.assert_ended_once(key)

    def test_stuck_reply_after_five_minutes_once(self):
        self.fake.fail = {"guard end"}
        self.cancel()
        current = self.ctx.store.active_request()
        for later in (301, 900):
            self.assertFalse(lifecycle.drive(self.ctx, current, current.ending_since + later))
        self.assertEqual(self.replies(), [messages.text("cancel_stuck")])

    def test_merged_ending_stops_nothing_and_keeps_no_tombstone(self):
        self.assertTrue(lifecycle.finish(self.ctx, self.request, "merged", stop=False))
        self.assertEqual(self.fake.threads["chat"]["status"], "active")
        self.assertEqual(
            self.fake.guard_calls,
            [("end", {"token": "t1", "cancelled": False, "released": False})],
        )
        self.assertEqual(self.replies(), [])

    def test_stop_without_pr_ends(self):
        self.assertTrue(lifecycle.stop_work(self.ctx, self.request, "qa_failed"))
        self.assertIsNone(self.ctx.store.active_request())
        self.assertEqual(self.replies(), [messages.text("stopped", reason="qa_failed")])

    def test_stop_with_pr_stays_active_and_announces_once(self):
        self.request.issue = 7
        self.rows.append(pr_row(1, "issue-7/x"))
        for _ in range(2):
            self.assertTrue(lifecycle.stop_work(self.ctx, self.request, "qa_failed"))
        self.assertEqual(self.ctx.store.active_request().status, "active")
        self.assertEqual(len(self.replies()), 1)

    def test_stop_with_unknown_pr_state_does_not_end(self):
        def call(*args):
            raise RuntimeError("down")

        self.ctx.gh = Gh(call)
        self.request.issue = 7
        self.assertIsNone(lifecycle.has_pr(self.ctx, self.request))
        self.assertFalse(
            lifecycle.stop_work(self.ctx, self.request, "other", announce=False)
        )
        self.assertEqual(self.ctx.store.active_request().status, "active")
        self.assertEqual(self.replies(), [])


if __name__ == "__main__":
    unittest.main()
