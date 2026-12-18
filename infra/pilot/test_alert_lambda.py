"""Alert relay formatting and the on-call hook (#195). Run: python -B -m unittest infra/pilot/test_alert_lambda.py"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "alert_lambda"))
import handler as relay  # noqa: E402

ALARM = {"AlarmName": "earsburning-prod-5xx", "AlarmDescription": "5xx above 5% for 2 minutes",
         "NewStateValue": "ALARM", "NewStateReason": "Threshold Crossed: 2 datapoints [9.1, 7.5]",
         "StateChangeTime": "2026-12-18T10:00:00.000+0000", "Region": "EU (Frankfurt)"}


def event(message):
    return {"Records": [{"Sns": {"Message": message}}]}


class FormatTests(unittest.TestCase):
    def test_alarm_message(self):
        text = relay.format_alarm(ALARM)
        self.assertTrue(text.startswith("[ALARM] earsburning-prod-5xx\n"))
        self.assertIn("Reason: Threshold Crossed", text)
        self.assertIn("RUNBOOKS.md", text)
        self.assertNotIn("On-call summary", text)

    def test_recovery_and_summary(self):
        text = relay.format_alarm(dict(ALARM, NewStateValue="OK"), "Deploy at 09:58 likely cause.")
        self.assertTrue(text.startswith("[OK] "))
        self.assertTrue(text.endswith("On-call summary:\nDeploy at 09:58 likely cause."))

    def test_plain_message_and_length_limit(self):
        self.assertIn("hello", relay.format_alarm("hello"))
        self.assertLessEqual(len(relay.format_alarm(dict(ALARM, NewStateReason="x" * 9000))), relay.LIMIT)


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def post(self, url, payload, timeout):
        self.calls.append((url, payload))
        return {"summary": "Looks like a bad release."} if "hook" in url else {"ok": True}

    def run_handler(self, environ):
        return relay.handler(event(json.dumps(ALARM)), None, secret=lambda arn: ("T0KEN", "42"),
                             post=self.post, environ=environ)

    def test_sends_to_telegram_without_hook(self):
        self.assertEqual(self.run_handler({"ALERT_SECRET_ARN": "arn"}), {"sent": 1})
        [(url, payload)] = self.calls
        self.assertEqual(url, "https://api.telegram.org/botT0KEN/sendMessage")
        self.assertEqual(payload["chat_id"], "42")
        self.assertNotIn("T0KEN", payload["text"])

    def test_hook_summary_is_appended(self):
        self.run_handler({"ALERT_SECRET_ARN": "arn", "ONCALL_HOOK_URL": "https://hook.example/oncall"})
        (hook_url, hook_payload), (_, message) = self.calls
        self.assertEqual(hook_payload, {"alarm": ALARM})
        self.assertIn("On-call summary:\nLooks like a bad release.", message["text"])

    def test_hook_failure_still_alerts(self):
        def post(url, payload, timeout):
            if "hook" in url:
                raise OSError("down")
            self.calls.append((url, payload))
            return {}
        relay.handler(event(json.dumps(ALARM)), None, secret=lambda arn: ("T", "1"), post=post,
                      environ={"ALERT_SECRET_ARN": "arn", "ONCALL_HOOK_URL": "https://hook.example"})
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("On-call summary", self.calls[0][1]["text"])

    def test_function_summary_preferred_and_failure_falls_back_to_hook(self):
        env = {"ALERT_SECRET_ARN": "arn", "ONCALL_FUNCTION": "fn", "ONCALL_HOOK_URL": "https://hook.example"}
        relay.handler(event(json.dumps(ALARM)), None, secret=lambda a: ("T", "1"), post=self.post, environ=env,
                      invoke=lambda name, alarm: {"summary": "From lambda."})
        self.assertEqual([u for u, _ in self.calls], ["https://api.telegram.org/botT/sendMessage"])
        self.assertIn("On-call summary:\nFrom lambda.", self.calls[0][1]["text"])
        self.calls.clear()

        def broken(name, alarm):
            raise OSError("timeout")
        relay.handler(event(json.dumps(ALARM)), None, secret=lambda a: ("T", "1"), post=self.post, environ=env,
                      invoke=broken)
        self.assertIn("Looks like a bad release.", self.calls[-1][1]["text"])


if __name__ == "__main__":
    unittest.main()
