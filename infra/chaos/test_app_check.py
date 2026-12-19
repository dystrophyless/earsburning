import io
import json
import traceback
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from http.client import BadStatusLine
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler
from urllib.response import addinfourl

from app_check import AppCheckError, AppClient, MissingCredentials, from_env, source_failed_events

BASE_URL = "https://drill.invalid"
EMAIL = "sentinel@example.invalid"
PASSWORD = "sentinel-password"
SESSION = "sentinel-session"


class Response(io.BytesIO):
    def __init__(self, status=200, body=b"", headers=()):
        super().__init__(body)
        self.status = status
        self.headers = Message()
        for name, value in headers:
            self.headers[name] = value


class AppCheckTests(unittest.TestCase):
    def test_missing_credentials_names_only(self):
        for environ, missing in (
            ({}, "EB_DRILL_EMAIL, EB_DRILL_PASSWORD"),
            ({"EB_DRILL_EMAIL": EMAIL, "EB_DRILL_PASSWORD": ""}, "EB_DRILL_PASSWORD"),
            ({"EB_DRILL_PASSWORD": PASSWORD}, "EB_DRILL_EMAIL"),
        ):
            with self.subTest(missing=missing):
                with self.assertRaises(MissingCredentials) as raised:
                    from_env(environ)
                self.assertEqual(str(raised.exception), missing)

    def test_from_env_defaults_to_production_and_rejects_http(self):
        environ = {"EB_DRILL_EMAIL": EMAIL, "EB_DRILL_PASSWORD": PASSWORD}
        with patch("app_check.AppClient") as client:
            self.assertIs(from_env(environ), client.return_value)
            client.assert_called_once_with("https://app.earsburning.app", EMAIL, PASSWORD)

        environ["EB_DRILL_BASE_URL"] = f"http://{EMAIL}:{PASSWORD}@drill.invalid"
        with self.assertRaises(AppCheckError) as raised:
            from_env(environ)
        self.assertEqual(str(raised.exception), "base URL must be HTTPS")

    def test_login_refresh_and_feed_share_only_the_session_cookie(self):
        opener = Mock(side_effect=[
            Response(headers=[
                ("Set-Cookie", "unrelated=ignored; Path=/"),
                ("Set-Cookie", f"eb_session={SESSION}; Path=/; Secure; HttpOnly"),
            ]),
            Response(body=b'{"state":"pending"}'),
            Response(body=b'{"state":"ready"}'),
        ])
        client = AppClient(BASE_URL + "/", EMAIL, PASSWORD, opener=opener, timeout=7)
        self.assertEqual(client.login(), 200)
        self.assertEqual(client.refresh("test phrase"), (200, {"state": "pending"}))
        self.assertEqual(client.feed(), (200, {"state": "ready"}))
        login, refresh, feed = [call.args[0] for call in opener.call_args_list]
        for req, method, path in (
            (login, "POST", "/api/auth/login"),
            (refresh, "PUT", "/api/discover/product"),
            (feed, "GET", "/api/discover"),
        ):
            self.assertEqual(req.get_method(), method)
            self.assertEqual(req.full_url, BASE_URL + path)
        for call in opener.call_args_list:
            self.assertEqual(call.kwargs, {"timeout": 7})
        for req in (login, refresh):
            self.assertEqual(req.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(login.data), {"email": EMAIL, "password": PASSWORD})
        self.assertEqual(
            json.loads(refresh.data),
            {"product": "earsburning chaos drill", "phrases": ["test phrase"]},
        )
        self.assertIsNone(feed.data)
        self.assertIsNone(login.get_header("Cookie"))
        for req in (refresh, feed):
            self.assertEqual(req.get_header("Cookie"), f"eb_session={SESSION}")
        self.assertEqual(repr(client), "AppClient()")

    def test_successful_login_requires_nonempty_session_cookie(self):
        for headers in ([], [("Set-Cookie", "eb_session=; Max-Age=0")]):
            with self.subTest(headers=headers):
                opener = Mock(return_value=Response(headers=headers))
                client = AppClient(BASE_URL, EMAIL, PASSWORD, opener=opener)
                with self.assertRaisesRegex(AppCheckError, "^no session cookie$"):
                    client.login()
                opener.assert_called_once()

    def test_http_errors_are_statuses_after_one_attempt(self):
        for status in (401, 429):
            for method, args in (("login", ()), ("refresh", ("phrase",)), ("feed", ())):
                with self.subTest(status=status, method=method):
                    body = io.BytesIO(SESSION.encode())
                    failure = HTTPError(BASE_URL, status, PASSWORD, Message(), body)
                    opener = Mock(side_effect=failure)
                    client = AppClient(BASE_URL, EMAIL, PASSWORD, opener=opener)
                    expected = status if method == "login" else (status, None)
                    self.assertEqual(getattr(client, method)(*args), expected)
                    opener.assert_called_once()
                    self.assertTrue(body.closed)

    def test_default_opener_does_not_follow_redirects(self):
        headers = Message()
        headers["Location"] = "https://other.invalid/"
        redirect = addinfourl(io.BytesIO(), headers, BASE_URL, code=302)
        redirect.msg = "Found"
        with patch.object(HTTPSHandler, "https_open", return_value=redirect) as transport:
            client = AppClient(BASE_URL, EMAIL, PASSWORD)
            self.assertEqual(client.login(), 302)
            transport.assert_called_once()

    def test_network_errors_are_safe_to_print(self):
        for failure_type in (URLError, OSError, BadStatusLine):
            with self.subTest(failure_type=failure_type):
                opener = Mock(side_effect=failure_type(f"{EMAIL} {PASSWORD} {SESSION}"))
                client = AppClient(BASE_URL, EMAIL, PASSWORD, opener=opener)
                try:
                    client.login()
                except AppCheckError as failure:
                    self.assertEqual(str(failure), f"network: {failure_type.__name__}")
                    formatted = "".join(traceback.format_exception(failure))
                    for sentinel in (EMAIL, PASSWORD, SESSION):
                        self.assertNotIn(sentinel, formatted)
                else:
                    self.fail("expected AppCheckError")
                opener.assert_called_once()

    def test_feed_returns_none_for_non_object_bodies(self):
        for body in (b"", b"busy", b"[]", b"null", b"\xff"):
            with self.subTest(body=body):
                opener = Mock(return_value=Response(body=body))
                client = AppClient(BASE_URL, EMAIL, PASSWORD, opener=opener)
                self.assertEqual(client.feed(), (200, None))
                opener.assert_called_once()

    def test_log_reader_filters_fields_without_truncating_coverage(self):
        messages = ["not json", "[]", "null"]
        start = datetime(2026, 12, 18, tzinfo=timezone.utc)
        expected = [
            {"eb_event": "source_failed", "source": source, "reason": "HTTPError",
             "at": (start + timedelta(seconds=i)).isoformat()}
            for i, source in enumerate(["stackexchange"] * 20 + ["lemmy"])
        ]
        messages.extend(json.dumps(dict(item, email=EMAIL, account="example")) for item in expected)
        aws = Mock(return_value={"events": [{"message": msg} for msg in messages]})
        self.assertEqual(source_failed_events(aws, 100, 200), expected)
        aws.assert_called_once_with([
            "logs", "filter-log-events", "--log-group-name", "/earsburning/app",
            "--start-time", "100", "--end-time", "200",
            "--filter-pattern", '{ $.eb_event = "source_failed" }',
        ])

    def test_log_reader_validates_values_and_redacts_unknown_reasons(self):
        valid = {"eb_event": "source_failed", "source": "lemmy", "reason": "HTTPError",
                 "at": "2026-12-18T12:00:00+00:00"}
        payloads = [
            valid,
            dict(valid, reason=f"failed for {EMAIL}"),
            dict(valid, reason=SESSION),
            dict(valid, reason={"session": SESSION}),
            dict(valid, source=EMAIL),
            dict(valid, at=SESSION),
            dict(valid, at=123),
            dict(valid, at="2026-12-18T12:00:00"),
            dict(valid, eb_event=SESSION),
        ]
        aws = Mock(return_value={"events": [{"message": json.dumps(item)} for item in payloads]})
        events = source_failed_events(aws, 100, 200)
        self.assertEqual(events, [valid, *[dict(valid, reason="redacted")] * 3])
        serialized = json.dumps(events)
        self.assertNotIn(EMAIL, serialized)
        self.assertNotIn(SESSION, serialized)
