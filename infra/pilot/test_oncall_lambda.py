"""On-call responder (#208). Run: python -B -m unittest infra/pilot/test_oncall_lambda.py"""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("oncall_handler", HERE / "oncall_lambda" / "handler.py")
oc = importlib.util.module_from_spec(_spec)
sys.modules["oncall_handler"] = oc
_spec.loader.exec_module(oc)

ALARM = {"AlarmName": "earsburning-prod-5xx", "NewStateValue": "ALARM"}
ENV = {"ECS_CLUSTER": "c", "ECS_SERVICE": "earsburning-app", "LOG_GROUP": "/earsburning/app"}


class FakeLogs:
    def start_query(self, **kw):
        return {"queryId": kw["queryString"][:12]}

    def get_query_results(self, queryId):
        row = [{"field": "path", "value": "/api/feed"}, {"field": "n", "value": "7"}, {"field": "@ptr", "value": "x"}]
        return {"status": "Complete", "results": [row]}


class FakeXray:
    def get_trace_summaries(self, **kw):
        return {"TraceSummaries": [{"Id": "1-abc", "Duration": 2.5, "Http": {"HttpStatus": 500, "HttpURL": "https://x/api?a=b"}}]}


class FakeCw:
    def describe_alarms(self, **kw):
        return {"MetricAlarms": [{"Namespace": "AWS/ApplicationELB", "MetricName": "TargetResponseTime", "Period": 60,
                                  "Statistic": "Average", "Threshold": 1, "Dimensions": []}]}

    def get_metric_data(self, **kw):
        return {"MetricDataResults": [{"Label": "m", "Values": [1.234567, 2.0]}]}


class FakeEcs:
    def describe_services(self, **kw):
        return {"services": [{"deployments": [{"status": "PRIMARY", "rolloutState": "COMPLETED", "taskDefinition": "arn:aws:ecs:r:1:task-definition/earsburning-app:9",
                                               "runningCount": 2, "desiredCount": 2, "createdAt": "t"}]}]}

    def describe_task_definition(self, **kw):
        return {"taskDefinition": {"containerDefinitions": [{"name": "app", "image": "123.dkr.ecr/x/app:abcdef1234"}]}}


class FakeSecrets:
    def get_secret_value(self, SecretId):
        return {"SecretString": json.dumps({"model_id": "m", "key": "K"})}


def clients():
    return {"logs": FakeLogs(), "xray": FakeXray(), "cloudwatch": FakeCw(), "ecs": FakeEcs(), "secretsmanager": FakeSecrets()}


COMMITS = lambda timeout: [{"sha": "abc1234", "date": "d", "msg": "Fix feed paging"}]  # noqa: E731


class RedactTests(unittest.TestCase):
    def test_secrets_removed(self):
        raw = ("user a.b+c@example.com Authorization: Bearer abcdef123456 cookie=sessionvalue "
               "GET /api/x?token=abc&u=1 hash " + "a" * 40 + " blob " + "Qm9" * 20 + " ghp_" + "x" * 20)
        out = oc.redact(raw)
        for leak in ("example.com", "abcdef123456", "sessionvalue", "token=abc", "a" * 40, "Qm9" * 20, "ghp_"):
            self.assertNotIn(leak, out)
        self.assertIn("/api/x", out)

    def test_nested(self):
        self.assertEqual(oc.redact_all({"k": ["me@x.io", 3]}), {"k": ["[email]", 3]})


