"""Request logs are one JSON object per line, carry the trace and never contain secrets."""
import http.client
import io
import json
import os
import tempfile
import time
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.telemetry import FIELDS, Telemetry, pseudonym, record, safe_path, span, trace_context


class TraceContextTests(unittest.TestCase):
    def test_traceparent_wins(self):
        headers = {"traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
                   "X-Amzn-Trace-Id": "Root=1-5759e988-bd862e3fe1be46a994272793"}
        self.assertEqual(trace_context(headers), ("4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"))

    def test_alb_trace_header(self):
        headers = {"X-Amzn-Trace-Id": "Self=1-1-2;Root=1-5759e988-bd862e3fe1be46a994272793;Parent=53995c3f42cd8ad8"}
        self.assertEqual(trace_context(headers), ("5759e988bd862e3fe1be46a994272793", "53995c3f42cd8ad8"))

    def test_generated_when_missing_or_invalid(self):
        for headers in ({}, {"traceparent": "00-" + "0" * 32 + "-00f067aa0ba902b7-01"}, {"traceparent": "junk"}):
            trace_id, parent = trace_context(headers)
            self.assertRegex(trace_id, r"^[0-9a-f]{32}$")
            self.assertIsNone(parent)
            self.assertLessEqual(abs(int(trace_id[:8], 16) - time.time()), 5)


class FormatTests(unittest.TestCase):
    def test_pseudonym_is_stable_keyed_and_opaque(self):
        self.assertEqual(pseudonym("acct-1", "k"), pseudonym("acct-1", "k"))
        self.assertNotEqual(pseudonym("acct-1", "k"), pseudonym("acct-1", "other"))
        self.assertNotIn("acct-1", pseudonym("acct-1", "k"))
        self.assertRegex(pseudonym("acct-1", "k"), r"^[0-9a-f]{16}$")
        self.assertIsNone(pseudonym(None, "k"))

    def test_path_drops_query_and_odd_characters(self):
        self.assertEqual(safe_path("/verify?code=123456&email=a@b.c"), "/verify")
        self.assertEqual(safe_path("/a b<script>"), "/a_b_script_")

    def test_record_keeps_only_allowed_fields(self):
        out = record("info", "request", trace_id="t", email="a@b.c", token="secret", cookie="eb_session=x")
        self.assertEqual(set(out) - set(FIELDS), set())
        self.assertNotIn("secret", json.dumps(out))

    def test_span_shape(self):
        out = span("a" * 32, "b" * 16, None, "GET /", 1, 2, 503, "GET", "/")
        self.assertEqual(out["status"]["code"], 2)
        self.assertNotIn("parentSpanId", out)


class RequestLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        path = os.path.join(self.dir.name, "d.sqlite")
        self.store = Store(path)
        self.auth = Auth(path)
        self.out = io.StringIO()
        telemetry = Telemetry({"EB_LOG_KEY": "test-key"}, stream=self.out)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, None, auth=self.auth, telemetry=telemetry))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            data = None if body is None else json.dumps(body).encode()
            all_headers = {"Host": f"127.0.0.1:{self.port}", **(headers or {})}
            if data is not None:
                all_headers["Content-Type"] = "application/json"
            conn.request(method, path, body=data, headers=all_headers)
            res = conn.getresponse()
            res.read()
            return res.status, res.getheader("Set-Cookie")
        finally:
            conn.close()

    def lines(self, count):
        """Wait for count lines: the server logs after it has answered."""
        for _ in range(100):
            text = self.out.getvalue()
            if text.count("\n") >= count and text.endswith("\n"):
                break
            time.sleep(0.02)
        return [json.loads(line) for line in self.out.getvalue().splitlines()]

    def test_request_line_has_trace_status_and_duration(self):
        status, _ = self.call("GET", "/api/discover", headers={
            "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"})
        self.assertEqual(status, 401)
        [line] = self.lines(1)
        self.assertEqual(line["trace_id"], "4bf92f3577b34da6a3ce929d0e0e4736")
        self.assertRegex(line["span_id"], r"^[0-9a-f]{16}$")
        self.assertEqual((line["level"], line["msg"], line["method"]), ("warn", "request", "GET"))
        self.assertEqual((line["path"], line["status"]), ("/api/discover", 401))
        self.assertIsInstance(line["duration_ms"], float)
        self.assertNotIn("user_id", line)
        self.assertTrue(line["ts"].endswith("Z"))

    def test_query_string_is_not_logged(self):
        self.call("GET", "/login?code=123456&email=person@example.com")
        [line] = self.lines(1)
        self.assertEqual(line["path"], "/login")
        self.assertNotIn("123456", self.out.getvalue())

    def test_signed_in_user_is_pseudonymous_and_secrets_stay_out(self):
        email, password = "person@example.com", "correct horse battery staple"
        status, cookie = self.call("POST", "/api/auth/signup", {"email": email, "password": password})
        self.assertIn(status, (200, 201))
        session = cookie.split(";", 1)[0]
        self.call("GET", "/api/auth/me", headers={"Cookie": session})
        lines = self.lines(2)
        text = self.out.getvalue()
        for secret in (email, password, session.split("=", 1)[1], "person"):
            self.assertNotIn(secret, text)
        me = [line for line in lines if line["path"] == "/api/auth/me"][0]
        self.assertRegex(me["user_id"], r"^[0-9a-f]{16}$")
        for line in lines:
            self.assertEqual(set(line) - set(FIELDS), set())


if __name__ == "__main__":
    unittest.main()
