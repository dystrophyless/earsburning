import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from test_drill import Clock, run_main

import drill


TASKS = ["arn:task/c/one", "arn:task/c/two"]
ORIGINAL_SCALING = {
    "DynamicScalingInSuspended": True,
    "DynamicScalingOutSuspended": False,
    "ScheduledScalingSuspended": False,
}
EXECUTE = ["full-outage", "--execute", "--confirm", "earsburning-prod"]


class FakeOutageAws:
    def __init__(self):
        self.clock = Clock()
        self.calls = []
        self.desired = 2
        self.minimum = 2
        self.maximum = 6
        self.scaling = ORIGINAL_SCALING.copy()
        self.healthy = True
        self.namespace = "earsburning/Probe"
        self.injected = None
        self.restore_at = None
        self.zero_after = 24
        self.reappear_after = None
        self.alarm_after = 52
        self.restore_failure = None
        self.readback_mismatch = None
        self.stop_error = None
        self.stop_response = None
        self.unhealthy_restore = False

    def __call__(self, args):
        command = " ".join(args[:2])
        self.calls.append((self.clock(), args))
        if command == "ecs describe-services":
            pending = 0
            running = self.desired if self.healthy and not (self.restore_at and self.unhealthy_restore) else 0
            if self.desired == 0:
                elapsed = (self.clock() - self.injected).total_seconds()
                pending = int(self.zero_after is None or elapsed < self.zero_after)
                if self.reappear_after is not None and elapsed >= self.reappear_after:
                    pending = 1
            return {"services": [{"status": "ACTIVE", "runningCount": running, "pendingCount": pending,
                                  "desiredCount": self.desired, "deployments": [{}],
                                  "loadBalancers": [{"targetGroupArn": "arn:tg"}]}]}
        if command == "elbv2 describe-target-health":
            return {"TargetHealthDescriptions": [{"TargetHealth": {"State": "healthy"}}]}
        if command == "cloudwatch describe-alarms":
            return {"MetricAlarms": [{"AlarmName": "earsburning-prod-unreachable", "Namespace": self.namespace}]}
        if command == "application-autoscaling describe-scalable-targets":
            return {"ScalableTargets": [{"MinCapacity": self.minimum, "MaxCapacity": self.maximum,
                                        "SuspendedState": self.scaling.copy()}]}
        if command == "application-autoscaling register-scalable-target":
            state = dict((key, value == "true") for key, value in
                         (pair.split("=") for pair in self.option(args, "--suspended-state").split(",")))
            if state == ORIGINAL_SCALING and self.restore_failure == "scaling":
                raise KeyboardInterrupt()
            self.minimum = int(self.option(args, "--min-capacity"))
            self.maximum = int(self.option(args, "--max-capacity"))
            self.scaling = state
            if state == ORIGINAL_SCALING and self.readback_mismatch == "scaling":
                self.maximum += 1
            return None
        if command == "ecs list-tasks":
            return {"taskArns": list(TASKS) if self.desired else []}
        if command == "ecs update-service":
            desired = int(self.option(args, "--desired-count"))
            if desired == 0:
                self.injected = self.clock()
                self.clock.sleep(3)
            else:
                self.restore_at = self.clock()
                if self.restore_failure == "desired count":
                    raise drill.DrillError("desired update failed")
                if self.readback_mismatch == "desired count":
                    desired += 1
            self.desired = desired
            return None
        if command == "ecs stop-task":
            if self.option(args, "--task") == TASKS[0]:
                if self.stop_error:
                    raise self.stop_error
                return self.stop_response
            return None
        if command == "cloudwatch describe-alarm-history":
            since = datetime.fromisoformat(self.option(args, "--start-date"))
            events = []
            if self.alarm_after is not None:
                alarm_at = self.injected + timedelta(seconds=self.alarm_after)
                if since <= alarm_at <= self.clock():
                    events.append({"Timestamp": alarm_at.isoformat(), "HistorySummary": "Alarm updated from OK to ALARM"})
            if self.restore_at is not None and events:
                events.append({"Timestamp": self.restore_at.isoformat(), "HistorySummary": "Alarm updated from ALARM to OK"})
            return {"AlarmHistoryItems": events}
        raise AssertionError(f"unexpected AWS command: {args}")

    @staticmethod
    def option(args, flag):
        return args[args.index(flag) + 1]

    def calls_for(self, *command):
        return [(at, args) for at, args in self.calls if args[:2] == list(command)]


