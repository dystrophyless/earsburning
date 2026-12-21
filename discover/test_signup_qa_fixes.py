"""Regressions for the signup findings from QA on #340.

The PostgreSQL class is skipped unless EB_TEST_DATABASE_URL names a disposable database.
"""
import unittest
from unittest.mock import patch

from discover import signup as signup_module
from discover import test_postgres, test_signup_http as signup_http

PASSWORD = signup_http.PASSWORD


class SignupQaChecks:
    """Mixed into a ServerCase for each database backend."""

    def post(self, browser, action, payload=None, enrollment=None):
        return browser.request("POST", "/api/auth/signup/" + action, payload, enrollment)

    def assert_error(self, response, status, code):
        self.assertEqual((response[0], response[1] and response[1].get("code")), (status, code), response[1])

    def test_password_step_stays_closed_once_the_address_has_an_account(self):
        port = self.serve()
        first, second = signup_http.Browser(port), signup_http.Browser(port, client="203.0.113.9")
        first_id = self.start(first)
        first_code = self.code()
        self.clock.t += 61
        second_id = self.start(second)
        second_code = self.code()
        self.assertEqual(self.post(first, "verify", {"code": first_code}, first_id)[0], 200)
        self.assertEqual(self.complete(first, first_id)[0], 201)
        for _ in range(2):
            self.assert_error(self.post(second, "verify", {"code": second_code}, second_id),
                              400, "signup_code_wrong")
        self.assertEqual(second.request("GET", "/api/auth/signup/status")[1]["stage"], "code")
        self.assert_error(self.complete(second, second_id, "another password"), 409, "signup_not_verified")
        self.assertEqual(second.request("POST", "/api/auth/login",
                                        {"email": "ann@example.com", "password": PASSWORD})[0], 200)

    def test_completing_one_browser_ends_the_other_password_step(self):
        port = self.serve()
        first, second = signup_http.Browser(port), signup_http.Browser(port, client="203.0.113.9")
        first_id = self.verified(first)
        self.clock.t += 61
        second_id = self.verified(second)
        self.assertEqual(second.request("GET", "/api/auth/signup/status")[1]["stage"], "password")
        self.assertEqual(self.complete(first, first_id)[0], 201)
        self.assertEqual(second.request("GET", "/api/auth/signup/status")[1],
                         {"mode": "email-first", "stage": "idle"})
        self.assert_error(self.post(second, "verify", {"code": "000000"}, second_id), 409, "signup_used")
        self.assert_error(self.complete(second, second_id, "another password"), 409, "signup_used")
        self.assertEqual(second.request("POST", "/api/auth/login",
                                        {"email": "ann@example.com", "password": PASSWORD})[0], 200)

    def test_unusable_enrollments_are_refused_before_hashing(self):
        port = self.serve()
        browser = signup_http.Browser(port)
        with patch.object(signup_module, "_hash", wraps=signup_module._hash) as hashed:
            self.assert_error(self.complete(browser, None), 400, "signup_enrollment_missing")
            self.assert_error(self.complete(browser, "enr_none"), 400, "signup_enrollment_missing")
            enrollment = self.start(browser)
            self.assert_error(self.complete(browser, "enr_other"), 409, "signup_enrollment_changed")
            self.assert_error(self.complete(browser, enrollment), 409, "signup_not_verified")
            self.assertEqual(self.post(browser, "verify", {"code": self.code()}, enrollment)[0], 200)
            stranger = signup_http.Browser(port)
            self.assert_error(self.complete(stranger, enrollment), 400, "signup_enrollment_missing")
            self.clock.t += 15 * 60
            self.assert_error(self.complete(browser, enrollment), 409, "signup_expired")
            self.assertEqual(hashed.call_count, 0)
            self.clock.t += 61
            enrollment = self.verified(browser)
            self.assertEqual(self.complete(browser, enrollment)[0], 201)
            self.assert_error(self.complete(browser, enrollment), 409, "signup_used")
            self.assertEqual(hashed.call_count, 1)

    def test_rejected_resend_looks_the_same_for_new_and_existing_addresses(self):
        port = self.serve()
        signup_http.Auth(self.path, clock=self.clock).signup("taken@example.com", PASSWORD)
        shapes = []
        for email in ("fresh@example.com", "taken@example.com"):
            browser = signup_http.Browser(port, client=email)
            enrollment = self.start(browser, email)
            self.clock.t += 61
            self.mailer.outcomes = ["rejected"]
            self.assert_error(self.post(browser, "resend", enrollment=enrollment), 502, "signup_delivery_failed")
            found = browser.request("GET", "/api/auth/signup/status")[1]
            verify = self.post(browser, "verify", {"code": "123456"}, enrollment)
            shapes.append((sorted(found), verify[0], verify[1]["code"]))
        self.assertEqual(shapes[0], shapes[1])
        self.assertNotIn("codeExpiresAt", shapes[0][0])
        self.assertEqual(shapes[0][2], "signup_code_expired")

    def test_non_ascii_enrollment_id_gets_a_typed_response(self):
        browser = signup_http.Browser(self.serve())
        for action in ("verify", "resend", "complete"):
            self.assert_error(self.post(browser, action, {"code": "123456", "password": PASSWORD}, "enr_é"),
                              400, "signup_enrollment_missing")
        self.start(browser)
        for action in ("verify", "resend", "complete"):
            self.assert_error(self.post(browser, action, {"code": "123456", "password": PASSWORD}, "enr_é"),
                              409, "signup_enrollment_changed")
        self.assert_error(browser.request("DELETE", "/api/auth/signup/status", enrollment="enr_é"),
                          409, "signup_enrollment_changed")

    def test_nul_in_the_email_is_rejected_before_the_database(self):
        browser = signup_http.Browser(self.serve())
        with patch.object(signup_module, "_write", side_effect=AssertionError("database used")):
            self.assert_error(self.post(browser, "start", {"email": "a\0nn@example.com"}),
                              400, "signup_invalid_email")
        self.assertEqual(self.mailer.messages, [])


class SQLiteSignupQaTests(SignupQaChecks, signup_http.ServerCase):
    pass


@unittest.skipUnless(test_postgres.database.is_postgres(test_postgres.URL),
                     "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresSignupQaTests(SignupQaChecks, test_postgres.PostgresCase):
    pass


if __name__ == "__main__":
    unittest.main()
