import base64
import hmac
import json
import os
import time
import unittest

from discover.billing import Billing

INVALID_LOG_MESSAGE = "Polar webhook secret configuration error (invalid_whsec)"


def _make_whsec():
    raw_key = os.urandom(24)
    b64_part = base64.b64encode(raw_key).decode("ascii")
    return f"whsec_{b64_part}", b64_part, raw_key


def _signed_headers(key, body, *, event_id="msg_test_1", timestamp=None, signature=None):
    stamp = str(int(time.time()) if timestamp is None else timestamp)
    if signature is None:
        signed = f"{event_id}.{stamp}.".encode() + body
        signature = "v1," + base64.b64encode(hmac.digest(key, signed, "sha256")).decode("ascii")
    headers = {"webhook-timestamp": stamp, "webhook-signature": signature}
    if event_id is not None:
        headers["webhook-id"] = event_id
    return headers


def _payload():
    return json.dumps({"type": "subscription.updated", "data": {"customer": {"external_id": "acct"}}}).encode()


class BillingWhsecTest(unittest.TestCase):
    def test_whsec_secret_accepts_standard_webhook_signature(self):
        secret, b64_part, raw_key = _make_whsec()
        body = _payload()
        headers = _signed_headers(raw_key, body)
        with self.assertNoLogs("discover.billing", "DEBUG"):
            billing = Billing("tok", webhook_secret=secret)
            self.assertEqual(billing.webhook(headers, body), 200)
        for text in (repr(billing),):
            self.assertNotIn(secret, text)
            self.assertNotIn(b64_part, text)
            self.assertNotIn(raw_key.hex(), text)
            self.assertNotIn(repr(raw_key), text)
            self.assertNotIn(raw_key, text.encode("latin-1"))

    def test_from_env_trims_surrounding_spaces_around_whsec_secret(self):
        secret, _, raw_key = _make_whsec()
        body = _payload()
        headers = _signed_headers(raw_key, body)
        billing = Billing.from_env({"POLAR_WEBHOOK_SECRET": f"  {secret}  "})
        self.assertEqual(billing.webhook(headers, body), 200)

    def test_legacy_raw_secret_still_accepted(self):
        secret = "legacy-raw"
        body = _payload()
        headers = _signed_headers(secret.encode(), body)
        billing = Billing("tok", webhook_secret=secret)
        self.assertEqual(billing.webhook(headers, body), 200)

    def test_malformed_whsec_secrets_return_503_and_log_once(self):
        for bad_secret in ("whsec_!!!notbase64", "whsec_", "whsec_===="):
            with self.subTest(secret=bad_secret):
                suffix = bad_secret[len("whsec_"):]
                body = _payload()
                headers = _signed_headers(os.urandom(24), body)
                with self.assertLogs("discover.billing", "ERROR") as logs:
                    billing = Billing("tok", webhook_secret=bad_secret)
                    self.assertEqual(billing.webhook(headers, body), 503)
                    self.assertEqual(billing.webhook(headers, body), 503)
                self.assertEqual(len(logs.records), 1)
                message = logs.records[0].getMessage()
                self.assertEqual(message, INVALID_LOG_MESSAGE)
                self.assertIsNone(logs.records[0].exc_info)
                formatted = "\n".join(logs.output)
                for text in (formatted, message, repr(billing)):
                    self.assertNotIn(bad_secret, text)
                    if suffix:
                        self.assertNotIn(suffix, text)
                        self.assertNotIn(base64.b64encode(suffix.encode()).decode("ascii"), text)

    def test_whsec_rejects_raw_string_and_unrelated_key(self):
        secret, _, _ = _make_whsec()
        body = _payload()
        billing = Billing("tok", webhook_secret=secret)
        self.assertEqual(billing.webhook(_signed_headers(secret.encode(), body), body), 401)
        self.assertEqual(billing.webhook(_signed_headers(os.urandom(24), body), body), 401)

    def test_whsec_preserves_header_and_timestamp_checks(self):
        secret, _, raw_key = _make_whsec()
        body = _payload()
        now = int(time.time())
        billing = Billing("tok", webhook_secret=secret)

        # Missing webhook-id
        self.assertEqual(billing.webhook(_signed_headers(raw_key, body, event_id=None), body), 401)
        # Timestamp outside ±300 s window
        self.assertEqual(billing.webhook(_signed_headers(raw_key, body, timestamp=now - 301), body), 401)
        self.assertEqual(billing.webhook(_signed_headers(raw_key, body, timestamp=now + 301), body), 401)
        # Signature header without a matching v1, entry
        wrong_sig_headers = _signed_headers(raw_key, body, signature="v2,abc123")
        self.assertEqual(billing.webhook(wrong_sig_headers, body), 401)
        mismatched_v1_headers = _signed_headers(
            raw_key, body, signature="v1," + base64.b64encode(os.urandom(32)).decode("ascii")
        )
        self.assertEqual(billing.webhook(mismatched_v1_headers, body), 401)


if __name__ == "__main__":
    unittest.main()
