import io
import json
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from infra.chaos import probe_ready

CHECKED_AT = datetime(2026, 12, 20, 12, 0, 7, tzinfo=timezone.utc)
ACCOUNT_ID = "123456789012"
ALERT_TOPIC_ARN = f"arn:aws:sns:us-east-1:{ACCOUNT_ID}:earsburning-prod-alerts-us-east-1"


class FakeAws:
    def __init__(self):
        self.calls = []
        self.alarm = {
            "Namespace": "earsburning/Probe",
            "MetricName": "AppHealthz",
            "Dimensions": [{"Name": "Host", "Value": "app.earsburning.app"}],
            "Statistic": "Maximum",
            "Period": 10,
            "EvaluationPeriods": 3,
            "DatapointsToAlarm": 3,
            "Threshold": 1.0,
            "ComparisonOperator": "LessThanThreshold",
            "TreatMissingData": "breaching",
            "StateValue": "OK",
            "AlarmConfigurationUpdatedTimestamp": (CHECKED_AT - timedelta(minutes=90)).isoformat(),
        }
        self.history = []
        self.omit_slots = set()
        self.failed_slot = None
        self.lambda_sums = {}
        self.hook_url = ""
        self.environment_readable = True

    def __call__(self, args):
        self.calls.append(args)

        def option(name):
            return args[args.index(name) + 1]

        operation = tuple(args[:2])
        if operation == ("cloudwatch", "describe-alarms"):
            alarm_name = option("--alarm-names")
            actions = [] if alarm_name.endswith("-shadow") else [ALERT_TOPIC_ARN]
            return {"MetricAlarms": [{
                "AlarmArn": f"arn:aws:cloudwatch:us-east-1:{ACCOUNT_ID}:alarm:{alarm_name}",
                "ActionsEnabled": True,
                "AlarmActions": actions,
                "OKActions": actions,
                "InsufficientDataActions": [],
                **self.alarm,
            }]}
        if operation == ("cloudwatch", "describe-alarm-history"):
            return {"AlarmHistoryItems": self.history}
        if operation == ("cloudwatch", "get-metric-statistics"):
            metric = option("--metric-name")
            if metric in ("Errors", "Throttles"):
                return {"Datapoints": [{"Sum": self.lambda_sums[metric]}] if metric in self.lambda_sums else []}
            if metric != "AppHealthz":
                raise AssertionError(metric)
            start = datetime.fromisoformat(option("--start-time"))
            end = datetime.fromisoformat(option("--end-time"))
            slots = int((end - start).total_seconds()) // 10
            return {"Datapoints": [
                {
                    "Timestamp": (end - timedelta(seconds=10 * slot)).isoformat(),
                    "Maximum": 0.0 if slot == self.failed_slot else 1.0,
                    "SampleCount": 2.0 if slot == 5 else 1.0,
                }
                for slot in range(1, slots + 1)
                if slot not in self.omit_slots
            ]}
        if operation == ("lambda", "get-function-configuration"):
            return {"hook_empty": not self.hook_url, "environment_readable": self.environment_readable}
        raise AssertionError(f"Unexpected AWS operation: {operation}")


