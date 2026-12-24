import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from discover.mailer import RESEND_URL, MailAmbiguous, MailDefinite, MailLookupUnavailable, ResendMailer
from discover.test_support import cheap_hashing
from discover.test_trial_reminder import ReminderFixture


def setUpModule():
    cheap_hashing()


class TrialReminderRecoveryTests(ReminderFixture, unittest.TestCase):
    def test_crash_after_claim_recovers_at_lease_expiry(self):
        with patch.object(self.access, "sync", side_effect=RuntimeError("worker stopped")):
            with self.assertRaises(RuntimeError):
                self.dispatch()
        first = self.reminders()[0]
        self.assertEqual(first["state"], "sending")
        self.assertIsNone(first["first_attempt_at"])
        self.clock.advance(minutes=9)
        self.dispatch()
        self.assertEqual(self.mailer.keys, [])
        self.clock.advance(minutes=1)
        self.dispatch()
        self.assertEqual(len(self.mailer.messages), 1)
        self.assertEqual(self.reminders()[0]["state"], "sent")

    def test_lost_ack_retries_with_the_same_key(self):
        self.mailer.outcomes.append("lost_ack")
        self.dispatch()
        first_attempt = self.reminders()[0]["first_attempt_at"]
        self.clock.advance(hours=22)
        self.dispatch()
        self.assertEqual(len(self.mailer.messages), 1)
        self.assertEqual(self.mailer.keys, [self.mailer.keys[0]] * 2)
        (row,) = self.reminders()
        self.assertEqual(row["state"], "sent")
        self.assertEqual(row["first_attempt_at"], first_attempt)

    def test_lost_ack_after_25_hours_is_found_without_resending(self):
        self.mailer.outcomes.append("lost_ack")
        self.dispatch()
        self.clock.advance(hours=25)
        self.dispatch()
        (row,) = self.reminders()
        self.assertEqual((row["state"], row["email_id"]), ("sent", self.mailer.messages[0][0]))
        self.assertEqual(len(self.mailer.keys), 1)

    def test_unavailable_listing_after_25_hours_alerts_without_resending(self):
        self.mailer.outcomes.append("lost_ack")
        self.dispatch()
        self.clock.advance(hours=25)
        self.mailer.lookup_available = False
        with self.assertLogs("discover.trial_reminder", "WARNING") as logs:
            self.dispatch()
        self.assertEqual(logs.output, ["WARNING:discover.trial_reminder:trial_reminder_uncertain"])
        self.assertEqual(self.reminders()[0]["state"], "uncertain")
        self.assertEqual(len(self.mailer.keys), 1)
        self.mailer.lookup_available = True
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "sent")
        self.assertEqual(len(self.mailer.keys), 1)

    def test_confirmed_absence_after_25_hours_rotates_key(self):
        self.mailer.outcomes.append("timeout")
        self.dispatch()
        old_key, = self.mailer.keys
        self.clock.advance(hours=25)
        self.dispatch()
        self.assertEqual(self.mailer.keys, [old_key, old_key.rsplit("/", 1)[0] + "/1"])
        self.assertEqual(len(self.mailer.messages), 1)
        (row,) = self.reminders()
        self.assertEqual((row["state"], row["key_suffix"]), ("sent", 1))
        self.assertEqual(datetime.fromisoformat(row["first_attempt_at"]), self.clock())

    def test_refusal_after_ambiguity_keeps_the_old_key_uncertain(self):
        self.mailer.outcomes.extend(("lost_ack", "rejected"))
        self.dispatch()
        self.clock.advance(minutes=15)
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "uncertain")
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "sent")
        self.assertEqual(self.mailer.keys, [self.mailer.keys[0]] * 2)

    def test_definite_refusal_is_retried(self):
        self.mailer.outcomes.append("rejected")
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "pending")
        self.assertEqual(self.mailer.messages, [])
        self.clock.advance(minutes=15)
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "sent")
        self.assertEqual(self.mailer.keys, [self.mailer.keys[0]] * 2)

    def test_polar_outage_does_not_send_from_stale_state(self):
        self.billing.unavailable = True
        with self.assertLogs("discover.access", "WARNING"):
            self.dispatch()
        self.assertEqual(self.mailer.keys, [])
        self.assertIsNone(self.reminders()[0]["first_attempt_at"])
        self.billing.unavailable = False
        self.dispatch()
        self.assertEqual(self.reminders()[0]["state"], "sent")

    def test_expired_trial_alerts_without_sending(self):
        self.mailer.outcomes.append("rejected")
        self.dispatch()
        self.clock.advance(hours=48)
        with self.assertLogs("discover.trial_reminder", "WARNING") as logs:
            self.dispatch()
        self.assertEqual(logs.output, ["WARNING:discover.trial_reminder:trial_reminder_expired"])
        self.assertEqual(self.reminders()[0]["state"], "expired")
        self.assertEqual(self.mailer.messages, [])