class DiagnoseTests(unittest.TestCase):
    def run_diag(self, env=ENV, cl=None, clock=None, **kw):
        return oc.diagnose(ALARM, cl or clients(), env, now=1_000_000, clock=clock, commits=COMMITS,
                           sleep=lambda s: None, **kw)

    def test_fallback_without_model(self):
        text = self.run_diag()["summary"]
        for part in ("Alarm: earsburning-prod-5xx", "path=/api/feed", "1-abc", "release abcdef1234", "Fix feed paging",
                     "PRIMARY/COMPLETED 2/2"):
            self.assertIn(part, text)
        self.assertLessEqual(len(text), oc.LIMIT)
        self.assertNotIn("?a=b", text)

    def test_model_packet_is_used_and_redacted_and_trimmed(self):
        seen = {}

        def model(cfg, evidence, timeout):
            seen.update(cfg=cfg, evidence=evidence, timeout=timeout)
            return "Suspected root cause: bad deploy mail me@x.io\n" + "x " * 2000

        out = self.run_diag(dict(ENV, ONCALL_MODEL_SECRET_ARN="arn"), model=model)["summary"]
        self.assertIn("Suspected root cause", out)
        self.assertNotIn("me@x.io", out)
        self.assertLessEqual(len(out), oc.LIMIT)
        self.assertEqual(seen["cfg"]["model_id"], "m")
        self.assertLess(seen["timeout"], oc.BUDGET)

    def test_model_failure_falls_back(self):
        def model(cfg, evidence, timeout):
            raise OSError("down")
        out = self.run_diag(dict(ENV, ONCALL_MODEL_SECRET_ARN="arn"), model=model)["summary"]
        self.assertIn("Alarm: earsburning-prod-5xx", out)

    def test_failing_sources_are_reported_not_fatal(self):
        cl = clients()
        cl["xray"] = None  # AttributeError on use
        out = self.run_diag(cl=cl)["summary"]
        self.assertIn("Unavailable: traces", out)
        self.assertIn("Fix feed paging", out)

    def test_budget_stops_log_polling(self):
        class Slow(FakeLogs):
            def get_query_results(self, queryId):
                return {"status": "Running"}
        t = [0.0]
        clock = oc.Clock(oc.BUDGET, now=lambda: t[0])

        def sleep(s):
            t[0] += 4.0
        cl = clients()
        cl["logs"] = Slow()
        out = oc.diagnose(ALARM, cl, ENV, now=1_000_000, clock=clock, commits=COMMITS, sleep=sleep)["summary"]
        self.assertIn("Alarm:", out)
        self.assertLess(t[0], oc.BUDGET)

    def test_handler_accepts_alarm_wrapper(self):
        out = oc.handler({"alarm": ALARM}, None, clients=clients(), environ=ENV, commits=COMMITS, sleep=lambda s: None)
        self.assertIn("summary", out)


class TerraformTests(unittest.TestCase):
    WRITE = re.compile(r"(?i):(put|create(?!logstream)|delete|update|modify|run|start(?!query)|stop|register|deregister|tag|"
                       r"untag|attach|detach|set|invoke|\*)")

    def test_policy_is_read_only(self):
        tf = (HERE / "oncall.tf").read_text()
        block = tf.split('resource "aws_iam_role_policy" "oncall_lambda"')[1].split('resource "aws_lambda_function"')[0]
        actions = re.findall(r'"([a-z0-9-]+:[A-Za-z*]+)"', block)
        self.assertTrue(actions)
        allowed_writes = {"logs:CreateLogStream", "logs:PutLogEvents"}  # the responder's own log stream
        for a in actions:
            if a in allowed_writes:
                continue
            self.assertIsNone(self.WRITE.match(a[a.index(":"):]), a)
        for needed in ("logs:StartQuery", "xray:GetTraceSummaries", "cloudwatch:GetMetricData", "ecs:DescribeServices",
                       "secretsmanager:GetSecretValue"):
            self.assertIn(needed, actions)
        self.assertEqual(block.count("logs:PutLogEvents"), 1)

    def test_alert_lambda_may_only_invoke_responder(self):
        tf = (HERE / "oncall.tf").read_text()
        block = tf.split('"alert_invokes_oncall"')[1].split("output")[0]
        self.assertIn("aws_lambda_function.oncall.arn", block)
        self.assertEqual(re.findall(r'"([a-z0-9-]+:[A-Za-z*]+)"', block), ["lambda:InvokeFunction"])


if __name__ == "__main__":
    unittest.main()
