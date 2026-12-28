"""Tests for dialog polling, safety rules, partial answers and stale checks."""

from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest

from orchestrator import watchdog
from orchestrator.bridge import adapters, outbound, questions, report
from orchestrator.bridge.chats import Config, Context
from orchestrator.bridge.store import Row, Store


def _claude_interaction(
    pint_id: str = "pint_c1",
    thread: str = "thr_1",
    prompt: str = "Which color?",
    options: list[dict] | None = None,
    *,
    status: str = "pending",
    multi: bool = False,
    free_text: bool = True,
    required: bool = True,
    extra_questions: list[dict] | None = None,
) -> dict:
    opts = options if options is not None else [
        {"value": "toolu_1:question-1:option-1", "label": "Red", "description": "Warm tone"},
        {"value": "toolu_1:question-1:option-2", "label": "Blue", "description": "Cool tone"},
    ]
    qs = [
        {
            "id": "toolu_1:question-1",
            "prompt": prompt,
            "shortLabel": "Color",
            "multiSelect": multi,
            "allowFreeText": free_text,
            "required": required,
            "options": opts,
        }
    ]
    if extra_questions:
        qs.extend(extra_questions)
    return {
        "id": pint_id,
        "threadId": thread,
        "status": status,
        "origin": {"kind": "provider"},
        "payload": {"kind": "user_question", "questions": qs},
    }


def _codex_interaction(
    pint_id: str = "pint_x1",
    thread: str = "thr_2",
    prompt: str = "Which layout?",
    options: list[dict] | None = None,
    *,
    status: str = "pending",
    multi: bool = False,
    free_text: bool = True,
) -> dict:
    opts = options if options is not None else [
        {"value": "q0o0", "label": "Compact", "description": "Dense cards"},
        {"value": "q0o1", "label": "Spacious", "description": "Wide cards"},
    ]
    return {
        "id": pint_id,
        "threadId": thread,
        "status": status,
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
            "title": "Layout choice",
            "data": {
                "questions": [
                    {
                        "id": "q0",
                        "prompt": prompt,
                        "shortLabel": "Layout",
                        "multiSelect": multi,
                        "allowFreeText": free_text,
                        "options": opts,
                    }
                ]
            },
            "presentation": {
                "label": {"pending": "Asking a question", "completed": "Asked"},
                "icon": {"glyph": "MessageQuestion"},
            },
        },
    }


FAKE_KEY = "-".join(("sk", "1234567890abcdef"))  # made up, built so scanners skip it


class FakeTg:
    def __init__(self):
        self.next_id = 100
        self.sent: list[tuple[int, str, object]] = []
        self.edits: list[tuple[int, str, object]] = []
        self.button_edits: list[tuple[int, object]] = []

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


class FakeBb:
    def __init__(self):
        self.calls: list[tuple] = []
        self.threads: list[dict] = []
        self.info: dict[str, dict] = {}
        self.pending: dict[str, list[dict]] = {}
        self.interactions: dict[str, dict] = {}
        self.history: dict[str, list[dict]] = {}
        self.history_error: Exception | None = None
        self.answer_error: Exception | None = None
        self.modes: list[dict] = [
            {"id": "claude-code", "capabilities": {"permissionModes": ["auto", "full"]}},
            {"id": "codex", "capabilities": {"permissionModes": ["auto", "full"]}},
            {"id": "acp-antigravity", "capabilities": {"permissionModes": ["full"]}},
        ]

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("thread", "list"):
            return list(self.threads)
        if args[:2] == ("provider", "list"):
            return list(self.modes)
        if args[:2] == ("thread", "show"):
            return self.info[args[2]]
        if args[:3] == ("thread", "interactions", "list"):
            return list(self.pending.get(args[3], []))
        if args[:3] == ("thread", "interactions", "show"):
            return self.interactions[args[3]]
        if args[:3] == ("thread", "interactions", "answer"):
            if self.answer_error is not None:
                raise self.answer_error
            return {"ok": True}
        if args[:3] == ("thread", "interactions", "respond"):
            if self.answer_error is not None:
                raise self.answer_error
            return {"ok": True}
        if args[:2] == ("thread", "history"):
            if self.history_error is not None:
                raise self.history_error
            return list(self.history.get(args[2], []))
        raise AssertionError(f"unexpected call: {args}")

    def add_thread(
        self,
        tid: str,
        title: str = "Feature work",
        *,
        provider: str = "claude-code",
        mode: str | None = "auto",
        parent: str | None = None,
        archived: bool = False,
    ) -> None:
        row = {
            "id": tid,
            "title": title,
            "providerId": provider,
            "parentThreadId": parent,
            "projectId": "proj_1",
            "archivedAt": "2026-12-28T00:00:00Z" if archived else None,
        }
        self.threads = [t for t in self.threads if t["id"] != tid] + [row]
        self.info[tid] = {
            "thread": row,
            "executionOptions": None if mode is None else {"permissionMode": mode},
        }


class QuestionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.config = Config(
            token="tok",
            owner_id=42,
            checkout=root,
            state_dir=root / "state",
            project="proj_1",
        )
        self.store = Store(self.config.state_dir / "telegram.db")
        self.watch = watchdog.Store(root / "watch")
        self.tg = FakeTg()
        self.fake_bb = FakeBb()
        self.ctx = Context(
            self.config, self.store, adapters.Bb(self.fake_bb), adapters.Gh(lambda *a: []),
            self.tg, self.watch,
        )

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _reopen(self) -> Context:
        self.store.close()
        self.store = Store(self.config.state_dir / "telegram.db")
        self.ctx = Context(
            self.config, self.store, adapters.Bb(self.fake_bb), adapters.Gh(lambda *a: []),
            self.tg, self.watch,
        )
        return self.ctx

    def _deliver_design(self, thread: str, design_id: str) -> None:
        group = f"design:{design_id}"
        self.store.queue("Design 1/1: home.png", chat=thread, group=group)
        outbound.drain(self.ctx)

    def test_claude_and_codex_dialogs_end_to_end_source_first_no_choice_values(self):
        self.fake_bb.add_thread("thr_1", "Color picker", provider="claude-code")
        self.fake_bb.add_thread("thr_2", "Card layout", provider="codex")
        c_raw = _claude_interaction()
        x_raw = _codex_interaction()
        self.fake_bb.pending["thr_1"] = [c_raw]
        self.fake_bb.pending["thr_2"] = [x_raw]
        self.fake_bb.interactions["pint_c1"] = c_raw
        self.fake_bb.interactions["pint_x1"] = x_raw

        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)

        self.assertEqual(len(self.tg.sent), 2)
        mid1, text1, buttons1 = self.tg.sent[0]
        self.assertIn("Color picker", text1)
        self.assertIn("Which color?", text1)
        self.assertEqual([row[0][0] for row in buttons1], ["Red", "Blue"])
        mid2, text2, buttons2 = self.tg.sent[1]
        self.assertIn("Card layout", text2)
        self.assertEqual([row[0][0] for row in buttons2], ["Compact", "Spacious"])

        q1 = self.store.get_question(self.store.message_target(mid1).question_id)
        q2 = self.store.get_question(self.store.message_target(mid2).question_id)
        self.assertEqual(questions.submit_answer(self.ctx, q1.id, "Red").outcome, "submitted")
        self.assertEqual(questions.submit_answer(self.ctx, q2.id, "Spacious").outcome, "submitted")

        answer_calls = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "answer")]
        respond_calls = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "respond")]
        self.assertEqual(len(answer_calls), 1)
        self.assertEqual(len(respond_calls), 1)
        self.assertNotIn("--choice", answer_calls[0])
        self.assertIn(questions.SOURCE_MARK, answer_calls[0][6])
        self.assertNotIn("toolu_1:question-1:option-1", " ".join(answer_calls[0]))
        self.assertIn(questions.SOURCE_MARK, respond_calls[0][6])
        self.assertIn('"selected": []', respond_calls[0][6])
        self.assertNotIn("q0o1", respond_calls[0][6])

    def test_multi_select_toggle_and_done_and_partial_answers(self):
        self.fake_bb.add_thread("thr_1", "Theme builder")
        extra = {
            "id": "toolu_1:question-2",
            "prompt": "Header style?",
            "shortLabel": "Header",
            "multiSelect": False,
            "allowFreeText": True,
            "required": True,
            "options": [
                {"value": "opt_a", "label": "Minimal", "description": ""},
                {"value": "opt_b", "label": "Tall", "description": ""},
            ],
        }
        raw = _claude_interaction(
            prompt="Pick accents",
            multi=True,
            extra_questions=[extra],
        )
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_c1"] = raw

        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 2)
        q_multi = self.store.get_question(self.store.message_target(self.tg.sent[0][0]).question_id)
        q_second = self.store.get_question(self.store.message_target(self.tg.sent[1][0]).question_id)

        toggled = questions.toggle_option(self.ctx, q_multi.id, 1)
        self.assertEqual(toggled.data["selected"], [1])
        self.assertTrue(self.tg.button_edits[-1][1][1][0][0].startswith("✓ "))

        first_res = questions.submit_answer(
            self.ctx, q_multi.id, questions.selected_labels(toggled)
        )
        self.assertEqual(first_res.outcome, "partial")
        self.assertFalse(any(c[:3] == ("thread", "interactions", "answer") for c in self.fake_bb.calls))

        second_res = questions.submit_answer(self.ctx, q_second.id, "Minimal")
        self.assertEqual(second_res.outcome, "submitted")
        answer_calls = [c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "answer")]
        self.assertEqual(len(answer_calls), 1)
        joined = " ".join(answer_calls[0])
        self.assertEqual(joined.count(questions.SOURCE_MARK), 2)
        self.assertIn("Blue", joined)
        self.assertIn("Minimal", joined)

    def test_approval_owner_only_no_free_text_and_unmatched_design_blocked(self):
        self.fake_bb.add_thread("thr_1", "Billing work")
        cases = [
            ("pint_a", "Should I run this migration?", None, True),
            (
                "pint_b",
                "Pick one",
                [{"value": "y", "label": "Yes", "description": ""}, {"value": "n", "label": "No", "description": ""}],
                True,
            ),
            ("pint_c", "[owner-only] Which color?", None, True),
            ("pint_d", "Which border?", None, False),
            ("pint_e", "[design:d-abcdef] Approve this screen?", [{"value": "y", "label": "Approve", "description": ""}, {"value": "n", "label": "Send back", "description": ""}], True),
        ]
        for pid, prompt, opts, free in cases:
            raw = _claude_interaction(pint_id=pid, prompt=prompt, options=opts, free_text=free)
            self.fake_bb.pending["thr_1"] = [raw]
            self.fake_bb.interactions[pid] = raw
            questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)

        self.assertEqual(len(self.tg.sent), len(cases))
        for mid, text, buttons in self.tg.sent:
            self.assertIsNone(buttons)
            self.assertIn("only on the computer", text)
            self.assertNotIn("[owner-only]", text)
            self.assertNotIn("[design:", text)
            q = self.store.get_question(self.store.message_target(mid).question_id)
            self.assertTrue(q.computer_only)
            self.assertEqual(questions.submit_answer(self.ctx, q.id, "Red").outcome, "computer_only")
        self.assertFalse(any(c[:3] == ("thread", "interactions", "answer") for c in self.fake_bb.calls))

    def test_delivered_design_allows_one_question_and_ordinary_question_works(self):
        self.fake_bb.add_thread("thr_1", "Home redesign")
        self.fake_bb.add_thread("thr_other", "Other chat")
        self._deliver_design("thr_1", "d-112233")

        # Wrong chat cannot use thr_1's design id.
        wrong = _claude_interaction(
            pint_id="pint_wrong",
            thread="thr_other",
            prompt="[design:d-112233] Approve this screen?",
            options=[
                {"value": "a", "label": "Approve", "description": ""},
                {"value": "b", "label": "Send back", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_other"] = [wrong]
        self.fake_bb.interactions["pint_wrong"] = wrong
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        wrong_q = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.assertTrue(wrong_q.computer_only)

        # Same chat can use it once.
        first = _claude_interaction(
            pint_id="pint_ok",
            thread="thr_1",
            prompt="[design:d-112233] Approve this screen?",
            options=[
                {"value": "a", "label": "Approve", "description": ""},
                {"value": "b", "label": "Send back", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [first]
        self.fake_bb.interactions["pint_ok"] = first
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        mid_ok, text_ok, buttons_ok = self.tg.sent[-1]
        self.assertNotIn("[design:", text_ok)
        self.assertIsNotNone(buttons_ok)
        ok_q = self.store.get_question(self.store.message_target(mid_ok).question_id)
        self.assertFalse(ok_q.computer_only)
        self.assertEqual(questions.submit_answer(self.ctx, ok_q.id, "Approve").outcome, "submitted")

        # Reusing the same design id on a second question fails closed.
        reuse = _claude_interaction(
            pint_id="pint_reuse",
            thread="thr_1",
            prompt="[design:d-112233] Approve the next screen?",
            options=[
                {"value": "a", "label": "Approve", "description": ""},
                {"value": "b", "label": "Send back", "description": ""},
            ],
        )
        self.fake_bb.pending["thr_1"] = [reuse]
        self.fake_bb.interactions["pint_reuse"] = reuse
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        reuse_q = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.assertTrue(reuse_q.computer_only)
        self.assertIsNone(self.tg.sent[-1][2])

        # Ordinary product question is submitted normally.
        ordinary = _claude_interaction(pint_id="pint_prod", thread="thr_1", prompt="Which color?")
        self.fake_bb.pending["thr_1"] = [ordinary]
        self.fake_bb.interactions["pint_prod"] = ordinary
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        prod_q = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.assertFalse(prod_q.computer_only)
        self.assertEqual(questions.submit_answer(self.ctx, prod_q.id, "Blue").outcome, "submitted")

    def test_relink_same_prompt_and_tag_and_no_resend_after_restart(self):
        self.fake_bb.add_thread("thr_1", "Layout work")
        raw1 = _claude_interaction(pint_id="pint_1", prompt="[q:q-abc123] Which color?")
        self.fake_bb.pending["thr_1"] = [raw1]
        self.fake_bb.interactions["pint_1"] = raw1
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertNotIn("[q:", self.tg.sent[0][1])

        # Restart and poll again with same dialog -> no resend.
        self._reopen()
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)

        # New dialog with same chat and prompt -> re-linked, not re-sent.
        raw2 = _claude_interaction(pint_id="pint_2", prompt="Which color?")
        self.fake_bb.pending["thr_1"] = [raw2]
        self.fake_bb.interactions["pint_2"] = raw2
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        linked = self.store.find_questions_by_interaction("pint_2")
        self.assertEqual(len(linked), 1)
        self.assertEqual(linked[0].report_tag, "q-abc123")

    def test_answered_reported_question_is_not_resent_as_dialog(self):
        self.fake_bb.add_thread("thr_1", "Search feature")
        code = report.main(
            ["question", "--work", "Search feature"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
            stdin_bytes=b'{"questions":[{"prompt":"Sort order?","options":["Newest","Oldest"]}]}',
        )
        self.assertEqual(code, 0)
        outbound.deliver_reports(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        q = self.store.get_question(self.store.message_target(self.tg.sent[0][0]).question_id)
        self.assertIsNotNone(q.report_tag)
        self.assertEqual(questions.submit_answer(self.ctx, q.id, "Newest").outcome, "reported")

        tagged = _claude_interaction(pint_id="pint_after", prompt=f"[q:{q.report_tag}] Sort order?")
        self.fake_bb.pending["thr_1"] = [tagged]
        self.fake_bb.interactions["pint_after"] = tagged
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)

    def test_stale_checks_computer_answer_closed_report_archive_and_expired(self):
        self.fake_bb.add_thread("thr_1", "Onboarding")
        raw = _claude_interaction(pint_id="pint_1", prompt="[q:q-dead01] Which color?")
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_1"] = raw
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q = self.store.get_question(self.store.message_target(self.tg.sent[0][0]).question_id)

        # Open while pending.
        self.assertEqual(questions.check_question(self.ctx, q.id).state, "open")

        # Resolved on computer -> closed and message edited.
        self.fake_bb.interactions["pint_1"] = _claude_interaction(pint_id="pint_1", status="resolved")
        res = questions.check_question(self.ctx, q.id)
        self.assertEqual(res.state, "closed")
        self.assertTrue(self.tg.edits)
        self.assertIsNone(self.tg.edits[-1][2])

        # Closed report closes an open question.
        raw2 = _claude_interaction(pint_id="pint_2", prompt="[q:q-beef02] Which size?")
        self.fake_bb.pending["thr_1"] = [raw2]
        self.fake_bb.interactions["pint_2"] = raw2
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q2 = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        report.main(
            ["closed", "q-beef02"],
            state_dir=self.config.state_dir,
            watch_dir=self.watch.root,
            thread="thr_1",
            bb=adapters.Bb(self.fake_bb),
        )
        self.assertEqual(questions.check_question(self.ctx, q2.id).state, "closed")

        # Expired dialog stays open when history only has older or bridge prompts.
        raw3 = _claude_interaction(pint_id="pint_3", prompt="Which font?")
        self.fake_bb.pending["thr_1"] = [raw3]
        self.fake_bb.interactions["pint_3"] = raw3
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q3 = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.fake_bb.interactions["pint_3"] = _claude_interaction(pint_id="pint_3", status="expired")
        self.fake_bb.history["thr_1"] = [
            {
                "id": "phist_1",
                "createdAt": (q3.created_at - 10) * 1000,
                "input": [{"type": "text", "text": "older prompt", "mentions": []}],
            },
            {
                "id": "phist_2",
                "createdAt": (q3.created_at + 5) * 1000,
                "input": [{"type": "text", "text": "[telegram owner]\nhi", "mentions": []}],
            },
        ]
        res3 = questions.check_question(self.ctx, q3.id)
        self.assertEqual(res3.state, "open")
        self.assertTrue(res3.expired)

        # Late computer prompt closes expired dialog.
        self.fake_bb.history["thr_1"].append(
            {
                "id": "phist_3",
                "createdAt": (q3.created_at + 20) * 1000,
                "input": [{"type": "text", "text": "Do serif", "mentions": []}],
            }
        )
        self.assertEqual(questions.check_question(self.ctx, q3.id).state, "closed")

        # Unreadable history closes expired dialog.
        raw4 = _claude_interaction(pint_id="pint_4", prompt="Which icon?")
        self.fake_bb.pending["thr_1"] = [raw4]
        self.fake_bb.interactions["pint_4"] = raw4
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q4 = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.fake_bb.interactions["pint_4"] = _claude_interaction(pint_id="pint_4", status="interrupted")
        self.fake_bb.history_error = RuntimeError("boom")
        self.assertEqual(questions.check_question(self.ctx, q4.id).state, "closed")

        # Archived chat closes question.
        self.fake_bb.history_error = None
        raw5 = _claude_interaction(pint_id="pint_5", prompt="Which shape?")
        self.fake_bb.pending["thr_1"] = [raw5]
        self.fake_bb.interactions["pint_5"] = raw5
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q5 = self.store.get_question(self.store.message_target(self.tg.sent[-1][0]).question_id)
        self.fake_bb.add_thread("thr_1", "Onboarding", archived=True)
        self.assertEqual(questions.check_question(self.ctx, q5.id).state, "closed")

    def test_failed_submit_rereads_resolved_vs_uncertain_never_resubmits(self):
        self.fake_bb.add_thread("thr_1", "Settings")
        raw1 = _claude_interaction(pint_id="pint_1", prompt="Which color?")
        raw2 = _claude_interaction(pint_id="pint_2", prompt="Which theme?")
        self.fake_bb.pending["thr_1"] = [raw1, raw2]
        self.fake_bb.interactions["pint_1"] = raw1
        self.fake_bb.interactions["pint_2"] = raw2
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        q1 = self.store.get_question(self.store.message_target(self.tg.sent[0][0]).question_id)
        q2 = self.store.get_question(self.store.message_target(self.tg.sent[1][0]).question_id)

        self.fake_bb.answer_error = RuntimeError("HTTP 409")
        self.fake_bb.interactions["pint_1"] = _claude_interaction(pint_id="pint_1", status="resolved")
        self.assertEqual(questions.submit_answer(self.ctx, q1.id, "Red").outcome, "closed")
        self.assertEqual(self.store.get_question(q1.id).status, "closed")

        self.fake_bb.interactions["pint_2"] = _claude_interaction(pint_id="pint_2", status="pending")
        self.assertEqual(questions.submit_answer(self.ctx, q2.id, "Blue").outcome, "uncertain")
        self.assertEqual(self.store.get_question(q2.id).status, "uncertain")
        # Never resubmits once uncertain.
        self.assertEqual(questions.submit_answer(self.ctx, q2.id, "Blue").outcome, "closed")
        self.assertEqual(
            len([c for c in self.fake_bb.calls if c[:3] == ("thread", "interactions", "answer")]),
            2,
        )

    def test_other_shape_and_full_access_chat_notices_only(self):
        self.fake_bb.add_thread("thr_role", "Dev child", parent="thr_main")
        self.fake_bb.add_thread("thr_full", "Full access chat", mode="full")
        self.fake_bb.pending["thr_role"] = [
            {"id": "pint_perm", "threadId": "thr_role", "status": "pending", "payload": {"kind": "permission"}}
        ]
        self.fake_bb.pending["thr_full"] = [_claude_interaction(pint_id="pint_full", thread="thr_full")]

        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)

        self.assertEqual(len(self.tg.sent), 2)
        self.assertIn("Approve this on the computer", self.tg.sent[0][1])
        self.assertIsNone(self.tg.sent[0][2])
        self.assertEqual(self.store.message_target(self.tg.sent[0][0]).chat, "thr_main")
        self.assertIn("not using the automatic safety check", self.tg.sent[1][1])
        self.assertIsNone(self.tg.sent[1][2])
        self.assertEqual(self.store.message_target(self.tg.sent[1][0]).chat, "thr_full")
        self.assertEqual(self.store.open_questions(), [])

    def test_late_answer_text_contains_mark_and_prompt(self):
        out = questions.late_answer_text("Which color?", "Blue")
        self.assertTrue(out.startswith(questions.SOURCE_MARK))
        self.assertIn("Which color?", out)
        self.assertIn("ignore if already answered", out.lower())
        self.assertIn("Blue", out)

    def test_private_text_in_question_replaced_with_notice(self):
        self.fake_bb.add_thread("thr_1", "Private test")
        raw = _claude_interaction(
            pint_id="pint_priv",
            prompt="Check C:\\Users\\someone\\secret.txt?",
        )
        self.fake_bb.pending["thr_1"] = [raw]
        self.fake_bb.interactions["pint_priv"] = raw
        questions.poll_dialogs(self.ctx)
        outbound.drain(self.ctx)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertNotIn("C:\\Users", self.tg.sent[0][1])
        self.assertIn("Read it on the computer", self.tg.sent[0][1])
        self.assertIsNone(self.tg.sent[0][2])

        # Ensure queued message created right now also works with drain.
        self.store.queue("Normal note", chat="thr_1", group="g1")
        outbound.drain(self.ctx)
        self.assertEqual(self.tg.sent[-1][1], "Normal note")

        # Drain safety net also catches private text added directly to outbox.
        self.store._insert_row(Row("api_key=" + FAKE_KEY, chat="thr_1", group="g2"))
        outbound.drain(self.ctx)
        self.assertNotIn(FAKE_KEY, self.tg.sent[-1][1])
        self.assertIn("Read it on the computer", self.tg.sent[-1][1])

        # Confirm created_at is reasonable.
        self.assertLessEqual(
            self.store.open_questions()[0].created_at, int(time.time()) + 5
        )


if __name__ == "__main__":
    unittest.main()
