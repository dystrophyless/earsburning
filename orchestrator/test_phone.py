"""Local fixtures only. No credentials, GitHub writes or Telegram traffic."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import ANY, Mock, patch

from orchestrator import delivery, graph, phone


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


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE progress (id INTEGER, key TEXT, PRIMARY KEY (id, key))")
        self.addCleanup(self.db.close)
        self.send = self.enterContext(patch.object(phone, "_send"))
        self.progress = phone._Progress(self.db, "token", 42, 7)

    def sent(self):
        return [call.args[2] for call in self.send.call_args_list]

    def test_fixed_messages_for_started_stages_and_stops(self):
        for stage, attempt in (("intake", 1), ("pm", 1), ("consistency_review", 1), ("dev", 1), ("qa", 1),
                               ("deploy_dev", 1)):
            self.progress(dict(stage=stage, attempt=attempt, reason="free text sk-secret"))
        self.assertEqual(self.sent(), ["Planning started.", "Development started.", "QA started."])
        self.progress(dict(stage="qa", attempt=1, target="escalate", reason="raw log token=abc"))
        self.assertEqual(self.sent()[-1], "Stopped at QA: needs human review.")
        self.progress(dict(stage="dev", attempt=2, target="budget_exhausted"))
        self.assertEqual(self.sent()[-1], "Stopped at development: budget exhausted.")
        self.progress(dict(stage="qa", attempt=2, target="deploy_dev"))
        self.assertEqual(len(self.sent()), 5)
        for value in ("free text", "sk-secret", "raw log", "token=abc"):
            self.assertNotIn(value, "\n".join(self.sent()))
        self.assertTrue(all(c.args[3] == phone.PROGRESS_WAIT for c in self.send.call_args_list))

    def test_repeat_events_are_not_sent_twice_but_new_attempts_are(self):
        for attempt in (1, 1, 2):
            self.progress(dict(stage="dev", attempt=attempt))
        self.assertEqual(self.sent(), ["Development started."] * 2)
        restarted = phone._Progress(self.db, "token", 42, 7)
        restarted(dict(stage="dev", attempt=2))
        self.assertEqual(len(self.sent()), 2)

    def test_failed_sender_is_swallowed_and_not_retried(self):
        self.send.side_effect = phone.PhoneError("down")
        self.progress(dict(stage="pm", attempt=1))
        self.progress(dict(stage="pm", attempt=1))
        self.assertEqual(self.send.call_count, 1)

    def test_interrupted_names_only_a_known_stage(self):
        self.assertNotIn("during", self.progress.interrupted())
        self.progress(dict(stage="dev", attempt=1))
        self.assertIn("during development", self.progress.interrupted())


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
        # Progress messages have their own tests. Keep the legacy wire sequences unchanged.
        self.silence = patch.object(phone._Progress, "send")
        self.silence.start()
        self.addCleanup(self.silence.stop)
        self.connect = self.enterContext(patch.object(phone.http.client, "HTTPSConnection"))
        self.sleep = self.enterContext(patch.object(phone.time, "sleep"))
        self.gh = self.enterContext(patch.object(phone, "_gh"))
        self.project = self.enterContext(patch.object(phone, "_project", return_value=dict(
            map="PROJECT_MAP.md", main="a"*40, production=None, catalog={})))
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

        self.agent = Mock(return_value=dict(verdict="pass", summary="Useful for release review.",
                                           tokens=10, cost_usd=0.01))
        self.budget = graph.Budget(100, 1)

    def poll(self, **kwargs):
        phone.poll(self.runner, self.root, agent=self.agent, budget=self.budget, mode="live", **kwargs)

    def turn(self, uid, text):
        self.wire.side_effect = [[update(text=text) | {"update_id": uid}], {}, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.poll()
        return self.wire.call_args_list[-2].kwargs["text"]

    def test_duplicate_requires_difference_before_publication(self):
        self.project.return_value["catalog"] = {"44": dict(kind="PR", state="open", title="Voice requests")}
        self.agent.return_value.update(summary="WORK 44 Which languages?")
        reply = self.turn(1, "Add voice messages")
        self.assertIn(phone.WEB + "/pull/44", reply)
        self.assertNotIn("WORK", reply)
        self.gh.assert_not_called()
        self.agent.return_value.update(summary="Support Spanish.")
        self.turn(2, "Spanish only")
        self.assertNotIn("Voice requests", self.gh.call_args.kwargs["data"])
        self.runner.assert_called_once()

    def test_catalog_match_without_keyword_hits(self):
        self.project.return_value["catalog"] = {
            "51": dict(kind="issue", state="open", title="Telegram notifications")}
        self.agent.return_value.update(verdict="clarify", summary="WORK 51 Что нужно добавить?")
        self.assertIn(phone.WEB + "/issues/51", self.turn(1, "Покажи, на каком этапе работа"))
        self.gh.assert_not_called()

    def test_punctuated_reference_preserves_question_and_link(self):
        self.project.return_value["catalog"] = {
            "51": dict(kind="issue", state="open", title="Telegram notifications")}
        for uid, mark in enumerate((".", ":"), 1):
            with self.subTest(mark=mark):
                self.agent.return_value.update(verdict="clarify", summary=f"WORK 51{mark} Что добавить?")
                self.assertEqual(self.turn(uid, "Покажи расходы"),
                                 f"Что добавить?\nissue (open) {phone.WEB}/issues/51")
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_exact_generated_title_prevents_automatic_pass(self):
        query = "Добавь уведомления о ходе выполнения задачи. " * 4
        self.project.return_value["catalog"] = {
            "51": dict(kind="issue", state="open", title=query[:100].strip())}
        self.assertIn(phone.WEB + "/issues/51", self.turn(1, query))
        self.gh.assert_not_called()

    def test_unverified_reference_never_publishes(self):
        self.project.return_value["catalog"] = {
            "51": dict(kind="issue", state="open", title="Telegram notifications")}
        for uid, summary in enumerate(("WORK 1 Missing", "WORK invalid", "WORK 99. Missing",
                                       "WORK 51.", "WORK 51.2 Invalid", "WORK 51: user@example.com")):
            self.agent.return_value.update(summary=summary)
            self.assertIn("stopped", self.turn(uid, "Add voice messages"))
        self.gh.assert_not_called()

    def test_reject_before_github(self):
        self.agent.return_value.update(verdict="reject", summary="This feature already exists.")
        self.assertEqual(self.turn(1, "Добавить поиск"), "This feature already exists.")
        self.gh.assert_not_called()
        self.runner.assert_not_called()
        with closing(sqlite3.connect(self.root / "phone.sqlite3")) as db:
            status, raw = db.execute("SELECT status,event FROM intake_spend").fetchone()
            self.assertEqual(status, "rejected")
            self.assertEqual(json.loads(raw)["tokens"], 10)
            self.assertEqual(json.loads(raw)["cost_usd"], 0.01)
            self.assertIsNone(db.execute("SELECT * FROM conversation").fetchone())

    def test_clarification_with_russian_quotes(self):
        question = "Показывать «0» или скрыть строку?"
        self.agent.return_value.update(verdict="clarify", summary=question)
        self.assertEqual(self.turn(1, "Improve reporting"), question)
        self.gh.assert_not_called()

    def test_clarify_across_restart_then_start_pm(self):
        self.agent.return_value.update(verdict="clarify", summary="Which report?")
        self.assertEqual(self.turn(1, "Improve reporting"), "Which report?")
        self.gh.assert_not_called()
        self.batch([update(text="wrong", chat={"id": 99, "type": "private"}) | {"update_id": 2}])
        self.agent.return_value = dict(verdict="pass", summary="Add totals to QA.", tokens=15, cost_usd=0.02)
        self.turn(3, "The QA report")
        stage, context, usd, tokens, seconds = self.agent.call_args.args
        self.assertEqual((stage, usd, tokens, seconds), ("intake", 0.99, 90, 300))
        self.assertEqual(context["issue"]["body"], [
            {"owner": "Improve reporting"}, {"intake": "Which report?"}, {"owner": "The QA report"}])
        payload = json.loads(self.gh.call_args.kwargs["data"])
        for text in ("Improve reporting", "The QA report", "Add totals to QA."):
            self.assertIn(text, payload["body"])
        self.assertNotIn("Which report?", payload["body"])
        self.assertNotIn("- [ ]", payload["body"])
        number, intake, _ = self.runner.call_args.args
        issue = dict(number=number, **payload)
        with closing(graph.Journal(self.root / "graph.db")) as journal:
            with self.assertRaises(ValueError):
                journal.start(issue | {"title": "changed"}, self.budget, "live", intake=intake)
            journal.start(issue, self.budget, "live", intake=intake)
            self.assertEqual([e["tokens"] for e in journal.history()], [10, 15])
            self.assertEqual(journal.history()[-1]["summary"], "Add totals to QA.")
            self.assertEqual(journal.load()["cost_usd"], 0.03)
            source = Mock()
            source.read_issue.return_value = issue
            pm = Mock(return_value=dict(verdict="fail", summary="Needs work", tokens=2, cost_usd=0.01))
            graph.run(journal, source, pm, None, "live", max_steps=1)
            pm.assert_called_once_with("pm", ANY, 0.97, 75, 300)
            self.assertEqual(pm.call_args.args[1]["project_evidence"]["main"], "a"*40)
            self.assertNotIn("PROJECT_MAP", payload["body"])
            self.assertEqual(pm.call_args.args[1]["outputs"]["intake"], "Add totals to QA.")

    def test_three_round_limit(self):
        self.agent.return_value.update(verdict="clarify", summary="What outcome?")
        for uid in range(3):
            reply = self.turn(uid, "More detail")
        self.assertIn("three rounds", reply)
        self.gh.assert_not_called()
        self.turn(4, "Fresh request")
        self.assertEqual(self.agent.call_args.args[1]["issue"]["body"], [{"owner": "Fresh request"}])

    def test_budget_shared_before_publication(self):
        self.budget = graph.Budget(20, 1)
        self.agent.return_value.update(verdict="clarify")
        self.turn(1, "Improve reporting")
        self.agent.return_value.update(verdict="pass")
        self.assertIn("budget", self.turn(2, "The QA report"))
        self.gh.assert_not_called()

    def test_private_intake_output_stops_dispatch(self):
        self.agent.return_value.update(summary="Send to private@example.org")
        self.assertNotIn("private@example.org", self.turn(1, "Improve reporting"))
        self.gh.assert_not_called()

    def batch(self, updates):
        self.wire.side_effect = [updates, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.poll()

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
            self.poll()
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
        self.assertIn("Show QA status, pipe, Display FAIL", payload["body"])
        self.runner.assert_called_once_with(90, ANY, ANY)
        self.assertIn("issues/90", self.reply)
        for value in ("Show QA status", "fixture", "T2dnUw=="):
            self.assertNotIn(value, self.reply)
            self.assertNotIn(value.encode(), (self.root / "phone.sqlite3").read_bytes())

    def assert_voice_request(self, transcript):
        self.voice((200, json.dumps({"text": transcript}).encode()))
        self.assertEqual(self.agent.call_args.args[1]["issue"]["body"], [{"owner": transcript}])
        self.runner.assert_called_once_with(90, ANY, ANY)

    def test_russian_voice_with_check(self):
        self.assert_voice_request("Задача: Добавить поиск. ПРОВЕРКА — Поиск находит отчёт.")

    def test_russian_voice_intent_only(self):
        self.assert_voice_request("Хочу видеть упоминания бренда.")

    def test_english_voice_without_prefix(self):
        self.assert_voice_request("Show QA status, PIPE: Display FAIL")

    def test_voice_intent_still_filters_private_data(self):
        self.voice((200, json.dumps({"text": "Напиши мне на private@example.org"}).encode()))
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_voice_fallback(self):
        *_, fallback = self.voice((415, b""), (200, b'{"text":"/task Show status | Display FAIL"}'))
        self.assertEqual(json.loads(fallback.request.call_args.args[2])["model"],
                         "openai/whisper-large-v3-turbo")
        self.runner.assert_called_once_with(90, ANY, ANY)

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
            self.poll()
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
            self.poll(recheck=lambda number: next(replies))
        sent = [c.kwargs["text"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]
        self.assertEqual(len(sent), 2)
        self.assertNotIn("https://dev.example.org", sent[0])
        self.assertIn("https://dev.example.org", sent[1])
        self.batch([update()])
        self.runner.assert_called_once_with(90, ANY, ANY)

    def test_authorized_and_durable_dedupe(self):
        self.wire.side_effect = [[update(), update()], {}, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.poll()
        self.assertEqual(self.wire.call_args.kwargs["offset"], 124)
        self.batch([update()])
        self.runner.assert_called_once_with(90, ANY, ANY)
        self.assertEqual(self.gh.call_count, 2)
        self.assertEqual(self.gh.call_args.args[0], "repos/dystrophyless/earsburning/issues")
        payload = json.loads(self.gh.call_args.kwargs["data"])
        self.assertIn("## Acceptance criteria", payload["body"])
        self.assertEqual(set(payload["labels"]), {"ai-agent", "phone-triggered"})
        sent = self.wire.call_args_list[1].kwargs
        self.assertEqual(sent["chat_id"], 42)
        for item in ("issues/90", "pull/91", "dev.example.org", "555", "$0.02", "QA PASS"):
            self.assertIn(item, sent["text"])
        data = (self.root / "phone.sqlite3").read_bytes()
        self.assertNotIn(b"Show QA status", data)
        self.assertNotIn(b"x" * 21, data)

    def test_report_formats_numbers_only_for_display(self):
        for tokens, expected in [(0, "0"), (999, "999"), (1000, "1 000"), (1234567, "1 234 567")]:
            with self.subTest(tokens=tokens):
                result = dict(tokens=tokens, cost_usd=0.06891, estimated=True)
                self.assertEqual(phone._report(90, result).splitlines()[-2:],
                                 [f"Tokens: {expected}", "Budget estimate: $0.07"])
                self.assertEqual(result, dict(tokens=tokens, cost_usd=0.06891, estimated=True))

    def test_owner_gets_acceptance_and_intake_messages_before_the_run(self):
        self.silence.stop()
        self.runner.side_effect = lambda n, intake, progress: (
            progress(dict(stage="qa", attempt=1)), self.runner.return_value)[1]
        self.wire.side_effect = [[update()], {}, {}, {}, {}, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.poll()
        sent = [c.kwargs["text"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]
        self.assertEqual(sent[0], "Request accepted.")
        self.assertEqual(sent[1], "Intake passed. " + phone.WEB + "/issues/90")
        self.assertEqual(sent[2], "QA started.")
        self.assertIn("pull/91", sent[3])
        waits = [c.kwargs["wait"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]
        self.assertEqual(waits, [phone.PROGRESS_WAIT] * 3 + [40])
        db = sqlite3.connect(self.root / "phone.sqlite3")
        try:
            keys = {k for _, k in db.execute("SELECT id,key FROM progress")}
        finally:
            db.close()
        self.assertEqual(keys, {"accepted", "intake", "qa:1"})

    def test_notification_failure_does_not_stop_the_run(self):
        self.silence.stop()
        self.wire.side_effect = [[update()], phone.PhoneError("down"), phone.PhoneError("down"), {},
                                 KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.poll()
        self.runner.assert_called_once_with(90, ANY, ANY)
        sent = [c.kwargs["text"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]
        self.assertIn("pull/91", sent[-1])

    def test_interrupted_run_names_the_last_started_stage(self):
        self.runner.side_effect = lambda n, intake, progress: (
            progress(dict(stage="dev", attempt=1)), 1 / 0)[1]
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            self.poll()
        self.assertIn("during development", self.wire.call_args.kwargs["text"])

    def test_unauthorized_messages_and_forwards_are_silent(self):
        for i, change in enumerate((
            {"from": {"id": 99, "is_bot": False}}, {"from": {"id": 42, "is_bot": True}},
            {"chat": {"id": 42, "type": "group"}}, {"chat": {"id": 99, "type": "private"}},
            {"via_bot": {}}, {"forward_origin": {}}, {"text": None},
        )):
            self.batch([update(**change) | {"update_id": i}])
        self.assertTrue(all(c.args[1] == "getUpdates" for c in self.wire.call_args_list))
        self.gh.assert_not_called()
        self.runner.assert_not_called()

    def test_bad_configuration(self):
        os.environ["EB_TELEGRAM_CHAT_ID"] = "43"
        with self.assertRaises(phone.PhoneError):
            self.poll()
        self.wire.assert_not_called()

    def test_secret_or_invalid_task_never_published(self):
        for i, text in enumerate(("/task unsafe | API key here", "   ",
                                  "/task go now | private@example.org")):
            self.wire.side_effect = [[update(text=text) | {"update_id": i}], {}, KeyboardInterrupt()]
            with self.assertRaises(KeyboardInterrupt):
                self.poll()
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
            self.assertEqual(phone._create_issue("a goal", "a check", 2)[0], 90)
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
                    self.poll()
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
            self.poll()
        self.assertEqual(self.gh.call_count, 2)
        self.assertEqual(self.gh.call_args.args[0], f"repos/{phone.REPO}/issues")
        self.runner.assert_not_called()

    def test_missing_label(self):
        self.gh.side_effect = ["test-workflow-owner", json.dumps(self.issue | {"labels": []})]
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            self.poll()
        self.runner.assert_not_called()
        self.batch([update()])
        self.assertEqual(self.gh.call_count, 2)

    def test_uncertain_execution_is_not_replayed(self):
        self.runner.side_effect = RuntimeError("sensitive failure")
        self.wire.side_effect = [[update()], {}]
        with self.assertRaises(phone.PhoneError):
            self.poll()
        self.assertNotIn("sensitive", self.wire.call_args.kwargs["text"])
        self.batch([update()])
        self.runner.assert_called_once_with(90, ANY, ANY)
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
            self.assertIn("starts a separate request", text)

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
