"""Offline HTTP and subprocess failures through the real phone handler."""

from contextlib import closing, redirect_stderr
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from orchestrator import diagnostics, phone
from orchestrator.test_receipt_codes import BUDGET, GOAL, OWNER, TOKEN, ledger, update


BODY = "vendor body fixture"
TRANSCRIPT = "private transcript fixture"
PRIVATE_DATA = f"{TOKEN} {GOAL} {TRANSCRIPT} {BODY}"


def connection(status, body=b""):
    conn = Mock()
    conn.getresponse.return_value = Mock(status=status)
    conn.getresponse.return_value.read.return_value = body
    return conn


class PhoneDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.state_dir = Path(self.enterContext(TemporaryDirectory()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(diagnostics, "_state_dir", None))
        # ACL behavior is covered by the diagnostics tests. Keep the real file writer.
        self.enterContext(patch.object(diagnostics, "_windows_private", return_value=True))
        self.enterContext(patch.dict(phone.os.environ, EB_AGENT_LOGIN="fixture-agent",
                                     EB_TELEGRAM_TOKEN=TOKEN, EB_TELEGRAM_OWNER_ID=str(OWNER),
                                     EB_TELEGRAM_CHAT_ID=str(OWNER), OPENROUTER_API_KEY="fixture-key"))
        self.enterContext(patch.object(phone, "repository", return_value=phone.REPO))
        self.enterContext(patch.object(phone, "check_origin"))
        self.enterContext(patch.object(phone, "verify_product"))
        self.connect = self.enterContext(patch.object(phone.http.client, "HTTPSConnection"))
        self.db = self.enterContext(closing(ledger()))
        self.run_issue = Mock()
        self.agent = Mock(return_value=dict(verdict="pass", summary="Add totals", tokens=1, cost_usd=0.01))

    def handle(self, item):
        diagnostics.configure(self.state_dir)
        phone._handle(self.db, TOKEN, OWNER, item, self.run_issue, self.agent, BUDGET, "live")

    def assert_record(self, *, where, code, status, detail=None):
        log = (self.state_dir / "diagnostics.log").read_text(encoding="ascii")
        self.assertEqual(log, self.stderr.getvalue())
        line, = log.splitlines()
        for private in (TOKEN, GOAL, TRANSCRIPT, BODY, "fixture-key"):
            self.assertNotIn(private, log)
        row = json.loads(line)
        self.assertEqual((row["where"], row["code"], row["status"], row.get("detail")),
                         (where, code, status, detail))

    def test_poll_records_one_telegram_502(self):
        conn = connection(502, PRIVATE_DATA.encode())
        self.connect.return_value = conn
        with self.assertRaises(phone.PhoneError):
            phone.poll(self.run_issue, self.state_dir, agent=self.agent, budget=BUDGET, mode="live")
        conn.getresponse.return_value.read.assert_not_called()
        self.assert_record(where="telegram:getUpdates", code="failed", status=502)

    def test_github_issue_post_failure_is_recorded_once_through_dispatch(self):
        error = subprocess.CalledProcessError(
            1, ["gh", "api"], stderr=f"gh: HTTP 404 Not Found ({PRIVATE_DATA})\n{PRIVATE_DATA}",
        )
        with patch.object(phone.project_map, "collect", return_value={"catalog": {}}), \
                patch.object(phone, "_send"), patch.object(
                    phone.subprocess, "run", side_effect=[Mock(stdout="fixture-agent"), error]) as run:
            with self.assertRaisesRegex(phone.PhoneError, "Phone dispatch halted") as stopped:
                self.handle(update())
            diagnostics.record_once(stopped.exception, "cli:phone", "exception")
        self.assertIn("--method", run.call_args.args[0])
        self.assertEqual(self.db.execute("SELECT code FROM receipt_reasons").fetchone(), ("github_failed",))
        self.run_issue.assert_not_called()
        self.assert_record(where="github:issues", code="failed", status=404, detail="Not Found")

    def test_terminal_voice_http_failure_is_recorded_once(self):
        self.connect.side_effect = [
            connection(200, b'{"ok": true, "result": {"file_path": "voice/one.oga"}}'),
            connection(200, b"OggS"),
            connection(422, PRIVATE_DATA.encode()),
            connection(422, PRIVATE_DATA.encode()),
        ]
        with patch.object(phone, "_send") as send:
            self.handle(update(voice={"file_id": "fixture"}))
        send.assert_called_once_with(TOKEN, OWNER, "Voice transcription failed. Send a text /task.")
        self.assertEqual(self.db.execute("SELECT code FROM receipt_reasons").fetchone(), ("voice_failed",))
        self.assert_record(where="openrouter:transcribe", code="voice_failed", status=422)

    def test_voice_download_failure_preserves_http_status(self):
        self.connect.side_effect = [
            connection(200, b'{"ok": true, "result": {"file_path": "voice/one.oga"}}'),
            connection(503, PRIVATE_DATA.encode()),
        ]
        with patch.object(phone, "_send"):
            self.handle(update(voice={"file_id": "fixture"}))
        self.assert_record(where="telegram:download", code="failed", status=503)
