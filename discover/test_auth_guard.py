"""Sign-in, password changes, and referral issuance coordinated with account cleanup."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import patch

from discover import auth as auth_module, db as database
from discover.account_guard import AccountGone
from discover.auth import Auth
from discover.guardtest import deleting, paused_writer, replacing
from discover.test_signup_slots import PASSWORD, auth_status, postgres_path, start_server
from discover.test_support import cheap_hashing

EMAIL = "fixture@example.test"
NEW_PASSWORD = "new-test-password"
REPLACEMENT_PASSWORD = "replacement-password"


def setUpModule():
    cheap_hashing()


class AuthGuardChecks:
    def fixture(self):
        auth = Auth(self.path)
        auth.signup(EMAIL, PASSWORD)
        return auth, auth.account(EMAIL)

    def delete(self, account, started):
        started.set()
        with deleting(self.path, account):
            pass

    def assert_no_account_rows(self):
        with closing(database.connect(self.path)) as db:
            for table in ("sessions", "referral_codes"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone(), (0,))

    def test_cleanup_waits_for_login_then_deletes_its_session(self):
        auth, account = self.fixture()
        started = Event()
        with ThreadPoolExecutor(1) as pool:
            with paused_writer(lambda: auth.login(EMAIL, PASSWORD)) as writer:
                deletion = pool.submit(self.delete, account, started)
                self.assertTrue(started.wait(5))
                with self.assertRaises(TimeoutError):
                    deletion.result(timeout=0.15)
            email, token = writer.result(timeout=5)
            deletion.result(timeout=5)
        self.assertEqual(email, EMAIL)
        self.assertIsNone(auth.lookup(token))
        self.assert_no_account_rows()

    def test_cleanup_first_refuses_a_login_whose_password_was_verified(self):
        auth, account = self.fixture()
        verified, resume = Event(), Event()

        def after_verify():
            verified.set()
            self.assertTrue(resume.wait(5))

        with patch.object(auth_module, "_after_verify", after_verify), ThreadPoolExecutor(1) as pool:
            login = pool.submit(auth.login, EMAIL, PASSWORD)
            try:
                self.assertTrue(verified.wait(5))
                with deleting(self.path, account):
                    resume.set()
                    with self.assertRaises(TimeoutError):
                        login.result(timeout=0.15)
            finally:
                resume.set()
            self.assertIsNone(login.result(timeout=5))
        self.assert_no_account_rows()

    def test_cleanup_waits_for_referral_issuance_then_deletes_the_code(self):
        auth, account = self.fixture()
        started = Event()
        with ThreadPoolExecutor(1) as pool:
            with paused_writer(lambda: auth.referral_code(account)) as writer:
                deletion = pool.submit(self.delete, account, started)
                self.assertTrue(started.wait(5))
                with self.assertRaises(TimeoutError):
                    deletion.result(timeout=0.15)
            self.assertTrue(writer.result(timeout=5))
            deletion.result(timeout=5)
        self.assert_no_account_rows()

    def test_cleanup_first_refuses_referral_issuance(self):
        auth, account = self.fixture()
        started = Event()

        def issue():
            started.set()
            return auth.referral_code(account)

        with ThreadPoolExecutor(1) as pool:
            with deleting(self.path, account):
                referral = pool.submit(issue)
                self.assertTrue(started.wait(5))
                with self.assertRaises(TimeoutError):
                    referral.result(timeout=0.15)
            with self.assertRaises(AccountGone):
                referral.result(timeout=5)
        self.assert_no_account_rows()

    def test_verified_password_cannot_sign_in_to_replacement_account(self):
        auth, account = self.fixture()
        port = start_server(self, auth)
        with patch.object(auth_module, "_after_verify", side_effect=lambda: replacing(self.path, EMAIL)) as hook:
            self.assertEqual(auth_status(port, "login", EMAIL), 401)
            hook.assert_called_once_with()
        self.assert_no_account_rows()
        self.assertNotEqual(auth.account(EMAIL), account)
        email, token = auth.login(EMAIL, "replacement")
        self.assertEqual(email, EMAIL)
        self.assertEqual(tuple(auth.lookup(token)), (EMAIL, auth.account(EMAIL)))

    def test_cleanup_waits_for_password_change_to_finish(self):
        auth = Auth(self.path)
        _, token = auth.signup(EMAIL, PASSWORD)
        account = auth.account(EMAIL)
        started = Event()
        with ThreadPoolExecutor(1) as pool:
            with paused_writer(lambda: auth.change_password(token, PASSWORD, NEW_PASSWORD)) as writer:
                deletion = pool.submit(self.delete, account, started)
                self.assertTrue(started.wait(5))
                with self.assertRaises(TimeoutError):
                    deletion.result(timeout=0.15)
            self.assertTrue(writer.result(timeout=5))
            deletion.result(timeout=5)
        _, replacement_token = auth.signup(EMAIL, REPLACEMENT_PASSWORD)
        self.assertIsNone(auth.lookup(token))
        self.assertIsNotNone(auth.lookup(replacement_token))
        self.assertIsNone(auth.login(EMAIL, NEW_PASSWORD))
        self.assertIsNotNone(auth.login(EMAIL, REPLACEMENT_PASSWORD))

    def test_cleanup_first_leaves_replacement_password_and_session_intact(self):
        auth = Auth(self.path)
        _, token = auth.signup(EMAIL, PASSWORD)
        account = auth.account(EMAIL)
        replacement_tokens = []

        def cleanup_and_replace():
            with deleting(self.path, account):
                pass
            _, replacement_token = auth.signup(EMAIL, REPLACEMENT_PASSWORD)
            replacement_tokens.append(replacement_token)

        with patch.object(auth_module, "_after_verify", side_effect=cleanup_and_replace) as hook:
            self.assertFalse(auth.change_password(token, PASSWORD, NEW_PASSWORD))
            hook.assert_called_once_with()
        self.assertNotEqual(auth.account(EMAIL), account)
        self.assertIsNone(auth.lookup(token))
        self.assertEqual(tuple(auth.lookup(replacement_tokens[0])), (EMAIL, auth.account(EMAIL)))
        self.assertIsNone(auth.login(EMAIL, NEW_PASSWORD))
        self.assertIsNotNone(auth.login(EMAIL, REPLACEMENT_PASSWORD))


class SQLiteAuthGuardTests(AuthGuardChecks, unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = str(Path(directory) / "auth.sqlite")


class PostgresAuthGuardTests(AuthGuardChecks, unittest.TestCase):
    def setUp(self):
        self.path = postgres_path(self)
