"""Offline checks for phone receipt reasons and the pre-publication gate."""

from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import Mock, patch

from orchestrator import diagnostics, graph, phone
from orchestrator.preflight import PreflightError


TOKEN = "123456:" + "t" * 24
OWNER = 42
BUDGET = graph.Budget(100, 1)
GOAL = "Improve reporting"


def ledger():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT);
        CREATE TABLE receipt_reasons (id INTEGER PRIMARY KEY, code TEXT);
        CREATE TABLE conversation (id INTEGER PRIMARY KEY, data TEXT);
        CREATE TABLE intake_spend (id INTEGER PRIMARY KEY, status TEXT, event TEXT);
        CREATE TABLE progress (id INTEGER, key TEXT, PRIMARY KEY (id, key));
    """)
    return db


def update(uid=1, **content):
    return {"update_id": uid, "message": {
        "from": {"id": OWNER, "is_bot": False}, "chat": {"id": OWNER, "type": "private"},
        **(content or {"text": GOAL}),
    }}


class ReceiptCodeTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(ledger()))
        self.project = self.enterContext(patch.object(phone.project_map, "collect",
                                                      return_value={"catalog": {}}))
        self.enterContext(patch.object(phone, "repository", return_value=phone.REPO))
        self.reply = self.enterContext(patch.object(phone, "_send"))
        self.gh = self.enterContext(patch.object(phone, "_gh"))
        self.issue = self.enterContext(patch.object(phone, "_create_issue", return_value=(77, "fixture")))
        self.diagnostic = self.enterContext(patch.object(phone.diagnostics, "record_once"))
        self.run_issue = Mock(return_value={"stage": "await_human"})
        self.agent = Mock(return_value={
            "verdict": "pass", "summary": "Add totals", "tokens": 1, "cost_usd": 0.01,
        })

    def handle(self, item=None, **kwargs):
        phone._handle(self.db, TOKEN, OWNER, item if item is not None else update(),
                      self.run_issue, self.agent, BUDGET, kwargs.pop("mode", "live"), **kwargs)

    def assert_reason(self, code, *, uid=1, status=None):
        self.assertEqual(self.db.execute("SELECT code FROM receipt_reasons WHERE id=?", (uid,)).fetchone(),
                         (code,))
        receipt = self.db.execute("SELECT status FROM receipts WHERE id=?", (uid,)).fetchone()
        self.assertNotEqual(receipt, ("received",))
        if status is not None:
            self.assertEqual(receipt, (status,))

    def test_code_vocabulary(self):
        self.assertLessEqual(set(phone.RECEIPT_CODES), diagnostics.CODES)

    def test_invalid_update_id(self):
        for uid in (-1, None, True, "1", 2**63):
            with self.subTest(uid=uid), self.assertRaises(phone.PhoneError) as stopped:
                self.handle(update(uid))
            self.assertEqual(stopped.exception.code, "invalid_update")
        self.assert_reason("invalid_update", uid=-1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipts").fetchone(), (0,))
        self.reply.assert_not_called()

    def test_unsafe_text_and_voice_failure(self):
        self.handle(update(1, text="Contact fixture@example.org"))
        self.assert_reason("unsafe_text", status="error")
        self.handle(update(2, voice={}))
        self.assert_reason("voice_failed", uid=2, status="error")
        self.issue.assert_not_called()

    def test_intake_conflict(self):
        saved = {"scope": [], "state": graph.initial_state(BUDGET, "live"), "events": [], "messages": []}
        self.db.execute("INSERT INTO conversation VALUES (1, ?)", (json.dumps(saved),))
        self.handle()
        self.assert_reason("intake_conflict", status="error")
        self.issue.assert_not_called()

    def test_project_lookup_failure(self):
        self.project.side_effect = RuntimeError("private fixture")
        self.handle()
        self.assert_reason("intake_failed", status="error")
        self.issue.assert_not_called()

    def test_dirty_checkout_stops_intake(self):
        rates = dict.fromkeys(graph.bb.RATE_ENV.values(), "1")
        with patch.dict(phone.os.environ, rates), patch.object(phone, "command", return_value=" M tracked.py"):
            self.handle(mode="bb")
        self.assert_reason("intake_failed", status="escalate")
        self.agent.assert_not_called()
        self.issue.assert_not_called()

    def test_intake_stop_and_limit(self):
        self.agent.return_value["summary"] = "Email fixture@example.org"
        self.handle()
        self.assert_reason("intake_failed", status="escalate")
        self.agent.return_value.update(verdict="clarify", summary="Which totals?")
        for uid in (2, 3, 4):
            self.handle(update(uid))
        self.assert_reason("intake_failed", uid=4, status="limit")
        self.issue.assert_not_called()

    def test_preflight_failure(self):
        for uid, check in enumerate(("check_image", "ssh_account"), 1):
            with self.subTest(check=check):
                preflight = Mock(side_effect=PreflightError(check))
                self.handle(update(uid), preflight=preflight)
                preflight.assert_called_once_with()
                self.reply.assert_called_with(
                    TOKEN, OWNER, f"Preflight failed: {check}. No Issue was created. "
                    "Fix the runner and send the request again.",
                )
                self.assert_reason("preflight_failed", uid=uid)
        self.issue.assert_not_called()
        self.gh.assert_not_called()
        self.run_issue.assert_not_called()

    def test_dispatch_codes_and_fallback(self):
        for uid, code in enumerate(("github_failed", "issue_unverified", None), 1):
            with self.subTest(code=code):
                self.issue.side_effect = phone.PhoneError("fixed issue failure", code)
                with self.assertRaises(phone.PhoneError):
                    self.handle(update(uid))
                self.assert_reason(code or "dispatch_halted", uid=uid, status="creating")

    def test_dispatch_halt_keeps_running_receipt(self):
        error = RuntimeError("private fixture")
        self.run_issue.side_effect = error
        with self.assertRaisesRegex(phone.PhoneError, "Phone dispatch halted"):
            self.handle()
        self.assert_reason("dispatch_halted", status="running")
        self.diagnostic.assert_called_once_with(error, "dispatch", "exception")
        self.handle()
        self.run_issue.assert_called_once()

    def test_superseded_line_follows_verified_preview(self):
        dev = "https://dev.example.org"
        notice = "DEV may now serve a newer revision."
        with patch.dict(phone.os.environ, EB_DEV_URL=dev):
            for flag in (True, False, None, 1, "true"):
                with self.subTest(flag=flag):
                    result = {"stage": "await_human", "dev_url": dev, "dev_superseded": flag}
                    lines = phone._final(77, result, None, None).splitlines()
                    if flag is True:
                        self.assertEqual(lines[lines.index(dev) + 1], notice)
                    else:
                        self.assertNotIn(notice, lines)
            pending = {"stage": "await_dev", "dev_url": dev, "dev_superseded": True}
            self.assertNotIn(notice, phone._final(77, pending, None, None))
