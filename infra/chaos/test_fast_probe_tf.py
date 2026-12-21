"""Offline checks of the production outage probe configuration."""

import re
import runpy
import unittest
from pathlib import Path


PILOT = Path(__file__).resolve().parents[1] / "pilot"
ALIAS = "aws.us_east_1"
TOPIC_ARN = "aws_sns_topic.alerts_us_east_1[0].arn"
MOCK = 'mock_provider "aws" { alias = "us_east_1" }'


class FastProbeTerraformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (PILOT / "observability.tf").read_text(encoding="utf-8")
        cls.probe_source = (PILOT / "probe.tf").read_text(encoding="utf-8")

    def block(self, declaration):
        # Terraform fmt leaves top-level block boundaries at column zero.
        match = re.search(rf"^{re.escape(declaration)} \{{\n(.*?)^\}}$", self.source, re.M | re.S)
        self.assertIsNotNone(match, declaration)
        return match[1]

    def resource(self, resource_type, name):
        body = self.block(f'resource "{resource_type}" "{name}"')
        return dict(re.findall(r"^  (\w+) *= *(.+)$", body, re.M))

    def assert_attributes(self, attributes, expected):
        for name, value in expected.items():
            with self.subTest(attribute=name):
                self.assertEqual(attributes.get(name), value)

    def probe_description(self):
        match = re.search(r'^  probe_description\s*= "(.+)"$', self.probe_source, re.M)
        self.assertIsNotNone(match)
        return match[1]

    def test_probe_description_explains_alarm_and_ok(self):
        description = self.probe_description()
        self.assertIn(
            "ALARM: every probe failed in 3 consecutive 10 s slots or the probe stopped reporting; "
            "the app host is unreachable or unmonitored.",
            description,
        )
        self.assertIn("OK: probes succeed.", description)

    def test_relay_formats_the_probe_alarm_in_both_states(self):
        format_alarm = runpy.run_path(str(PILOT / "alert_lambda" / "handler.py"))["format_alarm"]
        name = "earsburning-prod-unreachable"
        description = self.probe_description()
        alarm = {"AlarmName": name, "AlarmDescription": description, "Region": "US East (N. Virginia)"}
        runbook = "Runbook: docs/infra/RUNBOOKS.md#production-slos-and-alerts"

        alarm_message = format_alarm(
            {**alarm, "NewStateValue": "ALARM", "NewStateReason": "Three slots fell below 1."},
            "Check the ALB targets.",
        )
        self.assertEqual(
            alarm_message.splitlines(),
            [f"[ALARM] {name}", description, "Reason: Three slots fell below 1.", runbook,
             "Region: US East (N. Virginia)", "", "On-call summary:", "Check the ALB targets."],
        )
        self.assertIn("unreachable", alarm_message)

        ok_message = format_alarm(
            {**alarm, "NewStateValue": "OK", "NewStateReason": "A slot reached 1."},
        )
        self.assertEqual(
            ok_message.splitlines(),
            [f"[OK] {name}", description, "Reason: A slot reached 1.", runbook,
             "Region: US East (N. Virginia)"],
        )
        # The shared description explains ALARM conditionally, even on OK.
        self.assertIn(" OK: probes succeed.", ok_message)
        self.assertNotIn("failed 3 times", ok_message)

    def test_new_probe_resources_use_the_external_region(self):
        for resource_type, name in (
            ("aws_cloudwatch_log_group", "app_probe"),
            ("aws_iam_role", "app_probe"),
            ("aws_iam_role_policy", "app_probe"),
            ("aws_lambda_function", "app_probe"),
            ("aws_lambda_function_event_invoke_config", "app_probe"),
            ("aws_cloudwatch_event_rule", "app_probe"),
            ("aws_lambda_permission", "app_probe"),
            ("aws_cloudwatch_event_target", "app_probe"),
            ("aws_cloudwatch_metric_alarm", "unreachable_shadow"),
        ):
            with self.subTest(resource=resource_type):
                self.assertRegex(
                    self.probe_source,
                    rf'(?m)^resource "{resource_type}" "{name}" \{{\n  provider\s*= aws\.us_east_1$',
                )

    def test_cross_region_relay(self):
        provider = self.block('provider "aws"')
        self.assertRegex(provider, r'(?m)^  alias\s*= "us_east_1"$')
        self.assertRegex(provider, r'(?m)^  region\s*= "us-east-1"$')
        self.assert_attributes(self.resource("aws_sns_topic", "alerts_us_east_1"), {
            "provider": ALIAS,
            "name": '"earsburning-prod-alerts-us-east-1"',
        })
        permission = self.resource("aws_lambda_permission", "alerts_us_east_1")
        self.assertNotIn("provider", permission)
        self.assert_attributes(permission, {
            "statement_id": '"AllowSnsUsEast1"',
            "action": '"lambda:InvokeFunction"',
            "function_name": "aws_lambda_function.alerts.function_name",
            "principal": '"sns.amazonaws.com"',
            "source_arn": TOPIC_ARN,
        })
        subscription = self.resource("aws_sns_topic_subscription", "alerts_us_east_1")
        self.assert_attributes(subscription, {
            "provider": ALIAS,
            "topic_arn": TOPIC_ARN,
            "protocol": '"lambda"',
            "endpoint": "aws_lambda_function.alerts.arn",
        })

    def test_probe_resources_follow_app_gating(self):
        for resource_type, name in (
            ("aws_cloudwatch_metric_alarm", "unreachable"),
            ("aws_sns_topic", "alerts_us_east_1"),
            ("aws_lambda_permission", "alerts_us_east_1"),
            ("aws_sns_topic_subscription", "alerts_us_east_1"),
        ):
            with self.subTest(resource=resource_type):
                self.assertEqual(self.resource(resource_type, name).get("count"), "local.alarm_count")

    def test_existing_alarm_paths(self):
        for resource, name in (("down", "earsburning-prod-down"), ("errors", "earsburning-prod-5xx")):
            with self.subTest(resource=resource):
                self.assert_attributes(self.resource("aws_cloudwatch_metric_alarm", resource), {
                    "alarm_name": f'"{name}"',
                    "alarm_actions": "local.alarm_actions",
                    "ok_actions": "local.alarm_actions",
                })

    def test_terraform_tests_mock_the_aliased_provider(self):
        test_files = sorted((PILOT / "tests").glob("*.tftest.hcl"))
        self.assertTrue(test_files)
        for path in test_files:
            with self.subTest(file=path.name):
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines.count(MOCK), 1)
                self.assertEqual(lines[lines.index(MOCK) - 1], 'mock_provider "aws" {}')


if __name__ == "__main__":
    unittest.main()
