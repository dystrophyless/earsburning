"""Authenticated app checks and CloudWatch excerpts for the chaos drill."""

import json
from collections.abc import Mapping
from datetime import datetime
from http.client import HTTPException
from http.cookies import CookieError, SimpleCookie
from urllib import error, parse, request

DEFAULT_BASE_URL = "https://app.earsburning.app"
LOGIN_PATH = "/api/auth/login"
SESSION_COOKIE = "eb_session"
LOG_SOURCES = ("hn", "stackexchange", "lemmy", "reddit", "x", "threads", "linkedin", "g2")
LOG_REASONS = (
    "HTTPError", "URLError", "TimeoutError", "ConnectionError", "OSError",
    "SourceFailure", "Unavailable", "JSONDecodeError", "budget_event_unavailable",
)


class AppCheckError(Exception):
    """A drill error with a message safe to display."""


class MissingCredentials(AppCheckError):
    def __init__(self, names: list[str]):
        super().__init__(", ".join(names))


def from_env(environ: Mapping[str, str]) -> "AppClient":
    required = ("EB_DRILL_EMAIL", "EB_DRILL_PASSWORD")
    missing = [name for name in required if not environ.get(name)]
    if missing:
        raise MissingCredentials(missing)
    return AppClient(
        environ.get("EB_DRILL_BASE_URL", DEFAULT_BASE_URL),
        environ["EB_DRILL_EMAIL"],
        environ["EB_DRILL_PASSWORD"],
    )


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A redirect would be a second request and could forward the session.
        return None


def _session_from(headers) -> str | None:
    if hasattr(headers, "get_all"):
        values = headers.get_all("Set-Cookie", [])
    else:
        values = [headers.get("Set-Cookie", "")]
    for value in values:
        try:
            cookie = SimpleCookie(value).get(SESSION_COOKIE)
        except CookieError:
            continue
        if cookie is not None and cookie.value:
            return cookie.coded_value
    return None


class AppClient:
    def __init__(self, base_url, email, password, opener=request.urlopen, timeout=20):
        try:
            url = parse.urlsplit(base_url)
        except ValueError:
            raise AppCheckError("base URL must be HTTPS") from None
        if (
            not base_url.startswith("https://")
            or not url.hostname
            or url.username is not None
            or "?" in base_url
            or "#" in base_url
            or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in base_url)
        ):
            raise AppCheckError("base URL must be HTTPS")
        self._base_url = base_url.rstrip("/")
        self._email = email
        self._password = password
        self._session = None
        if opener is request.urlopen:
            opener = request.build_opener(_NoRedirect()).open
        self._opener = opener
        self._timeout = timeout

    def __repr__(self) -> str:
        return "AppClient()"

    def login(self) -> int:
        status, _ = self._request(
            "POST", LOGIN_PATH, {"email": self._email, "password": self._password}
        )
        return status

    def refresh(self, phrase: str) -> tuple[int, dict | None]:
        return self._request(
            "PUT", "/api/discover/product",
            {"product": "earsburning chaos drill", "phrases": [phrase]},
        )

    def feed(self) -> tuple[int, dict | None]:
        return self._request("GET", "/api/discover")

    def _request(self, method, path, payload=None) -> tuple[int, dict | None]:
        req = request.Request(self._base_url + path, method=method)
        if payload is not None:
            req.data = json.dumps(payload).encode("utf-8")
            req.add_header("Content-Type", "application/json")
        if self._session is not None:
            req.add_header("Cookie", f"{SESSION_COOKIE}={self._session}")

        try:
            with self._opener(req, timeout=self._timeout) as response:
                status = response.status
                if path == LOGIN_PATH:
                    if status == 200:
                        self._session = _session_from(response.headers)
                        if self._session is None:
                            raise AppCheckError("no session cookie")
                    return status, None
                raw_body = response.read()
        except error.HTTPError as exc:
            exc.close()
            return exc.code, None
        except (OSError, HTTPException) as exc:
            raise AppCheckError(f"network: {type(exc).__name__}") from None

        body = _json(raw_body)
        return status, body if isinstance(body, dict) else None


def _json(raw):
    try:
        return json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None


def source_failed_events(aws, start_ms: int, end_ms: int) -> list[dict]:
    # AWS CLI pagination collects all pages. The drill limits only its stored excerpt.
    data = aws([
        "logs", "filter-log-events", "--log-group-name", "/earsburning/app",
        "--start-time", str(start_ms), "--end-time", str(end_ms),
        "--filter-pattern", '{ $.eb_event = "source_failed" }',
    ])
    events = []
    for entry in (data or {}).get("events", []):
        message = _json(entry.get("message"))
        if not isinstance(message, dict) or message.get("eb_event") != "source_failed":
            continue
        source = message.get("source")
        if source not in LOG_SOURCES:
            continue
        try:
            at = datetime.fromisoformat(message.get("at"))
        except (TypeError, ValueError):
            continue
        if at.tzinfo is None:
            continue
        reason = message.get("reason")
        events.append(dict(eb_event="source_failed", source=source,
                           reason=reason if reason in LOG_REASONS else "redacted", at=at.isoformat()))
    return events
