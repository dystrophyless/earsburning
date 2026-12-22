"""Send sign-up codes and trial reminders through the Resend email API."""
import http.client
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from threading import Lock

from .telemetry import traced_open

RESEND_URL = "https://api.resend.com/emails"
TIMEOUT = 10
RETRIES = 3
# https://resend.com/docs/dashboard/emails/idempotency-keys
RESEND_IDEMPOTENCY_WINDOW = timedelta(hours=24)


class MailError(Exception):
    pass


class MailDefinite(MailError):
    pass


class MailAmbiguous(MailError):
    pass


class MailLookupUnavailable(MailError):
    pass


def code_message(code):
    subject = "Your earsburning code"
    text = f"Your earsburning verification code is {code}. It expires in 10 minutes."
    html = f"<p>Your earsburning verification code is <strong>{code}</strong>.</p><p>It expires in 10 minutes.</p>"
    return subject, text, html


def existing_account_message(app_url="", *, unverified=False):
    """Private sign-in guidance when signup receives an address that already has an account."""
    subject = "Sign in to earsburning"
    login_url = f"{app_url.rstrip('/')}/login" if app_url else ""
    if unverified:
        intro = ("Someone entered this email address to create an earsburning account. "
                 "You already have an account waiting for email verification.")
        action_text = (f"Sign in with your existing password to finish verifying your email: {login_url}"
                       if login_url else "Sign in with your existing password to finish verifying your email.")
        action_html = (f'Sign in with your existing password to finish verifying your email: '
                       f'<a href="{escape(login_url)}">{escape(login_url)}</a>'
                       if login_url else "Sign in with your existing password to finish verifying your email.")
    else:
        intro = ("Someone entered this email address to create an earsburning account. "
                 "An account with this email already exists.")
        action_text = f"Sign in here: {login_url}" if login_url else "Sign in on earsburning with your existing password."
        action_html = (f'Sign in here: <a href="{escape(login_url)}">{escape(login_url)}</a>'
                       if login_url else "Sign in on earsburning with your existing password.")
    ignore = "If this wasn't you, you can ignore this email. Your password has not changed."
    text = "\n\n".join((intro, action_text, ignore))
    html = f"<p>{escape(intro)}</p><p>{action_html}</p><p>{escape(ignore)}</p>"
    return subject, text, html


def trial_reminder_message(plan, amount, date, app_url):
    """Render the approved email with display-ready plan, amount and date."""
    subject = f"Your earsburning trial ends on {date}"
    billing_url = f"{app_url.rstrip('/')}/billing"

    def paragraphs(plan, amount, date, billing):
        return (
            f"Your 7-day earsburning trial of {plan} ends on {date}.",
            f"On that day we'll charge {amount} to the card you added, and then {amount} every month.",
            "To keep looking for new posts, you don't need to do anything.\n"
            f"To stop before you're charged, cancel from {billing}",
            "If earsburning finds no post that fits your product in your first paid month, "
            "reply to this email and we'll look into a refund.",
        )

    text = "\n\n".join(paragraphs(plan, amount, date, f"your billing page: {billing_url}"))
    html = "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs(
        escape(plan), f"<strong>{escape(amount)}</strong>", f"<strong>{escape(date)}</strong>",
        f'<a href="{escape(billing_url)}">your billing page</a>',
    )).replace("\n", "<br>\n")
    return subject, text, html


