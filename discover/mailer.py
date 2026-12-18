"""Send one-time sign-up codes through the Resend email API (standard library only)."""
import json
from .telemetry import traced_open
import random
import time
import urllib.error
import urllib.request

RESEND_URL = "https://api.resend.com/emails"
TIMEOUT = 10
RETRIES = 3


class MailError(Exception):
    pass


def code_message(code):
    subject = "Your earsburning code"
    text = f"Your earsburning verification code is {code}. It expires in 10 minutes."
    html = f"<p>Your earsburning verification code is <strong>{code}</strong>.</p><p>It expires in 10 minutes.</p>"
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
        subject, text, html = code_message(code)
        body = json.dumps({"from": self.sender, "to": [email], "subject": subject,
                           "text": text, "html": html}).encode()
        for attempt in range(RETRIES + 1):
            request = urllib.request.Request(RESEND_URL, data=body, method="POST", headers={
                "Authorization": "Bearer " + self._key, "Content-Type": "application/json",
                "User-Agent": "earsburning-discover"})
            try:
                with traced_open(self._open, request, timeout=TIMEOUT) as response:
                    response.read()
                    return
            except urllib.error.HTTPError as e:
                retry, reason = e.code == 429 or e.code >= 500, f"HTTP {e.code}"
            except (urllib.error.URLError, OSError):
                retry, reason = True, "network error"
            if not retry or attempt == RETRIES:
                raise MailError(f"Resend send failed: {reason}") from None
            self._sleep(0.5 * 2 ** attempt + random.uniform(0, 0.25))


class FakeMailer:
    """Record sent codes instead of sending email; for tests and local runs."""

    def __init__(self):
        self.sent = []

    def send_code(self, email, code):
        self.sent.append((email, code))
