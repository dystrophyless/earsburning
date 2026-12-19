UI: none

# Plan for #310: detect a full app outage within 120 s

## Approach

Replace the Route 53 health-check signal with a probe Lambda in us-east-1. The probe writes a high-resolution metric, and a 10-second alarm reads it. The alarm keeps its existing Terraform address and name, so a single `terraform apply` switches the signal source atomically.

1. **Probe Lambda in us-east-1** (`earsburning-prod-app-probe`, python3.12, arm64, 128 MB, timeout 65 s).
   - An EventBridge rule (`rate(1 minute)`) in us-east-1 invokes it.
   - Each invocation probes `https://app.earsburning.app/healthz` at every wall-clock 10-second boundary, from its start until 58 s later (about six probes).
   - Each probe uses a 5 s timeout and does not follow redirects.
   - Right after each probe it calls `PutMetricData` once: namespace `earsburning/Probe`, metric `AppHealthz`, dimension `Host=app.earsburning.app`, value `1` (success) or `0` (failure), `StorageResolution=1`, timestamp = probe start.
   - It logs failures only, with no response bodies. It sends no credentials and uses a generic User-Agent `earsburning-probe`.
2. **Alarm `earsburning-prod-unreachable`**, same resource `aws_cloudwatch_metric_alarm.unreachable`, same name, same us-east-1 topic.
   - Settings: namespace `earsburning/Probe`, metric `AppHealthz`, dimension above, statistic `Maximum`, `period = 10`, `evaluation_periods = 3`, `datapoints_to_alarm = 3`, `threshold = 1`, `LessThanThreshold`, `treat_missing_data = "breaching"`.
   - `alarm_actions` and `ok_actions` stay `[aws_sns_topic.alerts_us_east_1[0].arn]`.
   - `Maximum` means a 10-second bucket breaches only when no probe in it succeeded or no data arrived. If two invocations overlap, a success wins and no false alarm comes from the overlap. Three consecutive failed buckets correspond to three consecutive failed probes.
   - New neutral description: "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: 3 consecutive probes failed, the app host is unreachable. OK: probes succeed. Runbook: Production SLOs and alerts." It explains both states and never says a failure is happening now. The ALARM message still states the host is unreachable (criterion 12).
3. **Remove** `aws_route53_health_check.app` in the same apply. The alarm update drops its reference, and Terraform's stored dependency orders the update before the health check is destroyed. So production always has an outage alarm, and the new detector is live first (criterion 14, constraint on replacement order). The alarm `depends_on` the probe's event target and Lambda permission, so the probe exists before the alarm switches.
4. **Relay unchanged.** `infra/pilot/alert_lambda/handler.py` is not modified. The Telegram format and the AI on-call summary stay as they are (criteria 5, 13).
5. **Drill `full-outage`** in `infra/chaos/drill.py`, a new mode next to `task-kill` and `upstream-503`. It keeps dry-run as the default and requires `--execute --confirm earsburning-prod`.
   - Checks the service is healthy.
   - Records the service's desired count and the app scalable target's state.
   - Suspends dynamic scaling (`register-scalable-target --suspended-state` with scale-in and scale-out suspended).
   - Sets desired count to 0, then stops every RUNNING task. Injection time = the first `stop-task` call.
   - Holds for `--hold` seconds (default and minimum 180 for this mode). It polls the probe alarm history and refuses to shorten the hold.
   - In `finally`: restores the desired count, resumes scaling with the recorded suspended state, and waits for healthy.
   - Result JSON: `injected`, the probe ALARM and OK times, `seconds_to_alarm`, `objective_met` (alarm ≤ 120 s), `hold_seconds`, `restored`, and `telegram_alarm_received: null` for the operator.
   - `task-kill` and `upstream-503` keep their behaviour. `run_drills.py` is unchanged; its preflight still finds the alarm by the same name.
6. **Docs.** `docs/infra/chaos-drills.md` gets the new probe description, the `full-outage` procedure, two pending result rows and how to record the Telegram receipt. `docs/infra/RUNBOOKS.md` gets the alert's meaning and the first-apply note. `docs/infra/finops.md` gets the itemized cost. `docs/HANDOFF.md` updates the outage-alert row. ADR 0008's status becomes `Superseded by 0014` (status line only).

