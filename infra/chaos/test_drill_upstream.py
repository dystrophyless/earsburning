import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from test_drill import Clock, FakeAws, run_main

import drill

ORIGINAL = "arn:td/earsburning-app:5"
TEMP = "arn:td/earsburning-app:6"
EXECUTE = ["upstream-503", "--execute", "--confirm", "earsburning-prod", "--hold", "30"]


class FakeUpstreamAws(FakeAws):
    def __init__(self, clock, containers=None, reports=None, log_events=None, log_reasons=None):
        super().__init__()
        self.initial_time = clock()
        self.revision = ORIGINAL
        self.phase = "initial"
        self.containers = ([{"name": "app"}, {"name": "worker"}, {"name": "proxy", "environment": [
            {"name": "PROXY_MODE", "value": "enabled"}
        ]}] if containers is None else containers)
        self.reports = reports or {}
        self.log_events = ([("stackexchange", 2), ("lemmy", 3)] if log_events is None else log_events)
        self.log_reasons = log_reasons or {}

    def __call__(self, args):
        key = tuple(args[:2])
        if key == ("ecs", "describe-services"):
            service = super().__call__(args)["services"][0]
            report = self.reports.get(self.phase, self.revision)
            revision = report() if callable(report) else report
            service.update(taskDefinition=revision, deployments=[{"taskDefinition": revision}])
            return {"services": [service]}
        if key == ("ecs", "describe-task-definition"):
            self.calls.append(args)
            return {"taskDefinition": {"family": "earsburning-app", "taskDefinitionArn": ORIGINAL,
                                       "containerDefinitions": deepcopy(self.containers)}}
        if key == ("ecs", "update-service"):
            self.revision = args[-1]
            self.phase = "fault" if self.revision == TEMP else "revert"
        if key == ("logs", "filter-log-events"):
            self.calls.append(args)
            self.last_log_start_ms = int(args[args.index("--start-time") + 1])
            return {"events": [{"message": json.dumps({
                "eb_event": "source_failed", "source": source, "reason": self.log_reasons.get(source, "HTTPError"),
                "at": (self.initial_time + timedelta(seconds=offset)).isoformat(), "ignored": "discard me",
            })} for source, offset in self.log_events]}
        return super().__call__(args)


class FakeApp:
    def __init__(self, login=200, refresh=200, feed=(200, {"state": "ready"})):
        self.login_status = login
        self.refresh_status = refresh
        self.feed_response = feed
        self.calls = []

    def login(self):
        self.calls.append("login")
        if isinstance(self.login_status, Exception):
            raise self.login_status
        return self.login_status

    def refresh(self, phrase):
        self.calls.append(("refresh", phrase))
        return self.refresh_status, {}

    def feed(self):
        self.calls.append("feed")
        return self.feed_response


class UpstreamTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.initial_time = self.clock()
        self.app = FakeApp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def make(self, **kwargs):
        self.aws = FakeUpstreamAws(self.clock, **kwargs)
        return drill.Drill(aws=self.aws, clock=self.clock, sleep=self.clock.sleep,
                           timeout=20, interval=10, app=self.app)

    def execute(self, **kwargs):
        code, stdout, stderr = run_main(EXECUTE, self.make(**kwargs), self.folder)
        result = json.loads(next(self.folder.glob("*.json")).read_text(encoding="utf-8"))
        return code, stdout, stderr, result, {check["name"]: check for check in result["checks"]}

    def assert_reverted(self, result):
        self.assertTrue(result["reverted"])
        self.assertEqual([args[-1] for args in self.aws.calls if args[:2] == ["ecs", "update-service"]],
                         [TEMP, ORIGINAL])

    def assert_manual_revert_after_rollback(self, stderr, result, checks):
        self.assertIsNone(result["recovered"])
        self.assertTrue(checks["original_revision_restored"]["passed"])
        self.assertNotIn("ecs deregister-task-definition", self.aws.names())
        self.assertIn("run manually: aws ecs update-service --cluster earsburning-pilot "
                      f"--service earsburning-app --task-definition {ORIGINAL}", stderr)

    def test_happy_path(self):
        code, stdout, _, result, checks = self.execute()
        self.assertEqual(code, 0)
        self.assertEqual(list(checks), ["fault_revision_serving", "login", "refresh_200", "feed_state_valid",
                                        "log_source_failed", "original_revision_restored"])
        self.assertTrue(all(check["passed"] for check in checks.values()))
        self.assertTrue(result["passed"])
        self.assert_reverted(result)
        self.assertTrue(result["restored"])
        self.assertIn("ecs deregister-task-definition", self.aws.names())
        self.assertEqual(result["guarded_sources"], ["stackexchange", "lemmy"])
        self.assertEqual(result["unguarded_sources"], ["hn"])
        self.assertIn("partial-upstream", result["scope_note"])
        self.assertEqual(result["drill_account"], "configured")
        self.assertEqual(result["refresh_at"], self.initial_time.isoformat())
        self.assertEqual(result["hold_end"], (self.initial_time + timedelta(seconds=30)).isoformat())
        self.assertEqual(self.aws.last_log_start_ms, int(self.initial_time.timestamp() * 1000))
        self.assertEqual(set(result["source_failed_events"][0]), {"eb_event", "source", "reason", "at"})
        self.assertEqual(self.app.calls, ["login", ("refresh", f"chaos drill {result['start']}"), "feed"])
        self.assertIn("| passed |", stdout)

    def test_faults_app_and_worker_but_preserves_proxy(self):
        _, _, _, result, _ = self.execute()
        self.assertEqual(result["fault_containers"], ["app", "worker"])
        registration = next(args for args in self.aws.calls if args[:2] == ["ecs", "register-task-definition"])
        self.assertEqual(json.loads(registration[-1])["containerDefinitions"], [
            {"name": "app", "environment": [{"name": "EB_FAULT_UPSTREAM", "value": "503"}]},
            {"name": "worker", "environment": [{"name": "EB_FAULT_UPSTREAM", "value": "503"}]},
            {"name": "proxy", "environment": [{"name": "PROXY_MODE", "value": "enabled"}]},
        ])

    def test_app_only_definition(self):
        _, _, _, result, _ = self.execute(containers=[{"name": "app"}])
        self.assertEqual(result["fault_containers"], ["app"])

    def test_refuses_missing_app_or_already_faulted_original_before_writing(self):
        for containers, message in (
            ([{"name": "worker"}], "no app container in task definition"),
            ([{"name": "app"}, {"name": "worker", "environment": [{"name": "EB_FAULT_UPSTREAM", "value": "503"}]}],
             "original task definition already sets EB_FAULT_UPSTREAM; refusing"),
            ([{"name": "app"}, {"name": "proxy", "secrets": [{"name": "EB_FAULT_UPSTREAM"}]}],
             "original task definition already sets EB_FAULT_UPSTREAM; refusing"),
        ):
            with self.subTest(containers=containers), redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(drill.DrillError, message):
                    self.make(containers=containers).upstream_503()
                self.assertNotIn("ecs register-task-definition", self.aws.names())
                self.assertNotIn("ecs update-service", self.aws.names())

    def test_serving_checks_health_and_deployment_arn_using_one_service_read(self):
        runner = self.make()
        good = {"taskDefinition": TEMP}
        scenarios = [
            ([good], True, True),
            ([{}], True, True),
            ([{"taskDefinition": ORIGINAL}], True, False),
            ([good, good], True, False),
            ([good], False, False),
        ]
        for deployments, healthy, expected in scenarios:
            with self.subTest(deployments=deployments, healthy=healthy):
                service = {"taskDefinition": TEMP, "status": "ACTIVE", "runningCount": 1 if healthy else 0,
                           "desiredCount": 1, "deployments": deployments}
                with (patch.object(runner, "service", return_value=service) as describe,
                      patch.object(runner, "target_healthy", return_value=True)):
                    self.assertEqual(runner.serving(TEMP), (expected, TEMP))
                    describe.assert_called_once_with()

    def test_rollback_before_checks_still_reverts(self):
        code, _, stderr, result, checks = self.execute(reports={"fault": ORIGINAL})
        self.assertEqual(code, 1)
        self.assertEqual(checks["fault_revision_serving"]["detail"], f"before checks: running {ORIGINAL}")
        self.assertIn("Failed checks: fault_revision_serving", stderr)
        for name in ("login", "refresh_200", "feed_state_valid", "log_source_failed"):
            self.assertEqual(checks[name]["detail"], "not run")
        self.assertEqual(self.app.calls, [])
        self.assertIsNone(result["hold_end"])
        self.assert_reverted(result)
        self.assert_manual_revert_after_rollback(stderr, result, checks)

    def test_rollback_during_hold_still_records_log_check(self):
        def revision():
            return TEMP if self.clock() < self.initial_time + timedelta(seconds=20) else ORIGINAL

        code, _, stderr, result, checks = self.execute(reports={"fault": revision})
        self.assertEqual(code, 1)
        self.assertEqual(checks["fault_revision_serving"]["detail"], f"after hold: running {ORIGINAL} (rolled back)")
        self.assertTrue(checks["log_source_failed"]["passed"])
        self.assertFalse(result["passed"])
        self.assert_reverted(result)
        self.assert_manual_revert_after_rollback(stderr, result, checks)

    def test_unconfirmed_restore_retains_temporary_revision(self):
        code, _, stderr, result, checks = self.execute(reports={"revert": TEMP})
        self.assertEqual(code, 1)
        self.assert_reverted(result)
        self.assertFalse(result["restored"])
        self.assertIsNone(result["recovered"])
        self.assertEqual(checks["original_revision_restored"]["detail"], f"running {TEMP}")
        self.assertNotIn("ecs deregister-task-definition", self.aws.names())
        self.assertIn(f"RESTORE NOT CONFIRMED, run manually: aws ecs update-service --cluster earsburning-pilot "
                      f"--service earsburning-app --task-definition {ORIGINAL}", stderr)
        self.assertEqual(drill.markdown_row(result).split("|")[5].strip(), "-")

    def test_app_unavailable_records_single_skipped_app_check(self):
        self.app = None
        code, _, _, result, checks = self.execute()
        self.assertEqual(code, 1)
        self.assertEqual(list(checks), ["fault_revision_serving", "app_checks", "original_revision_restored"])
        self.assertEqual(checks["app_checks"], {"name": "app_checks", "passed": False, "detail": "not run"})
        self.assertTrue(checks["fault_revision_serving"]["passed"])
        self.assertTrue(checks["original_revision_restored"]["passed"])
        self.assert_reverted(result)

    def test_logs_ignore_out_of_window_events(self):
        for events in ([("lemmy", 3)], [("lemmy", 3), ("stackexchange", -1), ("stackexchange", 151)]):
            with self.subTest(events=events):
                code, _, _, result, checks = self.execute(log_events=events)
                self.assertEqual(code, 1)
                self.assertEqual(checks["log_source_failed"]["detail"], "missing: stackexchange")
                self.assertEqual([event["source"] for event in result["source_failed_events"]], ["lemmy"])
                self.assertEqual(self.clock(), self.initial_time + timedelta(seconds=150))
                self.assert_reverted(result)
                self.clock.t = self.initial_time

    def test_log_polling_keeps_evidence_from_earlier_query(self):
        first, second = [
            {"eb_event": "source_failed", "source": source, "reason": "HTTPError", "at": when.isoformat()}
            for source, when in (("lemmy", self.initial_time),
                                 ("stackexchange", self.initial_time + timedelta(seconds=35)))
        ]
        with patch.object(drill.app_check, "source_failed_events", side_effect=[[first], [second]]) as logs:
            code, _, _, result, checks = self.execute()
        self.assertEqual(code, 0)
        self.assertTrue(checks["log_source_failed"]["passed"])
        self.assertEqual(result["source_failed_events"], [first, second])
        start_ms = int(self.initial_time.timestamp() * 1000)
        self.assertEqual([call.args for call in logs.call_args_list],
                         [(self.aws, start_ms, start_ms + 30000), (self.aws, start_ms, start_ms + 40000)])

    def test_log_coverage_includes_events_beyond_the_excerpt_limit(self):
        log_events = [("stackexchange", offset) for offset in range(20)] + [("lemmy", 21)]
        code, _, _, result, checks = self.execute(log_events=log_events)
        self.assertEqual(code, 0)
        self.assertTrue(checks["log_source_failed"]["passed"])
        self.assertEqual(len(result["source_failed_events"]), 20)
        self.assertEqual({event["source"] for event in result["source_failed_events"]},
                         {"stackexchange", "lemmy"})
        self.assertEqual(self.aws.names().count("logs filter-log-events"), 1)

    def test_feed_pending_or_http_error(self):
        for response, expected_calls in (((200, {"state": "pending"}), 4), ((500, None), 1)):
            with self.subTest(response=response):
                self.app = FakeApp(feed=response)
                code, _, _, result, checks = self.execute()
                self.assertEqual(code, 1)
                self.assertFalse(checks["feed_state_valid"]["passed"])
                self.assertIn(str(response[0]), checks["feed_state_valid"]["detail"])
                self.assertEqual(self.app.calls.count("feed"), expected_calls)
                self.assert_reverted(result)
                self.clock.t = self.initial_time

    def test_refresh_failure_skips_feed_and_logs(self):
        self.app = FakeApp(refresh=503)
        code, _, stderr, result, checks = self.execute()
        self.assertEqual(code, 1)
        self.assertIn("Failed checks: refresh_200", stderr)
        self.assertEqual(checks["refresh_200"]["detail"], 503)
        self.assertEqual(checks["feed_state_valid"]["detail"], "not run")
        self.assertEqual(checks["log_source_failed"]["detail"], "not run")
        self.assertNotIn("feed", self.app.calls)
        self.assert_reverted(result)

    def test_login_failure_occurs_once_and_preserves_hold(self):
        for status, detail in ((401, "401 wrong credentials, not retried"),
                               (429, "429 account locked, not retried"),
                               (drill.app_check.AppCheckError("no session cookie"), "no session cookie")):
            with self.subTest(detail=detail):
                self.app = FakeApp(login=status)
                code, _, _, result, checks = self.execute()
                self.assertEqual(code, 1)
                self.assertEqual(self.app.calls, ["login"])
                self.assertEqual(checks["login"]["detail"], detail)
                for name in ("refresh_200", "feed_state_valid", "log_source_failed"):
                    self.assertEqual(checks[name]["detail"], "not run")
                self.assertEqual(self.clock(), self.initial_time + timedelta(seconds=30))
                self.assert_reverted(result)
                self.clock.t = self.initial_time

    def test_missing_credentials_refuse_before_aws_or_drill_construction(self):
        stderr = io.StringIO()
        with patch.object(drill, "Drill") as constructor, redirect_stderr(stderr):
            code = drill.main(EXECUTE, environ={}, out=self.folder)
        self.assertEqual(code, 2)
        constructor.assert_not_called()
        self.assertIn("Refusing: set EB_DRILL_EMAIL, EB_DRILL_PASSWORD", stderr.getvalue())
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_auth_material_never_appears_in_output(self):
        email, password, cookie = "drill-test@example.invalid", "test-password-sentinel", "test-cookie-sentinel"
        bodies = [{"sentinel": email}, {"sentinel": password}, {"state": cookie}]
        calls = []

        class Response(io.BytesIO):
            status = 200
            headers = {"Set-Cookie": f"eb_session={cookie}; Path=/"}

        def opener(request, **kwargs):
            calls.append(request)
            return Response(json.dumps(bodies[len(calls) - 1]).encode())

        self.app = drill.app_check.AppClient("https://example.invalid", email, password, opener)
        code, stdout, stderr, result, checks = self.execute(log_reasons={
            "stackexchange": f"failed for {email}",
            "lemmy": f"eb_session={cookie}",
        })
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[1].get_header("Cookie"), f"eb_session={cookie}")
        self.assertEqual(checks["feed_state_valid"]["detail"], "200 invalid")
        self.assertEqual([event["reason"] for event in result["source_failed_events"]], ["redacted", "redacted"])
        result_file = next(self.folder.glob("*.json")).read_text(encoding="utf-8")
        for value in (email, password, cookie):
            for output in (stdout, stderr, result_file):
                self.assertNotIn(value, output)
        self.assert_reverted(result)

    def test_dry_run_does_not_open_aws_or_http(self):
        runner = self.make()
        with patch.object(drill.app_check, "from_env") as from_env:
            code, stdout, _ = run_main(["upstream-503"], runner, self.folder)
            from_env.assert_not_called()
        self.assertEqual(code, 0)
        self.assertEqual(self.aws.calls, [])
        self.assertEqual(self.app.calls, [])
        for detail in ("already sets", "`app` and `worker`", "before the app checks", "Sign in once",
                       "refresh", "valid state", "still serving", "source_failed", "120 seconds",
                       "original revision is serving", "partial-upstream"):
            self.assertIn(detail, stdout)
