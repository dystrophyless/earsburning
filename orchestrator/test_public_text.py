"""Exercise the phone intake filter and the separate SLO route guard."""

from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from orchestrator import phone
from orchestrator.test_receipt_codes import BUDGET, OWNER, TOKEN, ledger, update


class PublicTextTests(unittest.TestCase):
    def test_ordinary_technical_text(self):
        for snippet in (
            '#266', '"quoted text"', "\x60inline code\x60", "review [ ]",
            "https://example.org/a", "@reviewer", "a" * 30, "1234567",
            "token in prose", "[sound effect]", "a=b & c*d",
            "https://example.org/path?query=x&sort=y#section",
        ):
            with self.subTest(snippet=snippet):
                self.assertTrue(phone._public(snippet))
        self.assertTrue(phone._public("a" * 1500))
        self.assertFalse(phone._public("a" * 1501))
        self.assertFalse(phone._public("# []&&"))

    def test_sensitive_text_never_reaches_github(self):
        secrets = (
            *("gh" + prefix + "_" + "q" * 20 for prefix in "pousr"),
            "github_pat_" + "q" * 20, "sk-ab_Cd-ef", "AKIA" + "1" * 16,
            "123456:" + "x" * 20, "Bearer abc123", "-----BEGIN CERTIFICATE-----",
            "key=value", 'token="value"', "password: value", "secret=value",
            "fixture@example.org", "fixture&@example.org", '"quoted local"@example.org',
            "192.0.2.1", "a1" * 16,
            "https://credential@example.com/path", "https://a:b@example.com",
            "https://user%40x@example.com/p", "HTTPS://A:B@X.ORG", "//tok@example.com/x",
            "https://a:b@localhost", "//name@local/path",
        )
        with closing(ledger()) as db, patch.object(phone, "_send") as send, \
                patch.object(phone, "_gh") as gh, patch.object(phone, "_create_issue") as create, \
                patch.object(phone.diagnostics, "record_once"):
            for uid, secret in enumerate(secrets, 1):
                with self.subTest(uid=uid):
                    phone._handle(db, TOKEN, OWNER, update(uid, text=f"Use {secret} here"),
                                  Mock(), Mock(), BUDGET, "live")
                    send.assert_called_once_with(
                        TOKEN, OWNER, "Send a short public request in plain text without private details.",
                    )
                    send.reset_mock()
            gh.assert_not_called()
            create.assert_not_called()
            self.assertEqual(db.execute("SELECT DISTINCT code FROM receipt_reasons").fetchall(),
                             [("unsafe_text",)])

    def test_slo_route_guard(self):
        with TemporaryDirectory() as directory:
            export = Path(directory) / "incident.json"
            for route in ("/api/" + "a" * 28, "/api/@reviewer", "/https://example.org"):
                with self.subTest(route=route):
                    self.assertIsNotNone(phone.PRIVATE.search(route))
                    export.write_text(json.dumps({
                        "slo": "p95", "route": route, "trace": "a" * 32,
                        "before": "a" * 7, "after": "b" * 7, "component": "api", "signal": "db",
                    }), encoding="utf-8")
                    with self.assertRaises(phone.PhoneError):
                        phone.packet(export)
