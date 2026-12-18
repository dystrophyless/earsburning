"""POST /api/auth/password changes the password and revokes the account's other sessions."""
import http.client
import json
import os
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover.__main__ import handler
from discover.auth import LOCK_SECONDS, Auth
from discover.feed import Store


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


class PasswordTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        owner = Store(self.path, account="owner")
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(owner, None, auth=self.auth))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        _, self.token = self.auth.signup("ann@example.com", "old password")
        _, self.other = self.auth.login("ann@example.com", "old password")

    def request(self, method, path, payload=None, token=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers, body = {}, raw
        if payload is not None:
            body = json.dumps(payload).encode()
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=body, headers=headers)
            res = conn.getresponse()
            data = res.read()
            parsed = json.loads(data) if data and res.getheader("Content-Type") == "application/json" else None
            return res.status, parsed
        finally:
            conn.close()

    def change(self, current, new, token=None):
        return self.request("POST", "/api/auth/password", {"current": current, "new": new},
                            token=self.token if token is None else token)

    def test_change_keeps_this_session_and_revokes_the_others(self):
        self.assertEqual(self.change("old password", "new password"), (204, None))
        self.assertEqual(self.request("GET", "/api/auth/me", token=self.token),
                         (200, {"email": "ann@example.com"}))
        self.assertEqual(self.request("GET", "/api/auth/me", token=self.other)[0], 401)
        self.assertIsNone(self.auth.login("ann@example.com", "old password"))
        self.assertIsNotNone(self.auth.login("ann@example.com", "new password"))

    def test_change_survives_a_restart(self):
        self.assertEqual(self.change("old password", "new password")[0], 204)
        reopened = Auth(self.path, clock=self.clock)
        self.assertIsNotNone(reopened.login("ann@example.com", "new password"))
        self.assertIsNotNone(reopened.lookup(self.token))

    def test_wrong_current_password_is_401_and_changes_nothing(self):
        self.assertEqual(self.change("not my password", "new password"),
                         (401, {"error": "Wrong current password"}))
        self.assertIsNotNone(self.auth.lookup(self.other))
        self.assertIsNotNone(self.auth.login("ann@example.com", "old password"))

    def test_invalid_new_password_is_400(self):
        for new in ("short", "x" * 1025, None, 12345678):
            status, body = self.change("old password", new)
            self.assertEqual(status, 400, new)
            self.assertIn("error", body)
        self.assertIsNotNone(self.auth.login("ann@example.com", "old password"))

    def test_malformed_requests_are_400(self):
        for raw in (b"not json", b"[]", b'"text"'):
            self.assertEqual(self.request("POST", "/api/auth/password", raw=raw, token=self.token)[0], 400)
        self.assertEqual(self.change(None, "new password")[0], 400)

    def test_session_is_required(self):
        self.assertEqual(self.change("old password", "new password", token="")[0], 401)
        self.assertEqual(self.change("old password", "new password", token="forged")[0], 401)
        self.assertIsNotNone(self.auth.login("ann@example.com", "old password"))

    def test_repeated_wrong_passwords_lock_for_fifteen_minutes(self):
        for _ in range(5):
            self.assertEqual(self.change("wrong guess", "new password")[0], 401)
        self.assertEqual(self.change("old password", "new password")[0], 429)
        self.clock.t += LOCK_SECONDS + 1
        self.assertEqual(self.change("old password", "new password")[0], 204)

    def test_passwords_never_appear_in_responses(self):
        for current in ("old password", "wrong guess"):
            status, body = self.change(current, "brand new secret")
            self.assertNotIn("brand new secret", json.dumps(body))


if __name__ == "__main__":
    unittest.main()
