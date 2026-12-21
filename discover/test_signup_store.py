"""Unit and storage tests for email-first signup enrollments, quotas and atomic completion."""
from contextlib import closing
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from discover import account_guard as guard, db as database, migrate
from discover.auth import Auth, SignupLimited
from discover.mailer import FakeMailer
from discover.signup import (
    CODE_SECONDS,
    DeliveryFailed,
    EmailSendLimited,
    EnrollmentChanged,
    EnrollmentExpired,
    EnrollmentIdRequired,
    EnrollmentMissing,
    EnrollmentNotVerified,
    EnrollmentUsed,
    PASSWORD_WINDOW_SECONDS,
    RESEND_SECONDS,
    SIGNUP_HEADER,
    START_WINDOW,
    SignupStartLimited,
    SignupStore,
)
from discover.verify import SEND_WINDOW, TooMany, Verifier

PASSWORD = "correct horse battery"
CLIENT = "198.51.100.10"
OTHER = "198.51.100.20"


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = float(t)

    def __call__(self):
        return self.t


def extract_code(mailer, index=-1):
    _, _, subject, text, html, _ = mailer.messages[index]
    match = re.search(r"\b(\d{6})\b", text)
    assert match, f"No 6-digit code in message {subject!r}: {text!r}"
    return match.group(1)


