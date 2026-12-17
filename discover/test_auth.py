import os
import sqlite3
import tempfile
import unittest
from contextlib import closing

from discover import auth as authmod
from discover.auth import Auth, Locked
from discover.feed import ACCOUNT_RE


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)

    def test_signup_login_lookup_logout(self):
        email, token = self.auth.signup(" Ann@Example.com ", "password1")
        self.assertEqual(email, "ann@example.com")
        found = self.auth.lookup(token)
        self.assertEqual(found[0], "ann@example.com")
        self.assertTrue(ACCOUNT_RE.fullmatch(found[1]))
        self.assertRegex(found[1], "^u[0-9a-f]{16}$")
        email2, token2 = self.auth.login("ANN@example.com", "password1")
        self.assertEqual(email2, "ann@example.com")
        self.assertEqual(self.auth.lookup(token2), found)
        self.auth.logout(token2)
        self.assertIsNone(self.auth.lookup(token2))
        self.assertIsNotNone(self.auth.lookup(token))

    def test_password_and_token_not_stored_plainly(self):
        _, token = self.auth.signup("a@example.com", "password1")
        with closing(sqlite3.connect(self.path)) as db:
            salt, digest = db.execute("SELECT salt, hash FROM users").fetchone()
            tokens = [r[0] for r in db.execute("SELECT token FROM sessions")]
        self.assertEqual(len(salt), 16)
        self.assertNotIn(b"password1", digest)
        self.assertGreaterEqual(authmod.ITERATIONS, 200_000)
        self.assertNotIn(token, tokens)

    def test_invalid_signup(self):
        for email, password in (("nope", "password1"), ("a@example.com", "short"),
                                (None, "password1"), ("a@example.com", 12345678)):
            with self.assertRaises(ValueError):
                self.auth.signup(email, password)

    def test_duplicate_email(self):
        self.auth.signup("a@example.com", "password1")
        with self.assertRaises(KeyError):
            self.auth.signup("A@EXAMPLE.COM", "password2")

    def test_wrong_password_and_unknown_email(self):
        self.auth.signup("a@example.com", "password1")
        self.assertIsNone(self.auth.login("a@example.com", "password2"))
        self.assertIsNone(self.auth.login("b@example.com", "password1"))

    def test_session_expires_after_seven_days(self):
        _, token = self.auth.signup("a@example.com", "password1")
        self.clock.t += 7 * 24 * 3600 - 1
        self.assertIsNotNone(self.auth.lookup(token))
        self.clock.t += 2
        self.assertIsNone(self.auth.lookup(token))

    def test_lockout_after_five_failures(self):
        self.auth.signup("a@example.com", "password1")
        for _ in range(5):
            self.assertIsNone(self.auth.login("a@example.com", "wrong-pass"))
        with self.assertRaises(Locked):
            self.auth.login("a@example.com", "password1")
        self.assertIsNone(self.auth.login("b@example.com", "password1"))
        self.clock.t += 15 * 60 + 1
        self.assertIsNotNone(self.auth.login("a@example.com", "password1"))

    def test_reopen_keeps_users(self):
        self.auth.signup("a@example.com", "password1")
        self.assertIsNotNone(Auth(self.path, clock=self.clock).login("a@example.com", "password1"))


if __name__ == "__main__":
    unittest.main()
