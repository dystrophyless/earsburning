"""A rejected duplicate signup releases its own reservation, not a newer one."""
import os
import tempfile
import threading
import unittest
from unittest import mock

from discover import auth as auth_module
from discover.auth import Auth, SignupLimited, SignupLimiter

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


if __name__ == "__main__":
    unittest.main()
