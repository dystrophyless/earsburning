"""HTTP coverage for trusted signup keys and the off switch."""
import argparse
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr
from email.message import Message
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from unittest.mock import Mock, patch

from discover.__main__ import handler, main, trust_from, trusted_clients
from discover.account_guard import AccountGone
from discover.auth import Auth
from discover.feed import Store
from discover.test_support import cheap_hashing

ADDRESS = "198.51.100.7"
PASSWORD = "test-password"
SWITCH = "EB_TRUST_PROXY_CLIENT_IP"
LIMIT = [201] * 5 + [429]


def setUpModule():
    cheap_hashing()


class TrustSwitchTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "discover.sqlite"
        self.auth = Auth(self.path)

    def serve(self, flag=True, environ=None, telemetry=None):
        trust = trust_from(argparse.Namespace(trust_proxy_client_ip=flag), environ or {})
        app = handler(Store(self.path), None, auth=self.auth, trust_client_ip=trust, telemetry=telemetry)
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), app))
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        return server.server_port

    def signup(self, port, number, real=None, forwarded=None):
        headers = {"Content-Type": "application/json"}
        if real is not None:
            headers["X-Real-IP"] = real
        if forwarded is not None:
            headers["X-Forwarded-For"] = forwarded
        data = json.dumps({"email": f"signup{number}@example.test", "password": PASSWORD})
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
            conn.request("POST", "/api/auth/signup", body=data, headers=headers)
            with conn.getresponse() as response:
                response.read()
                return response.status

    def slots(self):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute("SELECT client, COUNT(*) FROM signup_slots GROUP BY client"))

    def test_rotating_first_entries_charge_only_the_matching_address(self):
        port = self.serve()
        statuses = [self.signup(port, i, ADDRESS, f"203.0.113.{i}, {ADDRESS}") for i in range(6)]
        self.assertEqual(statuses, LIMIT)
        self.assertEqual(self.slots(), {ADDRESS: 5})

    def check_mixed_requests(self, match_first):
        port = self.serve()
        reals = [ADDRESS if (i % 2 == 0) == match_first else f"203.0.113.{i}" for i in range(6)]
        self.assertEqual([self.signup(port, i, real, ADDRESS) for i, real in enumerate(reals)], LIMIT)
        expected = {real: 1 for real in reals[:5] if real != ADDRESS}
        self.assertEqual(self.slots(), {ADDRESS: 5, **expected})

    def test_matching_then_mismatched_requests_share_the_limit(self):
        self.check_mixed_requests(match_first=True)

    def test_mismatched_then_matching_requests_share_the_limit(self):
        self.check_mixed_requests(match_first=False)

    def test_missing_or_invalid_real_address_also_charges_the_forwarded_address(self):
        port = self.serve()
        reals = [ADDRESS, ADDRESS, ADDRESS, ADDRESS, None, "invalid", ADDRESS]
        statuses = [self.signup(port, i, real, ADDRESS) for i, real in enumerate(reals)]
        self.assertEqual(statuses, [201] * 5 + [429, 429])
        self.assertEqual(self.slots(), {ADDRESS: 5, "unknown": 1})

    def test_rotating_final_entries_also_charge_the_fixed_real_address(self):
        port = self.serve()
        statuses = [self.signup(port, i, ADDRESS, f"203.0.113.{i}") for i in range(6)]
        self.assertEqual(statuses, LIMIT)
        self.assertEqual(self.slots()[ADDRESS], 5)

    def test_missing_and_invalid_headers_share_the_unknown_key(self):
        port = self.serve()
        reals = [None, "invalid", None, "invalid", None, "invalid"]
        self.assertEqual([self.signup(port, i, real) for i, real in enumerate(reals)], LIMIT)
        self.assertEqual(self.slots(), {"unknown": 5})

    def test_last_forwarded_field_and_invalid_final_entry(self):
        headers = Message()
        headers["X-Real-IP"] = ADDRESS
        headers["X-Forwarded-For"] = "203.0.113.1"
        headers["x-forwarded-for"] = f"203.0.113.2, {ADDRESS}"
        self.assertEqual(trusted_clients(headers), ADDRESS)
        headers["X-Forwarded-For"] = ""
        self.assertEqual(trusted_clients(headers), (ADDRESS, "unknown"))

    def test_no_flag_or_explicit_off_allows_signups_without_writing_slots(self):
        for flag, environ, start in ((False, {}, 0), (True, {SWITCH: "0"}, 6)):
            with self.subTest(flag=flag, environ=environ):
                port = self.serve(flag, environ)
                statuses = [self.signup(port, i, ADDRESS, ADDRESS) for i in range(start, start + 6)]
                self.assertEqual(statuses, [201] * 6)
                self.assertEqual(self.slots(), {})

    def test_invalid_switch_stops_startup_with_or_without_flag(self):
        for flag in ([], ["--trust-proxy-client-ip"]):
            with self.subTest(flag=flag), patch.dict(os.environ, {SWITCH: "1"}), \
                    patch("sys.argv", ["discover", *flag]), redirect_stderr(io.StringIO()) as stderr, \
                    self.assertRaises(SystemExit) as exit_info:
                main()
            self.assertEqual(exit_info.exception.code, 2)
            self.assertIn(f"{SWITCH} must be unset or 0", stderr.getvalue())

    def test_account_gone_returns_401_and_records_status(self):
        _, token = self.auth.signup("member@example.test", PASSWORD)
        telemetry = Mock()
        recorded = Event()
        telemetry.request.side_effect = lambda *args: recorded.set()
        port = self.serve(telemetry=telemetry)
        with patch.object(self.auth, "referral_code", side_effect=AccountGone) as referral, \
                closing(HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
            conn.request("GET", "/api/auth/referral", headers={"Cookie": f"eb_session={token}"})
            with conn.getresponse() as response:
                self.assertEqual(response.status, 401)
                self.assertEqual(json.load(response), {"error": "Sign in again"})
        referral.assert_called_once()
        self.assertTrue(recorded.wait(5))
        self.assertEqual(telemetry.request.call_args.args[:3], ("GET", "/api/auth/referral", 401))
