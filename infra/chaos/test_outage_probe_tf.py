"""Offline checks of the production outage probe configuration."""

import re
import unittest
from pathlib import Path


PILOT = Path(__file__).resolve().parents[1] / "pilot"
ALIAS = "aws.us_east_1"
TOPIC_ARN = "aws_sns_topic.alerts_us_east_1[0].arn"
HEALTH_CHECK_ID = "aws_route53_health_check.app[0].id"
MOCK = 'mock_provider "aws" { alias = "us_east_1" }'


class OutageProbeTerraformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (PILOT / "observability.tf").read_text(encoding="utf-8")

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

    def test_health_check(self):
        health_check = self.resource("aws_route53_health_check", "app")
        self.assertNotIn("provider", health_check)
        self.assert_attributes(health_check, {
            "type": '"HTTPS"',
            "fqdn": "local.hosts.app",
            "port": "443",
            "resource_path": '"/healthz"',
            "request_interval": "10",
            "failure_threshold": "3",
            "enable_sni": "true",
            "measure_latency": "false",
            "tags": 'merge(local.obs_tags, { Name = "earsburning-prod-app-healthz" })',
        })

    def test_probe_alarm(self):
        self.assert_attributes(self.resource("aws_cloudwatch_metric_alarm", "unreachable"), {
            "provider": ALIAS,
            "alarm_name": '"earsburning-prod-unreachable"',
            "namespace": '"AWS/Route53"',
            "metric_name": '"HealthCheckStatus"',
            "dimensions": f"{{ HealthCheckId = {HEALTH_CHECK_ID} }}",
            "statistic": '"Minimum"',
            "period": "60",
            "evaluation_periods": "1",
            "datapoints_to_alarm": "1",
            "threshold": "1",
            "comparison_operator": '"LessThanThreshold"',
            "treat_missing_data": '"breaching"',
            "alarm_actions": f"[{TOPIC_ARN}]",
            "ok_actions": f"[{TOPIC_ARN}]",
            "tags": "local.obs_tags",
        })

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
            ("aws_route53_health_check", "app"),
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
