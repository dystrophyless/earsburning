import json
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from test_drill import Clock, FakeAws, make, run_main

import drill


class ProbeAws(FakeAws):
    def __init__(self, probe_delay):
        super().__init__()
        self.probe_delay = probe_delay
        self.clock = Clock()

    def __call__(self, args):
        if args[:2] != ["cloudwatch", "describe-alarm-history"]:
            return super().__call__(args)
        self.calls.append(args)
        alarm = args[args.index("--alarm-name") + 1]
        delay = self.probe_delay if alarm == "earsburning-prod-unreachable" else 40
        if delay is None:
            return {"AlarmHistoryItems": []}
        return {"AlarmHistoryItems": [
            {"Timestamp": (self.clock.t + timedelta(seconds=delay)).isoformat(),
             "HistorySummary": "Alarm updated from OK to ALARM"},
            {"Timestamp": (self.clock.t + timedelta(seconds=delay + 20)).isoformat(),
             "HistorySummary": "Alarm updated from ALARM to OK"},
        ]}


class ProbeTests(unittest.TestCase):
    def test_objective_uses_probe_delay_and_leaves_phone_fields_empty(self):
        for delay, expected in ((90, True), (120, True), (150, False), (None, False)):
            with self.subTest(delay=delay), tempfile.TemporaryDirectory() as folder:
                aws = ProbeAws(delay)
                code, stdout, _ = run_main(
                    ["task-kill", "--execute", "--confirm", "earsburning-prod"], make(aws), folder
                )
                result = json.loads(next(Path(folder).glob("*.json")).read_text(encoding="utf-8"))
                probe = result["alarms"]["earsburning-prod-unreachable"]
                down = result["alarms"]["earsburning-prod-down"]
                self.assertEqual(code, 0)
                self.assertIs(result["objective_met"], expected)
                self.assertEqual(probe["seconds_to_alarm"], delay)
                self.assertEqual(down["seconds_to_alarm"], 40)
                self.assertEqual(result["alarm"], "earsburning-prod-unreachable")
                self.assertEqual(result["alert_alarm"], probe["alarm"])
                self.assertEqual(result["alert_ok"], probe["ok"])
                self.assertEqual(result["alert_ref"], "Alarm updated from OK to ALARM" if delay else None)
                self.assertIsNone(result["telegram_alarm_received"])
                self.assertIsNone(result["oncall_reply_received"])
                self.assertIn("telegram_alarm_received", result["objective_note"])
                self.assertIn("| objective_met |", stdout)
                histories = [args for args in aws.calls if args[:2] == ["cloudwatch", "describe-alarm-history"]]
                self.assertTrue(all(args[-2:] == ["--region", "us-east-1"] for args in histories[:-1]))
                self.assertEqual(histories[-1][3], "earsburning-prod-down")
                self.assertEqual(sum(args[3] == "earsburning-prod-down" for args in histories), 1)
                self.assertNotIn("--region", histories[-1])

    def test_aws_region_defaults_only_when_absent(self):
        for flags, expected_region in (([], "eu-central-1"), (["--region", "us-east-1"], "us-east-1")):
            with self.subTest(flags=flags), patch.object(drill.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, "{}", "")
                drill.run_aws(["cloudwatch", "describe-alarm-history", *flags])
                cli, = run.call_args.args
                self.assertEqual(cli.count("--region"), 1)
                self.assertEqual(cli[cli.index("--region") + 1], expected_region)

    def test_dry_run_describes_both_alarms_and_receipt(self):
        aws = ProbeAws(90)
        code, stdout, _ = run_main(["task-kill"], make(aws), None)
        self.assertEqual(code, 0)
        self.assertEqual(aws.calls, [])
        for expected in ("earsburning-prod-unreachable", "us-east-1", "earsburning-prod-down",
                         "120-second", "telegram_alarm_received"):
            self.assertIn(expected, stdout)
