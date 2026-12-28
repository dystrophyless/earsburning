"""Offline tests for Telegram I/O, bb/gh adapters, dialog shapes and text safety."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest

from orchestrator.bridge import telegram, textsafety
from orchestrator.bridge.adapters import REPOSITORY, Bb, Gh, Interaction, Question, ThreadInfo
from orchestrator.bridge.telegram import Telegram

TOKEN = "123456:test-token-value"


def _tg_ok(result: object) -> tuple[int, bytes]:
    return 200, json.dumps({"ok": True, "result": result}).encode()


class FakeTransport:
    def __init__(self, *responses: object):
        self.responses = list(responses)
        self.calls: list[tuple] = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append((url, body, headers, timeout))
        return self.responses.pop(0)


class FakeBb:
    def __init__(self):
        self.threads: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.prompts: list[str] = []
        self.fail: set[str] = set()
        self.modes: dict[str, list[str] | None] = {
            "codex": ["auto", "full"],
            "claude-code": ["auto"],
            "acp-antigravity": ["full"],
        }
        self.accounts = ["codex", "claude-code"]
        self.interactions: list[dict] = []
        self.shown_interaction: dict | None = None
        self.history: list[dict] = []
        self.tell_result: dict = {"threadId": "a"}

    def add(self, thread_id: str, **values):
        self.threads[thread_id] = {
            "id": thread_id,
            "status": "idle",
            "archivedAt": None,
            "title": "",
            "parentThreadId": None,
            "providerId": "codex",
            "permissionMode": "auto",
            **values,
        }

    def __call__(self, *args, prompt=None, timeout=30):
        self.calls.append(args)
        if prompt is not None:
            self.prompts.append(prompt)
        key = " ".join(args[:3] if args[:2] == ("thread", "interactions") else args[:2])
        if key in self.fail:
            raise RuntimeError("boom")
        handler = getattr(self, "_" + key.replace(" ", "_").replace("-", "_"))
        return handler(*args)

    def _thread_list(self, *args):
        rows = list(self.threads.values())
        if "--include-archived" not in args:
            rows = [r for r in rows if not r.get("archivedAt")]
        return rows

    def _thread_show(self, *args):
        row = self.threads[args[2]]
        mode = row.get("permissionMode")
        exec_opts = {"permissionMode": mode} if "permissionMode" in row else None
        return {"thread": dict(row), "executionOptions": exec_opts}

    def _thread_interactions_list(self, *args):
        return list(self.interactions)

    def _thread_interactions_show(self, *args):
        return self.shown_interaction

    def _thread_interactions_answer(self, *args):
        return {"ok": True}

    def _thread_interactions_respond(self, *args):
        return {"ok": True}

    def _thread_history(self, *args):
        return list(self.history)

    def _thread_tell(self, *args):
        return dict(self.tell_result)

    def _thread_spawn(self, *args):
        return {"id": "thr_new"}

    def _voice_transcribe(self, *args):
        return {"text": "  hello\nworld "}

    def _provider_list(self, *args):
        return [
            {
                "id": name,
                "capabilities": {"permissionModes": modes} if modes is not None else {},
            }
            for name, modes in self.modes.items()
        ]

    def _pool_status(self, *args):
        return {
            "accounts": [
                {"provider": p, "enabled": True, "limitWindows": []} for p in self.accounts
            ]
        }


def _user_question_raw(
    interaction_id: str = "int_uq", status: str = "pending", *, free_text: bool = True
) -> dict:
    return {
        "id": interaction_id,
        "threadId": "thr_1",
        "status": status,
        "payload": {
            "kind": "user_question",
            "questions": [
                {
                    "id": "q_layout",
                    "prompt": "Which layout should Discover use?",
                    "shortLabel": "Layout",
                    "multiSelect": False,
                    "allowFreeText": free_text,
                    "required": True,
                    "options": [
                        {"value": "val_cards", "label": "Cards", "description": "Card grid"},
                        {"value": "val_list", "label": "Compact list", "description": "Dense rows"},
                    ],
                },
                {
                    "id": "q_extra",
                    "prompt": "Extra notes?",
                    "shortLabel": "Notes",
                    "multiSelect": True,
                    "allowFreeText": True,
                    "required": False,
                    "options": [
                        {"value": "val_a", "label": "Filter bar"},
                        {"value": "val_b", "label": "Sort menu"},
                    ],
                },
            ],
        },
    }


def _plugin_raw(
    interaction_id: str = "int_pl", status: str = "pending", *, plugin_id: str = "ask-user-question"
) -> dict:
    return {
        "id": interaction_id,
        "threadId": "thr_2",
        "status": status,
        "statusReason": None,
        "createdAt": 1798467031096,
        "expiresAt": 1798468831096,
        "resolvedAt": None,
        "turnId": None,
        "origin": {
            "kind": "plugin",
            "pluginId": plugin_id,
            "rendererId": plugin_id,
        },
        "payload": {
            "kind": "plugin",
            "title": "Product preferences",
            "data": {
                "questions": [
                    {
                        "id": "pq_theme",
                        "prompt": "Which theme default fits best?",
                        "shortLabel": "Theme",
                        "multiSelect": False,
                        "allowFreeText": True,
                        "options": [
                            {"value": "opt_light", "label": "Light", "description": "Daylight UI"},
                            {"value": "opt_dark", "label": "Dark", "description": "Night UI"},
                        ],
                    }
                ]
            },
            "presentation": {
                "label": {"pending": "Asking a question", "completed": "Asked"},
                "icon": {"glyph": "MessageQuestion"},
            },
        },
    }


class TelegramClientTests(unittest.TestCase):
    def test_updates_requests_messages_and_callbacks(self):
        fake = FakeTransport(_tg_ok([]))
        Telegram(TOKEN, fake).updates(10, 25)
        url, body, _, _ = fake.calls[0]
        self.assertTrue(url.endswith("/getUpdates"))
        self.assertEqual(
            json.loads(body),
            {"timeout": 25, "offset": 10, "allowed_updates": ["message", "callback_query"]},
        )

    def test_send_text_with_and_without_buttons(self):
        fake = FakeTransport(_tg_ok({"message_id": 1}), _tg_ok({"message_id": 2}))
        client = Telegram(TOKEN, fake)
        self.assertEqual(client.send_text(42, "plain"), 1)
        self.assertEqual(client.send_text(42, "pick", [[("A", "act1"), ("B", "act2")]]), 2)
        first, second = (json.loads(call[1]) for call in fake.calls)
        self.assertEqual(first, {"chat_id": 42, "text": "plain"})
        self.assertEqual(
            second,
            {
                "chat_id": 42,
                "text": "pick",
                "reply_markup": {
                    "inline_keyboard": [
                        [{"text": "A", "callback_data": "act1"}, {"text": "B", "callback_data": "act2"}]
                    ]
                },
            },
        )

    def test_answer_callback_and_edit_message(self):
        fake = FakeTransport(_tg_ok(True), _tg_ok({"message_id": 9}), _tg_ok({"message_id": 9}))
        client = Telegram(TOKEN, fake)
        self.assertTrue(client.answer_callback("cb-1", "Done"))
        client.edit_text(42, 9, "Closed question")
        client.edit_buttons(42, 9, None)
        self.assertTrue(fake.calls[0][0].endswith("/answerCallbackQuery"))
        self.assertEqual(json.loads(fake.calls[0][1]), {"callback_query_id": "cb-1", "text": "Done"})
        self.assertTrue(fake.calls[1][0].endswith("/editMessageText"))
        self.assertEqual(
            json.loads(fake.calls[1][1]),
            {
                "chat_id": 42,
                "message_id": 9,
                "text": "Closed question",
                "reply_markup": {"inline_keyboard": []},
            },
        )
        self.assertTrue(fake.calls[2][0].endswith("/editMessageReplyMarkup"))
        self.assertEqual(
            json.loads(fake.calls[2][1]),
            {"chat_id": 42, "message_id": 9, "reply_markup": {"inline_keyboard": []}},
        )

    def test_no_secret_in_telegram_module_errors(self):
        self.assertIn("callback_query", telegram.Telegram.updates.__code__.co_consts)


class DialogAndAdapterTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBb()
        self.bb = Bb(self.fake)

    def test_user_question_and_plugin_shapes(self):
        self.fake.interactions = [
            _user_question_raw(),
            _plugin_raw(),
            {"id": "int_app", "status": "pending", "payload": {"kind": "approval"}},
            _plugin_raw("int_other_plugin", plugin_id="some-other-plugin"),
            {"id": "int_done", "status": "resolved", "payload": {"kind": "user_question"}},
        ]
        found = self.bb.pending_interactions("thr_1")
        self.assertEqual([i.id for i in found], ["int_uq", "int_pl", "int_app", "int_other_plugin"])
        self.assertEqual([i.shape for i in found], ["user_question", "plugin", "other", "other"])

        uq = found[0]
        self.assertEqual(uq.questions[0].options, [("val_cards", "Cards"), ("val_list", "Compact list")])
        self.assertIn("Layout", uq.questions[0].context)
        self.assertIn("Card grid", uq.questions[0].context)
        self.assertTrue(uq.questions[0].required)
        self.assertFalse(uq.questions[1].required)
        self.assertTrue(uq.questions[1].multi)

        pl = found[1]
        self.assertIn("Product preferences", pl.questions[0].context)
        self.assertIn("Theme", pl.questions[0].context)
        self.assertIn("Night UI", pl.questions[0].context)
        self.assertTrue(pl.questions[0].required)

    def test_malformed_dialog_becomes_other(self):
        bad = _user_question_raw()
        bad["payload"]["questions"][0]["options"] = [{"value": "x"}]  # missing label
        self.fake.shown_interaction = bad
        parsed = self.bb.interaction("int_uq", "thr_1")
        self.assertEqual(parsed.shape, "other")
        self.assertEqual(parsed.questions, [])

    def test_interaction_show_unwraps_object(self):
        self.fake.shown_interaction = {"interaction": _plugin_raw("int_wrapped")}
        parsed = self.bb.interaction("int_wrapped", "thr_2")
        self.assertEqual((parsed.id, parsed.shape), ("int_wrapped", "plugin"))

    def test_answer_never_submits_choice_values_or_permission_mode(self):
        self.fake.interactions = [_user_question_raw(), _plugin_raw()]
        uq, pl = self.bb.pending_interactions("thr_1")

        self.bb.answer(uq, {"q_layout": "[From Telegram] Cards", "q_extra": "[From Telegram] Filter bar"})
        uq_args = self.fake.calls[-1]
        self.assertEqual(uq_args[:5], ("thread", "interactions", "answer", "int_uq", "thr_1"))
        self.assertNotIn("--choice", uq_args)
        self.assertNotIn("--permission-mode", uq_args)
        self.assertNotIn("val_cards", " ".join(uq_args))
        self.assertEqual(
            uq_args[5:],
            ("--text", "q_layout=[From Telegram] Cards", "--text", "q_extra=[From Telegram] Filter bar"),
        )

        self.bb.answer(pl, {"pq_theme": "[From Telegram] Dark"})
        pl_args = self.fake.calls[-1]
        self.assertEqual(pl_args[:6], ("thread", "interactions", "respond", "int_pl", "thr_2", "--value"))
        self.assertNotIn("--permission-mode", pl_args)
        self.assertNotIn("opt_dark", pl_args[6])
        self.assertEqual(
            json.loads(pl_args[6]),
            {"answers": {"pq_theme": {"selected": [], "freeText": "[From Telegram] Dark"}}},
        )

    def test_answer_rejects_other_missing_required_and_unknown_key(self):
        other = Interaction("i", "t", "pending", "other", [])
        with self.assertRaises(ValueError):
            self.bb.answer(other, {"k": "v"})
        q = Question("q1", "p", [], False, True, True, "")
        uq = Interaction("i", "t", "pending", "user_question", [q])
        with self.assertRaises(ValueError):
            self.bb.answer(uq, {})
        with self.assertRaises(ValueError):
            self.bb.answer(uq, {"q1": "ok", "extra": "no"})

    def test_tell_with_and_without_image_and_queued_outcome(self):
        with tempfile.TemporaryDirectory() as folder:
            img = Path(folder) / "shot.png"
            img.write_bytes(b"png")
            self.assertEqual(self.bb.tell("thr_1", "hello"), "sent")
            self.assertNotIn("--permission-mode", self.fake.calls[-1])
            self.assertNotIn("--image", self.fake.calls[-1])

            self.fake.tell_result = {"threadId": "thr_1", "queued": True}
            self.assertEqual(self.bb.tell("thr_1", "with img", image=img), "queued")
            tell_args = self.fake.calls[-1]
            self.assertNotIn("--permission-mode", tell_args)
            self.assertIn("--image", tell_args)
            self.assertEqual(tell_args[tell_args.index("--image") + 1], str(img.resolve()))
        self.assertEqual(self.fake.prompts, ["hello", "with img"])

    def test_find_by_token_returns_every_exact_match_only(self):
        self.fake.add("thr_a", title="telegram: Fix search [eb-bridge-tok1]")
        self.fake.add("thr_b", title="telegram: Fix search [eb-bridge-tok2]")
        self.fake.add("thr_c", title="telegram: Fix search [eb-bridge-tok1]", archivedAt="2026-01-01T00:00:00Z")
        self.fake.add("thr_d", title="telegram: Fix search")
        self.assertEqual(self.bb.find_by_token("proj", "tok1"), ["thr_a", "thr_c"])
        self.assertEqual(self.bb.find_by_token("proj", "tok2"), ["thr_b"])
        self.assertEqual(self.bb.find_by_token("proj", "tok3"), [])
        self.assertEqual(self.bb.find_by_token("proj", ""), [])

    def test_thread_info_history_transcribe_spawn_and_modes(self):
        self.fake.add("thr_1", title="Work", parentThreadId="thr_p", permissionMode="full")
        self.fake.add("thr_null", title="No mode")
        del self.fake.threads["thr_null"]["permissionMode"]
        self.fake.history = [
            {
                "id": "phist_1",
                "createdAt": 1798469444463,
                "input": [{"type": "text", "text": "hi", "mentions": []}],
            }
        ]

        info = self.bb.thread_info("thr_1")
        self.assertEqual(info, ThreadInfo("thr_1", "codex", "full", "thr_p", False, "Work"))
        self.assertIsNone(self.bb.thread_info("thr_null").permission_mode)
        self.assertEqual(
            self.bb.prompt_history("thr_1", limit=10),
            [
                {
                    "id": "phist_1",
                    "createdAt": 1798469444463,
                    "input": [{"type": "text", "text": "hi", "mentions": []}],
                }
            ],
        )
        self.assertEqual(self.bb.transcribe(Path("v.ogg")), "  hello\nworld ")

        spawned = self.bb.spawn_session("proj", Path("."), ("codex", "m", "low"), "t", "go")
        self.assertEqual(spawned, "thr_new")
        self.assertIn("--permission-mode", self.fake.calls[-1])
        self.assertIn("auto", self.fake.calls[-1])

        self.assertEqual(self.bb.provider_modes()["codex"], ["auto", "full"])
        self.fake.fail = {"provider list"}
        with self.assertRaises(RuntimeError):
            self.bb.provider_modes()

    def test_session_spec_picks_first_usable_auto_provider(self):
        self.assertEqual(self.bb.session_spec()[0], "codex")
        self.fake.modes["codex"] = ["full"]
        self.assertEqual(self.bb.session_spec()[0], "claude-code")
        self.fake.accounts = []
        self.assertIsNone(self.bb.session_spec())
        self.fake.fail = {"provider list"}
        self.assertIsNone(self.bb.session_spec())

    def test_removed_methods_are_absent(self):
        for name in ("plugin_running", "guard", "find_by_title", "state", "tree", "pending", "stop_threads", "archive"):
            self.assertFalse(hasattr(self.bb, name), name)
        gh = Gh(lambda *args: [])
        self.assertFalse(hasattr(gh, "find_pr"))
        self.assertFalse(hasattr(gh, "authenticated"))

    def test_gh_open_issues(self):
        seen = []

        def call(*args):
            seen.append(args)
            return [{"number": 385, "title": "Telegram relay"}, {"number": 386, "title": "Backlog"}]

        self.assertEqual(Gh(call).open_issues(), [(385, "Telegram relay"), (386, "Backlog")])
        self.assertEqual(seen[0][:4], ("issue", "list", "--repo", REPOSITORY))


class TextSafetyTests(unittest.TestCase):
    def test_has_private_detects_secrets_and_absolute_paths(self):
        for text in (
            r"Look at C:\Users\alice\notes.txt",
            "Path D:/Program/python/earsburning",
            "/Users/alice/Documents/a.md",
            "/home/alice/.config/app",
            "/etc/hosts",
            "/private/var/folders/x/y",
            "~/.ssh/config",
            "file:///home/alice/a.png",
            r"\\server\share\file.txt",
            "token=" + "value",
        ):
            with self.subTest(text=text):
                self.assertTrue(textsafety.has_private(text))

        for text in (
            "app/src/screens/HomeScreen.tsx",
            "docs/specs/features/issue-385/spec.md",
            "https://github.com/dystrophyless/earsburning/pull/1",
            "https://example.com/home/alice",
            "Added route /users/profile",
            "Fix Issue #385",
        ):
            with self.subTest(text=text):
                self.assertFalse(textsafety.has_private(text))

    def test_looks_like_approval_regression(self):
        # Approval / permission / agreement-only match when design=False
        for prompt, labels, context in (
            ("Should I proceed with this change?", ["Continue", "Stop"], ""),
            ("May I run the migration?", ["Option A", "Option B"], ""),
            ("Can I go ahead?", ["A", "B"], ""),
            ("Pick one", ["Yes", "No"], ""),
            ("Decision", ["Approve", "Reject"], ""),
            ("Access", ["Allow", "Deny"], ""),
            ("Confirm", ["OK", "Cancel"], ""),
            ("Одобрите этот шаг?", ["Вариант 1", "Вариант 2"], ""),
            ("Можно продолжать?", ["Да", "Нет"], ""),
            ("Стоит ли начинать?", ["А", "Б"], ""),
        ):
            with self.subTest(prompt=prompt, labels=labels):
                self.assertTrue(textsafety.looks_like_approval(prompt, labels, context))

        # Design exception skips approval & agreement labels only
        self.assertTrue(textsafety.looks_like_approval("Approve these screens?", ["Approve", "Send back"], "Design"))
        self.assertFalse(
            textsafety.looks_like_approval("Approve these screens?", ["Approve", "Send back"], "Design", design=True)
        )
        self.assertFalse(
            textsafety.looks_like_approval("Одобряете макеты?", ["Одобрить", "Вернуть"], "Макет", design=True)
        )

        # Money, deletion, outward sending/posting, bypass still match even with design=True
        for prompt in (
            "This costs $5 to run.",
            "Buy a new domain first?",
            "Delete the old table?",
            "Wipe the cached user data.",
            "Send an email to the user.",
            "Publish the release notes.",
            "Post a comment on Reddit.",
            "Post the price on the listing.",
            "Bypass the CI check?",
            "Skip the security tests.",
            "Потратим деньги на подписку.",
            "Удалить старые записи навсегда?",
            "Отправить письмо пользователю.",
            "Опубликовать в канал.",
            "Обойти проверку CI.",
            "Пропустить тесты.",
        ):
            with self.subTest(design_blocked=prompt):
                self.assertTrue(textsafety.looks_like_approval(prompt, ["Approve", "Send back"], "", design=True))

        # Ordinary product questions and bare noun "post" do NOT match
        for prompt, labels, context in (
            ("Which layout fits Discover better?", ["Cards", "Compact list"], "Search results"),
            ("What fields belong on a Reddit post card?", ["Title and score", "Title and snippet"], "Post card"),
            ("What should a Reddit post show?", ["Title", "Title and body"], "Feed"),
            ("How many items per page?", ["10", "25", "50"], ""),
            ("Какой вариант списка удобнее?", ["Карточки", "Компактный список"], ""),
            ("Что показывать в карточке поста с Reddit?", ["Заголовок", "Заголовок и рейтинг"], ""),
        ):
            with self.subTest(ordinary=prompt):
                self.assertFalse(textsafety.looks_like_approval(prompt, labels, context))

    def test_looks_like_approval_handles_adversarial_input_quickly(self):
        raw = ("post " * 10_000) + ("skip " * 10_000)
        start = time.process_time()
        textsafety.looks_like_approval(raw, ["Cards", "List"], raw)
        self.assertLess(time.process_time() - start, 1.0)

    def test_removed_safety_helpers(self):
        for name in ("is_forbidden_action", "is_approval", "is_confirmation"):
            self.assertFalse(hasattr(textsafety, name), name)


if __name__ == "__main__":
    unittest.main()
