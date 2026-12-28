"""Offline tests for bridge storage, chat lookup, reachability, work list and messages."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.bridge import chats, messages
from orchestrator.bridge.adapters import ThreadInfo
from orchestrator.bridge.chats import Config, Context, Item
from orchestrator.bridge.store import DB_NAME, QuestionRecord, Row, Store


def _failing_rows():
    yield Row("first")
    raise RuntimeError("boom")


class FakeBb:
    def __init__(self, rows: list[dict] | None = None, infos: dict[str, ThreadInfo] | None = None):
        self.rows = list(rows or [])
        self.infos = dict(infos or {})
        self.fail_info: set[str] = set()

    def project_threads(self, project: str, *, include_archived: bool = False):
        return [
            r for r in self.rows
            if include_archived or not r.get("archivedAt")
        ]

    def thread_info(self, thread: str) -> ThreadInfo:
        if thread in self.fail_info:
            raise RuntimeError("boom")
        return self.infos[thread]


class FakeGh:
    def __init__(self, issues: list[tuple[int, str]] | None = None):
        self.issues = list(issues or [])

    def open_issues(self) -> list[tuple[int, str]]:
        return list(self.issues)


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / DB_NAME
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())

    def reopen(self):
        self.store.close()
        self.store = Store(self.path)

    def test_duplicate_update_ignored_after_reopen(self):
        self.assertIsNone(self.store.next_offset())
        self.assertTrue(self.store.claim_update(7))
        self.store.finish_update(7, "delivered")
        self.reopen()
        self.assertFalse(self.store.claim_update(7))
        self.assertEqual(self.store.next_offset(), 8)
        self.assertEqual(self.store.recover(), 0)

    def test_interrupted_claim_and_send_are_marked_uncertain(self):
        self.store.claim_update(1)
        self.store.queue("hello", chat="thr_a", group="g")
        taken = self.store.next_outbound()
        self.assertEqual(taken.text, "hello")
        self.reopen()
        self.assertEqual(self.store.recover(), 2)
        self.assertFalse(self.store.claim_update(1))
        self.assertIsNone(self.store.next_outbound())
        self.assertIsNone(self.store.delivered("g"))
        self.assertEqual(self.store.recover(), 0)

    def test_outbox_buttons_chat_question_and_message_map(self):
        buttons = [[("Red", "act_1"), ("Blue", "act_2")]]
        row_id = self.store.queue(
            "Work\nPick a color",
            buttons=buttons,
            chat="thr_1",
            question_id="q1",
            group="d-1",
        )
        out = self.store.next_outbound()
        self.assertEqual(out.id, row_id)
        self.assertEqual(out.buttons, buttons)
        self.assertEqual((out.chat, out.question_id, out.group), ("thr_1", "q1", "d-1"))
        self.store.mark_sent(out.id, 42)
        self.reopen()
        target = self.store.message_target(42)
        self.assertEqual((target.chat, target.question_id, target.preview), ("thr_1", "q1", "Work"))
        self.assertEqual(self.store.delivered("d-1"), 42)
        self.assertEqual(self.store.delivered("d-1", chat="thr_1"), 42)
        self.assertIsNone(self.store.delivered("d-1", chat="thr_other"))

    def test_delivered_requires_every_row_sent(self):
        self.store.queue("a", group="g")
        self.store.queue("b", path="shot.png", group="g")
        first = self.store.next_outbound()
        self.store.mark_sent(first.id, 10)
        self.assertIsNone(self.store.delivered("g"))
        second = self.store.next_outbound()
        self.store.mark_sent(second.id, 11)
        self.assertEqual(self.store.delivered("g"), 11)

    def test_queue_once_is_atomic(self):
        with self.assertRaises(RuntimeError):
            self.store.queue_once("k", _failing_rows())
        self.assertFalse(self.store.has_once("k"))
        self.assertTrue(self.store.queue_once("k", [Row("a")]))
        self.reopen()
        self.assertFalse(self.store.queue_once("k", [Row("b")]))
        self.assertTrue(self.store.has_once("k"))
        self.assertEqual(self.store.next_outbound().text, "a")
        self.assertIsNone(self.store.next_outbound())

    def test_questions_holds_actions_and_queued(self):
        q = QuestionRecord(
            id="pint_1:q0",
            chat="thr_1",
            interaction_id="pint_1",
            question_key="q0",
            report_tag="q-abc123",
            design_id="d-111111",
            shape="plugin",
            prompt="Which layout?",
            data={"options": [{"label": "A"}]},
            created_at=100,
        )
        self.store.save_question(q)
        self.store.set_question_message(q.id, 99)
        self.assertEqual(self.store.find_question_by_tag("q-abc123").id, q.id)
        self.assertEqual(self.store.find_question_by_prompt("thr_1", "Which layout?").id, q.id)
        self.assertEqual(self.store.find_questions_by_interaction("pint_1")[0].message_id, 99)
        self.assertTrue(self.store.design_used("d-111111"))
        self.assertFalse(self.store.design_used("d-222222"))
        self.store.set_question_status(q.id, "closed")
        self.assertEqual(self.store.open_questions(), [])
        self.assertIsNone(self.store.find_question_by_prompt("thr_1", "Which layout?"))

        self.store.put_hold("h1", "voice", {"text": "hi"}, created_at=1)
        self.store.put_hold("t1", "spawn", {"token": "abc"}, created_at=2)
        self.assertEqual(self.store.get_hold("h1").data, {"text": "hi"})
        self.assertEqual([h.id for h in self.store.list_holds("spawn")], ["t1"])
        self.store.delete_hold("h1")
        self.assertIsNone(self.store.get_hold("h1"))

        self.store.put_action("a1", "choice", {"q": "q1"})
        self.assertFalse(self.store.get_action("a1").used)
        self.assertTrue(self.store.mark_action_used("a1"))
        self.assertFalse(self.store.mark_action_used("a1"))
        self.store.delete_action("a1")
        self.assertIsNone(self.store.get_action("a1"))

        self.store.add_queued("thr_1", "hi", created_at=10)
        self.assertEqual(len(self.store.pending_queued("thr_1")), 1)
        self.assertEqual(self.store.mark_queued_notified("thr_1"), 1)
        self.assertEqual(self.store.pending_queued("thr_1"), [])

    def test_explicit_message_map(self):
        self.store.map_message(77, "thr_9", question_id="q9", preview="First\nSecond")
        target = self.store.message_target(77)
        self.assertEqual((target.chat, target.question_id, target.preview), ("thr_9", "q9", "First"))


class ChatsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / "bridge" / DB_NAME)
        self.addCleanup(lambda: self.store.close())
        self.watch = watchdog.Store(self.root / "watch")
        self.config = Config("tok", 1, self.root, self.root / "bridge", "proj")

    def make_ctx(self, rows: list[dict], issues: list[tuple[int, str]]):
        bb = FakeBb(rows)
        gh = FakeGh(issues)
        return Context(self.config, self.store, bb, gh, mock.Mock(), self.watch)

    def test_config_repr_hides_token(self):
        self.assertNotIn("tok", repr(self.config))

    def test_current_follows_replacement_and_pending_flag(self):
        records = [
            {
                "work": "w1",
                "thread": "thr_c",
                "closed": False,
                "pending": {"from": "thr_b"},
                "superseded": [{"thread": "thr_a"}],
            },
            {
                "work": "w2",
                "thread": "thr_b",
                "closed": True,
                "pending": None,
                "superseded": [{"thread": "thr_0"}],
            },
        ]
        self.assertEqual(chats.current(records, "thr_a"), ("thr_c", True))
        self.assertEqual(chats.current(records, "thr_c"), ("thr_c", True))
        self.assertEqual(chats.current(records, "thr_0"), ("thr_c", True))
        self.assertEqual(chats.current(records, "thr_other"), ("thr_other", False))

        records[0]["pending"] = None
        self.assertEqual(chats.current(records, "thr_a"), ("thr_c", False))

    def test_reachable_requires_auto_and_provider_support(self):
        modes = {"codex": ["auto", "full"], "claude-code": ["auto"], "acp-antigravity": ["full"]}
        bb = FakeBb(infos={
            "auto_ok": ThreadInfo("auto_ok", "codex", "auto", None, False, ""),
            "full": ThreadInfo("full", "codex", "full", None, False, ""),
            "accept": ThreadInfo("accept", "codex", "accept-edits", None, False, ""),
            "none": ThreadInfo("none", "codex", None, None, False, ""),
            "gem": ThreadInfo("gem", "acp-antigravity", "auto", None, False, ""),
            "err": ThreadInfo("err", "codex", "auto", None, False, ""),
            "unknown_p": ThreadInfo("unknown_p", "mystery", "auto", None, False, ""),
        })
        bb.fail_info.add("err")
        self.assertTrue(chats.reachable(bb, "auto_ok", modes))
        for tid in ("full", "accept", "none", "gem", "err", "unknown_p"):
            with self.subTest(tid=tid):
                self.assertFalse(chats.reachable(bb, tid, modes))

    def test_work_name_cleans_tags_and_adds_issues(self):
        self.assertEqual(
            chats.work_name("telegram: Add dark mode [eb-bridge-abc123]"),
            "Add dark mode",
        )
        self.assertEqual(chats.work_name("[replaced] Fix search", [42]), "Fix search (#42)")
        self.assertEqual(chats.work_name("Fix #42 bug", [42, 43]), "Fix #42 bug (#43)")
        self.assertEqual(chats.work_name("", [385]), "#385")
        self.assertEqual(chats.work_name(""), "Untitled chat")

    def test_work_list_contents_and_filtering(self):
        self.watch.save_record({
            "work": "w1",
            "project": "proj",
            "thread": "thr_rec",
            "issues": [10],
            "superseded": [{"thread": "thr_old"}],
            "handovers": [],
            "episode": {"key": None, "resumed_at": None, "retry_at": None},
            "pending": None,
            "stopped": False,
            "closed": False,
        })
        self.store.save_question(QuestionRecord(
            id="q1", chat="thr_q", shape="plugin", prompt="Choice?", status="open"
        ))
        rows = [
            {"id": "thr_rec", "title": "Feature A", "projectId": "proj"},
            {"id": "thr_old", "title": "telegram: Feature A [eb-bridge-111]", "projectId": "proj"},
            {"id": "thr_tg", "title": "telegram: Add filter [eb-bridge-222]", "projectId": "proj"},
            {"id": "thr_tg_arch", "title": "telegram: Old [eb-bridge-333]", "projectId": "proj",
             "archivedAt": "2026-12-01T00:00:00Z"},
            {"id": "thr_q", "title": "Computer chat", "projectId": "proj"},
            {"id": "thr_child", "title": "telegram: Role [eb-bridge-444]", "projectId": "proj",
             "parentThreadId": "thr_rec"},
            {"id": "thr_other_proj", "title": "telegram: Other [eb-bridge-555]",
             "projectId": "other"},
            {"id": "thr_plain", "title": "Just browsing", "projectId": "proj"},
        ]
        issues = [(10, "Active"), (20, "Orphan"), (30, "Backlog 1"), (31, "Backlog 2")]
        ctx = self.make_ctx(rows, issues)
        branches = "refs/heads/issue-10/active\nrefs/remotes/origin/issue-20/orphan\nrefs/heads/main\n"
        with mock.patch("orchestrator.watchdog._git", return_value=branches):
            items = chats.work_list(ctx)
        self.assertEqual(items, [
            Item("chat", "thr_rec", 10, "Feature A (#10)"),
            Item("chat", "thr_tg", None, "Add filter"),
            Item("chat", "thr_q", None, "Computer chat"),
            Item("issue", None, 20, "Issue #20: Orphan (nobody is working on it)"),
            Item("issue", None, None, "2 other open Issues"),
        ])

    def test_issue_branches_handles_missing_git(self):
        with mock.patch("orchestrator.watchdog._git", return_value=None):
            self.assertEqual(chats.issue_branches(self.root), set())

    def test_messages_render_key_notices(self):
        self.assertEqual(
            messages.text("question_closed"),
            "That question is already closed; nothing was sent",
        )
        self.assertIn("computer", messages.text("computer_only", work="W").lower())
        self.assertIn("automatic", messages.text("full_access", work="W").lower())
        self.assertIn("open question", messages.text("queued", work="W").lower())
        self.assertIn("not be resent", messages.text("uncertain").lower())
        self.assertIn("could not be confirmed", messages.text("start_unconfirmed").lower())
        self.assertIn("recovery gave up", messages.text("work_stopped", work="W").lower())


if __name__ == "__main__":
    unittest.main()
