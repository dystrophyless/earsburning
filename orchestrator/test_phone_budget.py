from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from orchestrator import delivery, graph, phone


def message(text, uid, **changes):
    body = {"from": {"id": 42, "is_bot": False}, "chat": {"type": "private", "id": 42}, "text": text}
    return {"update_id": uid, "message": body | changes}


def event(stage, tokens, cost, **extra):
    return {"stage": stage, "target": "next", "tokens": tokens, "cost_usd": cost,
            "reason": "SECRET-REASON"} | extra


class BudgetCommandTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "EB_REPOSITORY": phone.REPO, "EB_AGENT_LOGIN": "test-workflow-owner",
            "OPENROUTER_API_KEY": "fixture", "EB_TELEGRAM_TOKEN": "1:" + "x" * 21,
            "EB_TELEGRAM_OWNER_ID": "42", "EB_TELEGRAM_CHAT_ID": "42",
        }))
        self.enterContext(patch.object(delivery, "command", return_value=delivery.REMOTE))
        self.wire = self.enterContext(patch.object(phone, "_telegram"))
        self.gh = self.enterContext(patch.object(phone, "_gh", return_value="test-workflow-owner"))
        self.project = self.enterContext(patch.object(phone, "_project"))
        self.runner = Mock()
        self.agent = Mock(return_value=dict(verdict="pass", summary="Useful for release review.",
                                           tokens=1, cost_usd=0.001))

    def poll(self, updates):
        batches = [updates]

        def wire(token, method, **payload):
            if method == "getUpdates":
                if batches:
                    return batches.pop()
                raise KeyboardInterrupt()
            return {}

        self.wire.side_effect = wire
        with self.assertRaises(KeyboardInterrupt):
            phone.poll(self.runner, self.root, agent=self.agent, budget=graph.Budget(100, 1), mode="live")

    def journal(self, number, events, **state):
        journal = graph.Journal(self.root / f"issue-{number}.sqlite3")
        data = dict(tokens=0, cost_usd=0, estimated=False, summary="SECRET-SUMMARY") | state
        with journal.db:
            journal.db.execute("INSERT INTO run VALUES(1,?)", (json.dumps(data),))
            journal.db.executemany("INSERT INTO trace VALUES(?)", [(json.dumps(e),) for e in events])
        journal.close()

    def receipts(self, *rows):
        with closing(sqlite3.connect(self.root / "phone.sqlite3")) as db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT)")
            db.executemany("INSERT INTO receipts VALUES (?,?,'reported')", rows)
            db.commit()

    def replies(self):
        return [c.kwargs["text"] for c in self.wire.call_args_list if c.args[1] == "sendMessage"]

    def snapshot(self):
        files = {p.name: p.read_bytes() for p in self.root.glob("issue-*.sqlite3")}
        with closing(sqlite3.connect(self.root / "phone.sqlite3")) as db:
            files["conversation"] = repr(db.execute("SELECT * FROM conversation").fetchall())
        return files

    def test_latest_issue_is_reported_without_side_effects(self):
        self.journal(80, [event("dev", 1, 0.5)], tokens=1, cost_usd=0.5)
        self.journal(90, [
            event("qa", 7, 0.25), event("dev", 100, 0.1), event("dev", None, None, usage_unknown=True),
            event("intake", 10, 0.01), event("pm", 20, 0.02), event("other", 999, 9.0),
        ], tokens=137, cost_usd=0.38, estimated=True)
        self.receipts((5, 80), (9, 90), (10, None))
        self.poll([])  # creates the phone tables before the snapshot
        before = self.snapshot()
        logins = self.gh.call_count
        self.wire.reset_mock()
        self.poll([message("/budget", 11)])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.replies(), [
            f"https://github.com/{phone.repository()}/issues/90\n"
            "Intake: 10 tokens, $0.01\nPM: 20 tokens, $0.02\n"
            "Dev: 100 tokens, $0.10, usage partly unknown\nQA: 7 tokens, $0.25\n"
            "Total: 137 tokens (incomplete)\nBudget estimate: $0.38"])
        for text in ("SECRET", "pull", "thread"):
            self.assertNotIn(text, self.replies()[0])
        self.agent.assert_not_called()
        self.runner.assert_not_called()
        self.project.assert_not_called()
        self.assertEqual(self.gh.call_count, logins)  # /budget makes no GitHub call
        with closing(sqlite3.connect(self.root / "phone.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT status FROM receipts WHERE id=11").fetchone(), ("budget",))

    def test_round_only_after_summing_stage_costs(self):
        self.journal(90, [event("dev", 12000, 0.034), event("dev", 345, 0.034)],
                     tokens=12345, cost_usd=0.068)
        self.receipts((9, 90))
        self.poll([message("/budget", 11)])
        self.assertEqual(self.replies()[0].splitlines()[-3:], [
            "Dev: 12 345 tokens, $0.07", "Total: 12 345 tokens", "Cost: $0.07"])

    def test_cost_label_without_estimate(self):
        self.journal(90, [event("deploy_dev", 3, 0.5)], tokens=3, cost_usd=0.5)
        self.receipts((9, 90))
        self.poll([message("/budget", 11)])
        self.assertTrue(self.replies()[0].endswith("Deploy: 3 tokens, $0.50\nTotal: 3 tokens\nCost: $0.50"))

    def test_invalid_numbers_mark_the_stage_partial(self):
        self.journal(90, [event("pm", -1, 0.1), event("qa", 5, float("inf"))], tokens=0, cost_usd=0)
        self.receipts((9, 90))
        self.poll([message("/budget", 11)])
        self.assertIn(", usage partly unknown", self.replies()[0].split("\n")[1])
        self.assertIn("Total: 0 tokens (incomplete)", self.replies()[0])

    def test_no_receipt_missing_and_corrupt_journals_keep_polling(self):
        self.poll([message("/budget", 1), message("/budget", 2)])
        self.assertEqual(self.replies(), ["No task budget recorded yet."] * 2)
        self.receipts((0, 70))
        self.wire.reset_mock()
        self.poll([message("/budget", 3)])
        self.assertEqual(self.replies(), ["Budget data unavailable."])
        (self.root / "issue-70.sqlite3").write_bytes(b"not a database" * 100)
        self.wire.reset_mock()
        self.poll([message("/budget", 4), message("/budget", 5)])
        self.assertEqual(self.replies(), ["Budget data unavailable."] * 2)

    def test_other_senders_chats_and_forwards_are_silent(self):
        self.journal(90, [], tokens=0, cost_usd=0)
        self.receipts((9, 90))
        with patch.object(phone, "budget_report") as report:
            self.poll([
                message("/budget", 11, chat={"type": "group", "id": 42}),
                message("/budget", 12, forward_origin={}),
                message("/budget", 13, **{"from": {"id": 99, "is_bot": False}}),
                message("/budget", 14, **{"from": {"id": 42, "is_bot": True}}),
            ])
        report.assert_not_called()
        self.assertEqual(self.replies(), [])

    def test_extra_text_still_goes_to_intake(self):
        self.project.return_value = dict(map="PROJECT_MAP.md", main="a" * 40, production=None, catalog={})
        self.agent.return_value["verdict"] = "clarify"
        with patch.object(phone, "budget_report") as report, patch.object(phone._Progress, "send"):
            self.poll([message("/budget please", 11)])
        report.assert_not_called()
        self.agent.assert_called()


if __name__ == "__main__":
    unittest.main()