class ProbeReadyTests(unittest.TestCase):
    def setUp(self):
        self.aws = FakeAws()

    def run_gate(self, before="switch", *options, aws=None):
        output = io.StringIO()
        with redirect_stdout(output):
            code = probe_ready.main(["--before", before, *options], aws=aws or self.aws, clock=lambda: CHECKED_AT)
        verdict = json.loads(output.getvalue())
        self.assertEqual(verdict["ready"], code == 0)
        self.assertEqual(len(verdict["checks"]), 5)
        return code, {result["name"]: result for result in verdict["checks"]}, output.getvalue()

    def test_healthy_windows_allow_both_stages_and_report_overlap(self):
        for stage, minutes, alarm in (
            ("switch", 60, "earsburning-prod-unreachable-shadow"),
            ("retire", 30, "earsburning-prod-unreachable"),
        ):
            with self.subTest(stage=stage):
                self.aws.calls.clear()
                self.aws.alarm["AlarmConfigurationUpdatedTimestamp"] = (
                    CHECKED_AT - timedelta(minutes=minutes)
                ).isoformat()
                code, checks, output = self.run_gate(stage)
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(output)["alarm"], alarm)
                self.assertEqual(checks["metric_coverage"]["expected_buckets"], minutes * 6)
                self.assertEqual(checks["metric_coverage"]["duplicate_buckets"], 1)
                self.assertEqual(checks["metric_coverage"]["newest_bucket_age_seconds"], 17)
                self.assertIn(alarm, self.aws.calls[0])

    def test_window_and_no_time_override(self):
        for stage, option, value in (
            ("switch", "--window", "59"),
            ("retire", "--window", "10"),
            ("switch", "--now", CHECKED_AT.isoformat()),
            ("retire", "--time", CHECKED_AT.isoformat()),
        ):
            with self.subTest(stage=stage, option=option), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as err:
                    self.run_gate(stage, option, value)
                self.assertEqual(err.exception.code, 2)
        self.assertEqual(self.aws.calls, [])
        code, checks, _ = self.run_gate("switch", "--window", "90")
        self.assertEqual(code, 0)
        self.assertEqual(checks["metric_coverage"]["expected_buckets"], 540)

    def test_default_clock_is_live_utc(self):
        self.assertIs(probe_ready.main.__defaults__[-1], probe_ready.now)
        output = io.StringIO()
        earliest = datetime.now(timezone.utc)
        with redirect_stdout(output):
            probe_ready.main(["--before", "switch"], aws=self.aws)
        actual = datetime.fromisoformat(json.loads(output.getvalue())["checked_at"])
        self.assertEqual(actual.utcoffset(), timedelta(0))
        self.assertLessEqual(earliest, actual)
        self.assertLessEqual(actual, datetime.now(timezone.utc))

    def test_recent_configurations_fail_with_otherwise_healthy_evidence(self):
        for stage, age in (("retire", 5), ("switch", 20)):
            with self.subTest(stage=stage):
                self.aws.alarm["AlarmConfigurationUpdatedTimestamp"] = (
                    CHECKED_AT - timedelta(minutes=age)
                ).isoformat()
                code, checks, _ = self.run_gate(stage)
                self.assertEqual(code, 1)
                self.assertEqual(checks["alarm_configuration"]["reasons"], ["alarm_configuration_too_recent"])
                self.assertTrue(checks["alarm_state_and_history"]["passed"])

    def test_live_route53_alarm_is_rejected(self):
        self.aws.alarm.update(Namespace="AWS/Route53", MetricName="HealthCheckStatus")
        code, checks, _ = self.run_gate("retire")
        self.assertEqual(code, 1)
        self.assertEqual(checks["alarm_configuration"]["mismatches"], ["Namespace", "MetricName"])

    def assert_configuration_mismatch(self, stage, field, value):
        with self.subTest(stage=stage, field=field, value=value):
            with patch.dict(self.aws.alarm, {field: value}):
                code, checks, _ = self.run_gate(stage)
            self.assertEqual(code, 1)
            self.assertEqual(checks["alarm_configuration"]["reasons"], ["alarm_configuration_mismatch"])
            self.assertEqual(checks["alarm_configuration"]["mismatches"], [field])
            for name in ("alarm_state_and_history", "metric_coverage", "probe_health", "relay_hook"):
                self.assertTrue(checks[name]["passed"])

    def test_both_stages_reject_each_metric_configuration_mismatch(self):
        for stage in ("switch", "retire"):
            for field, value in (
                ("Namespace", "AWS/Route53"),
                ("MetricName", "HealthCheckStatus"),
                ("Dimensions", [{"Name": "Host", "Value": "other.example"}]),
                ("Dimensions", []),
                ("Dimensions", [
                    {"Name": "Host", "Value": "app.earsburning.app"},
                    {"Name": "Environment", "Value": "prod"},
                ]),
                ("Statistic", "Minimum"),
                ("Period", 60),
                ("EvaluationPeriods", 4),
                ("DatapointsToAlarm", 2),
                ("Threshold", 0),
                ("ComparisonOperator", "GreaterThanThreshold"),
                ("TreatMissingData", "notBreaching"),
                ("Unit", "Seconds"),
                ("Unit", "Count"),
            ):
                self.assert_configuration_mismatch(stage, field, value)

    def test_both_stages_accept_unitless_alarm_configurations(self):
        for stage in ("switch", "retire"):
            for unit in (None, "None"):
                with self.subTest(stage=stage, unit=unit):
                    with patch.dict(self.aws.alarm, {"Unit": unit}):
                        code, checks, _ = self.run_gate(stage)
                    self.assertEqual(code, 0)
                    self.assertTrue(checks["alarm_configuration"]["passed"])

    def test_retire_requires_actions_enabled_and_a_valid_alarm_arn(self):
        self.assert_configuration_mismatch("retire", "ActionsEnabled", False)
        self.assert_configuration_mismatch("retire", "AlarmArn", "")

    def test_retire_requires_exact_topic_for_alarm_and_ok_actions(self):
        for field in ("AlarmActions", "OKActions"):
            for actions in (
                [],
                [ALERT_TOPIC_ARN.replace("us-east-1:", "eu-central-1:")],
                [ALERT_TOPIC_ARN.replace(ACCOUNT_ID, "111111111111")],
                [ALERT_TOPIC_ARN.replace("earsburning-prod-alerts-us-east-1", "different-topic")],
                [ALERT_TOPIC_ARN, f"arn:aws:sns:us-east-1:{ACCOUNT_ID}:different-topic"],
            ):
                self.assert_configuration_mismatch("retire", field, actions)

    def test_switch_rejects_any_actions_on_shadow_alarm(self):
        for field in ("AlarmActions", "OKActions", "InsufficientDataActions"):
            self.assert_configuration_mismatch("switch", field, [ALERT_TOPIC_ARN])

    def test_missing_failed_and_stale_buckets_fail(self):
        for omit_slots, failed_slot, reason in (
            ({10}, None, "missing_probe_buckets"),
            (set(), 10, "failed_probe_buckets"),
            ({1, 2}, None, "stale_probe_buckets"),
        ):
            with self.subTest(reason=reason):
                self.aws.omit_slots = omit_slots
                self.aws.failed_slot = failed_slot
                code, checks, _ = self.run_gate()
                self.assertEqual(code, 1)
                self.assertIn(reason, checks["metric_coverage"]["reasons"])

    def test_cloudwatch_retention_is_a_gate_failure(self):
        code, checks, _ = self.run_gate("switch", "--window", "181")
        self.assertEqual(code, 1)
        self.assertEqual(checks["metric_coverage"]["reasons"], ["window_exceeds_high_resolution_retention"])

    def test_lambda_errors_and_throttles_fail(self):
        for metric in ("Errors", "Throttles"):
            with self.subTest(metric=metric):
                self.aws.lambda_sums = {metric: 1}
                code, checks, _ = self.run_gate()
                self.assertEqual(code, 1)
                self.assertEqual(checks["probe_health"]["reasons"], [f"lambda_{metric.lower()}"])

    def test_non_ok_state_and_alarm_history_fail(self):
        self.aws.history = [{"HistoryData": json.dumps({"newState": {"stateValue": "ALARM"}})}]
        code, checks, _ = self.run_gate()
        self.assertEqual(code, 1)
        self.assertEqual(checks["alarm_state_and_history"]["reasons"], ["alarm_state_changed_in_window"])
        self.aws.alarm["StateValue"] = "INSUFFICIENT_DATA"
        self.aws.history.clear()
        code, checks, _ = self.run_gate()
        self.assertEqual(code, 1)
        self.assertEqual(checks["alarm_state_and_history"]["reasons"], ["alarm_not_ok"])

    def test_both_stages_reject_any_state_update_in_the_window(self):
        for stage, minutes in (("switch", 60), ("retire", 30)):
            timestamp = CHECKED_AT - timedelta(minutes=minutes) + timedelta(seconds=15)
            for old_state, new_state in (
                ("ALARM", "OK"),
                ("INSUFFICIENT_DATA", "OK"),
                ("OK", "ALARM"),
            ):
                with self.subTest(stage=stage, old_state=old_state, new_state=new_state):
                    self.aws.history = [{
                        "HistoryItemType": "StateUpdate",
                        "Timestamp": timestamp.isoformat(),
                        "HistoryData": json.dumps({
                            "oldState": {"stateValue": old_state},
                            "newState": {"stateValue": new_state},
                        }),
                    }]
                    code, checks, _ = self.run_gate(stage)
                    self.assertEqual(code, 1)
                    history = checks["alarm_state_and_history"]
                    self.assertTrue(history["current_state_ok"])
                    self.assertEqual(history["alarm_history_count"], 1)
                    self.assertEqual(history["reasons"], ["alarm_state_changed_in_window"])
                    for name in ("alarm_configuration", "metric_coverage", "probe_health", "relay_hook"):
                        self.assertTrue(checks[name]["passed"])

    def test_set_hook_and_environment_read_errors_fail_without_printing_values(self):
        self.aws.hook_url = "https://private.example/redacted-path"
        code, checks, output = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIs(checks["relay_hook"]["hook_empty"], False)
        self.assertNotIn(self.aws.hook_url, output)
        self.aws.environment_readable = False
        code, checks, _ = self.run_gate()
        self.assertEqual(code, 1)
        self.assertEqual(checks["relay_hook"]["reasons"], ["relay_environment_unavailable"])

    def test_cli_error_is_a_sanitized_json_failure(self):
        with patch.object(probe_ready.subprocess, "run", side_effect=subprocess.CalledProcessError(
            1, "aws", stderr="private environment data",
        )):
            code, checks, output = self.run_gate(aws=probe_ready.run_aws)
        self.assertEqual(code, 1)
        self.assertEqual(checks["relay_hook"]["reasons"], ["aws_read_failed"])
        self.assertNotIn("private environment data", output)

    def test_aws_calls_are_read_only_and_use_correct_regions_and_metric_dimensions(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual([tuple(args[:2]) for args in self.aws.calls], [
            ("cloudwatch", "describe-alarms"),
            ("cloudwatch", "describe-alarm-history"),
            ("cloudwatch", "get-metric-statistics"),
            ("cloudwatch", "get-metric-statistics"),
            ("cloudwatch", "get-metric-statistics"),
            ("lambda", "get-function-configuration"),
        ])
        for args in self.aws.calls[:-1]:
            self.assertIn("us-east-1", args)
        history = self.aws.calls[1]
        self.assertIn((CHECKED_AT - timedelta(minutes=60)).isoformat(), history)
        self.assertIn(CHECKED_AT.isoformat(), history)
        probe = self.aws.calls[2]
        self.assertIn("Name=Host,Value=app.earsburning.app", probe)
        self.assertIn("earsburning/Probe", probe)
        self.assertEqual(probe[probe.index("--statistics") + 1:], ["Maximum", "SampleCount"])
        for args in self.aws.calls[3:5]:
            self.assertIn("Name=FunctionName,Value=earsburning-prod-app-probe", args)
            self.assertIn("AWS/Lambda", args)
            self.assertEqual(args[-1], "Sum")
        relay = self.aws.calls[-1]
        self.assertIn("eu-central-1", relay)
        self.assertIn("earsburning-prod-alerts", relay)
        self.assertIn("ONCALL_HOOK_URL", relay[-1])


if __name__ == "__main__":
    unittest.main()
