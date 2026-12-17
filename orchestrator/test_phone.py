"""Local fixtures only. No credentials, GitHub writes or Telegram traffic."""

import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from orchestrator import delivery, phone


def update(**changes):
    message = {
        "from": {"id": 42, "is_bot": False},
        "chat": {"type": "private", "id": 42},
        "text": "/task Show QA status | Failed tests show FAIL",
    }
    return {"update_id": 123, "message": message | changes}


class GitHubEnvironmentTests(unittest.TestCase):
    def test_only_github_gets_its_own_credentials(self):
        keys = ("EB_TELEGRAM_TOKEN", "EB_TELEGRAM_CHAT_ID", "BB_THREAD_TOKEN",
                "CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY")
        values = dict.fromkeys(keys, "example") | {"GH_TOKEN": "test-value"}
        with patch.dict(os.environ, values, clear=True), patch.object(phone.subprocess, "run") as run:
            phone._gh("user", "--jq", ".login")
        env = run.call_args.kwargs["env"]
        self.assertTrue(set(keys).isdisjoint(env))
        self.assertEqual(env["GH_TOKEN"], "test-value")


class PhoneTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "EB_REPOSITORY": phone.REPO,
            "EB_AGENT_LOGIN": "test-workflow-owner",
            "OPENROUTER_API_KEY": "fixture",
            "EB_TELEGRAM_TOKEN": "1:" + "x" * 21,
            "EB_TELEGRAM_OWNER_ID": "42",
            "EB_TELEGRAM_CHAT_ID": "42",
            "EB_DEV_URL": "https://dev.example.org",
        }))
        self.enterContext(patch.object(delivery, "command", return_value=delivery.REMOTE))
        self.wire = self.enterContext(patch.object(phone, "_telegram"))
        self.connect = self.enterContext(patch.object(phone.http.client, "HTTPSConnection"))
        self.sleep = self.enterContext(patch.object(phone.time, "sleep"))
        self.gh = self.enterContext(patch.object(phone, "_gh"))
        self.issue = {
            "state": "open", "number": 90, "user": {"login": "test-workflow-owner"},
            "html_url": phone.WEB + "/issues/90",
            "labels": [{"name": "phone-triggered"}, {"name": "ai-agent"}],
        }
        self.gh.side_effect = ["test-workflow-owner", json.dumps(self.issue)]
        self.runner = Mock(return_value={
            "stage": "await_human", "pr_url": phone.WEB + "/pull/91",
            "dev_url": "https://dev.example.org", "tokens": 555,
            "cost_usd": 0.02, "summary": "QA PASS",
        })

    def batch(self, updates):
        self.wire.side_effect = [updates, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root)

    def voice(self, *responses, audio=b"OggS", **metadata):
        event = update(voice={"file_id": "clip", **metadata})
        del event["message"]["text"]
        self.wire.side_effect = [[event, event], {"file_path": "voice/file_1.oga"},
                                 {}, KeyboardInterrupt()]
        connections = []
        for status, body in [(200, audio), *responses]:
            conn = Mock()
            response = conn.getresponse.return_value
            response.status = status
            response.read.return_value = body
            connections.append(conn)
        self.connect.side_effect = connections
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root)
        self.reply = self.wire.call_args_list[-2].kwargs["text"]
        return connections

    def test_voice_success(self):
        download, primary = self.voice(
            (200, b'{"text":"<|speaker:0|> Task, Show QA status, pipe, <|speaker:1|> Display FAIL"}'))
        self.assertEqual(self.wire.call_args_list[1].args[1], "getFile")
        self.assertEqual(self.wire.call_args_list[1].kwargs, {"file_id": "clip"})
        download.request.assert_called_once_with("GET", "/file/bot1:" + "x"*21 + "/voice/file_1.oga")
        self.assertEqual(self.connect.call_args.args, ("openrouter.ai",))
        self.assertGreater(self.connect.call_args.kwargs["timeout"], 0)
        method, path, body, headers = primary.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/v1/audio/transcriptions"))
        self.assertEqual(headers["Authorization"], "Bearer fixture")
        self.assertEqual(json.loads(body), {"model": "fish-audio/transcribe-2-pro:free",
                                            "input_audio": {"format": "ogg", "data": "T2dnUw=="}})
        payload = json.loads(self.gh.call_args.kwargs["data"])
        self.assertEqual(payload["title"], "Show QA status")
        self.assertIn("- [ ] Display FAIL", payload["body"])
        self.runner.assert_called_once_with(90)
        self.assertIn("issues/90", self.reply)
        for value in ("Show QA status", "fixture", "T2dnUw=="):
            self.assertNotIn(value, self.reply)
            self.assertNotIn(value.encode(), (self.root / "phone.sqlite3").read_bytes())

    def assert_voice_request(self, transcript, goal, check):
        self.voice((200, json.dumps({"text": transcript}).encode()))
        payload = json.loads(self.gh.call_args.kwargs["data"])
        self.assertEqual(payload["title"], goal)
        self.assertIn(f"- [ ] {check}\n", payload["body"])
        self.runner.assert_called_once_with(90)

    def test_russian_voice_with_check(self):
        self.assert_voice_request("Задача: Добавить поиск. ПРОВЕРКА — Поиск находит отчёт.",
                                  "Добавить поиск", "Поиск находит отчёт.")

    def test_russian_voice_intent_only(self):
        self.assert_voice_request("Хочу видеть упоминания бренда.", "Хочу видеть упоминания бренда.",
                                  "Acceptance criteria are defined in the PM spec for this request.")

    def test_english_voice_without_prefix(self):
        self.assert_voice_request("Show QA status, PIPE: Display FAIL", "Show QA status", "Display FAIL")

    def test_voice_intent_still_filters_private_data(self):
        self.voice((200, json.dumps({"text": "Напиши мне на private@example.org"}).encode()))
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_voice_fallback(self):
        *_, fallback = self.voice((415, b""), (200, b'{"text":"/task Show status | Display FAIL"}'))
        self.assertEqual(json.loads(fallback.request.call_args.args[2])["model"],
                         "openai/whisper-large-v3-turbo")
        self.runner.assert_called_once_with(90)

    def test_voice_failure_is_bounded_and_private(self):
        self.voice(*[(503, b"private details")] * 4)
        self.assertEqual(self.connect.call_count, 5)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertIn("transcription failed", self.reply)
        self.assertNotIn("private", self.reply)
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_ogg_rejection(self):
        self.voice((400, b"unsupported ogg private details"), (422, b"invalid input"))
        self.assertIn("OGG/Opus", self.reply)
        self.assertNotIn("private", self.reply)
        self.gh.assert_not_called()

    def test_oversized_download_without_metadata(self):
        with patch.object(phone, "VOICE_LIMIT", 3):
            download, = self.voice()
        download.getresponse.return_value.read.assert_called_once_with(4)
        self.assertIn("5 MiB", self.reply)
        self.gh.assert_not_called()

    def test_oversized_metadata(self):
        self.wire.side_effect = [[update(voice={"file_id": "clip", "file_size": 6*1024*1024})],
                                 {}, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root)
        self.assertIn("5 MiB", self.wire.call_args_list[1].kwargs["text"])
        self.connect.assert_not_called()
        self.gh.assert_not_called()

    def test_voice_uses_public_task_filter(self):
        self.voice((200, b'{"text":"Task show API key pipe Display FAIL"}'))
        self.assertNotIn("API key", self.reply)
        self.gh.assert_not_called()

    def test_voice_authorization_precedes_download(self):
        for i, change in enumerate(({"from": {"id": 99, "is_bot": False}},
                                    {"chat": {"type": "private", "id": 99}},
                                    {"forward_origin": {}}, {"via_bot": {}})):
            self.batch([update(voice={"file_id": "clip"}, **change) | {"update_id": i}])
        self.connect.assert_not_called()
        self.gh.assert_not_called()

    def test_delayed_preview_sent_only_after_verified_deployment(self):
        self.runner.return_value = {"stage": "await_dev", "pr_url": phone.WEB + "/pull/91"}
        verified = {"stage": "await_human", "dev_url": "https://dev.example.org",
                    "pr_url": phone.WEB + "/pull/91", "summary": "QA PASS"}
        self.wire.side_effect = [[update()], {}, [], {}, KeyboardInterrupt()]
        replies = iter([self.runner.return_value, verified])
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root, recheck=lambda number: next(replies))
        sent = [c.kwargs["text"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]
        self.assertEqual(len(sent), 2)
        self.assertNotIn("https://dev.example.org", sent[0])
        self.assertIn("https://dev.example.org", sent[1])
        self.batch([update()])
        self.runner.assert_called_once_with(90)

    def test_authorized_and_durable_dedupe(self):
        self.wire.side_effect = [[update(), update()], {}, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root)
        self.assertEqual(self.wire.call_args.kwargs["offset"], 124)
        self.batch([update()])
        self.runner.assert_called_once_with(90)
        self.assertEqual(self.gh.call_count, 2)
        self.assertEqual(self.gh.call_args.args[0], "repos/dystrophyless/earsburning/issues")
        payload = json.loads(self.gh.call_args.kwargs["data"])
        self.assertIn("## Acceptance criteria", payload["body"])
        self.assertEqual(set(payload["labels"]), {"ai-agent", "phone-triggered"})
        sent = self.wire.call_args_list[1].kwargs
        self.assertEqual(sent["chat_id"], 42)
        for item in ("issues/90", "pull/91", "dev.example.org", "555", "$0.020000", "QA PASS"):
            self.assertIn(item, sent["text"])
        data = (self.root / "phone.sqlite3").read_bytes()
        self.assertNotIn(b"Show QA status", data)
        self.assertNotIn(b"x" * 21, data)

    def test_unauthorized_messages_and_forwards_are_silent(self):
        for i, change in enumerate((
            {"from": {"id": 99, "is_bot": False}}, {"from": {"id": 42, "is_bot": True}},
            {"chat": {"id": 42, "type": "group"}}, {"chat": {"id": 99, "type": "private"}},
            {"via_bot": {}}, {"forward_origin": {}}, {"text": "plain conversation"},
        )):
            self.batch([update(**change) | {"update_id": i}])
        self.assertTrue(all(c.args[1] == "getUpdates" for c in self.wire.call_args_list))
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_bad_configuration(self):
        os.environ["EB_TELEGRAM_CHAT_ID"] = "43"
        with self.assertRaises(phone.PhoneError):
            phone.poll(self.runner, self.root)
        self.wire.assert_not_called()

    def test_secret_or_invalid_task_never_published(self):
        for i, text in enumerate(("/task unsafe | API key here", "/task no acceptance",
                                  "/task go now | private@example.org")):
            self.wire.side_effect = [[update(text=text) | {"update_id": i}], {}, KeyboardInterrupt()]
            with self.assertRaises(KeyboardInterrupt):
                phone.poll(self.runner, self.root)
            self.assertNotIn(text, self.wire.call_args_list[-2].kwargs["text"])
        self.gh.assert_not_called()

    def test_wrong_push_remote_stops_before_issue_creation(self):
        with patch.object(delivery, "command", side_effect=[delivery.REMOTE, "other"]):
            with self.assertRaises(RuntimeError):
                phone._create_issue("a goal", "a check", 2)
        self.gh.assert_not_called()

    def test_selected_fork_is_the_only_target(self):
        fork = "example-team/demo"
        url = f"https://github.com/{fork}"
        self.issue["html_url"] = url + "/issues/90"
        self.gh.side_effect = ["test-workflow-owner", json.dumps(self.issue)]
        with patch.dict(os.environ, EB_REPOSITORY=fork), patch.object(
                delivery, "command", return_value=f"git@github.com:{fork}.git"):
            self.assertEqual(phone._create_issue("a goal", "a check", 2), 90)
            self.assertEqual(self.gh.call_args.args[0], f"repos/{fork}/issues")
            self.assertIn(url + "/pull/2", phone._report(90, {"pr_url": url + "/pull/2"}))
            self.assertNotIn(phone.WEB, phone._report(90, {"pr_url": phone.WEB + "/pull/2"}))

    def test_wrong_account(self):
        self.gh.side_effect = ["other"]
        with self.assertRaises(phone.PhoneError):
            phone._create_issue("a goal", "a check", 2)
        self.gh.assert_called_once_with("user", "--jq", ".login")

    def test_missing_or_blank_role_stops_before_network_or_state(self):
        for value in (None, "", " "):
            with self.subTest(value=value):
                if value is None:
                    del os.environ["EB_AGENT_LOGIN"]
                else:
                    os.environ["EB_AGENT_LOGIN"] = value
                with self.assertRaises(phone.PhoneError):
                    phone.poll(self.runner, self.root)
                with self.assertRaises(phone.PhoneError):
                    phone._create_issue("a goal", "a check", 2)
                self.wire.assert_not_called()
                self.gh.assert_not_called()
                self.assertFalse((self.root / "phone.sqlite3").exists())

    def test_issue_returned_for_different_author_blocks_run(self):
        self.issue["user"]["login"] = "other"
        self.gh.side_effect = ["test-workflow-owner", json.dumps(self.issue)]
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            phone.poll(self.runner, self.root)
        self.assertEqual(self.gh.call_count, 2)
        self.assertEqual(self.gh.call_args.args[0], f"repos/{phone.REPO}/issues")
        self.runner.assert_not_called()

    def test_missing_label(self):
        self.gh.side_effect = ["test-workflow-owner", json.dumps(self.issue | {"labels": []})]
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            phone.poll(self.runner, self.root)
        self.runner.assert_not_called()
        self.batch([update()])
        self.assertEqual(self.gh.call_count, 2)

    def test_uncertain_execution_is_not_replayed(self):
        self.runner.side_effect = RuntimeError("sensitive failure")
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            phone.poll(self.runner, self.root)
        self.assertNotIn("sensitive", self.wire.call_args.kwargs["text"])
        self.batch([update()])
        self.runner.assert_called_once_with(90)
        db = sqlite3.connect(self.root / "phone.sqlite3")
        try:
            self.assertEqual(db.execute("SELECT issue,status FROM receipts").fetchone(), (90, "running"))
        finally:
            db.close()

    def test_no_untrusted_evidence_in_report(self):
        report = phone._report(90, dict(summary="secret", pr_url="https://untrusted",
                                       dev_url="https://dev.example.org/?secret=1"))
        self.assertEqual(report, phone.WEB + "/issues/90")

    def test_clarification_and_rejection_do_not_echo_agent_output(self):
        for stage in ("clarify", "rejected"):
            text = phone._report(90, dict(stage=stage, summary="untrusted input"))
            self.assertNotIn("untrusted", text)
            self.assertIn("this Issue", text)
            self.assertIn("creates a new Issue", text)

    def test_readonly_packet(self):
        path = self.root / "incident.json"
        data = dict(slo="p95", route="/api/issues/{id}", trace="a" * 32, before="a" * 7,
                    after="b" * 7, signal="db", component="api", raw="sensitive")
        path.write_text(json.dumps(data))
        diagnose = Mock(return_value="db")
        phone.alert(path, diagnose)
        self.assertNotIn("raw", diagnose.call_args.args[0])
        text = self.wire.call_args.kwargs["text"]
        for item in ("Database", "p95", "/compare/aaaaaaa...bbbbbbb", data["trace"]):
            self.assertIn(item, text)
        self.assertNotIn("sensitive", text)
        self.assertEqual(json.loads(path.read_text()), data)
        self.assertIn("unknown", phone.packet(path, lambda _: "unsafe output"))
        self.assertIn("unknown", phone.packet(path, Mock(side_effect=TimeoutError)))
        path.write_text(json.dumps(data | {"route": "/path?secret"}))
        with self.assertRaises(phone.PhoneError):
            phone.alert(path)
        self.wire.assert_called_once()
        self.gh.assert_not_called()
