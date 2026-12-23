"""Offline check of the production 5xx rate (#354).

The expression is read from observability.tf and evaluated for one minute at a
time, so there is no second copy of the formula here.
"""

import csv
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TF = (ROOT / "infra/pilot/observability.tf").read_text(encoding="utf-8")
RUNBOOK = (ROOT / "docs/infra/RUNBOOKS.md").read_text(encoding="utf-8")
REPLAY_MD = (ROOT / "docs/infra/5xx-replay-2026-12-21.md").read_text(encoding="utf-8")
REPLAY_CSV = ROOT / "docs/infra/5xx-replay-2026-12-21.csv"

EXPRESSION = re.search(r'^\s*error_rate_expression\s*=\s*"([^"]*)"', TF, re.M)[1]
METRICS = {
    "t2": "HTTPCode_Target_2XX_Count",
    "t3": "HTTPCode_Target_3XX_Count",
    "t4": "HTTPCode_Target_4XX_Count",
    "t5": "HTTPCode_Target_5XX_Count",
    "e5": "HTTPCode_ELB_5XX_Count",
}
WORDING = "app responses plus load-balancer 5xx"


def rate(**minute):
    """Evaluate the Terraform expression; absent inputs have no data point."""
    functions = {
        "FILL": lambda value, default: default if value is None else value,
        "SUM": sum,
        "IF": lambda condition, then, otherwise: then if condition else otherwise,
    }
    values = {key: minute.pop(key, None) for key in METRICS}
    assert not minute, f"unknown inputs: {minute}"
    return eval(EXPRESSION, {"__builtins__": {}}, {**functions, **values})


def block(start, end):
    return re.search(re.escape(start) + r".*?" + end, TF, re.S)[0]


ALARM = block('resource "aws_cloudwatch_metric_alarm" "errors" {', r"\n}\n")
WIDGET = block('title = "5xx"', r'\{ type = "metric"')


class RateTest(unittest.TestCase):
    def test_cases(self):
        cases = [
            ({"e5": 93}, 100),
            ({}, 0),
            (dict.fromkeys(METRICS, 0), 0),
            ({"t2": 100, "e5": 100}, 50),
            ({"t2": 100}, 0),
            ({"t2": 90, "t5": 10}, 10),
            ({"t3": 40, "t4": 50, "e5": 10}, 10),
        ]
        for minute, expected in cases:
            with self.subTest(minute=minute):
                actual = rate(**minute)
                self.assertAlmostEqual(actual, expected)
                self.assertTrue(0 <= actual <= 100)


class WiringTest(unittest.TestCase):
    def test_inputs_map_to_metrics_and_dimensions(self):
        self.assertRegex(
            TF,
            r"app_dims\s*=\s*\{ LoadBalancer = local\.alb_dim, "
            r"TargetGroup = local\.app_tg_dim \}",
        )
        inputs = block("error_rate_inputs = {", r"\n  }\n")
        entries = re.findall(
            r'(\w+) = \{ name = "(\w+)", dims = (local\.app_dims|\{[^}]*\}),', inputs
        )
        self.assertEqual({key: name for key, name, _ in entries}, METRICS)
        for key, _, dims in entries:
            expected = (
                "{ LoadBalancer = local.alb_dim }" if key == "e5" else "local.app_dims"
            )
            self.assertEqual(dims, expected, key)
        self.assertNotIn("RequestCount", inputs)

    def test_alarm_uses_shared_rate(self):
        for line in (
            r"expression\s*=\s*local\.error_rate_expression",
            r"label\s*=\s*local\.error_rate_label",
            r"for_each\s*=\s*local\.error_rate_inputs",
            r"id\s*=\s*metric_query\.key",
            r"metric_name\s*=\s*metric_query\.value\.name",
            r"dimensions\s*=\s*metric_query\.value\.dims",
            r"period\s*=\s*60\n",
            r'stat\s*=\s*"Sum"',
        ):
            self.assertRegex(ALARM, line)
        self.assertNotIn("RequestCount", ALARM)

    def test_widget_uses_shared_rate(self):
        for text in (
            "period = 60",
            "for id, m in local.error_rate_inputs",
            '["AWS/ApplicationELB", m.name]',
            "for k, v in m.dims : [k, v]",
            'stat = "Sum", id = id',
            "expression = local.error_rate_expression",
            "label = local.error_rate_label",
            'id = "rate", yAxis = "right"',
        ):
            self.assertIn(text, WIDGET)
        self.assertNotIn("RequestCount", WIDGET)

    def test_no_other_rate_formula(self):
        self.assertEqual(
            re.findall(r"\bexpression\s*=\s*(\S+?),?\s", TF),
            ["local.error_rate_expression"] * 2,
        )
        self.assertEqual(TF.count("100*"), 1)

    def test_alarm_behaviour_is_unchanged(self):
        for name, value in (
            ("alarm_name", '"earsburning-prod-5xx"'),
            ("threshold", "5"),
            ("comparison_operator", '"GreaterThanThreshold"'),
            ("evaluation_periods", "2"),
            ("datapoints_to_alarm", "2"),
            ("treat_missing_data", '"notBreaching"'),
            ("alarm_actions", "local.alarm_actions"),
            ("ok_actions", "local.alarm_actions"),
        ):
            self.assertRegex(ALARM, rf"\b{name}\s*=\s*{re.escape(value)}\n")


class WordingTest(unittest.TestCase):
    def test_alarm_and_runbook_describe_the_same_rate(self):
        self.assertRegex(ALARM, rf"alarm_description\s*=.*{WORDING}")
        row = re.search(r"^\| Errors \|.*$", RUNBOOK, re.M)[0]
        self.assertIn(WORDING, row)


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REPLAY_CSV.open(encoding="utf-8", newline="") as stream:
            cls.rows = list(csv.DictReader(stream))

    @staticmethod
    def inputs(row):
        return {key: float(row[name]) for key, name in METRICS.items() if row[name]}

    def test_record_has_the_terraform_expression(self):
        self.assertIn(f"\n{EXPRESSION}\n", REPLAY_MD)

    def test_rows_match_the_expression(self):
        checked = 0
        for row in self.rows:
            minute = self.inputs(row)
            if not minute and not row["new_rate_pct"]:
                continue
            recorded = float(row["new_rate_pct"])
            self.assertAlmostEqual(rate(**minute), recorded, delta=0.01, msg=row)
            self.assertTrue(0 <= recorded <= 100, row)
            checked += 1
        self.assertGreater(checked, 0)

    def test_full_outage_meets_the_alarm_condition(self):
        times = [
            datetime.strptime(row["timestamp_utc"], "%Y-%m-%dT%H:%M:%SZ")
            for row in self.rows
        ]
        for earlier, later in zip(times, times[1:]):
            self.assertEqual(later - earlier, timedelta(seconds=60), later)

        def full_outage(row):
            minute = self.inputs(row)
            return (
                minute.get("e5", 0) > 0
                and not any(minute.get(key) for key in ("t2", "t3", "t4", "t5"))
                and float(row["new_rate_pct"]) == 100
            )

        self.assertTrue(
            any(
                full_outage(first) and full_outage(second)
                for first, second in zip(self.rows, self.rows[1:])
            )
        )


if __name__ == "__main__":
    unittest.main()