class SignupStoreTests(unittest.TestCase):
    def setUp(self):
        # Password strength is test_auth's concern; these tests only need hashes that round-trip.
        cheap = patch("discover.auth.ITERATIONS", 1_000)
        cheap.start()
        self.addCleanup(cheap.stop)
        self.dir = self.enterContext(tempfile.TemporaryDirectory())
        self.path = str(Path(self.dir) / "signup.sqlite")
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)
        self.mailer = FakeMailer(clock=self.clock)
        self.verifier = Verifier(self.path, self.mailer, clock=self.clock)
        self.store = SignupStore(
            self.path,
            self.auth,
            self.mailer,
            clock=self.clock,
            app_url="https://app.example.test",
        )

    def rows(self, sql, params=()):
        with closing(database.connect(self.path)) as db:
            return db.execute(sql, params).fetchall()

    def test_migration_0010_and_account_guard_classification(self):
        steps = {version: file.name for version, file in migrate.migrations()}
        self.assertEqual(steps[10], "0010_email_first_signup.sql")
        with closing(database.connect(self.path)) as db:
            self.assertEqual(guard.unclassified_tables(db), [])
        for table in ("signup_enrollments", "signup_start_slots", "signup_email_sends"):
            self.assertIsNotNone(self.rows("SELECT COUNT(*) FROM " + table))
        self.assertEqual(SIGNUP_HEADER, "X-Signup-Enrollment-Id")

    def test_start_and_verify_create_no_account_or_session(self):
        self.assertEqual(self.store.status(None).stage, "idle")
        started = self.store.start("  New@Example.TEST ", client=CLIENT)
        self.assertEqual(started.stage, "code")
        self.assertEqual(started.email, "new@example.test")
        self.assertTrue(started.enrollment_id.startswith("enr_"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM users"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM sessions"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_start_slots"), [(1,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_email_sends"), [(1,)])

        # Raw cookie token and verification code are never stored plainly.
        code = extract_code(self.mailer)
        with open(self.path, "rb") as f:
            raw = f.read().replace(b"\x00", b"")
        self.assertNotIn(started.cookie.encode(), raw)
        self.assertNotIn(code.encode(), raw)

        # Cannot complete before verifying.
        with self.assertRaises(EnrollmentNotVerified):
            self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)

        verified = self.store.verify(started.cookie, started.enrollment_id, code)
        self.assertEqual((verified.status, verified.stage), ("ok", "password"))
        self.assertEqual(verified.password_expires_at, self.clock.t + PASSWORD_WINDOW_SECONDS)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM users"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM sessions"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])

        # Retrying verify after success does not extend the 15-minute window.
        original_deadline = verified.password_expires_at
        self.clock.t += 120
        retried = self.store.verify(started.cookie, started.enrollment_id, code)
        self.assertEqual(retried.status, "ok")
        self.assertEqual(retried.password_expires_at, original_deadline)

        # Status resumes password step until deadline.
        resumed = self.store.status(started.cookie)
        self.assertEqual(resumed.stage, "password")
        self.assertEqual(resumed.enrollment_id, started.enrollment_id)
        self.assertEqual(resumed.email, "new@example.test")
        self.assertEqual(resumed.password_expires_at, original_deadline)

    def test_complete_commits_account_attribution_session_proof_and_consumption(self):
        _, referrer_token = self.auth.signup("referrer@example.test", PASSWORD)
        referrer_account = self.auth.lookup(referrer_token)[1]
        ref_code = self.auth.referral_code(referrer_account)

        started = self.store.start(
            "founder@example.test",
            attribution={
                "ref": ref_code,
                "utm_source": "hn",
                "utm_medium": "social",
                "utm_campaign": "launch",
                "utm_term": "crm",
                "utm_content": "post1",
            },
            client=CLIENT,
        )
        code = extract_code(self.mailer)
        self.store.verify(started.cookie, started.enrollment_id, code)

        # Invalid password leaves enrollment valid for retry and spends no completion slot.
        with self.assertRaises(ValueError):
            self.store.complete(started.cookie, started.enrollment_id, "short", client=CLIENT)
        with self.assertRaises(ValueError):
            self.store.complete(started.cookie, started.enrollment_id, "12345678\ud800", client=CLIENT)
        self.assertEqual(self.store.status(started.cookie).stage, "password")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])

        done = self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)
        self.assertEqual(done.email, "founder@example.test")
        self.assertEqual(self.auth.lookup(done.token), (done.email, done.account))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(1,)])
        self.assertEqual(
            self.rows("SELECT ref, utm_source, utm_medium, utm_campaign, utm_term, utm_content "
                      "FROM signup_attribution WHERE account=?", (done.account,)),
            [(ref_code, "hn", "social", "launch", "crm", "post1")],
        )
        self.assertEqual(
            self.rows("SELECT account FROM signup_sessions WHERE account=?", (done.account,)),
            [(done.account,)],
        )
        self.assertEqual(self.store.status(started.cookie).stage, "idle")

        # Replay fails without creating a second account, changing password or charging a slot.
        with self.assertRaises(EnrollmentUsed):
            self.store.complete(started.cookie, started.enrollment_id, "different-password", client=CLIENT)
        self.assertIsNotNone(self.auth.login("founder@example.test", PASSWORD))
        self.assertIsNone(self.auth.login("founder@example.test", "different-password"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(1,)])

    def test_stale_enrollment_id_preserves_newer_enrollment_on_verify_resend_complete_and_cancel(self):
        first = self.store.start("first@example.test", client=CLIENT)
        first_code = extract_code(self.mailer)
        self.store.verify(first.cookie, first.enrollment_id, first_code)

        # Second enrollment in the same browser revokes the first.
        second = self.store.start("second@example.test", client=CLIENT, previous_cookie=first.cookie)
        second_code = extract_code(self.mailer)
        self.assertEqual(self.store.status(first.cookie).stage, "idle")
        self.assertEqual(self.store.status(second.cookie).enrollment_id, second.enrollment_id)

        # Old enrollment ID against the newer cookie cannot verify, resend, complete or cancel it.
        with self.assertRaises(EnrollmentChanged):
            self.store.verify(second.cookie, first.enrollment_id, second_code)
        with self.assertRaises(EnrollmentChanged):
            self.store.resend(second.cookie, first.enrollment_id)
        with self.assertRaises(EnrollmentChanged):
            self.store.complete(second.cookie, first.enrollment_id, PASSWORD, client=CLIENT)
        with self.assertRaises(EnrollmentChanged):
            self.store.cancel(second.cookie, first.enrollment_id)

        # Missing header is rejected.
        with self.assertRaises(EnrollmentIdRequired):
            self.store.verify(second.cookie, "", second_code)
        with self.assertRaises(EnrollmentIdRequired):
            self.store.complete(second.cookie, None, PASSWORD, client=CLIENT)
        with self.assertRaises(EnrollmentIdRequired):
            self.store.cancel(second.cookie, "")

        # Another browser's cookie cannot use the enrollment ID.
        with self.assertRaises(EnrollmentMissing):
            self.store.complete("other-browser-cookie", second.enrollment_id, PASSWORD, client=CLIENT)

        # The newer enrollment still finishes cleanly with its matching ID and cookie.
        self.assertEqual(self.store.verify(second.cookie, second.enrollment_id, second_code).status, "ok")
        done = self.store.complete(second.cookie, second.enrollment_id, PASSWORD, client=CLIENT)
        self.assertEqual(done.email, "second@example.test")
        self.assertIsNone(self.auth.account("first@example.test"))

    def test_matching_cancel_is_idempotent_and_absent_cancel_succeeds(self):
        started = self.store.start("cancel@example.test", client=CLIENT)
        self.store.cancel(started.cookie, started.enrollment_id)
        self.assertEqual(self.store.status(started.cookie).stage, "idle")
        # Repeating matching cancel is idempotent.
        self.store.cancel(started.cookie, started.enrollment_id)
        # Missing cookie cancel is a no-op.
        self.store.cancel(None, started.enrollment_id)
        # Cannot verify or complete after cancel.
        with self.assertRaises(EnrollmentMissing):
            self.store.verify(started.cookie, started.enrollment_id, extract_code(self.mailer))

    def test_completion_rollback_leaves_no_partial_state_or_slot(self):
        started = self.store.start("rollback@example.test", attribution={"utm_source": "test"}, client=CLIENT)
        self.store.verify(started.cookie, started.enrollment_id, extract_code(self.mailer))

        def fail_session(db, email, *, signup_account):
            self.assertIsNotNone(db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone())
            raise RuntimeError("injected before commit")

        with patch.object(self.auth, "_session", fail_session), self.assertRaisesRegex(RuntimeError, "injected"):
            self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=(CLIENT, OTHER))

        self.assertEqual(self.rows("SELECT COUNT(*) FROM users"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_attribution"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM sessions"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_sessions"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])
        self.assertEqual(self.store.status(started.cookie).stage, "password")

        # Retrying after the rollback succeeds.
        done = self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)
        self.assertEqual(done.email, "rollback@example.test")

    def test_existing_verified_and_unverified_accounts_get_guidance_only(self):
        self.auth.signup("verified@example.test", PASSWORD)
        self.auth.signup("legacy@example.test", PASSWORD)
        self.verifier.start("legacy@example.test")

        v_start = self.store.start("verified@example.test", client=CLIENT)
        self.assertEqual(v_start.stage, "code")
        self.assertIn("already exists", self.mailer.messages[-1][3])
        self.assertIsNone(re.search(r"\b\d{6}\b", self.mailer.messages[-1][3]))
        self.assertEqual(self.store.verify(v_start.cookie, v_start.enrollment_id, "123456").status, "wrong")
        with self.assertRaises(EnrollmentNotVerified):
            self.store.complete(v_start.cookie, v_start.enrollment_id, "new-password-123", client=CLIENT)
        self.assertIsNotNone(self.auth.login("verified@example.test", PASSWORD))

        self.clock.t += RESEND_SECONDS
        l_start = self.store.start("legacy@example.test", client=CLIENT)
        self.assertEqual(l_start.stage, "code")
        self.assertIn("waiting for email verification", self.mailer.messages[-1][3])
        self.assertIsNone(re.search(r"\b\d{6}\b", self.mailer.messages[-1][3]))
        self.assertEqual(self.store.verify(l_start.cookie, l_start.enrollment_id, "123456").status, "wrong")
        self.assertTrue(self.verifier.pending("legacy@example.test"))
        self.assertIsNotNone(self.auth.login("legacy@example.test", PASSWORD))

    def test_start_quota_is_separate_from_completion_quota(self):
        # 5 starts allowed per rolling hour per client key; 6th dispatches no email.
        for i in range(5):
            self.store.start(f"u{i}@example.test", client=CLIENT)
        self.assertEqual(len(self.mailer.messages), 5)
        with self.assertRaises(SignupStartLimited) as caught:
            self.store.start("sixth@example.test", client=CLIENT)
        self.assertGreaterEqual(caught.exception.retry_after, 1)
        self.assertEqual(len(self.mailer.messages), 5)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])

        # Another client still has its own start quota.
        other_start = self.store.start("other@example.test", client=OTHER)
        self.assertEqual(len(self.mailer.messages), 6)

        # Rolling window expiry frees start slots and prunes expired enrollments.
        self.clock.t += START_WINDOW
        self.store.start("later@example.test", client=CLIENT)
        self.assertEqual(len(self.mailer.messages), 7)
        self.assertEqual(self.store.status(other_start.cookie).stage, "idle")

    def test_completion_quota_preserves_verification_for_retry(self):
        for i in range(5):
            self.auth.signup(f"direct{i}@example.test", PASSWORD, client=CLIENT)
        started = self.store.start("late@example.test", client=OTHER)
        self.store.verify(started.cookie, started.enrollment_id, extract_code(self.mailer))
        with self.assertRaises(SignupLimited):
            self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)
        self.assertEqual(self.store.status(started.cookie).stage, "password")
        self.assertIsNone(self.auth.account("late@example.test"))

    def test_email_send_cooldown_and_hourly_limit_across_connections(self):
        first = self.store.start("same@example.test", client=CLIENT)
        self.clock.t += RESEND_SECONDS - 1
        with self.assertRaises(EmailSendLimited):
            self.store.start("same@example.test", client=OTHER)
        with self.assertRaises(EmailSendLimited):
            self.store.resend(first.cookie, first.enrollment_id)
        self.assertEqual(len(self.mailer.messages), 1)

        # 4 more sends over the hour reach the 5/hour cap.
        for _ in range(4):
            self.clock.t += RESEND_SECONDS
            self.store.resend(first.cookie, first.enrollment_id)
        self.assertEqual(len(self.mailer.messages), 5)

        self.clock.t += RESEND_SECONDS
        with self.assertRaises(EmailSendLimited):
            self.store.resend(first.cookie, first.enrollment_id)
        with self.assertRaises(EmailSendLimited):
            self.store.start("same@example.test", client=OTHER)
        self.assertEqual(len(self.mailer.messages), 5)

        # Rolling past the first send unlocks one send.
        self.clock.t = 1_000_000.0 + SEND_WINDOW
        self.store.resend(first.cookie, first.enrollment_id)
        self.assertEqual(len(self.mailer.messages), 6)

    def test_shared_email_ledger_includes_legacy_resend(self):
        self.auth.signup("shared@example.test", PASSWORD)
        self.verifier.start("shared@example.test")
        self.clock.t += 10
        with self.assertRaises(EmailSendLimited):
            self.store.start("shared@example.test", client=CLIENT)
        self.clock.t += 50
        self.assertTrue(self.verifier.resend("shared@example.test"))
        self.clock.t += 10
        with self.assertRaises(EmailSendLimited):
            self.store.start("shared@example.test", client=CLIENT)

    def test_code_replacement_expiry_and_attempt_limits(self):
        started = self.store.start("code@example.test", client=CLIENT)
        old_code = extract_code(self.mailer)
        wrong = "000000" if old_code != "000000" else "111111"
        for _ in range(5):
            result = self.store.verify(started.cookie, started.enrollment_id, wrong)
            self.assertEqual(result.status, "wrong")
        with self.assertRaises(TooMany):
            self.store.verify(started.cookie, started.enrollment_id, old_code)

        # Resending replaces the code and resets attempts.
        self.clock.t += RESEND_SECONDS
        self.store.resend(started.cookie, started.enrollment_id)
        new_code = extract_code(self.mailer)
        if old_code != new_code:
            self.assertEqual(self.store.verify(started.cookie, started.enrollment_id, old_code).status, "wrong")

        # Code expires after 10 minutes.
        self.clock.t += CODE_SECONDS
        self.assertEqual(self.store.verify(started.cookie, started.enrollment_id, new_code).status, "expired")

        # Fresh code after expiry succeeds and opens the 15-minute password window.
        self.store.resend(started.cookie, started.enrollment_id)
        fresh = extract_code(self.mailer)
        self.assertEqual(self.store.verify(started.cookie, started.enrollment_id, fresh).status, "ok")

        # After 15 minutes, status reports expired and complete fails.
        self.clock.t += PASSWORD_WINDOW_SECONDS
        self.assertEqual(self.store.status(started.cookie).stage, "expired")
        with self.assertRaises(EnrollmentExpired):
            self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)

    def test_delivery_failures_retain_allowance_and_handle_definite_vs_ambiguous(self):
        self.mailer.outcomes.append("rejected")
        with self.assertRaises(DeliveryFailed) as caught:
            self.store.start("rej@example.test", client=CLIENT)
        self.assertFalse(caught.exception.ambiguous)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_start_slots"), [(1,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_email_sends"), [(1,)])
        # Rejected challenge cannot verify.
        self.assertEqual(
            self.rows("SELECT code_hash FROM signup_enrollments WHERE enrollment_id=?",
                      (caught.exception.enrollment_id,)),
            [(None,)],
        )
        self.assertEqual(
            self.store.verify(caught.exception.cookie, caught.exception.enrollment_id, "123456").status,
            "expired",
        )

        # Ambiguous delivery keeps the code usable and retains its allowance.
        self.mailer.outcomes.append("lost_ack")
        with self.assertRaises(DeliveryFailed) as amb:
            self.store.start("amb@example.test", client=CLIENT)
        self.assertTrue(amb.exception.ambiguous)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_start_slots"), [(2,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_email_sends"), [(2,)])
        code = extract_code(self.mailer)
        self.assertEqual(
            self.store.verify(amb.exception.cookie, amb.exception.enrollment_id, code).status,
            "ok",
        )
        self.assertTrue(all(key and key.startswith("signup/") for key in self.mailer.keys))

    def test_concurrent_email_uniqueness_at_complete(self):
        started = self.store.start("race@example.test", client=CLIENT)
        self.store.verify(started.cookie, started.enrollment_id, extract_code(self.mailer))
        # Account created concurrently before complete commits.
        self.auth.signup("race@example.test", "existing-password")
        with self.assertRaises(KeyError):
            self.store.complete(started.cookie, started.enrollment_id, PASSWORD, client=CLIENT)
        self.assertIsNotNone(self.auth.login("race@example.test", "existing-password"))
        self.assertIsNone(self.auth.login("race@example.test", PASSWORD))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_slots"), [(0,)])

    def test_sqlite_reopen_preserves_enrollment(self):
        started = self.store.start("reopen@example.test", client=CLIENT)
        reopened = SignupStore(self.path, self.auth, self.mailer, clock=self.clock)
        self.assertEqual(reopened.status(started.cookie).enrollment_id, started.enrollment_id)


if __name__ == "__main__":
    unittest.main()
