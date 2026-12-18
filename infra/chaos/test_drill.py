import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drill  # noqa: E402


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += timedelta(seconds=seconds)


class FakeAws:
    def __init__(self, healthy=True, fail_on=None):
        self.calls, self.healthy, self.fail_on = [], healthy, fail_on
        self.td = "arn:td/earsburning-app:5"

    def __call__(self, args):
        self.calls.append(args)
        key = " ".join(args[:2])
        if self.fail_on == key:
            raise drill.DrillError("boom")
        if key == "ecs describe-services":
            return {"services": [{"status": "ACTIVE", "runningCount": 1 if self.healthy else 0, "desiredCount": 1,
                                  "deployments": [{}], "taskDefinition": self.td,
                                  "loadBalancers": [{"targetGroupArn": "arn:tg"}]}]}
        if key == "elbv2 describe-target-health":
            return {"TargetHealthDescriptions": [{"TargetHealth": {"State": "healthy" if self.healthy else "unhealthy"}}]}
        if key == "ecs list-tasks":
            return {"taskArns": ["arn:task/c/abc"]}
        if key == "ecs describe-task-definition":
            return {"taskDefinition": {"family": "earsburning-app", "revision": 5, "taskDefinitionArn": self.td,
                                       "containerDefinitions": [{"name": "app", "environment": [{"name": "A", "value": "1"}]}]}}
        if key == "ecs register-task-definition":
            return {"taskDefinition": {"taskDefinitionArn": "arn:td/earsburning-app:6"}}
        if key == "cloudwatch describe-alarm-history":
            return {"AlarmHistoryItems": [
                {"Timestamp": "2026-12-18T12:01:00+00:00", "HistorySummary": "Alarm updated from OK to ALARM"},
                {"Timestamp": "2026-12-18T12:03:00+00:00", "HistorySummary": "Alarm updated from ALARM to OK"}]}
        return {}

    def names(self):
        return [" ".join(c[:2]) for c in self.calls]


def make(aws):
    clock = Clock()
    return drill.Drill(aws=aws, sleep=clock.sleep, clock=clock, timeout=120, interval=10)


def run_main(argv, d, out):
    o, e = io.StringIO(), io.StringIO()
    with redirect_stdout(o), redirect_stderr(e):
        code = drill.main(argv, drill=d, out=out)
    return code, o.getvalue(), e.getvalue()


class SafetyTests(unittest.TestCase):
    def test_dry_run_is_default_and_makes_no_aws_calls(self):
        aws = FakeAws()
        code, out, _ = run_main(["task-kill"], make(aws), tempfile.mkdtemp())
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        self.assertEqual(aws.calls, [])

    def test_execute_requires_confirm(self):
        aws = FakeAws()
        code, _, err = run_main(["task-kill", "--execute"], make(aws), tempfile.mkdtemp())
        self.assertEqual(code, 2)
        self.assertIn("--confirm", err)
        self.assertEqual(aws.calls, [])

    def test_wrong_confirm_is_refused(self):
        aws = FakeAws()
        code, _, _ = run_main(["upstream-503", "--execute", "--confirm", "yes"], make(aws), tempfile.mkdtemp())
        self.assertEqual(code, 2)
        self.assertEqual(aws.calls, [])

    def test_dry_run_flag_wins_over_execute(self):
        aws = FakeAws()
        code, out, _ = run_main(["task-kill", "--dry-run", "--execute", "--confirm", "earsburning-prod"],
                                make(aws), tempfile.mkdtemp())
        self.assertEqual(code, 0)
        self.assertEqual(aws.calls, [])

    def test_unhealthy_start_is_refused_without_injecting(self):
        for name in ("task-kill", "upstream-503"):
            aws = FakeAws(healthy=False)
            code, _, err = run_main([name, "--execute", "--confirm", "earsburning-prod"], make(aws), tempfile.mkdtemp())
            self.assertEqual(code, 1)
            self.assertIn("not healthy", err)
            self.assertNotIn("ecs stop-task", aws.names())
            self.assertNotIn("ecs register-task-definition", aws.names())

    def test_task_kill_records_times_and_row(self):
        aws, folder = FakeAws(), tempfile.mkdtemp()
        code, out, _ = run_main(["task-kill", "--execute", "--confirm", "earsburning-prod"], make(aws), folder)
        self.assertEqual(code, 0)
        self.assertIn("ecs stop-task", aws.names())
        self.assertIn("2026-12-18T12:01:00+00:00", out)
        self.assertEqual(len(os.listdir(folder)), 1)

    def test_upstream_reverts_on_exception(self):
        aws = FakeAws(fail_on="ecs describe-task-definition")
        with self.assertRaises(drill.DrillError):
            make(aws).upstream_503(hold=0)
        # Nothing was changed, so nothing to revert.
        self.assertNotIn("ecs update-service", aws.names())

    def test_upstream_reverts_when_wait_fails(self):
        aws = FakeAws()
        d = make(aws)
        original_wait = d.wait

        def broken(check, what):
            if "fault revision" in what:
                raise drill.DrillError("timed out")
            return original_wait(check, what)
        d.wait = broken
        with self.assertRaises(drill.DrillError):
            d.upstream_503(hold=0)
        updates = [c for c in aws.calls if c[:2] == ["ecs", "update-service"]]
        self.assertEqual(updates[0][-1], "arn:td/earsburning-app:6")
        self.assertEqual(updates[-1][-1], aws.td)

    def test_upstream_happy_path_injects_then_restores(self):
        aws = FakeAws()
        result = make(aws).upstream_503(hold=0)
        self.assertTrue(result["reverted"])
        register = next(c for c in aws.calls if c[:2] == ["ecs", "register-task-definition"])
        self.assertIn("EB_FAULT_UPSTREAM", register[-1])
        self.assertNotIn("taskDefinitionArn", register[-1])
        self.assertIn("ecs deregister-task-definition", aws.names())


if __name__ == "__main__":
    unittest.main()
