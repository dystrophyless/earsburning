"""Offline phone workflow fixture for #286 with zero real usage."""

from contextlib import closing
from functools import partial
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from . import delivery, graph, phone
from .proof import Fixture


MODE = "fixture"
OWNER = 42
TOKEN = "1:offline-fixture"
LOGIN = "fixture-agent"
REQUEST = "Keep repeated observations from reopening a decision."
INTAKE = "Compare decision revisions before reopening."
SPLIT = "Split this request into smaller changes."
DEV_URL = "https://dev.example.org"
ISSUE_URL = f"{phone.WEB}/issues/90"
PR_URL = f"{phone.WEB}/pull/91"
SHA = "a" * 40


class PhoneDelivery(Fixture):
    def __init__(self, directory, posted):
        super().__init__(directory)
        self.posted = posted

    def read_issue(self):
        payload, = self.posted
        return dict(number=90, **payload)

    def publish(self, summary, expected_digest):
        if self.snapshot() != expected_digest or not summary.startswith("QA PASS."):
            raise AssertionError("Fixture changes must pass QA before publishing")
        return dict(pr_url=PR_URL, dev_url=DEV_URL, sha=SHA, ci=[])


class ScriptedAgent:
    def __init__(self, intake, dev_summary):
        self.intake = intake
        self.dev_summary = dev_summary
        self.calls = []

    def at(self, tree):
        return partial(self, tree=tree)

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout, *, tree=None):
        self.calls.append(stage)
        verdict = "pass"
        if stage == "intake":
            verdict, summary = self.intake
        elif stage == "pm":
            if context.get("compact") is not True:
                raise AssertionError("Expected compact phone planning")
            spec = ("## Goal\nKeep repeat observations closed.\n## Acceptance criteria\n"
                    f"- [ ] {Fixture.criterion}\n"
                    "## Out of scope\nIngestion\n## Constraints\nNo external calls")
            task = dict(id="decision", goal="Compare revisions strictly", files=["decision.py"],
                        depends=[], criteria=[1], tests=["Repeated revisions stay closed"])
            summary = {
                "specification": spec,
                "plan": "UI: none\nCompare the old and new revision in the decision module.",
                "tasks": "```json tasks\n" + json.dumps([task]) + "\n```",
            }[context["pm_step"]]
        elif stage == "consistency_review":
            summary = "OK"
        elif stage == "dev":
            (tree / "decision.py").write_text("def reopen(old, new): return new > old\n",
                                             encoding="utf-8")
            summary = self.dev_summary
        elif stage == "qa":
            summary = json.dumps([dict(criterion=Fixture.criterion, verdict="PASS",
                                       evidence="Checked equal and increasing revisions")])
        else:
            raise AssertionError(f"Unscripted agent stage {stage}")
        # Scripted values exercise accounting. No provider is called or billed.
        return dict(verdict=verdict, summary=summary, tokens=10, cost_usd=0.02)


class PhoneEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.state_dir = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.enterContext(closing(sqlite3.connect(self.state_dir / "phone.sqlite3")))
        self.db.executescript("""
            CREATE TABLE receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT);
            CREATE TABLE conversation (id INTEGER PRIMARY KEY, data TEXT);
            CREATE TABLE intake_spend (id INTEGER PRIMARY KEY, status TEXT, event TEXT);
            CREATE TABLE progress (id INTEGER, key TEXT, PRIMARY KEY (id, key));
        """)
        self.posted = []
        self.sent = []
        self.budget = graph.Budget(tokens=1_000_000, usd=5, turn_tokens=25_000, turn_usd=0.25,
                                   turn_max_tokens=250_000, turn_max_usd=1)
        self.enterContext(patch.dict(os.environ, {
            "EB_AGENT_LOGIN": LOGIN, "EB_DEV_URL": DEV_URL, "OPENROUTER_API_KEY": "offline-fixture",
        }))
        self.enterContext(patch.object(phone, "_telegram", side_effect=self.telegram))
        self.enterContext(patch.object(phone, "repository", return_value=phone.REPO))
        self.enterContext(patch.object(phone, "check_origin"))
        self.enterContext(patch.object(phone, "verify_product"))
        self.enterContext(patch.object(phone, "_project", return_value={"catalog": {}}))
        self.gh = self.enterContext(patch.object(phone, "_gh", side_effect=self.github))
        # Intake's clean-checkout preflight must be independent of the test runner's worktree.
        self.enterContext(patch.object(phone, "command", side_effect=self.git))
        self.download = self.enterContext(patch.object(phone, "_download", return_value=b"fixture ogg"))
        self.transcription = Mock()
        self.transcription.getresponse.return_value = Mock(
            status=200, **{"read.return_value": json.dumps({"text": REQUEST}).encode("utf-8")})
        self.https = self.enterContext(patch.object(
            phone.http.client, "HTTPSConnection", return_value=self.transcription))

    def telegram(self, token, method, *, wait, **payload):
        self.assertEqual((token, method, payload["chat_id"]), (TOKEN, "sendMessage", OWNER))
        self.sent.append(payload["text"])

    def github(self, *args, data=None):
        if args == ("user", "--jq", ".login"):
            return LOGIN
        self.assertEqual(args, (f"repos/{phone.REPO}/issues", "--method", "POST", "--input", "-"))
        payload = json.loads(data)
        self.posted.append(payload)
        return json.dumps(dict(number=90, state="open", html_url=ISSUE_URL,
                               user={"login": LOGIN}, labels=[{"name": label} for label in payload["labels"]]))

    def git(self, root, *args):
        self.assertEqual(root, phone.ROOT)
        return {("git", "status", "--porcelain"): "", ("git", "rev-parse", "HEAD"): SHA}[args]

    def handle(self, *, intake=("pass", INTAKE), dev_summary="Compared fixture revisions.", **content):
        self.agent = ScriptedAgent(intake, dev_summary)
        message = {"from": {"id": OWNER, "is_bot": False}, "chat": {"id": OWNER, "type": "private"},
                   **content}
        phone._handle(self.db, TOKEN, OWNER, dict(update_id=1, message=message), self.run_issue,
                      self.agent, self.budget, MODE, state_dir=self.state_dir)

    def run_issue(self, number, intake, progress):
        self.assertEqual(number, 90)
        workspace = self.state_dir / "workspace"
        workspace.mkdir()
        fixture = PhoneDelivery(workspace, self.posted)
        journal = graph.Journal(self.state_dir / "issue-90.sqlite3")
        try:
            journal.start(fixture.read_issue(), self.budget, MODE, intake=intake)
            # The offline publisher returns no CI rows and this fixture has no required CI jobs.
            with patch.object(delivery, "REQUIRED_CHECKS", ()):
                self.result = graph.run(journal, fixture, self.agent, fixture.checks, MODE,
                                        progress=progress)
            self.trace = journal.history()
        finally:
            journal.close()
        return self.result

    def assert_preview(self):
        payload, = self.posted
        self.assertCountEqual(payload["labels"], ["ai-agent", "phone-triggered"])
        self.assertEqual(payload["title"], REQUEST)
        self.assertIn(f"## Description\n\n{REQUEST}\n\n## Intake\n\n{INTAKE}\n", payload["body"])
        stages = ["intake", "pm", "consistency_review", "dev", "qa", "deploy_dev", "await_human"]
        self.assertEqual([(event["stage"], event["target"]) for event in self.trace],
                         list(zip(stages, stages[1:])),
                         [event["reason"] for event in self.trace])
        self.assertEqual(self.result["stage"], stages[-1])
        self.assertEqual(self.result["plan"]["criteria"], [Fixture.criterion])
        self.assertEqual(self.result["sha"], SHA)
        self.assertEqual(self.db.execute("SELECT issue, status FROM receipts").fetchall(),
                         [(90, "reported")])

        final, = [message for message in self.sent if any(
            marker in message for marker in (DEV_URL, PR_URL, "QA PASS", "Total:"))]
        self.assertEqual(final, self.sent[-1])
        budget_lines = [
            "Intake: 10 tokens, $0.02",
            "PM: 30 tokens, $0.06",
            "Review: 10 tokens, $0.02",
            "Dev: 10 tokens, $0.02",
            "QA: 10 tokens, $0.02",
            "Deploy: 0 tokens, $0.00",
            "Total: 70 tokens",
            "Cost: $0.14",
        ]
        final_lines = final.splitlines()
        for line in (ISSUE_URL, "await_human", PR_URL, DEV_URL, "QA PASS"):
            self.assertIn(line, final_lines)
        self.assertEqual(final_lines[-len(budget_lines):], budget_lines)
        self.assertEqual(phone.budget_report(self.db, self.state_dir).splitlines(),
                         [ISSUE_URL, *budget_lines])

    def test_text_request_reaches_preview(self):
        self.handle(text=REQUEST)
        self.assert_preview()
        self.download.assert_not_called()
        self.https.assert_not_called()

    def test_voice_request_reaches_preview(self):
        voice = {"file_id": "fixture-voice", "file_size": 11}
        self.handle(voice=voice)
        self.assert_preview()
        self.download.assert_called_once_with(TOKEN, voice)
        self.https.assert_called_once_with("openrouter.ai", timeout=30)
        self.transcription.request.assert_called_once()
        method, path, body, _ = self.transcription.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/v1/audio/transcriptions"))
        self.assertEqual(json.loads(body)["input_audio"], {"data": "Zml4dHVyZSBvZ2c=", "format": "ogg"})

    def test_agent_summary_does_not_leak_into_messages(self):
        secret_like = "sk-offlinefixtureonly"
        free_text = "The private fixture records an unfinished revision."
        self.handle(text=REQUEST, dev_summary=f"{free_text} {secret_like}")
        self.assert_preview()
        self.assertIn(free_text, self.result["outputs"]["dev"])
        for message in self.sent:
            self.assertNotIn(free_text, message)
            self.assertNotIn(secret_like, message)

    def test_split_ends_at_intake_without_an_issue(self):
        self.handle(text="Rewrite every screen and replace the storage layer.",
                    intake=("clarify", f"SPLIT {SPLIT}"))
        self.assertEqual(self.agent.calls, ["intake"])
        self.gh.assert_not_called()
        self.assertEqual(self.posted, [])
        self.assertFalse((self.state_dir / "issue-90.sqlite3").exists())
        status, recorded = self.db.execute("SELECT status, event FROM intake_spend").fetchone()
        event = json.loads(recorded)
        self.assertEqual(self.sent, [
            "Request accepted.",
            "Stopped at Intake: needs clarification.\n"
            "Reason: request_too_large\n"
            "Split this request into smaller changes or move it to the operator workflow.\n"
            f"Total: {event['tokens']} tokens\n"
            f"Cost: ${event['cost_usd']:.2f}",
        ])
        for message in self.sent:
            self.assertNotIn(SPLIT, message)
        self.assertEqual(status, "clarify")
        self.assertEqual(event["reason"], "Request too large")
