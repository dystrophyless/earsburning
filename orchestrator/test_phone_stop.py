"""Offline phone intake, stop reporting and receipt tests for #286."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from orchestrator import graph, phone


ISSUE_URL = f"{phone.WEB}/issues/286"
PR_URL = f"{phone.WEB}/pull/287"
DEV_URL = "https://dev.example.org"
INTAKE = dict(verdict="pass", summary="Show QA totals.", tokens=10, cost_usd=0.01)
PRIVATE_SUMMARY = "Unpublished findings include sk-exampleonly"
SPLIT_STOP = ("Stopped at Intake: needs clarification.\nReason: request_too_large\n"
              "Split this request into smaller changes or move it to the operator workflow.")


def update(uid=1, text="Show QA totals"):
    return dict(update_id=uid, message={
        "from": {"id": 42, "is_bot": False},
        "chat": {"id": 42, "type": "private"},
        "text": text,
    })


class PhoneStopTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.receipts = self.root / "phone.sqlite3"
        self.trace = self.root / "issue-286.sqlite3"
        self.enterContext(patch.dict(os.environ, {
            "EB_AGENT_LOGIN": "test-workflow-owner",
            "EB_REPOSITORY": phone.REPO,
            "EB_TELEGRAM_TOKEN": "1:" + "x" * 21,
            "EB_TELEGRAM_OWNER_ID": "42",
            "EB_TELEGRAM_CHAT_ID": "42",
            "EB_DEV_URL": DEV_URL,
        }))
        self.enterContext(patch.object(phone, "check_origin"))
        self.enterContext(patch.object(phone, "verify_product"))
        self.enterContext(patch.object(phone, "_project", return_value={"catalog": {}}))
        issue = dict(number=286, state="open", html_url=ISSUE_URL,
                     user={"login": "test-workflow-owner"},
                     labels=[{"name": "ai-agent"}, {"name": "phone-triggered"}])
        self.gh = self.enterContext(patch.object(
            phone, "_gh", side_effect=["test-workflow-owner", json.dumps(issue)]))
        self.wire = self.enterContext(patch.object(phone, "_telegram"))
        self.agent = Mock(return_value=INTAKE.copy())
        self.runner = Mock(return_value=dict(stage="await_human", summary=PRIVATE_SUMMARY))
        self.budget = graph.Budget(100, 1)

    def poll(self, *updates, recheck=None):
        batches = iter([list(updates)])

        def transport(token, method, **payload):
            if method == "getUpdates":
                batch = next(batches, None)
                if batch is None:
                    raise KeyboardInterrupt
                return batch

        self.wire.side_effect = transport
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root, agent=self.agent, budget=self.budget,
                       mode="live", recheck=recheck)

    def sent(self):
        return [call.kwargs["text"] for call in self.wire.call_args_list
                if call.args[1] == "sendMessage"]

    def query(self, sql):
        with closing(sqlite3.connect(self.receipts)) as db:
            return db.execute(sql).fetchall()

    def assert_intake_only(self, count):
        self.gh.assert_not_called()
        self.runner.assert_not_called()
        self.assertEqual([call.args[0] for call in self.agent.call_args_list], ["intake"] * count)

    def journal(self, number, intake):
        payload = json.loads(self.gh.call_args.kwargs["data"])
        issue = dict(number=number, **payload)
        with closing(graph.Journal(self.trace)) as journal:
            journal.start(issue, self.budget, "live", intake=intake)
        return issue

    def test_split_for_large_and_infrastructure_requests(self):
        for uid, (request, verdict) in enumerate([
            ("Add billing, onboarding, search and a team dashboard", "pass"),
            ("Change the DNS and deployment workflow", "reject"),
        ], 1):
            self.agent.return_value.update(verdict=verdict, summary="SPLIT Private arbitrary prose")
            self.poll(update(uid, request))
            self.assertEqual(self.sent()[-1], f"{SPLIT_STOP}\nTotal: {10 * uid} tokens\nCost: ${0.01 * uid:.2f}")
        self.assert_intake_only(2)
        self.assertNotIn("Private arbitrary prose", "\n".join(self.sent()))
        for status, raw in self.query("SELECT status,event FROM intake_spend ORDER BY id"):
            event = json.loads(raw)
            self.assertEqual((status, event["target"], event["reason"]),
                             ("clarify", "clarify", "Request too large"))

    def test_split_does_not_override_budget_exhaustion(self):
        # Also exercise the defensive case of a stale output at a terminal budget stage.
        def exhausted(state, draft, agent, checks, budget):
            state["pending"].update(target="budget_exhausted", reason="Below the per-turn minimum")
            state.update(stage="budget_exhausted", pending=None,
                         outputs={"intake": "SPLIT Which feature comes first?"})

        with patch.object(graph, "finish_node", side_effect=exhausted):
            self.poll(update())
        self.assert_intake_only(0)
        self.assertEqual(self.sent()[-1], "Stopped at Intake: budget exhausted.\n"
                                         "Reason: budget_exhausted\nTotal: 0 tokens\nCost: $0.00")
        [(status, raw)] = self.query("SELECT status,event FROM intake_spend")
        event = json.loads(raw)
        self.assertEqual((status, event["target"], event["reason"]),
                         ("budget_exhausted", "budget_exhausted", "Below the per-turn minimum"))
        self.assertEqual(self.query("SELECT * FROM conversation"), [])

    def test_intake_overrun_reports_recorded_usage_without_issue(self):
        self.agent.return_value.update(summary=PRIVATE_SUMMARY, tokens=2500, cost_usd=1.50)
        self.budget = graph.Budget(3000, 1)
        self.poll(update())
        self.assert_intake_only(1)
        self.assertEqual(self.sent(), [
            "Request accepted.",
            "Stopped at Intake: budget exhausted.\nReason: budget_exhausted\n"
            "Total: 2 500 tokens\nCost: $1.50",
        ])
        [(status, raw)] = self.query("SELECT status,event FROM intake_spend")
        event = json.loads(raw)
        self.assertEqual((status, event["target"], event["tokens"], event["cost_usd"]),
                         ("budget_exhausted", "budget_exhausted", 2500, 1.50))
        self.assertEqual(self.query("SELECT issue FROM receipts"), [(None,)])

    def test_split_does_not_extend_three_round_limit(self):
        self.agent.return_value["summary"] = "SPLIT Which feature comes first?"
        self.poll(*(update(uid) for uid in range(1, 4)))
        self.assert_intake_only(3)
        self.assertEqual(sum(message.startswith(SPLIT_STOP) for message in self.sent()), 2)
        self.assertEqual(self.sent()[-1], "Stopped at Intake: needs clarification.\nReason: request_too_large\n"
                                         "Intake stopped after three rounds. Send a new request with more detail.\n"
                                         "Total: 30 tokens\nCost: $0.03")
        self.assertEqual(self.query("SELECT status FROM receipts ORDER BY id"),
                         [("clarify",), ("clarify",), ("limit",)])
        self.assertEqual(self.query("SELECT * FROM conversation"), [])

    def test_short_request_creates_issue_with_compact_handoff_and_private_final(self):
        self.poll(update())
        payload = json.loads(self.gh.call_args.kwargs["data"])
        self.assertEqual(payload["title"], "Show QA totals")
        self.assertIn(INTAKE["summary"], payload["body"])
        self.assertEqual(set(payload["labels"]), {"ai-agent", "phone-triggered"})
        self.runner.assert_called_once()
        number, (state, events), _ = self.runner.call_args.args
        self.assertEqual(number, 286)
        self.assertEqual(state["outputs"]["intake"], INTAKE["summary"])
        self.assertIs(state["compact"], True)
        self.assertEqual(events[-1]["target"], "pm")
        self.assertNotIn("Unpublished findings", "\n".join(self.sent()))
        self.assertNotIn("sk-exampleonly", "\n".join(self.sent()))

    def test_private_split_summary_is_never_sent(self):
        self.agent.return_value["summary"] = "SPLIT " + PRIVATE_SUMMARY
        self.poll(update())
        self.assert_intake_only(1)
        self.assertEqual(self.sent(), ["Request accepted.", f"{SPLIT_STOP}\nTotal: 10 tokens\nCost: $0.01"])

    def test_split_stop_reports_usage_without_agent_prose_or_issue(self):
        self.agent.return_value.update(verdict="clarify", summary="SPLIT Private arbitrary prose")
        self.poll(update())
        self.assert_intake_only(1)
        self.assertEqual(self.sent(), ["Request accepted.", f"{SPLIT_STOP}\nTotal: 10 tokens\nCost: $0.01"])
        self.assertEqual(self.query("SELECT issue FROM receipts"), [(None,)])

    def test_rejection_still_filters_private_text(self):
        self.agent.return_value.update(verdict="reject", summary=PRIVATE_SUMMARY)
        self.poll(update())
        self.assert_intake_only(1)
        self.assertEqual(self.sent(), [
            "Request accepted.", "Intake stopped. Inspect the private ledger before retrying.",
        ])

    def test_plain_clarification_still_sends_the_filtered_question(self):
        question = "Which totals should the report show?"
        self.agent.return_value.update(verdict="clarify", summary=question)
        self.poll(update())
        self.assert_intake_only(1)
        self.assertEqual(self.sent(), ["Request accepted.", question])
        self.assertEqual(self.query("SELECT status FROM receipts"), [("clarify",)])

    def test_overrun_sends_one_stop_with_recorded_cost_and_is_not_replayed(self):
        self.agent.side_effect = [INTAKE, dict(verdict="pass", summary=PRIVATE_SUMMARY,
                                               tokens=2500, cost_usd=4.25)]

        def run(number, intake, progress):
            issue = self.journal(number, intake)
            source = Mock()
            source.read_issue.return_value = issue
            source.snapshot.return_value = "fixture"
            with closing(graph.Journal(self.trace)) as journal:
                state = graph.run(journal, source, self.agent, None, "live", progress=progress)
                self.assertEqual(journal.history()[-1]["tokens"], 2500)
                self.assertEqual(journal.history()[-1]["cost_usd"], 4.25)
            return state

        self.runner.side_effect = run
        item = update()
        with patch.object(phone, "_last_event", wraps=phone._last_event) as fallback:
            self.poll(item, item)
        fallback.assert_not_called()
        with closing(sqlite3.connect(self.receipts)) as db:
            phone._handle(db, "1:" + "x" * 21, 42, item, self.runner, self.agent, self.budget,
                          "live", state_dir=self.root)
            budget_text = phone.budget_report(db, self.root)
        self.poll(item)
        self.runner.assert_called_once()
        self.assertEqual([call.args[0] for call in self.agent.call_args_list], ["intake", "pm"])
        self.assertEqual(budget_text, "\n".join([
            ISSUE_URL, "Intake: 10 tokens, $0.01", "PM: 2 500 tokens, $4.25",
            "Total: 2 510 tokens", "Cost: $4.26",
        ]))
        self.assertEqual(self.sent(), [
            "Request accepted.", f"Intake passed. {ISSUE_URL}", "Planning started.",
            f"Stopped at planning: budget exhausted.\nReason: budget_exhausted\n{budget_text}",
        ])
        self.assertEqual([call.kwargs["wait"] for call in self.wire.call_args_list
                          if call.args[1] == "sendMessage"], [10, 10, 10, 40])
        self.assertEqual(self.query("SELECT status FROM receipts"), [("reported",)])
        self.assertEqual(self.query("SELECT key FROM progress ORDER BY key"),
                         [("accepted",), ("intake",), ("pm:1",)])

    def test_stop_falls_back_to_last_event_when_callback_did_not_run(self):
        def run(number, intake, progress):
            self.journal(number, intake)
            with closing(graph.Journal(self.trace)) as journal:
                state = journal.load()
                journal.save(state, dict(stage="pm", target="escalate", reason="Malformed PM reply"))
            return dict(stage="escalate", summary=PRIVATE_SUMMARY)

        self.runner.side_effect = run
        self.poll(update())
        self.assertEqual(self.sent()[-1], "\n".join([
            "Stopped at planning: needs human review.", "Reason: malformed_reply", ISSUE_URL,
            "Intake: 10 tokens, $0.01", "PM: 0 tokens, $0.00, usage partly unknown",
            "Total: 10 tokens (incomplete)", "Cost: $0.01",
        ]))

    def test_unreadable_journal_uses_stop_without_stage(self):
        self.trace.write_bytes(b"not a SQLite journal")
        self.runner.return_value = dict(stage="clarify", summary=PRIVATE_SUMMARY)
        self.poll(update())
        self.assertEqual(self.sent()[-1], "\n".join([
            "Stopped: needs clarification.", "Reason: needs_clarification", ISSUE_URL,
            "Budget data unavailable.",
        ]))

    def test_pending_and_verified_preview_each_send_once_with_budget(self):
        def run(number, intake, progress):
            self.journal(number, intake)
            return dict(stage="await_dev", pr_url=PR_URL, dev_url=DEV_URL, summary="QA PASS")

        self.runner.side_effect = run
        self.poll(update())
        pending = self.sent()[-1]
        self.assertIn("DEV deployment pending. Operator checklist step 7 in docs/agents/PHONE.md.", pending)
        self.assertNotIn(DEV_URL, pending)
        self.assertIn("Intake: 10 tokens, $0.01", pending)
        self.assertEqual(pending.count(ISSUE_URL), 1)
        self.assertEqual(self.query("SELECT status FROM receipts"), [("await_dev",)])

        recheck = Mock(return_value=dict(stage="await_human", pr_url=PR_URL, dev_url=DEV_URL, summary="QA PASS"))
        self.poll(recheck=recheck)
        with closing(sqlite3.connect(self.receipts)) as db:
            phone._previews(db, "fixture", 42, recheck, self.root)
        recheck.assert_called_once_with(286)
        self.assertEqual(len(self.sent()), 4)
        preview = self.sent()[-1]
        for line in (ISSUE_URL, PR_URL, DEV_URL, "QA PASS", "Intake: 10 tokens, $0.01"):
            self.assertIn(line, preview.splitlines())
        self.assertEqual(preview.count(ISSUE_URL), 1)
        self.assertEqual(self.query("SELECT status FROM receipts"), [("reported",)])
        self.assertEqual(self.query("SELECT key FROM progress ORDER BY key"),
                         [("accepted",), ("intake",)])

    def test_interrupted_known_issue_includes_context_and_budget(self):
        def run(number, intake, progress):
            self.journal(number, intake)
            progress(dict(stage="dev", attempt=1))
            raise RuntimeError(PRIVATE_SUMMARY)

        self.runner.side_effect = run
        with self.assertRaisesRegex(phone.PhoneError, "Phone dispatch halted"):
            self.poll(update())
        self.assertEqual(self.sent()[-1], "\n".join([
            "Task interrupted during development. Check the private receipt ledger before retrying.",
            "Reason: interrupted", ISSUE_URL, "Intake: 10 tokens, $0.01",
            "Total: 10 tokens", "Cost: $0.01",
        ]))


if __name__ == "__main__":
    unittest.main()