class ResendReminderTests(unittest.TestCase):
    def setUp(self):
        self.since = datetime.now(timezone.utc) - timedelta(hours=25)
        self.email = "founder@example.test"
        self.subject = "Trial ending"
        self.responses = []
        self.requests = []
        self.mailer = ResendMailer("test-api-key", "sender@example.test", opener=self.open)

    def open(self, request, *, timeout):
        self.requests.append(request)
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return io.BytesIO(json.dumps(result).encode())

    def error(self, status):
        return HTTPError(RESEND_URL, status, "private body", {}, io.BytesIO(b"private body"))

    def record(self, email_id, *, hours=1, recipient=None, subject=None):
        return {"id": email_id, "to": [recipient or self.email], "subject": subject or self.subject,
                "created_at": (self.since + timedelta(hours=hours)).isoformat()}

    def test_send_sets_the_http_key_and_returns_provider_id(self):
        self.responses.append({"id": "mail-id"})
        self.assertEqual(self.mailer.send_message(self.email, self.subject, "text", "<p>text</p>", "key"), "mail-id")
        request, = self.requests
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Idempotency-key"), "key")
        self.assertEqual(json.loads(request.data)["to"], [self.email])

    def test_send_failures_are_classified_without_provider_details(self):
        for response, kind in (
            (self.error(422), MailDefinite), (self.error(409), MailAmbiguous),
            (self.error(503), MailAmbiguous), (URLError("private reason"), MailAmbiguous), ({}, MailAmbiguous),
        ):
            with self.subTest(kind=kind, response=type(response)):
                self.responses.append(response)
                with self.assertRaises(kind) as caught:
                    self.mailer.send_message(self.email, self.subject, "text", "<p>text</p>", "key")
                self.assertNotIn("private", str(caught.exception))

    def test_find_sent_uses_pagination_and_matches_recipient_subject_and_time(self):
        self.responses.extend((
            {"has_more": True, "data": [self.record("wrong-to", recipient="other@example.test"),
                                        self.record("wrong-subject", subject="Other subject")]},
            {"has_more": False, "data": [self.record("match", hours=0)]},
        ))
        self.assertEqual(self.mailer.find_sent(self.email, self.subject, self.since), "match")
        first, second = self.requests
        self.assertEqual(first.get_method(), "GET")
        self.assertEqual(first.full_url, RESEND_URL + "?limit=100")
        self.assertEqual(second.full_url, RESEND_URL + "?limit=100&after=wrong-subject")

    def test_listing_cutoff_proves_absence_but_incomplete_listing_does_not(self):
        self.responses.append({"has_more": True, "data": [self.record("too-old", hours=-1)]})
        self.assertIsNone(self.mailer.find_sent(self.email, self.subject, self.since))
        for result in (self.error(401), {"has_more": True, "data": []}, {"data": []}):
            self.responses.append(result)
            with self.assertRaises(MailLookupUnavailable):
                self.mailer.find_sent(self.email, self.subject, self.since)