## Time budget (fault → Telegram)
- First failing probe: ≤ 10 s.
- Three failed buckets: about 30 s.
- High-resolution alarm evaluation and ingestion: about 10–20 s.
- SNS → relay → on-call wait: ≤ 20 s, then Telegram: a few seconds.
- Expected about 60–85 s, which leaves a 35–60 s margin under 120 s.
- The ALB answers 503 as soon as its last target is draining or gone, so a stopped task shows up on the first probe.

## Cost (criterion 17), us-east-1 list prices
| Item | Monthly |
| --- | --- |
| High-resolution alarm (10 s) | $0.30 |
| Custom metric | $0.30 |
| PutMetricData, about 263,000 calls at $0.01 per 1,000 | $2.63 |
| Lambda compute, arm64 128 MB about 60 s per minute ≈ 328,500 GB-s at $0.0000133334, worst case with no free tier | $4.38 |
| Lambda requests (43,800) and EventBridge scheduled rule | < $0.01 |
| Logs (failures only, 14-day retention) | < $0.05 |
| **Total, worst case** | **≈ $7.70** |
The removed Route 53 HTTPS fast-interval health check saves its own charge, so the net change is lower.

## Files to change and why
- `infra/pilot/probe_lambda/handler.py` (new): probe loop, classification and metric write.
- `infra/pilot/test_probe_lambda.py` (new): unit tests of classification and the loop with fake clock, opener and CloudWatch.
- `infra/pilot/probe.tf` (new): probe archive, us-east-1 log group (14 days), IAM role and policy, Lambda, EventBridge rule, target and permission. All resources use `count = local.alarm_count` and `provider = aws.us_east_1` where regional.
- `infra/pilot/observability.tf`: switch `aws_cloudwatch_metric_alarm.unreachable` to the new metric and description, add `depends_on` the probe, delete `aws_route53_health_check.app`, and repoint the dashboard widget (line 127) to the new metric.
- `infra/pilot/tests/outage_probe.tftest.hcl` (new): plan-time assertions on the alarm (criterion 15) and the probe wiring. Mock providers follow the ADR 0008 rule: `mock_provider "aws" {}` immediately followed by `mock_provider "aws" { alias = "us_east_1" }`, plus `mock_provider "archive" {}`.
- `infra/chaos/test_outage_probe_tf.py`: **retire** (see risk 1). Its still-valid checks (cross-region relay, gating, existing alarm paths, mocked alias in every tftest file) move to a new `infra/chaos/test_fast_probe_tf.py`, together with offline source checks of the new alarm and the health check's absence.
- `infra/chaos/drill.py`: add the `full-outage` mode, its plan text and its result.
- `infra/chaos/test_drill_full_outage.py` (new): tests of the full-outage mode with fake AWS.
- `.github/workflows/agent-checks.yml`: add `infra/pilot/test_probe_lambda.py`, `infra/chaos/test_fast_probe_tf.py` and `infra/chaos/test_drill_full_outage.py` to the unittest steps, and drop the retired file.
- Docs listed in step 6, plus `docs/adr/0014-…` (saved by the orchestrator).

