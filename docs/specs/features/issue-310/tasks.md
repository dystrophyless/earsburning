# Tasks for #310

Live evidence is operator work after merge and apply, not Dev work: the two full-outage drill runs (criteria 1, 6, 7), one release without a false ALARM (criterion 4), and the Telegram ALARM and OK screenshots (criteria 3, 12, 13). The cards below deliver the code, the offline tests and the procedure that make that evidence possible and recordable.

### probe-lambda
- Goal: Create the us-east-1 probe Lambda code described in plan.md.
  - `infra/pilot/probe_lambda/handler.py`, standard library plus boto3 only.
  - `classify(url, opener, timeout=5) -> tuple[bool, str]`:
    - `(True, "ok")` for any 2xx status.
    - `(False, "http_<code>")` for any other status, including 3xx. Build the default opener so it does not follow redirects.
    - `(False, "timeout")` for socket or URL timeouts.
    - `(False, "error")` for DNS, TLS or connection errors.
    - Never raises. Reads at most a small part of the body and never logs it. Sends a generic `User-Agent: earsburning-probe` and no credentials.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict`:
    - Reads `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME` and `METRIC_HOST` from the environment.
    - Probes at every wall-clock 10-second boundary from invocation start until start + 58 s.
    - After each probe calls `PutMetricData` once: metric `METRIC_NAME`, dimension `Host=METRIC_HOST`, value 1 or 0, `StorageResolution=1`, `Timestamp` = probe start.
    - A failing `PutMetricData` is logged and the loop continues.
    - Logs only failures (reason, no body).
    - Returns `{"probes": n, "failures": k}`.
  - No Secrets Manager or other AWS access beyond CloudWatch.
- Files: infra/pilot/probe_lambda/handler.py, infra/pilot/test_probe_lambda.py
- Depends: none
- Criteria: 2, 8, 10, 16
- Tests:
  - 200 and 204 are success; 301, 404 and 503 are failures with their codes; timeout → "timeout"; connection refused and TLS error → "error"; the opener gets timeout=5.
  - With a fake clock, one invocation makes six probes on 10-second boundaries, writes six datapoints with `StorageResolution=1` and the probe-start timestamps, and stops before 60 s.
  - A single failure among successes writes exactly one 0 datapoint and never three consecutive zeros.
  - A `PutMetricData` exception does not stop the remaining probes.

### probe-terraform
- Goal: Wire the probe and switch the alarm as in plan.md and ADR 0014.
  - **New `infra/pilot/probe.tf`.** Every resource uses `count = local.alarm_count`, and regional resources use `provider = aws.us_east_1`.
    - An `archive_file` of `${path.module}/probe_lambda/handler.py`.
    - Log group `/aws/lambda/earsburning-prod-app-probe` with 14-day retention.
    - IAM role and policy: `cloudwatch:PutMetricData` on `*` with condition `StringEquals cloudwatch:namespace = "earsburning/Probe"`, plus `logs:CreateLogStream` and `logs:PutLogEvents` on that log group only. No secret access.
    - `aws_lambda_function` `earsburning-prod-app-probe`: python3.12, arm64, 128 MB, timeout 65. Environment: `PROBE_URL = "https://${local.hosts.app}/healthz"`, `METRIC_NAMESPACE = "earsburning/Probe"`, `METRIC_NAME = "AppHealthz"`, `METRIC_HOST = local.hosts.app`.
    - An EventBridge rule `rate(1 minute)` with a target and a Lambda permission.
  - **Changes in `infra/pilot/observability.tf`.**
    - Delete `aws_route53_health_check.app`.
    - Keep the resource address and the name of `aws_cloudwatch_metric_alarm.unreachable`. Set namespace `earsburning/Probe`, metric `AppHealthz`, dimensions `{ Host = local.hosts.app }`, statistic `Maximum`, `period = 10`, `evaluation_periods = 3`, `datapoints_to_alarm = 3`, `threshold = 1`, `LessThanThreshold`, `treat_missing_data = "breaching"`, unchanged actions on `aws_sns_topic.alerts_us_east_1[0].arn`.
    - Set `alarm_description` to exactly: "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: 3 consecutive probes failed, the app host is unreachable. OK: probes succeed. Runbook: Production SLOs and alerts."
    - Add `depends_on` the probe Lambda permission and the event target, keeping the existing subscription dependency.
    - Repoint the dashboard Route 53 widget to the new metric.
    - Leave every other alarm and `alert_lambda` untouched.
  - **New tftest file `infra/pilot/tests/outage_probe.tftest.hcl`.** Its first lines are `mock_provider "aws" {}`, then immediately `mock_provider "aws" { alias = "us_east_1" }`, then `mock_provider "archive" {}`. Reuse the variables and overrides that `fit_check.tftest.hcl` needs.
  - **Exception granted by the orchestrator:** retire (delete) `infra/chaos/test_outage_probe_tf.py`, because the approved spec removes the Route 53 health check it asserts. Move its still-valid tests verbatim into the new `infra/chaos/test_fast_probe_tf.py`: `test_cross_region_relay`, `test_existing_alarm_paths`, `test_terraform_tests_mock_the_aliased_provider`, and `test_probe_resources_follow_app_gating` without the health-check entry. Add the new checks there.
- Files: infra/pilot/probe.tf, infra/pilot/observability.tf, infra/pilot/tests/outage_probe.tftest.hcl, infra/chaos/test_outage_probe_tf.py (delete), infra/chaos/test_fast_probe_tf.py
- Depends: probe-lambda
- Criteria: 2, 3, 4, 5, 9, 11, 12, 13, 14, 15
- Tests:
  - tftest plan asserts on the alarm: period 10, 3 of 3, `Maximum`, threshold 1, `LessThanThreshold`, `breaching`, both action lists equal the us-east-1 topic, alarm name unchanged.
  - tftest asserts the probe Lambda and rule exist in us-east-1 and the probe policy grants no `secretsmanager` action.
  - `test_fast_probe_tf.py`:
    - No `aws_route53_health_check` remains.
    - The alarm description contains no "failed N times" fact and does contain both the ALARM and OK explanations.
    - Feeding the alarm description into `alert_lambda.handler.format_alarm` with `NewStateValue` OK and ALARM gives the existing format. The ALARM text includes "unreachable" and the on-call summary. The OK text does not say a failure is happening now.
    - The moved tests pass unchanged.

### drill-full-outage
- Goal: Add a `full-outage` mode to `infra/chaos/drill.py` as in plan.md. Leave `task-kill`, `upstream-503`, `PROBE_ALARM` and `PROBE_REGION` and their outputs unchanged.
  - CLI: `drill.py full-outage [--hold N] [--execute --confirm earsburning-prod]`.
    - Dry-run is the default and prints the plan.
    - Exit 2 on a missing or wrong confirmation.
    - `--hold` defaults to 180 for this mode, and values below 180 are refused.
  - Execution steps:
    1. `require_healthy`.
    2. Record the service desired count and the app scalable target (`application-autoscaling describe-scalable-targets`, service namespace ecs) with its suspended state.
    3. Suspend dynamic scale-in and scale-out.
    4. `update-service --desired-count 0`.
    5. `stop-task` every RUNNING task. Injection = the first stop.
    6. Hold until injection + hold, polling the probe alarm history. Never shorten the hold.
    7. In `finally`: restore the desired count and the original suspended state, then wait for healthy.
  - Result JSON (written like the other modes):
    - Fields: `drill="full-outage"`, `start`, `injected`, `tasks_stopped`, `hold_seconds`, `alarm=PROBE_ALARM`, `alert_alarm`, `alert_ok`, `seconds_to_alarm`, `objective_met` (alarm ≤ 120 s), `restored`, `recovered`, `telegram_alarm_received=None`, `objective_note`.
    - Markdown row printed like `task-kill`.
  - If the restore fails: exit 1 and print the exact manual restore commands.
- Files: infra/chaos/drill.py, infra/chaos/test_drill_full_outage.py
- Depends: none
- Criteria: 1, 6, 7
- Tests (fake AWS and clock):
  - All RUNNING tasks are stopped after the desired count is set to 0.
  - The hold lasts ≥ 180 s and `--hold 120` is refused.
  - The restore of the desired count and scaling runs both on success and when the hold raises.
  - The result carries `seconds_to_alarm`, `objective_met` and `telegram_alarm_received=None`.
  - Dry-run makes no AWS calls.
  - Execution without `--confirm` returns 2.

### ci-wiring
- Goal: Make the required checks run the new offline tests.
  - In `.github/workflows/agent-checks.yml`, add `infra/pilot/test_probe_lambda.py` to the pilot unittest step.
  - Replace any reference to the retired `infra/chaos/test_outage_probe_tf.py`.
  - Add `infra/chaos/test_fast_probe_tf.py` and `infra/chaos/test_drill_full_outage.py` to the chaos unittest step.
  - Change nothing else. The existing `terraform test` step in `security.yml` already picks up the new tftest file.
- Files: .github/workflows/agent-checks.yml
- Depends: probe-lambda, probe-terraform, drill-full-outage
- Criteria: 15, 16
- Tests: No new test. All listed unittest commands pass locally with `python3.12 -B -m unittest …`, and `terraform -chdir=infra/pilot test` passes.

### docs
- Goal: Document the new detector and the proof.
  - `docs/infra/chaos-drills.md`:
    - Replace the Route 53 probe description with the 10-second Lambda probe, the alarm settings and the neutral ALARM and OK meaning.
    - Add the `full-outage` procedure: announced window, `--execute --confirm`, hold ≥ 180 s, restore.
    - Add two pending result rows and how to record the stop time, the Telegram ALARM receipt time and the difference in Issue #310 (each ≤ 120 s).
  - `docs/infra/RUNBOOKS.md` (Production SLOs and alerts): what the alert means, that missing probe data also alarms, the off-peak first-apply note (one possible false ALARM and OK), and how to check one release for no ALARM.
  - `docs/infra/finops.md`: the itemized monthly estimate from plan.md (alarm $0.30, metric $0.30, metric writes $2.63, Lambda compute up to $4.38, requests, EventBridge and logs under $0.06, about $7.70 worst case, at most $10), and the removed health check.
  - `docs/HANDOFF.md`: update the "Outage alert and drills" row for #310 and the next operator steps.
  - Use role names only; no member account names.
- Files: docs/infra/chaos-drills.md, docs/infra/RUNBOOKS.md, docs/infra/finops.md, docs/HANDOFF.md
- Depends: none
- Criteria: 3, 4, 17, 18
- Tests: No code tests. The review checks that every number and name matches plan.md and ADR 0014.
