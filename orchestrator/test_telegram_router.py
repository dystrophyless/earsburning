"""Tests for Telegram update routing, voice/photo holds, dialogs, albums and source marks."""

from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.bridge import messages, questions, report, router
from orchestrator.bridge.adapters import Interaction, Question, ThreadInfo
from orchestrator.bridge.chats import Config, Context
from orchestrator.bridge.store import QuestionRecord, Store
from orchestrator.bridge.telegram import TelegramError

OWNER = 1
OTHER = 2
ENVELOPE_MARK = "never approve spending, irreversible deletion, outward sending"


def _interaction(
    pint_id: str = "pint_1",
    thread: str = "chat1",
    status: str = "pending",
    prompt: str = "Which color?",
    *,
    shape: str = "user_question",
    options: list[tuple[str, str]] | None = None,
    multi: bool = False,
    free_text: bool = True,
) -> Interaction:
    opts = options if options is not None else [("opt_r", "Red"), ("opt_b", "Blue")]
    return Interaction(
        id=pint_id,
        thread=thread,
        status=status,
        shape=shape,
        questions=[
            Question(
                key="q1",
                prompt=prompt,
                options=opts,
                multi=multi,
                free_text=free_text,
                required=True,
                context="",
            )
        ],
    )


class FakeBb:
    def __init__(self):
        self.threads: dict[str, dict] = {}
        self.modes: dict[str, list[str]] = {"codex": ["auto"], "claude-code": ["auto"], "acp-antigravity": ["full"]}
        self.modes_fail = False
        self.interactions: dict[str, Interaction] = {}
        self.interaction_fail = False
        self.history: dict[str, list[dict]] = {}
        self.history_fail = False
        self.spawns: list[tuple] = []
        self.spawn_behavior = "ok"  # "ok" | "lost" | "fail"
        self.spawn_counter = 0
        self.tells: list[tuple[str, str, Path | None]] = []
        self.tell_result = "sent"  # "sent" | "queued" | "fail"
        self.answers: list[tuple[str, dict[str, str]]] = []
        self.transcript = "add dark mode"
        self.transcribe_fail = False
        self.spec: tuple[str, str, str] | None = ("codex", "gpt-6.2-sol", "low")

    def add_thread(
        self,
        tid: str,
        *,
        title: str = "Feature work",
        provider: str = "codex",
        mode: str | None = "auto",
        parent: str | None = None,
        archived: bool = False,
    ) -> None:
        self.threads[tid] = {
            "id": tid,
            "title": title,
            "providerId": provider,
            "permissionMode": mode,
            "parentThreadId": parent,
            "archivedAt": 1 if archived else None,
            "projectId": "p",
        }

    def project_threads(self, project: str, *, include_archived: bool = False, include_hidden: bool = False):
        return [
            dict(row) for row in self.threads.values()
            if row.get("projectId") == project and (include_archived or not row.get("archivedAt"))
        ]

    def thread_info(self, thread: str) -> ThreadInfo:
        row = self.threads.get(thread)
        if row is None:
            raise RuntimeError("not found")
        return ThreadInfo(
            id=row["id"],
            provider=row["providerId"],
            permission_mode=row["permissionMode"],
            parent=row["parentThreadId"],
            archived=bool(row.get("archivedAt")),
            title=row["title"],
        )

    def provider_modes(self) -> dict[str, list[str]]:
        if self.modes_fail:
            raise RuntimeError("modes failed")
        return dict(self.modes)

    def pending_interactions(self, thread: str) -> list[Interaction]:
        return [i for i in self.interactions.values() if i.thread == thread and i.status == "pending"]

    def interaction(self, interaction_id: str, thread: str) -> Interaction:
        if self.interaction_fail:
            raise RuntimeError("interaction unreadable")
        item = self.interactions.get(interaction_id)
        if item is None:
            raise RuntimeError("not found")
        return item

    def answer(self, interaction: Interaction, texts_by_key: dict[str, str]) -> None:
        self.answers.append((interaction.id, dict(texts_by_key)))
        self.interactions[interaction.id] = Interaction(
            id=interaction.id,
            thread=interaction.thread,
            status="resolved",
            shape=interaction.shape,
            questions=interaction.questions,
        )

    def prompt_history(self, thread: str, limit: int = 50) -> list[dict]:
        if self.history_fail:
            raise RuntimeError("history failed")
        return list(self.history.get(thread, ()))

    def tell(self, thread: str, text: str, image: Path | None = None) -> str:
        if self.tell_result == "fail":
            raise RuntimeError("tell failed")
        self.tells.append((thread, text, image))
        return self.tell_result

    def spawn_session(self, project: str, checkout: Path, spec: tuple, title: str, prompt: str) -> str:
        self.spawn_counter += 1
        tid = f"spawn{self.spawn_counter}"
        self.spawns.append((tid, spec, title, prompt))
        if self.spawn_behavior == "fail":
            raise RuntimeError("spawn failed")
        self.add_thread(tid, title=title, provider=spec[0], mode="auto")
        if self.spawn_behavior == "lost":
            raise RuntimeError("connection lost after spawn")
        return tid

    def find_by_token(self, project: str, token: str) -> list[str]:
        tag = f"[eb-bridge-{token}]"
        return [row["id"] for row in self.threads.values() if tag in (row.get("title") or "")]

    def transcribe(self, path: Path) -> str:
        if self.transcribe_fail:
            raise RuntimeError("transcribe failed")
        return self.transcript

    def session_spec(self):
        return self.spec


