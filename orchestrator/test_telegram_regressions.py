"""Regression tests for Issue #385 review (R1-R4) and QA (F1-F8, N1-N4) findings.

Uses real bb CLI JSON shapes recorded from read-only bb calls and feas385.md.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from orchestrator import watchdog
from orchestrator.bridge import adapters, outbound, questions, report, router, textsafety
from orchestrator.bridge.chats import Config, Context
from orchestrator.bridge.store import QuestionRecord, Store

OWNER = 42


def _real_codex_interaction(
    pint_id: str = "pint_7ae8yqcfj3",
    thread: str = "thr_exjuv4hpef",
    *,
    status: str = "pending",
    prompt: str = "Which language?",
    options: list[dict] | None = None,
) -> dict:
    opts = options if options is not None else [
        {"value": "q0o0", "label": "Python", "description": "Use Python."},
        {"value": "q0o1", "label": "Bash", "description": "Use Bash."},
    ]
    return {
        "id": pint_id,
        "threadId": thread,
        "status": status,
        "statusReason": None,
        "createdAt": 1798467031096,
        "expiresAt": 1798468831096,
        "resolvedAt": 1798467089774 if status == "resolved" else None,
        "turnId": None,
        "origin": {
            "kind": "plugin",
            "pluginId": "ask-user-question",
            "rendererId": "ask-user-question",
        },
        "payload": {
            "kind": "plugin",
            "title": "Language",
            "data": {
                "questions": [
                    {
                        "id": "q0",
                        "prompt": prompt,
                        "shortLabel": "Language",
                        "multiSelect": False,
                        "options": opts,
                        "allowFreeText": True,
                    }
                ]
            },
            "presentation": {
                "label": {"pending": "Asking a question", "completed": "Asked"},
                "icon": {"glyph": "MessageQuestion"},
            },
        },
    }


def _real_claude_interaction(
    pint_id: str = "pint_c1",
    thread: str = "thr_c1",
    *,
    status: str = "pending",
    prompt: str = "Which color?",
    options: list[dict] | None = None,
) -> dict:
    opts = options if options is not None else [
        {"value": "toolu_1:question-1:option-1", "label": "Red", "description": "Red"},
        {"value": "toolu_1:question-1:option-2", "label": "Blue", "description": "Blue"},
    ]
    return {
        "id": pint_id,
        "threadId": thread,
        "status": status,
        "expiresAt": None,
        "origin": {"kind": "provider"},
        "payload": {
            "kind": "user_question",
            "questions": [
                {
                    "id": "toolu_1:question-1",
                    "prompt": prompt,
                    "shortLabel": "Color",
                    "multiSelect": False,
                    "allowFreeText": True,
                    "required": True,
                    "options": opts,
                }
            ],
        },
    }


def _real_thread_row(
    tid: str,
    title: str = "Feature work",
    *,
    provider: str = "codex",
    parent: str | None = None,
    has_pending: bool = False,
) -> dict:
    return {
        "id": tid,
        "projectId": "proj_1",
        "environmentId": "env_1",
        "providerId": provider,
        "title": title,
        "status": "idle",
        "parentThreadId": parent,
        "archivedAt": None,
        "deletedAt": None,
        "hasPendingInteraction": has_pending,
    }


def _real_history_entry(entry_id: str, created_ms: int, text: str) -> dict:
    return {
        "id": entry_id,
        "createdAt": created_ms,
        "input": [{"type": "text", "text": text, "mentions": []}],
    }


class FakeTg:
    def __init__(self):
        self.next_id = 100
        self.sent: list[tuple[int, str, object]] = []
        self.edits: list[tuple[int, str, object]] = []
        self.button_edits: list[tuple[int, object]] = []
        self.callbacks: list[tuple[str, str | None]] = []

    def send_text(self, chat_id: int, text: str, buttons=None) -> int:
        mid = self.next_id
        self.next_id += 1
        self.sent.append((mid, text, buttons))
        return mid

    def send_file(self, chat_id: int, path: Path, caption: str) -> int:
        mid = self.next_id
        self.next_id += 1
        self.sent.append((mid, caption, str(path)))
        return mid

    def edit_text(self, chat_id: int, message_id: int, text: str, buttons=None) -> None:
        self.edits.append((message_id, text, buttons))

    def edit_buttons(self, chat_id: int, message_id: int, buttons=None) -> None:
        self.button_edits.append((message_id, buttons))

    def answer_callback(self, callback_id: str, text: str | None = None) -> bool:
        self.callbacks.append((callback_id, text))
        return True


class FakeBb:
    def __init__(self):
        self.calls: list[tuple] = []
        self.threads: dict[str, dict] = {}
        self.modes_by_thread: dict[str, str | None] = {}
        self.pending: dict[str, list[dict]] = {}
        self.interactions: dict[str, dict] = {}
        self.history: dict[str, list[dict]] = {}
        self.provider_fail = False
        self.fail_show: set[str] = set()
        self.tells: list[tuple[str, str]] = []
        self.spawns: list[tuple] = []
        self.spawn_n = 0

    def add_thread(
        self,
        tid: str,
        title: str = "Feature work",
        *,
        provider: str = "codex",
        mode: str | None = "auto",
        parent: str | None = None,
        has_pending: bool = False,
    ) -> None:
        self.threads[tid] = _real_thread_row(
            tid, title, provider=provider, parent=parent, has_pending=has_pending
        )
        self.modes_by_thread[tid] = mode

    def __call__(self, *args, prompt=None, timeout=30):
        self.calls.append(args)
        if args[:2] == ("thread", "list"):
            return list(self.threads.values())
        if args[:2] == ("provider", "list"):
            if self.provider_fail:
                raise RuntimeError("provider list failed")
            return [
                {"id": "codex", "capabilities": {"permissionModes": ["accept-edits", "auto", "full"]}},
                {"id": "claude-code", "capabilities": {"permissionModes": ["accept-edits", "auto", "full"]}},
                {"id": "acp-antigravity", "capabilities": {"permissionModes": ["accept-edits", "full"]}},
            ]
        if args[:2] == ("thread", "show"):
            tid = args[2]
            if tid in self.fail_show:
                raise RuntimeError("thread show failed")
            mode = self.modes_by_thread.get(tid)
            return {
                "thread": dict(self.threads[tid]),
                "executionOptions": None if mode is None else {"permissionMode": mode},
            }
        if args[:3] == ("thread", "interactions", "list"):
            return list(self.pending.get(args[3], []))
        if args[:3] == ("thread", "interactions", "show"):
            return self.interactions[args[3]]
        if args[:3] in (("thread", "interactions", "answer"), ("thread", "interactions", "respond")):
            return {"ok": True}
        if args[:2] == ("thread", "history"):
            return list(self.history.get(args[2], []))
        if args[:2] == ("thread", "tell"):
            self.tells.append((args[2], prompt or ""))
            return {"delivery": "sent"}
        if args[:2] == ("thread", "spawn"):
            self.spawn_n += 1
            tid = f"spawn_{self.spawn_n}"
            self.spawns.append((tid, prompt))
            self.add_thread(tid, title=f"telegram: {tid} [eb-bridge-tok{self.spawn_n}]")
            return {"id": tid}
        if args[:2] == ("pool", "status"):
            return {"accounts": [{"provider": "codex", "enabled": True, "limitWindows": []}]}
        raise AssertionError(f"unexpected bb call: {args}")


class FakeGh:
    def __init__(self, fail: bool = False):
        self.fail = fail

    def open_issues(self) -> list[tuple[int, str]]:
        if self.fail:
            raise RuntimeError("gh offline")
        return []


def _msg_update(text: str, update_id: int = 1, reply_to: int | None = None) -> dict:
    msg: dict = {
        "message_id": update_id,
        "date": int(time.time()),
        "from": {"id": OWNER},
        "chat": {"id": OWNER, "type": "private"},
        "text": text,
    }
    if reply_to is not None:
        msg["reply_to_message"] = {"message_id": reply_to}
    return {"update_id": update_id, "message": msg}


def _cb_update(data: str, update_id: int = 10, message_id: int = 100) -> dict:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cb_{update_id}",
            "from": {"id": OWNER},
            "data": data,
            "message": {
                "message_id": message_id,
                "chat": {"id": OWNER, "type": "private"},
            },
        },
    }


class BridgeRegressionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config = Config(
            token="tok",
            owner_id=OWNER,
            checkout=self.root,
            state_dir=self.root / "state",
            project="proj_1",
        )
        self.store = Store(self.config.state_dir / "telegram.db")
        self.watch = watchdog.Store(self.root / "watch")
        self.tg = FakeTg()
        self.fake_bb = FakeBb()
        self.fake_gh = FakeGh()
        self.ctx = Context(
            self.config, self.store, adapters.Bb(self.fake_bb), adapters.Gh(lambda *a: []),
            self.tg, self.watch,
        )
        self.ctx.gh = self.fake_gh

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _drain(self) -> list[tuple[int, str, object]]:
        before = len(self.tg.sent)
        outbound.drain(self.ctx)
        return self.tg.sent[before:]

    # --- R1 & F4: failed work discovery holds message and /list reports error ---
    def test_r1_f4_failed_work_lookup_holds_instead_of_spawning_and_list_reports_error(self):
        self.fake_bb.add_thread("thr_open", "telegram: Open work [eb-bridge-abc123]")
        self.fake_gh.fail = True

        outcome = router.handle(self.ctx, _msg_update("Follow-up note", update_id=1))
        self.assertEqual(outcome, "held")
        self.assertEqual(self.fake_bb.spawns, [])
        sent = self._drain()
        self.assertEqual(len(sent), 1)
        self.assertIn("Could not check open work", sent[0][1])
        buttons = sent[0][2]
        self.assertEqual([row[0][0] for row in buttons], ["Try again", "New request"])

        # /list also reports error instead of "No open work."
        self.assertEqual(router.handle(self.ctx, _msg_update("/list", update_id=2)), "work_list_failed")
        list_sent = self._drain()
        self.assertIn("Could not load open work", list_sent[0][1])
        self.assertNotIn("No open work", list_sent[0][1])

        # Once GitHub recovers, pressing "Try again" re-routes and finds the open chat.
        self.fake_gh.fail = False
        retry_cb = buttons[0][0][1]
        self.assertEqual(router.handle(self.ctx, _cb_update(retry_cb, update_id=3, message_id=sent[0][0])), "held")
        retry_sent = self._drain()
        self.assertIn("Which work is this for?", retry_sent[0][1])
        self.assertEqual(self.fake_bb.spawns, [])

        # Pressing "New request" explicitly starts a new chat even while gh fails.
        self.fake_gh.fail = True
        self.assertEqual(router.handle(self.ctx, _msg_update("Separate task", update_id=4)), "held")
        held_sent = self._drain()
        new_cb = held_sent[0][2][1][0][1]
        self.assertEqual(
            router.handle(self.ctx, _cb_update(new_cb, update_id=5, message_id=held_sent[0][0])),
            "chat_started",
        )
        self.assertEqual(len(self.fake_bb.spawns), 1)

    # --- R2: button labels validated before sending and editing keyboards ---
    def test_r2_private_button_labels_blocked_on_send_and_keyboard_edit(self):
        # Outbox send with safe text but secret / private path in button label.
        self.store.queue(
            "Open work:",
            buttons=[[("Fix C:\\Users\\alice\\.env", "pw-1")]],
            group="list_priv",
        )
        self.store.queue(
            "Pick option:",
            buttons=[[("Use sk-1234567890abcdef", "qo-1")]],
            group="opt_priv",
        )
        sent = self._drain()
        self.assertEqual(len(sent), 2)
        for _mid, text, buttons in sent:
            self.assertIn("Read it on the computer", text)
            self.assertIsNone(buttons)

        # toggle_option must never send private button labels via edit_buttons.
        q = QuestionRecord(
            id="q_priv",
            chat="thr_1",
            interaction_id="pint_p",
            question_key="q0",
            shape="plugin",
            prompt="Safe prompt?",
            status="open",
            message_id=777,
            data={
                "options": [["o0", "Safe"], ["o1", "C:\\Users\\bob\\key.pem"]],
                "multi": True,
                "option_actions": ["a0", "a1"],
                "done_action": "ad",
                "selected": [],
            },
        )
        self.store.save_question(q)
        questions.toggle_option(self.ctx, q.id, 0)
        self.assertTrue(self.tg.button_edits)
        self.assertIsNone(self.tg.button_edits[-1][1])

    # --- R3 & F5: closed report closes every question in a reported batch ---
    def test_r3_f5_closed_report_closes_all_questions_in_batch(self):
        self.fake_bb.add_thread("thr_1", "Search")
        code = report.main(
            ["question", "--work", "Search"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=(
                b'{"questions":['
                b'{"prompt":"First choice?","options":["A","B"]},'
                b'{"prompt":"Second choice?","options":["C","D"]}'
                b']}'
            ),
        )
        self.assertEqual(code, 0)
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 2)
        q1_id = self.store.message_target(sent[0][0]).question_id
        q2_id = self.store.message_target(sent[1][0]).question_id
        q1 = self.store.get_question(q1_id)
        q2 = self.store.get_question(q2_id)
        self.assertEqual(q1.report_tag, q2.report_tag)

        # Close via the single batch tag.
        self.assertEqual(
            report.main(
                ["closed", q1.report_tag],
                state_dir=self.config.state_dir,
                watch_dir=self.watch.root,
                thread="thr_1",
                bb=adapters.Bb(self.fake_bb),
            ),
            0,
        )
        questions.apply_closed_reports(self.ctx)
        self.assertEqual(self.store.get_question(q1_id).status, "closed")
        self.assertEqual(self.store.get_question(q2_id).status, "closed")

        # Replying to the second question must be refused as closed and deliver nothing.
        outcome = router.handle(self.ctx, _msg_update("C", update_id=10, reply_to=sent[1][0]))
        self.assertEqual(outcome, "question_closed")
        self.assertEqual(self.fake_bb.tells, [])

    # --- R4: closing a question cancels queued outbox rows and next_outbound checks status ---
    def test_r4_closed_question_cancels_queued_outbox_rows(self):
        self.fake_bb.add_thread("thr_1", "Outage test", has_pending=True)
        raw = _real_claude_interaction(pint_id="pint_outage", thread="thr_1")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_outage"] = raw

        # Poll during Telegram outage (do not drain).
        questions.poll_dialogs(self.ctx)
        q = self.store.open_questions()[0]
        # Question closes before drain runs.
        questions.close_question(self.ctx, q)
        self.assertEqual(self._drain(), [])

        # Even if a row is inserted directly into outbox for a closed question, next_outbound cancels it.
        self.store.queue("Stale question", buttons=[[("Red", "qo-x")]], chat="thr_1", question_id=q.id, group=q.id)
        self.assertIsNone(self.store.next_outbound())

    # --- F1: real Codex ask-user-question shape (no payload.origin) ---
    def test_f1_real_codex_interaction_shape_relayed_and_answered(self):
        # Recorded resolved interaction from bb thread interactions show pint_7ae8yqcfj3 thr_exjuv4hpef
        resolved = _real_codex_interaction(status="resolved")
        self.fake_bb.interactions["pint_7ae8yqcfj3"] = resolved
        shown = self.ctx.bb.interaction("pint_7ae8yqcfj3", "thr_exjuv4hpef")
        self.assertEqual(shown.shape, "plugin")
        self.assertEqual(shown.questions[0].prompt, "Which language?")
        self.assertEqual(shown.questions[0].options, [("q0o0", "Python"), ("q0o1", "Bash")])

        # Pending variant is polled and relayed with buttons, never "waiting for permission".
        self.fake_bb.add_thread("thr_exjuv4hpef", "Codex dialog", provider="codex", has_pending=True)
        pending = _real_codex_interaction(status="pending")
        self.fake_bb.pending["thr_exjuv4hpef"] = [pending]
        self.fake_bb.interactions["pint_7ae8yqcfj3"] = pending
        questions.poll_dialogs(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 1)
        self.assertIn("Which language?", sent[0][1])
        self.assertEqual([row[0][0] for row in sent[0][2]], ["Python", "Bash"])

        # Pressing "Bash" submits freeText with source mark and empty selected.
        bash_cb = sent[0][2][1][0][1]
        self.assertEqual(
            router.handle(self.ctx, _cb_update(bash_cb, update_id=1, message_id=sent[0][0])),
            "question_answered",
        )
        respond_calls = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "respond")]
        self.assertEqual(len(respond_calls), 1)
        self.assertIn('"selected": []', respond_calls[0][6])
        self.assertIn("Bash", respond_calls[0][6])
        self.assertIn(questions.SOURCE_MARK, respond_calls[0][6])

    # --- F2: poll_dialogs filters on hasPendingInteraction ---
    def test_f2_poll_dialogs_skips_threads_without_pending_interaction(self):
        for idx in range(50):
            self.fake_bb.add_thread(f"thr_idle_{idx}", f"Idle {idx}", has_pending=False)
        self.fake_bb.add_thread("thr_codex", "Codex chat", provider="codex", has_pending=True)
        self.fake_bb.add_thread("thr_child", "Role child", parent="thr_codex", has_pending=True)
        codex_raw = _real_codex_interaction(pint_id="pint_codex", thread="thr_codex")
        self.fake_bb.pending["thr_codex"] = [codex_raw]
        self.fake_bb.pending["thr_child"] = [
            {"id": "pint_perm", "threadId": "thr_child", "status": "pending", "payload": {"kind": "permission"}}
        ]
        self.fake_bb.interactions["pint_codex"] = codex_raw

        questions.poll_dialogs(self.ctx)
        polled = [c[3] for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "list")]
        self.assertEqual(sorted(polled), ["thr_child", "thr_codex"])
        sent = self._drain()
        self.assertEqual(len(sent), 2)

    # --- F3: relinking updates buttons/actions and binds option labels ---
    def test_f3_relink_reordered_or_replaced_options_never_submits_wrong_option(self):
        self.fake_bb.add_thread("thr_1", "Choice chat", provider="claude-code", has_pending=True)
        report.main(
            ["question", "--work", "Choice chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Pick color?","options":["Red","Blue"]}]}',
        )
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        mid, _text, old_buttons = sent[0]
        old_red_cb = old_buttons[0][0][1]

        # Linked dialog opens with REVERSED options [Blue, Red].
        reordered = _real_claude_interaction(
            pint_id="pint_rev",
            thread="thr_1",
            prompt="Pick color?",
            options=[
                {"value": "opt_b", "label": "Blue", "description": ""},
                {"value": "opt_r", "label": "Red", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [reordered]
        self.fake_bb.interactions["pint_rev"] = reordered
        questions.poll_dialogs(self.ctx)

        # Keyboard in Telegram is refreshed to [Blue, Red].
        self.assertTrue(self.tg.button_edits)
        new_buttons = self.tg.button_edits[-1][1]
        self.assertEqual([row[0][0] for row in new_buttons], ["Blue", "Red"])

        # Pressing the OLD "Red" button must NOT submit "Blue"!
        self.assertEqual(router.handle(self.ctx, _cb_update(old_red_cb, update_id=1, message_id=mid)), "ignored")
        self.assertFalse(any(c[:3] == ("thread", "interactions", "answer") for c in self.fake_bb.calls))

        # Pressing the NEW "Red" button submits "Red".
        new_red_cb = new_buttons[1][0][1]
        self.assertEqual(
            router.handle(self.ctx, _cb_update(new_red_cb, update_id=2, message_id=mid)),
            "question_answered",
        )
        answer_call = next(c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "answer"))
        self.assertIn("Red", answer_call[6])
        self.assertNotIn("Blue", answer_call[6])

    # --- F6: full-access chat's reported question sends notice only (no buttons) ---
    def test_f6_full_access_reported_question_sends_notice_only(self):
        self.fake_bb.add_thread("thr_full", "Full chat", provider="codex", mode="full")
        code = report.main(
            ["question", "--work", "Full chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_full",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Color?","options":["Red","Blue"]}]}',
        )
        self.assertEqual(code, 0)
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 1)
        self.assertIn("not using the automatic safety check", sent[0][1])
        self.assertIsNone(sent[0][2])
        self.assertEqual(self.store.open_questions(), [])
        self.assertEqual(self.store.message_target(sent[0][0]).chat, "thr_full")

        # Also: if a chat switches to full access after reporting, answering does not mark it answered.
        self.fake_bb.add_thread("thr_flip", "Flip chat", provider="codex", mode="auto")
        report.main(
            ["question", "--work", "Flip chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_flip",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Shape?","options":["Round","Square"]}]}',
        )
        outbound.deliver_reports(self.ctx)
        flip_mid = self._drain()[0][0]
        flip_q_id = self.store.message_target(flip_mid).question_id
        self.fake_bb.modes_by_thread["thr_flip"] = "full"
        self.assertEqual(
            router.handle(self.ctx, _msg_update("Round", update_id=9, reply_to=flip_mid)),
            "full_access",
        )
        self.assertEqual(self.store.get_question(flip_q_id).status, "open")

    # --- F7: recognizes real bb thread history `input` text blocks ---
    def test_f7_real_history_input_blocks_recognize_bridge_messages(self):
        self.fake_bb.add_thread("thr_1", "History test", provider="claude-code", has_pending=True)
        raw = _real_claude_interaction(pint_id="pint_h", thread="thr_1")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_h"] = raw
        questions.poll_dialogs(self.ctx)
        q = self.store.open_questions()[0]

        self.fake_bb.interactions["pint_h"] = _real_claude_interaction(
            pint_id="pint_h", thread="thr_1", status="expired"
        )
        self.fake_bb.history["thr_1"] = [
            _real_history_entry("phist_1", (q.created_at + 10) * 1000, "[telegram owner]\ncheck status"),
        ]
        res = questions.check_question(self.ctx, q.id)
        self.assertEqual(res.state, "open")
        self.assertTrue(res.expired)

        # A real non-bridge computer prompt closes it.
        self.fake_bb.history["thr_1"].append(
            _real_history_entry("phist_2", (q.created_at + 20) * 1000, "Ну давай.")
        )
        self.assertEqual(questions.check_question(self.ctx, q.id).state, "closed")

    # --- F8: permission and full-access notices are linked to their chat ---
    def test_f8_permission_and_full_access_notices_linked_to_chat(self):
        self.fake_bb.add_thread("thr_root", "Root chat", has_pending=True)
        self.fake_bb.add_thread("thr_full", "Full chat", mode="full", has_pending=True)
        self.fake_bb.add_thread("thr_child", "Child helper", parent="thr_root", has_pending=True)
        self.fake_bb.pending["thr_root"] = [
            {"id": "pint_p1", "threadId": "thr_root", "status": "pending", "payload": {"kind": "permission"}}
        ]
        self.fake_bb.pending["thr_child"] = [
            {"id": "pint_p2", "threadId": "thr_child", "status": "pending", "payload": {"kind": "permission"}}
        ]
        self.fake_bb.pending["thr_full"] = [_real_claude_interaction(pint_id="pint_f", thread="thr_full")]
        self.fake_bb.interactions["pint_f"] = self.fake_bb.pending["thr_full"][0]

        questions.poll_dialogs(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 3)
        targets = [self.store.message_target(mid).chat for mid, _t, _b in sent]
        self.assertEqual(targets, ["thr_root", "thr_full", "thr_root"])

        # Replying "yes" to permission notice routes to thr_root via tell, never spawns a new chat!
        outcome = router.handle(self.ctx, _msg_update("yes", update_id=50, reply_to=sent[0][0]))
        self.assertEqual(outcome, "sent")
        self.assertEqual(self.fake_bb.spawns, [])
        self.assertEqual(self.fake_bb.tells[0][0], "thr_root")

    # --- N1: missed untagged approval / deletion / spending / bypass wordings ---
    def test_n1_additional_approval_wordings(self):
        for prompt in (
            "Drop the old users table?",
            "Order the larger server?",
            "Get rid of old accounts?",
            "Merge PR 12 although QA failed?",
            "Заказать сервер побольше?",
        ):
            with self.subTest(prompt=prompt):
                self.assertTrue(textsafety.looks_like_approval(prompt, ["Option A", "Option B"]))

    # --- N2: refused second instance with --supervised exits 1 without stdin thread crash ---
    def test_n2_single_instance_supervised_exits_1_cleanly(self):
        script = (
            "import os, tempfile\n"
            "from pathlib import Path\n"
            "from orchestrator import watchdog\n"
            "from orchestrator.bridge import app\n"
            "from orchestrator.bridge.chats import Config\n"
            "tmp = Path(os.environ['EB_TEST_TMP'])\n"
            "cfg = Config('tok', 1, tmp, tmp, 'proj')\n"
            "app._check = lambda env: (cfg, object(), object())\n"
            "raise SystemExit(app.main(['run', '--supervised']))\n"
        )
        lock_path = self.root / "bridge.lock"
        with watchdog._exclusive(lock_path):
            env = {**os.environ, "EB_TEST_TMP": str(self.root)}
            started = time.monotonic()
            proc = subprocess.Popen(
                [sys.executable, "-B", "-c", script],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                cwd=str(Path(__file__).resolve().parents[1]),
            )
            try:
                returncode = proc.wait(timeout=10)
                stdout = proc.stdout.read()
            finally:
                if proc.stdin is not None:
                    proc.stdin.close()
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
            elapsed = time.monotonic() - started
        self.assertEqual(returncode, 1)
        self.assertIn(b"bridge: check failed: single_instance", stdout)
        # QA N3: refused second instance must not wait 30s for the lock.
        self.assertLess(elapsed, 5.0)

    # --- N3: questions longer than 4096 characters are split across Telegram messages ---
    def test_n3_long_question_is_split_under_4096_with_buttons_on_last_part(self):
        self.fake_bb.add_thread("thr_1", "Long question", provider="claude-code", has_pending=True)
        long_prompt = ("Sentence line for the owner.\n" * 200).strip()
        self.assertGreater(len(long_prompt), 4096)
        raw = _real_claude_interaction(pint_id="pint_long", thread="thr_1", prompt=long_prompt)
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_long"] = raw

        questions.poll_dialogs(self.ctx)
        sent = self._drain()
        self.assertGreater(len(sent), 1)
        for idx, (mid, text, buttons) in enumerate(sent):
            self.assertLessEqual(len(text), 4096)
            self.assertIsNotNone(self.store.message_target(mid).question_id)
            if idx < len(sent) - 1:
                self.assertIsNone(buttons)
            else:
                self.assertEqual([row[0][0] for row in buttons], ["Red", "Blue"])

    # --- N4: transient provider list failure does not send false full_access notice ---
    def test_n4_transient_provider_list_failure_defers_dialog_and_report(self):
        self.fake_bb.add_thread("thr_1", "Auto chat", provider="codex", mode="auto", has_pending=True)
        raw = _real_codex_interaction(pint_id="pint_n4", thread="thr_1")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_n4"] = raw
        report.main(
            ["question", "--work", "Auto chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Color?","options":["Red","Blue"]}]}',
        )

        # First pass fails provider list -> no false full_access notice, report kept on disk.
        self.fake_bb.provider_fail = True
        questions.poll_dialogs(self.ctx)
        outbound.deliver_reports(self.ctx)
        self.assertEqual(self._drain(), [])
        self.assertEqual(len(report.pending(self.config.state_dir)), 1)

        # Next pass succeeds -> both real dialog and reported question arrive cleanly.
        self.fake_bb.provider_fail = False
        questions.poll_dialogs(self.ctx)
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 2)
        self.assertEqual(len(report.pending(self.config.state_dir)), 0)
        for _mid, text, buttons in sent:
            self.assertNotIn("not using the automatic safety check", text)
            self.assertIsNotNone(buttons)

    # --- Round 2 / Review Blocker 1: dialog before report with shared batch tag ---
    def test_r2_blocker1_dialog_before_report_keeps_both_questions_and_ingests_missing(self):
        self.fake_bb.add_thread("thr_1", "Batch chat", provider="codex", has_pending=True)
        tag = "q-112233"
        dialog = {
            "id": "pint_batch",
            "threadId": "thr_1",
            "status": "pending",
            "statusReason": None,
            "createdAt": 1798467031096,
            "expiresAt": 1798468831096,
            "resolvedAt": None,
            "turnId": None,
            "origin": {
                "kind": "plugin",
                "pluginId": "ask-user-question",
                "rendererId": "ask-user-question",
            },
            "payload": {
                "kind": "plugin",
                "title": "Choices",
                "data": {
                    "questions": [
                        {
                            "id": "q0",
                            "prompt": f"[q:{tag}] Which layout?",
                            "shortLabel": "Layout",
                            "multiSelect": False,
                            "allowFreeText": True,
                            "options": [
                                {"value": "q0o0", "label": "Grid", "description": ""},
                                {"value": "q0o1", "label": "List", "description": ""},
                            ],
                        },
                        {
                            "id": "q1",
                            "prompt": f"[q:{tag}] Which accent?",
                            "shortLabel": "Accent",
                            "multiSelect": False,
                            "allowFreeText": True,
                            "options": [
                                {"value": "q1o0", "label": "Teal", "description": ""},
                                {"value": "q1o1", "label": "Plum", "description": ""},
                            ],
                        },
                    ]
                },
                "presentation": {
                    "label": {"pending": "Asking a question", "completed": "Asked"},
                    "icon": {"glyph": "MessageQuestion"},
                },
            },
        }
        self.fake_bb.pending["thr_1"] = [dialog]
        self.fake_bb.interactions["pint_batch"] = dialog
        questions.poll_dialogs(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 2)
        saved = self.store.find_questions_by_tag(tag)
        self.assertEqual(len(saved), 2)
        self.assertEqual(
            {(q.question_key, q.prompt) for q in saved},
            {("q0", "Which layout?"), ("q1", "Which accent?")},
        )

        # Report arriving later with both already-seen questions + one missing question
        # skips duplicates and ingests only the missing member.
        questions.ingest_report(
            self.ctx,
            "rep_batch_1",
            {
                "kind": "question",
                "thread": "thr_1",
                "work": "Batch chat",
                "question_tag": tag,
                "questions": [
                    {"prompt": "Which layout?", "options": ["Grid", "List"], "multiSelect": False},
                    {"prompt": "Which accent?", "options": ["Teal", "Plum"], "multiSelect": False},
                    {"prompt": "Which density?", "options": ["Compact", "Airy"], "multiSelect": False},
                ],
            },
        )
        sent_after = self._drain()
        self.assertEqual(len(sent_after), 1)
        self.assertIn("Which density?", sent_after[0][1])

    # --- Round 2 / QA G1: reworded dialog with shared batch tag never steals wrong question ---
    def test_g1_reworded_dialog_never_matches_by_options_or_steals_wrong_question(self):
        self.fake_bb.add_thread("thr_1", "G1 chat", provider="codex", has_pending=True)
        tag = "q-aabbcc"
        questions.ingest_report(
            self.ctx,
            "rep_g1",
            {
                "kind": "question",
                "thread": "thr_1",
                "work": "G1 chat",
                "question_tag": tag,
                "questions": [
                    {"prompt": "Which layout?", "options": ["Grid", "List"], "multiSelect": False},
                    {"prompt": "Which accent?", "options": ["Teal", "Plum"], "multiSelect": False},
                ],
            },
        )
        sent = self._drain()
        layout_mid = next(mid for mid, text, _b in sent if "Which layout?" in text)
        accent_mid = next(mid for mid, text, _b in sent if "Which accent?" in text)

        # Dialog rewords the accent question while keeping its options [Teal, Plum].
        reworded = _real_codex_interaction(
            pint_id="pint_g1",
            thread="thr_1",
            prompt=f"[q:{tag}] Choose accent colour",
            options=[
                {"value": "q0o0", "label": "Teal", "description": ""},
                {"value": "q0o1", "label": "Plum", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [reworded]
        self.fake_bb.interactions["pint_g1"] = reworded
        questions.poll_dialogs(self.ctx)

        layout_q = self.store.get_question(self.store.message_target(layout_mid).question_id)
        accent_q = self.store.get_question(self.store.message_target(accent_mid).question_id)
        self.assertIsNone(layout_q.interaction_id)
        # Same options are not enough: the reworded question is sent as a new one.
        self.assertIsNone(accent_q.interaction_id)
        self.assertEqual(
            [q.prompt for q in self.store.find_questions_by_interaction("pint_g1")],
            ["Choose accent colour"],
        )

        # Replying "Grid" to the layout message goes via tell (reported), NEVER submits as accent answer.
        self.assertEqual(router.handle(self.ctx, _msg_update("Grid", update_id=1, reply_to=layout_mid)), "sent")
        self.assertFalse(any(c[:3] == ("thread", "interactions", "respond") for c in self.fake_bb.calls))
        self.assertEqual(len(self.fake_bb.tells), 1)
        self.assertIn("Grid", self.fake_bb.tells[0][1])

        # Also: a reworded question whose options match neither creates a new question instead of stealing.
        unrelated = _real_codex_interaction(
            pint_id="pint_g1_new",
            thread="thr_1",
            prompt=f"[q:{tag}] Choose font?",
            options=[
                {"value": "q0o0", "label": "Serif", "description": ""},
                {"value": "q0o1", "label": "Sans", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [reworded, unrelated]
        self.fake_bb.interactions["pint_g1_new"] = unrelated
        questions.poll_dialogs(self.ctx)
        self.assertEqual(len(self.store.find_questions_by_interaction("pint_g1_new")), 1)
        self.assertEqual(self.store.find_questions_by_interaction("pint_g1_new")[0].prompt, "Choose font?")

    # --- Round 3: questions with identical options are never confused ---
    def _layout_report(self) -> str:
        code = report.main(
            ["question", "--work", "Layout chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=(
                b'{"questions":[{"prompt":"Mobile layout?","options":["Grid","List"]},'
                b'{"prompt":"Desktop layout?","options":["Grid","List"]}]}'
            ),
        )
        self.assertEqual(code, 0)
        return report.pending(self.config.state_dir)[0][1]["question_tag"]

    def _layout_dialog(self, tag: str, prompt: str) -> None:
        raw = _real_codex_interaction(
            pint_id="pint_layout",
            thread="thr_1",
            prompt=f"[q:{tag}] {prompt}",
            options=[
                {"value": "q0o0", "label": "Grid", "description": ""},
                {"value": "q0o1", "label": "List", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_layout"] = raw
        questions.poll_dialogs(self.ctx)

    def _assert_desktop_answer_only_reaches_desktop(self, sent: list) -> None:
        self.assertEqual(len(sent), 2)
        mobile = next(mid for mid, text, _b in sent if "Mobile layout?" in text)
        desktop = next(mid for mid, text, _b in sent if "Desktop layout?" in text)
        router.handle(self.ctx, _msg_update("Grid", update_id=1, reply_to=mobile))
        self.assertFalse(any(c[:3] == ("thread", "interactions", "respond") for c in self.fake_bb.calls))
        router.handle(self.ctx, _msg_update("List", update_id=2, reply_to=desktop))
        responds = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "respond")]
        self.assertEqual(len(responds), 1)
        self.assertIn("List", str(responds[0]))
        self.assertNotIn("Grid", str(responds[0]))

    def test_r3_identical_options_dialog_before_report(self):
        self.fake_bb.add_thread("thr_1", "Layout chat", has_pending=True)
        tag = self._layout_report()
        self._layout_dialog(tag, "Desktop layout?")
        outbound.deliver_reports(self.ctx)
        self._assert_desktop_answer_only_reaches_desktop(self._drain())

    def test_r3_identical_options_report_before_dialog(self):
        self.fake_bb.add_thread("thr_1", "Layout chat", has_pending=True)
        tag = self._layout_report()
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self._layout_dialog(tag, "Desktop layout?")
        self.assertEqual(self._drain(), [])
        self._assert_desktop_answer_only_reaches_desktop(sent)

    def test_r3_reworded_question_after_answer_never_takes_the_other_one(self):
        self.fake_bb.add_thread("thr_1", "Layout chat", has_pending=True)
        tag = self._layout_report()
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        mobile = next(mid for mid, text, _b in sent if "Mobile layout?" in text)
        desktop = next(mid for mid, text, _b in sent if "Desktop layout?" in text)
        router.handle(self.ctx, _msg_update("Grid", update_id=1, reply_to=mobile))
        self._layout_dialog(tag, "Layout on phones?")
        other = self.store.get_question(self.store.message_target(desktop).question_id)
        self.assertIsNone(other.interaction_id)
        self.assertEqual(len(self._drain()), 1)

    # --- Round 4: a wording match never overrides an explicit report tag ---
    def _report_one(self, prompt: str) -> str:
        code = report.main(
            ["question", "--work", "Layout chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=f'{{"questions":[{{"prompt":"{prompt}","options":["Grid","List"]}}]}}'.encode(),
        )
        self.assertEqual(code, 0)
        tags = [data["question_tag"] for _path, data in report.pending(self.config.state_dir)]
        return tags[-1]

    def _assert_only_desktop_tag_is_submitted(self, sent: list, desktop_tag: str) -> None:
        records = {mid: self.store.get_question(self.store.message_target(mid).question_id) for mid, _t, _b in sent}
        linked = self.store.find_questions_by_interaction("pint_layout")
        self.assertEqual([q.report_tag for q in linked], [desktop_tag])
        other = next(mid for mid, q in records.items() if q.report_tag != desktop_tag)
        router.handle(self.ctx, _msg_update("Grid", update_id=1, reply_to=other))
        self.assertFalse(any(c[:3] == ("thread", "interactions", "respond") for c in self.fake_bb.calls))

    def test_r4_other_tag_wording_report_before_dialog(self):
        self.fake_bb.add_thread("thr_1", "Layout chat", has_pending=True)
        self._report_one("Which layout?")
        desktop_tag = self._report_one("Desktop layout?")
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self._layout_dialog(desktop_tag, "Which layout?")
        self.assertEqual(self._drain(), [])
        self._assert_only_desktop_tag_is_submitted(sent, desktop_tag)

    def test_r4_other_tag_wording_dialog_before_report(self):
        self.fake_bb.add_thread("thr_1", "Layout chat", has_pending=True)
        self._report_one("Which layout?")
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        desktop_tag = self._report_one("Desktop layout?")
        self._layout_dialog(desktop_tag, "Which layout?")
        outbound.deliver_reports(self.ctx)
        sent += self._drain()
        self.assertEqual(len(sent), 2)
        self._assert_only_desktop_tag_is_submitted(sent, desktop_tag)

    # --- Round 2 / QA G2: failed thread show defers report and dialog instead of dropping ---
    def test_g2_failed_thread_show_defers_report_and_dialog_without_false_notice(self):
        self.fake_bb.add_thread("thr_1", "Auto chat", provider="codex", mode="auto", has_pending=True)
        raw = _real_codex_interaction(pint_id="pint_g2", thread="thr_1")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_g2"] = raw
        report.main(
            ["question", "--work", "Auto chat"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Color?","options":["Red","Blue"]}]}',
        )

        # First pass fails thread show -> no false full_access notice, report stays queued on disk.
        self.fake_bb.fail_show.add("thr_1")
        questions.poll_dialogs(self.ctx)
        outbound.deliver_reports(self.ctx)
        self.assertEqual(self._drain(), [])
        self.assertEqual(len(report.pending(self.config.state_dir)), 1)

        # Next pass recovers -> both dialog and reported question arrive cleanly.
        self.fake_bb.fail_show.clear()
        questions.poll_dialogs(self.ctx)
        outbound.deliver_reports(self.ctx)
        sent = self._drain()
        self.assertEqual(len(sent), 2)
        self.assertEqual(len(report.pending(self.config.state_dir)), 0)
        for _mid, text, buttons in sent:
            self.assertNotIn("not using the automatic safety check", text)
            self.assertIsNotNone(buttons)

    # --- Round 2 / Review Blocker 2 & QA N1: closing a split long question stays <= 4096 and clears buttons ---
    def test_r2_blocker2_n1_closing_long_question_bounds_edit_and_clears_buttons_on_error(self):
        self.fake_bb.add_thread("thr_1", "Long close", provider="claude-code", has_pending=True)
        long_prompt = ("Long line for the owner to read.\n" * 180).strip()
        self.assertGreater(len(long_prompt), 4096)
        raw = _real_claude_interaction(pint_id="pint_lclose", thread="thr_1", prompt=long_prompt)
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_lclose"] = raw
        questions.poll_dialogs(self.ctx)
        sent = self._drain()
        q = self.store.open_questions()[0]
        self.assertEqual(q.message_id, sent[-1][0])

        questions.close_question(self.ctx, q)
        self.assertEqual(len(self.tg.edits), 1)
        edit_mid, edit_text, edit_buttons = self.tg.edits[0]
        self.assertEqual(edit_mid, sent[-1][0])
        self.assertLessEqual(len(edit_text), 4096)
        self.assertIn("(Closed.)", edit_text)
        self.assertIsNone(edit_buttons)

        # Also test edit_text failing -> falls back to edit_buttons(..., None).
        raw2 = _real_claude_interaction(pint_id="pint_lclose2", thread="thr_1", prompt="x" * 4090)
        self.fake_bb.pending["thr_1"] = [raw2]
        self.fake_bb.interactions["pint_lclose2"] = raw2
        questions.poll_dialogs(self.ctx)
        self._drain()
        q2 = self.store.open_questions()[0]
        original_edit = self.tg.edit_text
        try:
            def fail_edit(*args, **kwargs):
                raise OSError("telegram edit failed")

            self.tg.edit_text = fail_edit
            questions.close_question(self.ctx, q2)
        finally:
            self.tg.edit_text = original_edit
        self.assertTrue(self.tg.button_edits)
        self.assertEqual(self.tg.button_edits[-1], (q2.message_id, None))

    # --- Round 2 / QA N2: failed provider list / thread show on button press keeps button usable ---
    def test_n2_round2_failed_provider_list_on_button_press_keeps_button_active(self):
        self.fake_bb.add_thread("thr_1", "Btn chat", provider="codex", mode="auto", has_pending=True)
        raw = _real_codex_interaction(pint_id="pint_btn", thread="thr_1")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_btn"] = raw
        questions.poll_dialogs(self.ctx)
        mid, _text, buttons = self._drain()[0]
        python_cb = buttons[0][0][1]

        # provider list fails during button press -> unreadable notice, NOT full_access, button stays active.
        self.fake_bb.provider_fail = True
        outcome = router.handle(self.ctx, _cb_update(python_cb, update_id=1, message_id=mid))
        self.assertEqual(outcome, "question_unreadable")
        notice = self._drain()[0][1]
        self.assertNotIn("not using the automatic safety check", notice)
        self.assertFalse(self.store.get_action(python_cb).used)

        # Once provider list recovers, pressing the SAME button submits cleanly.
        self.fake_bb.provider_fail = False
        outcome2 = router.handle(self.ctx, _cb_update(python_cb, update_id=2, message_id=mid))
        self.assertEqual(outcome2, "question_answered")
        respond_calls = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "respond")]
        self.assertEqual(len(respond_calls), 1)
        self.assertIn("Python", respond_calls[0][6])

        # Also check _deliver_tell reports chat_unreadable (not full_access) on failed thread show.
        self.store.map_message(999, "thr_1", preview="Chat note")
        self.fake_bb.fail_show.add("thr_1")
        self.assertEqual(router.handle(self.ctx, _msg_update("hello", update_id=3, reply_to=999)), "chat_unreadable")
        tell_notice = self._drain()[0][1]
        self.assertNotIn("not using the automatic safety check", tell_notice)

    # --- Issue #395: atomic ingest_report rollback on mid-write crash ---
    def test_issue_395_ingest_report_rolls_back_atomically_on_mid_write_crash(self):
        self.fake_bb.add_thread("thr_1", "Atomic work", provider="codex", mode="auto")
        payload = {
            "id": "rep-crash-1",
            "kind": "question",
            "thread": "thr_1",
            "work": "Atomic work",
            "question_tag": "q-112233",
            "questions": [
                {"prompt": "First question?", "options": ["A", "B"], "multiSelect": False},
                {"prompt": "Second question?", "options": ["C", "D"], "multiSelect": False},
            ],
        }
        original_queue = self.store.queue_once
        calls = 0

        def crash_on_second_queue(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("simulated mid-ingest crash")
            return original_queue(*args, **kwargs)

        self.store.queue_once = crash_on_second_queue
        try:
            with self.assertRaises(RuntimeError):
                questions.ingest_report(self.ctx, "rep-crash-1", payload)
        finally:
            self.store.queue_once = original_queue

        # Crash rolled back the once-key, all QuestionRecord rows, option actions, and queued rows.
        self.assertFalse(self.store.has_once("report:rep-crash-1"))
        self.assertEqual(self.store.open_questions("thr_1"), [])
        self.assertIsNone(self.store.next_outbound())
        self.assertEqual(self.store._value("SELECT COUNT(*) FROM actions"), 0)

        # Retry after recovery ingests the complete batch cleanly.
        self.assertTrue(questions.ingest_report(self.ctx, "rep-crash-1", payload))
        self.assertTrue(self.store.has_once("report:rep-crash-1"))
        self.assertEqual(len(self.store.open_questions("thr_1")), 2)
        sent = self._drain()
        self.assertEqual(len(sent), 2)

    # --- Issue #395: closed_tag is isolated per chat ---
    def test_issue_395_closed_tag_is_isolated_per_chat(self):
        self.fake_bb.add_thread("thr_a", "Chat A", provider="codex", mode="auto")
        self.fake_bb.add_thread("thr_b", "Chat B", provider="codex", mode="auto")
        shared_tag = "q-aabbcc"
        rep_a = {
            "id": "rep-a1",
            "kind": "question",
            "thread": "thr_a",
            "work": "Chat A",
            "question_tag": shared_tag,
            "questions": [{"prompt": "Question A?", "options": ["Yes A", "No A"], "multiSelect": False}],
        }
        rep_b = {
            "id": "rep-b1",
            "kind": "question",
            "thread": "thr_b",
            "work": "Chat B",
            "question_tag": shared_tag,
            "questions": [{"prompt": "Question B?", "options": ["Yes B", "No B"], "multiSelect": False}],
        }
        self.assertTrue(questions.ingest_report(self.ctx, "rep-a1", rep_a))
        self.assertTrue(questions.ingest_report(self.ctx, "rep-b1", rep_b))
        self._drain()

        # Close the shared tag in Chat A only (through real report.main).
        rc = report.main(
            ["closed", shared_tag],
            state_dir=self.config.state_dir,
            watch_dir=self.root / "watch",
            thread="thr_a",
            bb=self.ctx.bb,
        )
        self.assertEqual(rc, 0)
        questions.apply_closed_reports(self.ctx)

        self.assertEqual(self.store.open_questions("thr_a"), [])
        open_b = self.store.open_questions("thr_b")
        self.assertEqual(len(open_b), 1)
        self.assertEqual(open_b[0].prompt, "Question B?")
        # Chat B's question remains answerable via Telegram.
        outcome = router.handle(
            self.ctx,
            _msg_update("My answer B", update_id=901, reply_to=open_b[0].message_id),
        )
        self.assertEqual(outcome, "sent")
        self.assertEqual(self.store.open_questions("thr_b"), [])

        # A follow-up report with the same tag is suppressed in Chat A, but accepted in Chat B.
        rep_a2 = {**rep_a, "id": "rep-a2", "questions": [{"prompt": "After close A?", "options": [], "multiSelect": False}]}
        rep_b2 = {**rep_b, "id": "rep-b2", "questions": [{"prompt": "After close B?", "options": [], "multiSelect": False}]}
        self.assertTrue(questions.ingest_report(self.ctx, "rep-a2", rep_a2))
        self.assertTrue(questions.ingest_report(self.ctx, "rep-b2", rep_b2))
        self.assertEqual(self.store.open_questions("thr_a"), [])
        open_b2 = self.store.open_questions("thr_b")
        self.assertEqual(len(open_b2), 1)
        self.assertEqual(open_b2[0].prompt, "After close B?")


        # Also test relinked report -> dialog -> answered -> follow-up report with same tag in Chat B.
        raw_b = _real_codex_interaction(
            pint_id="pint_b_relink",
            thread="thr_b",
            prompt=f"After close B? [q:{shared_tag}]",
        )
        self.fake_bb.pending["thr_b"] = [raw_b]
        self.fake_bb.interactions["pint_b_relink"] = raw_b
        self.fake_bb.threads["thr_b"]["hasPendingInteraction"] = True
        questions.poll_dialogs(self.ctx)
        self._drain()
        relinked = self.store.open_questions("thr_b")[0]
        self.assertEqual(relinked.shape, "plugin")
        self.assertTrue((relinked.data or {}).get("from_report"))
        questions.close_question(self.ctx, relinked)

        rep_b3 = {**rep_b, "id": "rep-b3", "questions": [{"prompt": "Third question B?", "options": [], "multiSelect": False}]}
        self.assertTrue(questions.ingest_report(self.ctx, "rep-b3", rep_b3))
        open_b3 = self.store.open_questions("thr_b")
        self.assertEqual(len(open_b3), 1)
        self.assertEqual(open_b3[0].prompt, "Third question B?")


if __name__ == "__main__":
    unittest.main()