class FullOutageTests(unittest.TestCase):
    def run_drill(self, aws, args=EXECUTE):
        runner = drill.Drill(aws=aws, sleep=aws.clock.sleep, clock=aws.clock, timeout=30)
        with tempfile.TemporaryDirectory() as directory:
            code, stdout, stderr = run_main(args, runner, directory)
            path = next(Path(directory).glob("*.json"), None)
            result = json.loads(path.read_text(encoding="utf-8")) if path else None
        return code, result, stdout, stderr

    def assert_restore_commands(self, stderr):
        self.assertIn("aws ecs update-service --cluster earsburning-pilot --service earsburning-app --desired-count 2", stderr)
        self.assertIn("aws application-autoscaling register-scalable-target", stderr)
        self.assertIn("--min-capacity 2 --max-capacity 6", stderr)
        self.assertIn("DynamicScalingInSuspended=true,DynamicScalingOutSuspended=false,ScheduledScalingSuspended=false", stderr)

    def test_snapshot_timing_hold_and_alarm(self):
        aws = FakeOutageAws()
        code, result, stdout, stderr = self.run_drill(aws)
        self.assertEqual(code, 0, stderr)
        updates = aws.calls_for("ecs", "update-service")
        scale_at, scale_down = updates[0]
        self.assertEqual(aws.option(scale_down, "--desired-count"), "0")
        self.assertEqual(result["injected"], scale_at.isoformat())
        tasks = aws.calls_for("ecs", "list-tasks")
        registers = aws.calls_for("application-autoscaling", "register-scalable-target")
        self.assertEqual(len(tasks), 1)
        self.assertLess(aws.calls.index(tasks[0]), aws.calls.index(registers[0]))
        self.assertLess(aws.calls.index(registers[0]), aws.calls.index(updates[0]))
        self.assertEqual(aws.option(registers[0][1], "--suspended-state"),
                         "DynamicScalingInSuspended=true,DynamicScalingOutSuspended=true,ScheduledScalingSuspended=true")
        stops = aws.calls_for("ecs", "stop-task")
        self.assertTrue(all(at > scale_at for at, _ in stops))
        self.assertEqual([aws.option(args, "--task") for _, args in stops], TASKS)
        self.assertEqual(result["tasks_snapshot"], TASKS)
        self.assertEqual(result["tasks_stopped"], [{"task": task, "status": "stopped"} for task in TASKS])
        zero_at = datetime.fromisoformat(result["zero_running_at"])
        hold_end = datetime.fromisoformat(result["hold_end"])
        self.assertEqual((zero_at - scale_at).total_seconds(), 33)
        self.assertEqual(result["hold_seconds"], 180)
        self.assertGreaterEqual((hold_end - zero_at).total_seconds(), 180)
        self.assertGreaterEqual(aws.restore_at, hold_end)
        polls = [(at - zero_at).total_seconds() for at, _ in aws.calls_for("ecs", "describe-services")
                 if zero_at <= at < aws.restore_at]
        self.assertEqual(polls, list(range(0, 180, 10)))
        histories = aws.calls_for("cloudwatch", "describe-alarm-history")
        self.assertTrue(any(zero_at <= at < hold_end for at, _ in histories))
        self.assertTrue(all(aws.option(args, "--region") == "us-east-1" for _, args in histories))
        self.assertEqual((aws.desired, aws.minimum, aws.maximum, aws.scaling), (2, 2, 6, ORIGINAL_SCALING))
        self.assertTrue(result["restored"])
        self.assertTrue(result["outage_complete"])
        self.assertEqual(result["restore_errors"], [])
        self.assertEqual(result["seconds_to_alarm"], 52)
        self.assertTrue(result["objective_met"])
        self.assertIsNotNone(result["alert_ok"])
        self.assertIsNone(result["telegram_alarm_received"])
        self.assertIn("objective_met", stdout)

    def test_requested_hold_and_late_alarm(self):
        aws = FakeOutageAws()
        aws.alarm_after = 121
        code, result, _, stderr = self.run_drill(aws, [*EXECUTE, "--hold", "185"])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(result["hold_seconds"], 185)
        elapsed = datetime.fromisoformat(result["hold_end"]) - datetime.fromisoformat(result["zero_running_at"])
        self.assertGreaterEqual(elapsed.total_seconds(), 185)
        self.assertEqual(result["seconds_to_alarm"], 121)
        self.assertFalse(result["objective_met"])

    def test_already_stopped_task_is_recorded_and_next_task_is_stopped(self):
        for already_stopped_error in (True, False):
            with self.subTest(already_stopped_error=already_stopped_error):
                aws = FakeOutageAws()
                if already_stopped_error:
                    aws.stop_error = drill.DrillError("task already stopped")
                else:
                    aws.stop_response = {"task": {"lastStatus": "STOPPED"}}
                code, result, _, stderr = self.run_drill(aws)
                self.assertEqual(code, 0, stderr)
                self.assertEqual([stop["status"] for stop in result["tasks_stopped"]], ["already stopped", "stopped"])

    def test_interrupted_stop_restores_and_keeps_injection_time(self):
        aws = FakeOutageAws()
        aws.stop_error = KeyboardInterrupt()
        code, result, _, stderr = self.run_drill(aws)
        self.assertEqual(code, 1)
        self.assertEqual(result["injected"], aws.injected.isoformat())
        self.assertFalse(result["outage_complete"])
        self.assertTrue(result["restored"])
        self.assert_restore_commands(stderr)

    def test_pending_task_reappearing_aborts_and_restores(self):
        aws = FakeOutageAws()
        aws.reappear_after = 80
        code, result, _, stderr = self.run_drill(aws)
        self.assertEqual(code, 1)
        self.assertFalse(result["outage_complete"])
        self.assertFalse(result["objective_met"])
        self.assertTrue(result["restored"])
        self.assertIsNone(result["hold_end"])
        self.assertIn("reappeared", stderr)
        self.assert_restore_commands(stderr)

    def test_zero_wait_timeout_aborts_and_restores(self):
        aws = FakeOutageAws()
        aws.zero_after = None
        code, result, _, stderr = self.run_drill(aws)
        self.assertEqual(code, 1)
        self.assertFalse(result["outage_complete"])
        self.assertIsNone(result["zero_running_at"])
        last_stop, _ = aws.calls_for("ecs", "stop-task")[-1]
        self.assertEqual((aws.restore_at - last_stop).total_seconds(), 300)
        self.assertTrue(result["restored"])
        self.assertIn("timed out waiting for zero", stderr)
        self.assert_restore_commands(stderr)

    def test_restores_are_independent(self):
        for failure in ("desired count", "scaling"):
            with self.subTest(failure=failure):
                aws = FakeOutageAws()
                aws.restore_failure = failure
                code, result, _, stderr = self.run_drill(aws)
                self.assertEqual(code, 1)
                self.assertTrue(result["outage_complete"])
                self.assertFalse(result["restored"])
                self.assertIsNone(result["recovered"])
                self.assertEqual(len(aws.calls_for("ecs", "update-service")), 2)
                self.assertEqual(len(aws.calls_for("application-autoscaling", "register-scalable-target")), 2)
                self.assertTrue(any(error.startswith(f"{failure} restore:") for error in result["restore_errors"]))
                self.assert_restore_commands(stderr)

    def test_restore_readback_mismatch_fails(self):
        for mismatch in ("desired count", "scaling"):
            with self.subTest(mismatch=mismatch):
                aws = FakeOutageAws()
                aws.readback_mismatch = mismatch
                code, result, _, stderr = self.run_drill(aws)
                self.assertEqual(code, 1)
                self.assertFalse(result["restored"])
                self.assertTrue(any(error.startswith(f"{mismatch} read-back") for error in result["restore_errors"]))
                self.assert_restore_commands(stderr)

    def test_matching_restore_state_still_requires_a_healthy_service(self):
        aws = FakeOutageAws()
        aws.unhealthy_restore = True
        code, result, _, stderr = self.run_drill(aws)
        self.assertEqual(code, 1)
        self.assertEqual((aws.desired, aws.minimum, aws.maximum, aws.scaling), (2, 2, 6, ORIGINAL_SCALING))
        self.assertFalse(result["restored"])
        self.assertIsNone(result["recovered"])
        self.assertTrue(any(error.startswith("health verification:") for error in result["restore_errors"]))
        self.assert_restore_commands(stderr)

    def test_preflight_refuses_route53_and_unhealthy_service(self):
        for healthy in (True, False):
            with self.subTest(healthy=healthy):
                aws = FakeOutageAws()
                aws.namespace = "AWS/Route53"
                aws.healthy = healthy
                code, result, _, stderr = self.run_drill(aws)
                self.assertEqual(code, 2)
                self.assertIsNone(result)
                self.assertIn("earsburning/Probe" if healthy else "not healthy", stderr)
                self.assertFalse(aws.calls_for("ecs", "update-service"))
                self.assertFalse(aws.calls_for("application-autoscaling", "register-scalable-target"))

    def test_dry_run_confirmation_and_minimum_hold(self):
        for args, expected, text in ((["full-outage"], 0, "DRY RUN"),
                                     (["full-outage", "--execute"], 2, "--confirm"),
                                     ([*EXECUTE, "--hold", "120"], 2, "at least 180")):
            with self.subTest(args=args):
                aws = FakeOutageAws()
                code, result, stdout, stderr = self.run_drill(aws, args)
                self.assertEqual(code, expected)
                self.assertIn(text, stdout + stderr)
                self.assertIsNone(result)
                self.assertEqual(aws.calls, [])


if __name__ == "__main__":
    unittest.main()
