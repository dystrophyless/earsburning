"""A rejected duplicate signup releases its own reservation, not a newer one."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from discover import auth as auth_module
from discover.__main__ import handler
from discover.auth import Auth, SignupLimited, SignupLimiter
from discover.feed import Store

GOOD = "correct horse 1"
SLOW = "slow duplicate 1"


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class ReservationOwnership(unittest.TestCase):
    def test_duplicate_releases_only_its_own_slot(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = Clock()
        auth = Auth(os.path.join(tmp.name, "d.sqlite"), signup_limiter=SignupLimiter(clock=clock))
        auth.signup("taken@example.com", GOOD, client="other")
        started, resume, real = threading.Event(), threading.Event(), auth_module._hash

        def slow(password, salt):
            if password == SLOW:
                started.set()
                resume.wait(30)
            return real(password, salt)

        outcome = []

        def duplicate():
            try:
                auth.signup("taken@example.com", SLOW, client="c")
            except KeyError as exc:
                outcome.append(exc)

        with mock.patch.object(auth_module, "_hash", slow):
            thread = threading.Thread(target=duplicate)
            thread.start()
            self.assertTrue(started.wait(30))
            clock.t = 10
            auth.signup("v0@example.com", GOOD, client="c")
            resume.set()
            thread.join(30)
        self.assertEqual(len(outcome), 1)
        for n in range(1, 5):
            auth.signup(f"v{n}@example.com", GOOD, client="c")
        clock.t = 3601
        with self.assertRaises(SignupLimited):
            auth.signup("v5@example.com", GOOD, client="c")


class FailedSignupsKeepSlots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "d.sqlite")
        auth = Auth(path, signup_limiter=SignupLimiter(clock=Clock()))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Store(path, account="owner"), "p", auth=auth,
                                                                trust_client_ip=True))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def signup(self, n, **extra):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            body = json.dumps({"email": f"u{n}@example.com", "password": GOOD, **extra})
            conn.request("POST", "/api/auth/signup", body=body,
                         headers={"Content-Type": "application/json", "X-Real-IP": "198.51.100.7"})
            return conn.getresponse().status
        finally:
            conn.close()

    def five_more(self):
        self.assertEqual([self.signup(n) for n in range(1, 7)], [201] * 5 + [429])

    def test_unencodable_password_does_not_use_a_slot(self):
        self.assertEqual(self.signup(0, password="12345678\ud800"), 400)
        self.five_more()

    def test_unencodable_referral_code_does_not_use_a_slot(self):
        self.assertEqual(self.signup(0, ref="\ud800"), 400)
        self.five_more()


if __name__ == "__main__":
    unittest.main()
