import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, call, patch

import run_drills


EXECUTE = ["--execute", "--confirm", "earsburning-prod"]
IDENTITY_CALL = ["sts", "get-caller-identity"]
IDENTITY = {"Account": "123456789012", "UserId": "unused-user-id", "Arn": "unused-arn"}
ALARM_CALL = [
    "cloudwatch", "describe-alarms", "--alarm-names", "earsburning-prod-unreachable",
    "--region", "us-east-1",
]
ALARM = {"MetricAlarms": [{"AlarmName": "earsburning-prod-unreachable"}]}
ENVIRON = {"EB_DRILL_EMAIL": "email-value-marker", "EB_DRILL_PASSWORD": "password-value-marker"}
ARTIFACTS = (
    "telegram-alarm.png", "telegram-ok.png", "oncall-reply.txt", "dashboard-red.png",
    "dashboard-use.png", "xray-trace.png", "xray-trace-id.txt", "app-log-excerpt.json",
    "ssllabs-app.png", "ssllabs-api.png", "ssllabs-dev.png", "ssllabs-obs.png",
)


class RunDrillsTests(unittest.TestCase):
    def setUp(self):
        self.results = Path(self.enterContext(tempfile.TemporaryDirectory())) / "results"
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))

    def test_dry_run_prints_checklist_and_both_plans_without_network(self):
        aws = Mock(side_effect=AssertionError("AWS called during dry run"))
        with (
            patch("drill.subprocess.run", side_effect=AssertionError("AWS CLI called during dry run")),
            patch("drill.app_check.from_env", side_effect=AssertionError("HTTP client created during dry run")),
        ):
            code = run_drills.main([], aws=aws, environ={}, results=self.results)

        self.assertEqual(code, 0)
        aws.assert_not_called()
        self.assertFalse(self.results.exists())
        output = self.stdout.getvalue()
        self.assertLess(output.index("DRY RUN: task-kill"), output.index("DRY RUN: upstream-503"))
        for required in (
            "Terraform off-peak", "false ALARM followed by OK", "1–3 minutes of full outage",
            "app_min_capacity=1", "announce the planned outage window to the team",
            "degraded collection for all users", "`app` and `worker`", "Never retry failed sign-ins",
            "--force-new-deployment", "--task-definition <original ARN from the result JSON>",
            "aws ecs describe-services --cluster earsburning-pilot --services earsburning-app",
            "single deployment", "RESTORE NOT CONFIRMED", "restored=false",
            "aws ecs deregister-task-definition --task-definition <fault_task_definition from the result>",
            "Locked drill account (429)", "Wait for the lock to expire, check the password, then rerun once",
            "telegram_alarm_received", "two-minute objective", "20 seconds", "oncall_reply_received",
            "--filter-expression 'service(\"earsburning-app\")' --region eu-central-1",
            'fields @timestamp, eb_event, source, reason | filter eb_event = "source_failed"',
            "/earsburning/app", "Exclude `@message`", *ARTIFACTS,
        ):
            with self.subTest(required=required):
                self.assertIn(required.casefold(), output.casefold())
        for host in ("app", "api", "dev", "obs"):
            self.assertIn(f"https://www.ssllabs.com/ssltest/analyze.html?d={host}.earsburning.app&hideResults=on",
                          output)

    def test_execute_stops_on_task_kill_failure_and_saves_checklist(self):
        aws = Mock(side_effect=[IDENTITY, ALARM])
        drill_main = Mock(return_value=7)
        code = run_drills.main(EXECUTE, aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 7)
        self.assertEqual(aws.call_args_list, [call(IDENTITY_CALL), call(ALARM_CALL)])
        run_dir, = list(self.results.iterdir())
        drill_main.assert_called_once_with(["task-kill", *EXECUTE], out=run_dir)
        self.assertTrue((run_dir / "CHECKLIST.md").is_file())

    def test_execute_runs_both_drills_with_one_directory_and_an_empty_checklist(self):
        aws = Mock(side_effect=[IDENTITY, ALARM])
        drill_main = Mock(return_value=0)
        code = run_drills.main([*EXECUTE, "--hold", "45"], aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 0)
        run_dir, = list(self.results.iterdir())
        self.assertRegex(run_dir.name, r"^\d{8}T\d{6}\.\d{6}Z$")
        self.assertEqual(drill_main.call_args_list, [
            call(["task-kill", *EXECUTE], out=run_dir),
            call(["upstream-503", *EXECUTE, "--hold", "45"], out=run_dir),
        ])
        checklist = (run_dir / "CHECKLIST.md").read_text(encoding="utf-8")
        self.assertEqual(checklist, run_drills.CHECKLIST)
        for artifact in ARTIFACTS:
            with self.subTest(artifact=artifact):
                lines = [line for line in checklist.splitlines() if f"`{artifact}`" in line]
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith("- [ ] "))
        self.assertEqual(self.stdout.getvalue().splitlines()[0], IDENTITY["Account"])
        self.assert_private_values_hidden(checklist)

    def test_upstream_failure_returns_its_code_and_saves_checklist(self):
        aws = Mock(side_effect=[IDENTITY, ALARM])
        drill_main = Mock(side_effect=[0, 8])
        code = run_drills.main(EXECUTE, aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 8)
        run_dir, = list(self.results.iterdir())
        self.assertEqual(drill_main.call_args_list, [
            call(["task-kill", *EXECUTE], out=run_dir),
            call(["upstream-503", *EXECUTE, "--hold", "300"], out=run_dir),
        ])
        self.assertTrue((run_dir / "CHECKLIST.md").is_file())

    def test_missing_probe_refuses_before_creating_results(self):
        aws = Mock(side_effect=[IDENTITY, {"MetricAlarms": []}])
        drill_main = Mock()
        code = run_drills.main(EXECUTE, aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 2)
        self.assertIn("apply Terraform first", self.stderr.getvalue())
        self.assertEqual(aws.call_args_list, [call(IDENTITY_CALL), call(ALARM_CALL)])
        drill_main.assert_not_called()
        self.assertFalse(self.results.exists())
        self.assert_private_values_hidden()

    def test_missing_or_empty_drill_variable_refuses_before_alarm_lookup(self):
        for missing in ENVIRON:
            with self.subTest(missing=missing), redirect_stderr(io.StringIO()) as stderr:
                environ = ENVIRON.copy()
                if missing == "EB_DRILL_EMAIL":
                    del environ[missing]
                else:
                    environ[missing] = ""
                aws = Mock(return_value=IDENTITY)
                drill_main = Mock()
                code = run_drills.main(EXECUTE, aws, environ, drill_main, self.results)

                self.assertEqual(code, 2)
                self.assertEqual(stderr.getvalue(), f"Refusing: set {missing}.\n")
                aws.assert_called_once_with(IDENTITY_CALL)
                drill_main.assert_not_called()
                self.assertFalse(self.results.exists())
        self.assert_private_values_hidden()

    def test_execute_requires_explicit_production_confirmation(self):
        aws = Mock()
        drill_main = Mock()
        code = run_drills.main(["--execute"], aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 2)
        aws.assert_not_called()
        drill_main.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_aws_preflight_failure_does_not_print_raw_diagnostic(self):
        aws = Mock(side_effect=run_drills.drill.DrillError("unused-arn"))
        drill_main = Mock()
        code = run_drills.main(EXECUTE, aws, ENVIRON, drill_main, self.results)

        self.assertEqual(code, 2)
        self.assertIn("AWS preflight failed", self.stderr.getvalue())
        self.assert_private_values_hidden()
        drill_main.assert_not_called()
        self.assertFalse(self.results.exists())

    def assert_private_values_hidden(self, extra=""):
        output = self.stdout.getvalue() + self.stderr.getvalue() + extra
        for hidden in (*ENVIRON.values(), IDENTITY["UserId"], IDENTITY["Arn"]):
            self.assertNotIn(hidden, output)


if __name__ == "__main__":
    unittest.main()