class ResendMailer:
    """Post to Resend with a timeout and retries on 429, 5xx and network errors."""

    def __init__(self, api_key, sender, opener=urllib.request.urlopen, sleep=time.sleep):
        if not api_key or not sender:
            raise ValueError("Resend API key and sender are required")
        self._key, self.sender, self._open, self._sleep = api_key, sender, opener, sleep

    def __repr__(self):
        return f"ResendMailer(sender={self.sender!r})"

    def send_code(self, email, code):
        body = self._body(email, *code_message(code))
        for attempt in range(RETRIES + 1):
            try:
                self._request(RESEND_URL, body)
                return
            except urllib.error.HTTPError as e:
                retry, reason = e.code == 429 or e.code >= 500, f"HTTP {e.code}"
            except (OSError, http.client.HTTPException):
                retry, reason = True, "network error"
            if not retry or attempt == RETRIES:
                raise MailError(f"Resend send failed: {reason}") from None
            self._sleep(0.5 * 2 ** attempt + random.uniform(0, 0.25))

    def _body(self, email, subject, text, html):
        return json.dumps({"from": self.sender, "to": [email], "subject": subject,
                           "text": text, "html": html}).encode()

    def _request(self, url, body=None, key=None):
        headers = {"Authorization": "Bearer " + self._key, "User-Agent": "earsburning-discover"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if key is not None:
            headers["Idempotency-Key"] = key
        request = urllib.request.Request(url, data=body, headers=headers)
        with traced_open(self._open, request, timeout=TIMEOUT) as response:
            return response.read()

    def send_message(self, email, subject, text, html, idempotency_key=None):
        """Send once. The reminder job owns retries so it can revalidate the trial."""
        try:
            response = json.loads(self._request(RESEND_URL, self._body(email, subject, text, html), idempotency_key))
            email_id = response["id"]
            if isinstance(email_id, str) and email_id:
                return email_id
        except urllib.error.HTTPError as error:
            # A 409 can mean the same key was already accepted or is still in progress.
            if 400 <= error.code < 500 and error.code not in (408, 409):
                raise MailDefinite("Resend rejected the message") from None
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError):
            pass
        raise MailAmbiguous("Resend did not confirm the message")

    def find_sent(self, email, subject, since):
        """Filter the paginated listing by recipient, subject and creation time."""
        # The API lists newest first and only accepts pagination parameters.
        # https://resend.com/docs/api-reference/pagination
        params, cursors = {"limit": 100}, set()
        try:
            if isinstance(since, str):
                since = datetime.fromisoformat(since)
            if since.utcoffset() is None:
                raise ValueError
            # Standard Resend plans retain email data for 30 days.
            if since < datetime.now(timezone.utc) - timedelta(days=30):
                raise ValueError
            previous = None
            while True:
                payload = json.loads(self._request(f"{RESEND_URL}?{urllib.parse.urlencode(params)}"))
                rows, more = payload["data"], payload["has_more"]
                if not isinstance(rows, list) or not isinstance(more, bool):
                    raise ValueError
                for row in rows:
                    email_id, recipients, sent_subject = row["id"], row["to"], row["subject"]
                    created = datetime.fromisoformat(row["created_at"])
                    if (not isinstance(email_id, str) or not email_id or not isinstance(recipients, list)
                            or not isinstance(sent_subject, str)
                            or not all(isinstance(recipient, str) for recipient in recipients)
                            or created.utcoffset() is None or (previous is not None and created > previous)):
                        raise ValueError
                    previous = created
                    if created >= since and sent_subject == subject and email.casefold() in (
                        recipient.casefold() for recipient in recipients
                    ):
                        return email_id
                if not more or (rows and previous < since):
                    return None
                if not rows or email_id in cursors:
                    raise ValueError
                cursors.add(email_id)
                params["after"] = email_id
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError):
            raise MailLookupUnavailable("Resend sent email lookup unavailable") from None


class FakeMailer:
    """Record accepted messages and model provider behavior for offline tests."""

    def __init__(self, clock=lambda: datetime.now(timezone.utc)):
        self.sent = []
        self.messages = []
        self.keys = []
        self.outcomes = []
        self.lookup_available = True
        self.clock = clock
        self._accepted_keys = {}
        self._lock = Lock()

    def send_code(self, email, code):
        self.sent.append((email, code))

    def send_message(self, email, subject, text, html, idempotency_key=None):
        with self._lock:
            now = self.clock()
            if not isinstance(now, datetime):
                now = datetime.fromtimestamp(now, timezone.utc)
            self.keys.append(idempotency_key)
            outcome = self.outcomes.pop(0) if self.outcomes else "accepted"
            if outcome == "rejected":
                raise MailDefinite("Message rejected")
            if outcome == "timeout":
                raise MailAmbiguous("Message unconfirmed")
            accepted = self._accepted_keys.get(idempotency_key)
            if accepted is not None and now < accepted[0] + RESEND_IDEMPOTENCY_WINDOW:
                email_id = accepted[1]
            else:
                email_id = f"email-{len(self.messages) + 1}"
                self.messages.append((email_id, email, subject, text, html, now))
                if idempotency_key is not None:
                    self._accepted_keys[idempotency_key] = now, email_id
            if outcome == "lost_ack":
                raise MailAmbiguous("Message unconfirmed")
            return email_id

    def find_sent(self, email, subject, since):
        with self._lock:
            if not self.lookup_available:
                raise MailLookupUnavailable("Sent email lookup unavailable")
            if isinstance(since, str):
                since = datetime.fromisoformat(since)
            return next((message[0] for message in self.messages
                         if message[1:3] == (email, subject) and message[5] >= since), None)