class FakeGh:
    def __init__(self):
        self.issues: list[tuple[int, str]] = []

    def open_issues(self) -> list[tuple[int, str]]:
        return list(self.issues)


class FakeTg:
    def __init__(self):
        self.next_id = 100
        self.sent: list[tuple[int, str, object]] = []
        self.button_edits: list[tuple[int, object]] = []
        self.text_edits: list[tuple[int, str, object]] = []
        self.callbacks: list[tuple[str, str | None]] = []
        self.downloads: list[str] = []
        self.download_bytes = b"imgdata"
        self.download_fail = False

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
        self.text_edits.append((message_id, text, buttons))

    def edit_buttons(self, chat_id: int, message_id: int, buttons=None) -> None:
        self.button_edits.append((message_id, buttons))

    def answer_callback(self, callback_id: str, text: str | None = None) -> bool:
        self.callbacks.append((callback_id, text))
        return True

    def download(self, file_id: str, dest: Path, max_bytes: int) -> None:
        self.downloads.append(file_id)
        if self.download_fail:
            raise TelegramError("download failed")
        if len(self.download_bytes) > max_bytes:
            raise TelegramError("telegram file is too large", definite=True)
        Path(dest).write_bytes(self.download_bytes)


class RouterTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / ".runtime" / "bridge"
        self.bb = FakeBb()
        self.gh = FakeGh()
        self.tg = FakeTg()
        self.watch = watchdog.Store(self.root / ".runtime" / "watchdog")
        self.store = Store(self.state / "telegram.db")
        self.addCleanup(self.store.close)
        self.ctx = Context(
            Config("secret-token", OWNER, self.root, self.state, "p"),
            self.store,
            self.bb,
            self.gh,
            self.tg,
            self.watch,
        )
        self.next_uid = 0

    def msg_update(self, text=None, *, reply_to: int | None = None, sender: int = OWNER, chat_id: int = OWNER, chat_type: str = "private", **extra) -> dict:
        self.next_uid += 1
        msg: dict = {
            "message_id": self.next_uid,
            "date": int(time.time()),
            "from": {"id": sender},
            "chat": {"id": chat_id, "type": chat_type},
            **extra,
        }
        if text is not None:
            msg["text"] = text
        if reply_to is not None:
            msg["reply_to_message"] = {"message_id": reply_to}
        return {"update_id": self.next_uid, "message": msg}

    def cb_update(self, data: str, *, message_id: int = 50, sender: int = OWNER, chat_id: int = OWNER, chat_type: str = "private", **msg_extra) -> dict:
        self.next_uid += 1
        return {
            "update_id": self.next_uid,
            "callback_query": {
                "id": f"cb-{self.next_uid}",
                "from": {"id": sender},
                "data": data,
                "message": {
                    "message_id": message_id,
                    "chat": {"id": chat_id, "type": chat_type},
                    **msg_extra,
                },
            },
        }

    def drain(self) -> list[tuple[int, str, object]]:
        sent: list[tuple[int, str, object]] = []
        while (row := self.store.next_outbound()) is not None:
            mid = self.tg.send_text(OWNER, row.text, buttons=row.buttons)
            self.store.mark_sent(row.id, mid)
            if row.question_id is not None:
                self.store.set_question_message(row.question_id, mid)
            sent.append((mid, row.text, row.buttons))
        return sent

    def save_open_question(
        self,
        *,
        qid: str = "q-1",
        chat: str = "chat1",
        pint_id: str | None = "pint_1",
        prompt: str = "Which color?",
        options: list[list[str]] | None = None,
        multi: bool = False,
        computer_only: bool = False,
        created_at: int | None = None,
    ) -> tuple[QuestionRecord, int, list[str], str | None]:
        opts = options if options is not None else [["opt_r", "Red"], ["opt_b", "Blue"]]
        action_ids: list[str] = []
        done_id = None
        if not computer_only:
            for idx in range(len(opts)):
                aid = f"qo-{qid}-{idx}"
                self.store.put_action(aid, "q_opt", {"question_id": qid, "index": idx})
                action_ids.append(aid)
            if multi and opts:
                done_id = f"qd-{qid}"
                self.store.put_action(done_id, "q_done", {"question_id": qid})
        rec = QuestionRecord(
            id=qid,
            chat=chat,
            interaction_id=pint_id,
            question_key="q1",
            shape="reported" if pint_id is None else "user_question",
            prompt=prompt,
            computer_only=computer_only,
            status="open",
            data={
                "work": "Color work",
                "options": opts,
                "multi": multi,
                "free_text": True,
                "required": True,
                "selected": [],
                "option_actions": action_ids,
                "done_action": done_id,
                "display_text": f"Color work\n{prompt}",
            },
            created_at=int(time.time()) if created_at is None else created_at,
        )
        self.store.save_question(rec)
        mid = 500 + len(self.tg.sent)
        self.store.map_message(mid, chat, question_id=qid, preview=prompt)
        self.store.set_question_message(qid, mid)
        return rec, mid, action_ids, done_id

    def button_data(self, buttons, label: str) -> str:
        for row in buttons:
            for text, data in row:
                if text == label:
                    return data
        self.fail(f"button {label!r} not found in {buttons!r}")

    def test_non_owner_and_forwards_ignored_for_messages_photos_and_buttons(self):
        self.bb.add_thread("chat1")
        for upd in (
            self.msg_update("hi", sender=OTHER),
            self.msg_update("hi", chat_id=-5, chat_type="group"),
            self.msg_update("hi", **{"from": {"id": OWNER, "is_bot": True}}),
            self.msg_update("hi", via_bot={"id": 9}),
            self.msg_update("hi", forward_origin={"type": "user"}),
            self.msg_update(photo=[{"file_id": "p1", "file_size": 10}], sender=OTHER),
            self.cb_update("x", sender=OTHER),
            self.cb_update("x", chat_type="group", chat_id=-5),
            self.cb_update("x", forward_origin={}),
        ):
            self.assertEqual(router.handle(self.ctx, upd), "ignored")
        self.assertEqual((self.bb.spawns, self.bb.tells, self.tg.downloads, self.tg.callbacks), ([], [], [], []))

    def test_plain_message_with_no_open_work_spawns_auto_chat(self):
        outcome = router.handle(self.ctx, self.msg_update("Please merge and deploy the release"))
        self.assertEqual(outcome, "chat_started")
        self.assertEqual(len(self.bb.spawns), 1)
        _tid, spec, title, prompt = self.bb.spawns[0]
        self.assertEqual(spec[0], "codex")
        self.assertIn("[eb-bridge-", title)
        self.assertTrue(prompt.startswith("[telegram request]"))
        self.assertIn("Follow AGENTS.md.", prompt)
        self.assertIn(questions.SOURCE_MARK, prompt)
        self.assertIn("Please merge and deploy the release", prompt)
        sent = self.drain()
        self.assertEqual(len(sent), 1)
        self.assertIn("Started chat:", sent[0][1])

    def test_plain_message_with_open_work_is_held_until_choice(self):
        self.bb.add_thread("chat1", title="telegram: First [eb-bridge-aaa111]")
        self.bb.add_thread("chat2", title="telegram: Second [eb-bridge-bbb222]")
        outcome = router.handle(self.ctx, self.msg_update("Make the header blue"))
        self.assertEqual(outcome, "held")
        self.assertEqual((self.bb.spawns, self.bb.tells), ([], []))
        sent = self.drain()
        mid, text, buttons = sent[0]
        self.assertEqual(text, messages.text("choose_target"))
        labels = [row[0][0] for row in buttons]
        self.assertIn("First", labels)
        self.assertIn("Second", labels)
        self.assertEqual(labels[-1], messages.text("new_request_button"))

        pick = self.button_data(buttons, "Second")
        self.assertEqual(router.handle(self.ctx, self.cb_update(pick, message_id=mid)), "sent")
        self.assertEqual(len(self.bb.tells), 1)
        self.assertEqual(self.bb.tells[0][0], "chat2")
        # Double press ignored
        self.assertEqual(router.handle(self.ctx, self.cb_update(pick, message_id=mid)), "ignored")
        self.assertEqual(len(self.bb.tells), 1)

    def test_list_command_and_issue_without_chat(self):
        self.bb.add_thread("chat1", title="telegram: Existing [eb-bridge-aaa111]")
        self.gh.issues = [(42, "Orphan feature"), (99, "Backlog item")]
        with mock.patch("orchestrator.bridge.chats.issue_branches", return_value={42}):
            self.assertEqual(router.handle(self.ctx, self.msg_update("/list")), "listed")
        sent = self.drain()
        mid, text, buttons = sent[0]
        self.assertIn("1 other open Issue", text)
        issue_btn = self.button_data(buttons, "Issue #42: Orphan feature (nobody is working on it)")
        self.assertEqual(router.handle(self.ctx, self.cb_update(issue_btn, message_id=mid)), "target_selected")
        prompt_sent = self.drain()
        prompt_mid = prompt_sent[0][0]
        self.assertEqual(
            router.handle(self.ctx, self.msg_update("Please finish this", reply_to=prompt_mid)),
            "chat_started",
        )
        self.assertIn("Issue #42", self.bb.spawns[0][2])
        self.assertIn("Continue GitHub Issue #42.", self.bb.spawns[0][3])
        # Unknown commands show help
        self.assertEqual(router.handle(self.ctx, self.msg_update("/start")), "help")

    def test_reply_routes_to_chat_and_follows_replacement(self):
        self.bb.add_thread("old1", title="Old")
        self.bb.add_thread("new1", title="New")
        self.watch.save_record({
            "work": "w1", "project": "p", "thread": "new1", "closed": False,
            "pending": None, "superseded": [{"thread": "old1"}], "issues": [7],
        })
        self.store.map_message(77, "old1", question_id=None, preview="Original question")
        self.assertEqual(router.handle(self.ctx, self.msg_update("Go blue", reply_to=77)), "sent")
        self.assertEqual(self.bb.tells[0][0], "new1")
        body = self.bb.tells[0][1]
        self.assertIn("[telegram owner]", body)
        self.assertIn(ENVELOPE_MARK, body)
        self.assertIn("About: Original question", body)
        self.assertIn("<<<\nGo blue\n>>>", body)

    def test_single_and_multi_select_dialog_buttons(self):
        self.bb.add_thread("chat1")
        self.bb.interactions["pint_s"] = _interaction("pint_s", "chat1")
        _rec, mid, opt_ids, _done = self.save_open_question(qid="q-s", pint_id="pint_s")
        self.assertEqual(router.handle(self.ctx, self.cb_update(opt_ids[1], message_id=mid)), "question_answered")
        self.assertEqual(len(self.bb.answers), 1)
        self.assertEqual(self.bb.answers[0][1]["q1"], f"{questions.SOURCE_MARK}\nBlue")

        # Multi-select
        self.bb.interactions["pint_m"] = _interaction("pint_m", "chat1", multi=True)
        _rec, mid_m, m_opts, done_id = self.save_open_question(qid="q-m", pint_id="pint_m", multi=True)
        self.assertEqual(router.handle(self.ctx, self.cb_update(m_opts[0], message_id=mid_m)), "toggled")
        self.assertEqual(router.handle(self.ctx, self.cb_update(m_opts[1], message_id=mid_m)), "toggled")
        self.assertEqual(router.handle(self.ctx, self.cb_update(done_id, message_id=mid_m)), "question_answered")
        self.assertEqual(self.bb.answers[-1][1]["q1"], f"{questions.SOURCE_MARK}\nRed, Blue")

    def test_computer_only_question_uses_tell_only_never_answer(self):
        self.bb.add_thread("chat1")
        self.bb.interactions["pint_co"] = _interaction("pint_co", "chat1")
        _rec, mid, _opts, _done = self.save_open_question(qid="q-co", pint_id="pint_co", computer_only=True)
        self.assertEqual(router.handle(self.ctx, self.msg_update("go ahead", reply_to=mid)), "sent")
        self.assertEqual(self.bb.answers, [])
        self.assertEqual(len(self.bb.tells), 1)
        self.assertIn(ENVELOPE_MARK, self.bb.tells[0][1])

    def test_voice_hold_use_discard_and_limits(self):
        self.bb.add_thread("chat1", title="telegram: Work [eb-bridge-abc123]")
        # Too long
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(voice={"file_id": "v1", "duration": 121})),
            "voice_too_long",
        )
        self.assertEqual(self.tg.downloads, [])
        # Secret transcript rejected
        self.bb.transcript = "password=hunter2-secret"
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(voice={"file_id": "v2", "duration": 5})),
            "unsafe",
        )
        self.assertEqual(self.store.list_holds("voice"), [])
        # Valid voice held until Use
        self.bb.transcript = "Make it green"
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(voice={"file_id": "v3", "duration": 5})),
            "voice_confirm",
        )
        self.assertEqual((self.bb.tells, self.bb.spawns), ([], []))
        sent = self.drain()
        v_mid, v_text, v_btns = sent[-1]
        self.assertIn("Make it green", v_text)
        drop_id = self.button_data(v_btns, messages.text("voice_discard_button"))
        self.assertEqual(router.handle(self.ctx, self.cb_update(drop_id, message_id=v_mid)), "voice_dropped")
        self.assertEqual(self.bb.tells, [])

        # Confirming Use routes through normal rules (holds when open work exists)
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(voice={"file_id": "v4", "duration": 5})),
            "voice_confirm",
        )
        v_mid2, _t, v_btns2 = self.drain()[-1]
        use_id = self.button_data(v_btns2, messages.text("voice_use_button"))
        self.assertEqual(router.handle(self.ctx, self.cb_update(use_id, message_id=v_mid2)), "held")
        self.assertEqual(self.bb.tells, [])

    def test_photo_image_file_size_limit_and_dialog_order(self):
        self.bb.add_thread("chat1")
        # Oversized photo refused
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(photo=[{"file_id": "big", "file_size": 21 * 1024 * 1024}])),
            "file_too_large",
        )
        self.assertEqual(self.tg.downloads, [])
        # Photo replying to open dialog: tell FIRST, then answer
        self.bb.interactions["pint_p"] = _interaction("pint_p", "chat1")
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-p", pint_id="pint_p")
        events: list[str] = []
        orig_tell = self.bb.tell
        orig_answer = self.bb.answer

        def track_tell(thread, text, image=None):
            events.append("tell")
            return orig_tell(thread, text, image=image)

        def track_answer(interaction, texts_by_key):
            events.append("answer")
            return orig_answer(interaction, texts_by_key)

        self.bb.tell = track_tell
        self.bb.answer = track_answer
        outcome = router.handle(
            self.ctx,
            self.msg_update(
                document={"file_id": "doc1", "file_size": 100, "mime_type": "image/png", "file_name": "../../evil.png"},
                caption="Use this shade",
                reply_to=q_mid,
            ),
        )
        self.assertEqual(outcome, "question_answered")
        self.assertEqual(events, ["tell", "answer"])
        saved_path = self.bb.tells[0][2]
        assert saved_path is not None
        self.assertEqual(saved_path.parent, self.state / "photos")
        self.assertNotIn("evil", saved_path.name)
        self.assertEqual(saved_path.suffix, ".png")
        self.assertIn(ENVELOPE_MARK, self.bb.tells[0][1])
        self.assertEqual(
            self.bb.answers[0][1]["q1"],
            f"{questions.SOURCE_MARK}\nsee the attached picture: Use this shade",
        )

    def test_photo_to_computer_only_dialog_does_not_submit(self):
        self.bb.add_thread("chat1")
        self.bb.interactions["pint_pco"] = _interaction("pint_pco", "chat1")
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-pco", pint_id="pint_pco", computer_only=True)
        outcome = router.handle(
            self.ctx,
            self.msg_update(photo=[{"file_id": "p1", "file_size": 50}], caption="Receipt", reply_to=q_mid),
        )
        self.assertEqual(outcome, "computer_only_told")
        self.assertEqual(len(self.bb.tells), 1)
        self.assertEqual(self.bb.answers, [])

    def test_album_shares_target_for_held_message_and_new_chat(self):
        self.bb.add_thread("chat1", title="telegram: One [eb-bridge-a1b2c3]")
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "a1", "file_size": 10}], caption="Two pics", media_group_id="mg1"),
            ),
            "held",
        )
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "a2", "file_size": 10}], media_group_id="mg1"),
            ),
            "held",
        )
        mid, _t, btns = self.drain()[-1]
        pick = self.button_data(btns, "One")
        router.handle(self.ctx, self.cb_update(pick, message_id=mid))
        self.assertEqual(len(self.bb.tells), 2)
        self.assertEqual([t[0] for t in self.bb.tells], ["chat1", "chat1"])

    def test_album_to_open_dialog_submits_once_and_to_no_work_spawns_once(self):
        # No open work -> album spawns ONE chat and delivers both images to it
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "n1", "file_size": 10}], caption="First", media_group_id="mg_new"),
            ),
            "chat_started",
        )
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "n2", "file_size": 10}], media_group_id="mg_new"),
            ),
            "sent",
        )
        self.assertEqual(len(self.bb.spawns), 1)
        self.assertEqual([t[0] for t in self.bb.tells], [self.bb.spawns[0][0], self.bb.spawns[0][0]])

        # Open dialog -> album tells both images and submits dialog ONCE
        self.bb.add_thread("chat_dlg")
        self.bb.interactions["pint_alb"] = _interaction("pint_alb", "chat_dlg")
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-alb", chat="chat_dlg", pint_id="pint_alb")
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "d1", "file_size": 10}], caption="Pic1", reply_to=q_mid, media_group_id="mg_dlg"),
            ),
            "question_answered",
        )
        self.assertEqual(
            router.handle(
                self.ctx,
                self.msg_update(photo=[{"file_id": "d2", "file_size": 10}], reply_to=q_mid, media_group_id="mg_dlg"),
            ),
            "sent",
        )
        self.assertEqual(len(self.bb.answers), 1)
        self.assertEqual(len(self.bb.tells), 4)
        self.assertEqual([t[0] for t in self.bb.tells[2:]], ["chat_dlg", "chat_dlg"])

    def test_full_access_chat_queued_replacement_and_failed_tell(self):
        self.bb.add_thread("chat_full", title="Full", mode="full")
        self.store.map_message(10, "chat_full", preview="Hello")
        self.assertEqual(router.handle(self.ctx, self.msg_update("hi", reply_to=10)), "full_access")
        self.assertEqual(self.bb.tells, [])
        self.assertIn(messages.text("full_access", work="Full"), [t for _, t, _ in self.drain()])

        # Queued message + replacement notification
        self.bb.add_thread("chat_q", title="Queued work", mode="auto")
        self.bb.tell_result = "queued"
        self.store.map_message(11, "chat_q", preview="Q")
        self.assertEqual(router.handle(self.ctx, self.msg_update("later", reply_to=11)), "queued")
        self.assertIn("after its open question", self.drain()[-1][1])
        self.bb.add_thread("chat_q2", title="Queued work 2", mode="auto")
        self.watch.save_record({
            "work": "wq", "project": "p", "thread": "chat_q2", "closed": False,
            "pending": None, "superseded": [{"thread": "chat_q"}], "issues": [],
        })
        router.check_queued_replacements(self.ctx)
        self.assertIn("may not have arrived", self.drain()[-1][1])
        # Second run does not duplicate
        router.check_queued_replacements(self.ctx)
        self.assertEqual(self.drain(), [])

        # Failed tell does not retry
        self.bb.tell_result = "fail"
        self.assertEqual(router.handle(self.ctx, self.msg_update("oops", reply_to=11)), "delivery_failed")
        self.assertIn(messages.text("delivery_failed", work="Queued work 2"), self.drain()[-1][1])

    def test_expired_dialog_late_answer_vs_computer_prompt(self):
        self.bb.add_thread("chat1")
        now = int(time.time())
        self.bb.interactions["pint_e"] = _interaction("pint_e", "chat1", status="expired")
        _rec, mid, _opts, _done = self.save_open_question(qid="q-e", pint_id="pint_e", created_at=now - 60)
        self.bb.history["chat1"] = []
        self.assertEqual(router.handle(self.ctx, self.msg_update("Blue", reply_to=mid)), "answered_expired")
        self.assertEqual(self.bb.answers, [])
        self.assertIn("Late answer to an expired question", self.bb.tells[0][1])
        self.assertIn(questions.SOURCE_MARK, self.bb.tells[0][1])

        # With a computer prompt after question creation -> closed!
        self.bb.interactions["pint_e2"] = _interaction("pint_e2", "chat1", status="expired")
        _rec2, mid2, _opts2, _done2 = self.save_open_question(qid="q-e2", pint_id="pint_e2", created_at=now - 60)
        self.bb.history["chat1"] = [
            {
                "id": "phist_1",
                "createdAt": now * 1000,
                "input": [{"type": "text", "text": "computer answer", "mentions": []}],
            }
        ]
        self.assertEqual(router.handle(self.ctx, self.msg_update("Red", reply_to=mid2)), "question_closed")
        self.assertEqual(len(self.bb.tells), 1)

    def test_regression_source_first_every_delivery_carries_mark(self):
        # 1) New chat spawn
        router.handle(self.ctx, self.msg_update("Build widget"))
        self.assertIn(questions.SOURCE_MARK, self.bb.spawns[0][3])
        # 2) Plain tell reply
        self.bb.add_thread("chat1")
        self.store.map_message(20, "chat1", preview="hi")
        router.handle(self.ctx, self.msg_update("do it", reply_to=20))
        self.assertIn(ENVELOPE_MARK, self.bb.tells[0][1])
        # 3) Photo dialog reply
        self.bb.interactions["pint_sf"] = _interaction("pint_sf", "chat1")
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-sf", pint_id="pint_sf")
        router.handle(
            self.ctx,
            self.msg_update(photo=[{"file_id": "pf", "file_size": 20}], caption="ref", reply_to=q_mid),
        )
        self.assertIn(ENVELOPE_MARK, self.bb.tells[1][1])
        self.assertTrue(self.bb.answers[0][1]["q1"].startswith(questions.SOURCE_MARK))

    def test_regression_spawn_token_adoption_with_identical_requests(self):
        # First identical request spawns normally
        self.assertEqual(router.handle(self.ctx, self.msg_update("Same request")), "chat_started")
        first_id = self.bb.spawns[0][0]
        # Hold second request scenario: spawn unclear and matches ONLY second token
        self.bb.spawn_behavior = "lost"
        # Pick "New request" via _spawn_chat directly after verifying plain message is held
        self.assertEqual(router.handle(self.ctx, self.msg_update("Same request")), "held")
        mid, _t, btns = self.drain()[-1]
        new_btn = self.button_data(btns, messages.text("new_request_button"))
        self.assertEqual(router.handle(self.ctx, self.cb_update(new_btn, message_id=mid)), "chat_started")
        second_id = self.bb.spawns[1][0]
        self.assertNotEqual(first_id, second_id)
        self.assertIn(second_id, self.store.message_target(self.drain()[-1][0]).chat)

        # Third identical request fails before creating any thread -> must NOT adopt first or second
        self.bb.spawn_behavior = "fail"
        self.assertEqual(router.handle(self.ctx, self.msg_update("Same request")), "held")
        mid3, _t3, btns3 = self.drain()[-1]
        new_btn3 = self.button_data(btns3, messages.text("new_request_button"))
        self.assertEqual(router.handle(self.ctx, self.cb_update(new_btn3, message_id=mid3)), "start_unconfirmed")
        self.assertEqual(len(self.bb.spawns), 3)
        self.assertEqual(self.drain()[-1][1], messages.text("start_unconfirmed"))

    def test_regression_stale_after_computer_answer_and_voice_hold(self):
        self.bb.add_thread("chat1")
        self.bb.interactions["pint_st"] = _interaction("pint_st", "chat1", status="pending")
        _rec, q_mid, opt_ids, _done = self.save_open_question(qid="q-st", pint_id="pint_st")
        # Voice recorded while question is OPEN
        self.bb.transcript = "Blue please"
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(voice={"file_id": "vv", "duration": 3}, reply_to=q_mid)),
            "voice_confirm",
        )
        v_mid, _vt, v_btns = self.drain()[-1]
        use_id = self.button_data(v_btns, messages.text("voice_use_button"))

        # Now the question is answered on the computer!
        self.bb.interactions["pint_st"] = _interaction("pint_st", "chat1", status="resolved")

        # 1) Voice "Use"
        self.assertEqual(router.handle(self.ctx, self.cb_update(use_id, message_id=v_mid)), "question_closed")
        # 2) Text reply
        self.assertEqual(router.handle(self.ctx, self.msg_update("Red", reply_to=q_mid)), "question_closed")
        # 3) Button press
        self.assertEqual(router.handle(self.ctx, self.cb_update(opt_ids[0], message_id=q_mid)), "question_closed")
        # 4) Photo reply
        self.assertEqual(
            router.handle(self.ctx, self.msg_update(photo=[{"file_id": "pp", "file_size": 10}], reply_to=q_mid)),
            "question_closed",
        )
        self.assertEqual((self.bb.answers, self.bb.tells), ([], []))
        sent_texts = [t for _, t, _ in self.drain()]
        self.assertEqual(sent_texts.count(messages.text("question_closed")), 4)
        self.assertTrue(any(mid == q_mid and btns is None for mid, btns in self.tg.button_edits))

        # Also test closed report
        self.bb.interactions["pint_rp"] = _interaction("pint_rp", "chat1", status="pending")
        rec_rp, q_mid2, _o2, _d2 = self.save_open_question(qid="q-rp", pint_id="pint_rp")
        self.store.save_question(QuestionRecord(**{**rec_rp.__dict__, "report_tag": "q-abcdef"}))
        watchdog._write_json(
            self.state / "reports" / "1-closed.json",
            {"id": "1-closed", "kind": "closed", "question_tag": "q-abcdef"},
        )
        self.assertEqual(router.handle(self.ctx, self.msg_update("Red", reply_to=q_mid2)), "question_closed")
        self.assertEqual((self.bb.answers, self.bb.tells), ([], []))
        # Verify report file consumed
        self.assertEqual(report.pending(self.state), [])

    def test_unreadable_question_delivers_nothing(self):
        self.bb.add_thread("chat1")
        self.bb.interaction_fail = True
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-unr", pint_id="pint_u")
        self.assertEqual(router.handle(self.ctx, self.msg_update("Red", reply_to=q_mid)), "question_unreadable")
        self.assertEqual((self.bb.answers, self.bb.tells), ([], []))
        self.assertEqual(self.drain()[-1][1], messages.text("question_unreadable"))

    def test_reported_question_answer_delivers_via_tell(self):
        self.bb.add_thread("chat1")
        _rec, q_mid, _opts, _done = self.save_open_question(qid="q-rep", pint_id=None)
        self.assertEqual(router.handle(self.ctx, self.msg_update("Green", reply_to=q_mid)), "sent")
        self.assertEqual(self.bb.answers, [])
        self.assertEqual(len(self.bb.tells), 1)
        self.assertIn(questions.SOURCE_MARK, self.bb.tells[0][1])
        self.assertIn("Green", self.bb.tells[0][1])


if __name__ == "__main__":
    unittest.main()