## Shared interfaces
- `probe_lambda/handler.py`:
  - `classify(url, opener, timeout=5) -> tuple[bool, str]`. Returns `(True, "ok")` for 2xx. Returns `(False, "http_<code>")` for any other status, including 3xx because redirects are not followed. Returns `(False, "timeout")` for socket or URL timeouts, and `(False, "error")` for DNS, TLS or connection errors. It never raises.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict` returns `{"probes": n, "failures": k}`.
  - Environment variables: `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME`, `METRIC_HOST`.
  - If a `PutMetricData` call fails, the error is logged and the loop continues. A missing datapoint counts as breaching, so a broken writer alarms instead of hiding an outage.
- IAM: `cloudwatch:PutMetricData` on `*` with condition `StringEquals cloudwatch:namespace = earsburning/Probe`. `logs:CreateLogStream` and `logs:PutLogEvents` on the probe log group only. No Secrets Manager access (criterion 2).
- Drill CLI: `drill.py full-outage [--hold N] [--execute --confirm earsburning-prod]`. Exit 1 on `DrillError` after the restore attempt. Exit 2 on a missing or wrong confirmation.

## Risks and edge cases
1. **Existing test file must change.** `test_outage_probe_tf.py` asserts the Route 53 health check and the 60 s alarm that the spec removes, so it cannot pass unchanged. This needs the orchestrator's explicit exception to "never modify existing tests". It is retired, and its surviving checks are moved verbatim into the new file.
2. **Alarm name reuse versus criterion 14.** The plan removes the Route 53 health check and the Route 53-based alarm configuration, but keeps the name `earsburning-prod-unreachable` on the new metric. Reasons: the swap is atomic, there are no duplicate alerts, and `drill.py`, `run_drills.py`, `test_drill_probe.py`, `test_run_drills.py` and the runbooks keep working untouched. The reviewer must accept this reading of criterion 14. The alternative is a new alarm name, which forces edits to two more existing test files and a two-step apply.
3. **First apply** can send one false ALARM and then OK if the first probe invocation lands after the alarm update (up to 60 s of missing data). Apply off-peak and announce it; the runbook says so.
4. **Lambda or EventBridge outage in us-east-1** leaves no data, which counts as breaching, so the alarm fires. That is the intended fail-safe, and the description says probe failure is one possible cause.
5. **Invocation jitter or overlap**: probes align to wall-clock 10 s boundaries, and the `Maximum` statistic absorbs duplicate buckets. One empty bucket alone never meets 3 of 3.
6. **Rolling deploy** (min 100 %, max 200 %) keeps a healthy target throughout. Criterion 4 is checked from the alarm history over one real release window.
7. **Full-outage drill and autoscaling**: suspending dynamic scaling stops autoscaling from raising the desired count during the hold. The `finally` block restores the desired count and the scaling state even after a failure. If the restore itself fails, the drill exits 1 and prints the exact manual restore commands.
8. **AI on-call summary for us-east-1 alarms** may stay thin (known since ADR 0008). This is out of scope.

## Verification per criterion
| # | How |
| --- | --- |
| 1, 6, 7 | Two `full-outage --execute` runs, each holding ≥ 180 s. Record stop time, Telegram ALARM receipt and the difference in Issue #310, each ≤ 120 s. Offline: drill unit tests show all tasks are stopped, the desired count is 0 for the hold, the hold is ≥ 180 s, and the restore runs on success and on failure. |
| 2 | Probe in us-east-1 outside the app VPC; the tftest asserts the region alias; the IAM policy has no secret access; the plan adds no secret resource. |
| 3, 12 | The tftest and the offline source test assert that the description does not contain "failed" in the past or present tense as a fact and does contain both state explanations. Unit test: relay `format_alarm` with the new description and `NewStateValue=OK`. Live: Telegram OK screenshot. |
| 4 | Alarm history over one production release after apply shows no ALARM. |
| 5, 13, 14 | `alert_lambda` diff is empty. Offline test confirms the health check is gone, the other alarms' names and actions are unchanged, and the alarm still targets the us-east-1 topic. Live: Telegram ALARM shows the existing format with the on-call summary. |
| 8, 16 | Unit tests: 2xx → success; 301, 404 and 503 → failure; timeout → failure; connection or TLS error → failure; a 10 s cadence and a 5 s timeout are passed to the opener. |
| 9, 10, 11, 15 | tftest: `period = 10`, `evaluation_periods = 3`, `datapoints_to_alarm = 3`, `statistic = Maximum`, `threshold = 1`, `LessThanThreshold`, `treat_missing_data = breaching`, and both action lists equal the us-east-1 topic. Unit test: a sequence with one failure, or two failures followed by a success, produces no three consecutive zero buckets. |
| 17 | The finops table matches the itemized estimate (≤ $10). |
| 18 | Doc review of `chaos-drills.md` and `RUNBOOKS.md`. |

Required local checks: `terraform -chdir=infra/pilot test`, `python3.12 -B -m unittest infra/pilot/test_alert_lambda.py infra/pilot/test_oncall_lambda.py infra/pilot/test_probe_lambda.py infra/chaos/test_drill.py infra/chaos/test_drill_probe.py infra/chaos/test_run_drills.py infra/chaos/test_fast_probe_tf.py infra/chaos/test_drill_full_outage.py`.
