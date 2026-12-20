# Tasks for #310

Live evidence is operator work after merge, done stage by stage: the stage gates, two full-outage drill runs (criteria 1, 6, 7), one release without a false ALARM (criterion 4), and the Telegram screenshots (criteria 3, 12, 13).

### probe-lambda
- Goal: Create `infra/pilot/probe_lambda/handler.py`, standard library plus boto3 only. It implements the slot rules from plan.md.
  - `owned_slots(start) -> list[float]`: the six slot starts `60M + 10i`, where `M = floor((start + 10) / 60)`.
  - `classify(url, opener, timeout=5) -> tuple[bool, str]`:
    - `(True, "ok")` for 2xx;
    - `(False, "http_<code>")` for other statuses, including 3xx (the default opener does not follow redirects);
    - `(False, "timeout")` for timeouts;
    - `(False, "error")` for DNS, TLS or connection errors.
    - Never raises. Generic User-Agent `earsburning-probe`, no credentials, body never logged.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict`:
    - For each owned slot: skip if `now ≥ slot_end`; otherwise wait until `max(now, slot_start)`, probe, then call `PutMetricData` once with value 1 or 0, `StorageResolution=1`, `Timestamp` = probe start, dimension `Host`.
    - The CloudWatch client uses `connect_timeout=1`, `read_timeout=1`, `total_max_attempts=1`. A failed write is logged and dropped.
    - One log line of ≤ 200 bytes per failed probe; nothing for successes.
    - Returns `{"probes", "failures", "skipped", "write_errors"}`.
    - Reads `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME` and `METRIC_HOST` from the environment.
- Files: infra/pilot/probe_lambda/handler.py, infra/pilot/test_probe_lambda.py
- Depends: none
- Criteria: 2, 8, 9, 10, 16
- Tests:
  - Classification: 200 and 204 succeed; 301, 404 and 503 fail with their codes; timeout → "timeout"; connection refused and TLS error → "error"; timeout=5 is passed.
  - Start offsets M−10, M−0.5, M+0, M+3 and M+9.9 each give six probes, one per slot, with timestamps inside their slots. M+10.1 skips slot 0 and gives five. M+50 owns M+1 and waits at most 10 s.
  - Ten simulated consecutive invocations with ±5 s jitter give exactly one datapoint per slot and no gaps. A duplicate invocation owns the same minute.
  - A 5 s probe plus a 2 s write keeps every timestamp inside its slot, and the run ends within 70 s of start.
  - A write exception does not stop later probes.
  - One failure among successes never yields three consecutive zero slots.

### probe-terraform
- Goal: Implement the staged Terraform from plan.md.
  - **New `infra/pilot/probe.tf`:**
    - `variable "outage_probe_stage"` (string, default `"probe"`, validation one of `probe`, `switch`, `retire`) and an output with its value.
    - Resources in us-east-1 via `aws.us_east_1`, each with `count = local.alarm_count`:
      - `archive_file` of `probe_lambda/handler.py`;
      - log group `/aws/lambda/earsburning-prod-app-probe` with 14-day retention;
      - IAM role and policy with **exactly** two statements: `cloudwatch:PutMetricData` on `*` with `StringEquals cloudwatch:namespace = "earsburning/Probe"`, and `logs:CreateLogStream` plus `logs:PutLogEvents` on `"${log_group_arn}:*"`;
      - Lambda `earsburning-prod-app-probe`: python3.12, arm64, 128 MB, timeout 70, environment `PROBE_URL = "https://${local.hosts.app}/healthz"`, `METRIC_NAMESPACE = "earsburning/Probe"`, `METRIC_NAME = "AppHealthz"`, `METRIC_HOST = local.hosts.app`;
      - `aws_lambda_function_event_invoke_config` with retries 0 and max age 60;
      - EventBridge rule `cron(* * * * ? *)`, a target with `retry_policy` (0 retries, 60 s age) and an invoke permission.
    - Shadow alarm `earsburning-prod-unreachable-shadow` in us-east-1, `count` 1 only when the app is on and the stage is `probe`. It uses the final settings from plan.md with empty `alarm_actions` and `ok_actions`.
  - **Changes in `infra/pilot/observability.tf`:**
    - `aws_cloudwatch_metric_alarm.unreachable` keeps its address and name. In stage `probe` every attribute stays exactly as today. In `switch` and `retire` it uses the final probe settings and the exact description from plan.md, with unchanged actions. Add `depends_on` the probe target and permission.
    - `aws_route53_health_check.app` gets `count = 0` in stage `retire`.
    - The dashboard widget follows the stage.
    - Nothing else changes; `alert_lambda` is untouched.
  - **New `infra/pilot/tests/outage_probe.tftest.hcl`.** Its first lines are `mock_provider "aws" {}`, then `mock_provider "aws" { alias = "us_east_1" }`, then `mock_provider "archive" {}`. Reuse the variables and overrides that `fit_check.tftest.hcl` needs.
  - **Owner-approved exception (2026-12-20):** retire (delete) `infra/chaos/test_outage_probe_tf.py`, because the approved spec removes the Route 53 health check it asserts. Move verbatim into the new `infra/chaos/test_fast_probe_tf.py`: `test_cross_region_relay`, `test_existing_alarm_paths`, `test_terraform_tests_mock_the_aliased_provider`, and `test_probe_resources_follow_app_gating` without the health-check entry.
- Files: infra/pilot/probe.tf, infra/pilot/observability.tf, infra/pilot/tests/outage_probe.tftest.hcl, infra/chaos/test_outage_probe_tf.py (delete), infra/chaos/test_fast_probe_tf.py
- Depends: probe-lambda
- Criteria: 2, 3, 5, 9, 11, 12, 13, 14, 15
- Tests:
  - tftest, one run per stage:
    - `probe`: the Route 53 alarm attributes are unchanged, the health check and the shadow alarm exist, and the shadow alarm has period 10, 3 of 3, `Maximum`, `breaching` and no actions.
    - `switch`: the live alarm has period 10, 3 of 3, `Maximum`, threshold 1, `LessThanThreshold`, `breaching`, both actions equal to the us-east-1 topic and an unchanged name; the shadow alarm is gone; the health check exists.
    - `retire`: no health check.
    - An invalid stage fails validation.
    - The probe policy has exactly the two allowed statements and scopes.
  - `test_fast_probe_tf.py`:
    - The final description holds both state explanations and no failure-as-fact wording.
    - Relay `format_alarm` with that description gives the existing format: ALARM contains "unreachable" plus the summary, and OK does not claim a current failure.
    - The moved tests pass unchanged.

### probe-readiness
- Goal: Add the read-only stage gate `infra/chaos/probe_ready.py --stage {probe,switch} [--window MIN]` (default 60 for `probe`, 30 for `switch`). It uses the AWS CLI through subprocess, like `drill.py`.
  - Checks:
    1. us-east-1 `get-metric-data` for `earsburning/Probe` `AppHealthz`: every 10 s bucket in the window has Maximum 1, and the newest bucket is ≤ 30 s old. It reports missing, failed and duplicate (SampleCount > 1) buckets.
    2. The probe Lambda's `Errors` and `Throttles` sums are 0 in the window.
    3. The stage alarm (shadow for `probe`, `earsburning-prod-unreachable` for `switch`) is OK, has zero ALARM history items in the window, and for `switch` reads `earsburning/Probe`.
    4. The eu-central-1 relay `earsburning-prod-alerts` has an empty `ONCALL_HOOK_URL`. Only emptiness is reported; values are never printed.
  - Prints a JSON verdict with one entry per check. Exit 0 if all pass, 1 otherwise, 2 for bad arguments. No write calls.
- Files: infra/chaos/probe_ready.py, infra/chaos/test_probe_ready.py
- Depends: none
- Criteria: 4, 14
- Tests (fake AWS):
  - A complete healthy window passes.
  - One missing bucket, one failed bucket, or a newest bucket older than 30 s each fail with a named reason.
  - Lambda errors fail. A shadow ALARM history item fails.
  - `switch` fails when the live alarm still reads `AWS/Route53`.
  - A set hook URL fails and its value never appears in output.
  - No write commands are ever issued.

### drill-full-outage
- Goal: Add the `full-outage` mode to `infra/chaos/drill.py`, following step 7 of plan.md exactly. `task-kill`, `upstream-503`, `PROBE_ALARM`, `PROBE_REGION` and `run_drills.py` behaviour stay unchanged.
  - Preflight: the service is healthy and `earsburning-prod-unreachable` reads `earsburning/Probe`. Otherwise exit 2.
  - Snapshot before any change: desired count, scalable target min, max and `SuspendedState`, and the RUNNING task ARNs.
  - Suspend all scaling, set desired count to 0, `stop-task` each snapshotted ARN ("already stopped" is recorded, not fatal). `injected` = first stop call.
  - Wait until `runningCount == 0` and `pendingCount == 0` (timeout 300 s, then abort). `zero_running_at` starts the hold.
  - Hold ≥ `--hold` (default and minimum 180) from `zero_running_at`, polling every 10 s. Any running or pending task sets `outage_complete = false` and aborts. Also read the probe alarm history.
  - `finally` (catching `BaseException`): attempt (a) restore of the desired count and (b) restore of the scaling suspended state independently, each in its own try. Collect `restore_errors`, read both back against the snapshot, and wait for healthy. `restored` is true only if both match and the service is healthy.
  - Result fields as in plan.md. Exit 1 on a broken outage, a zero-wait timeout or a failed restore, printing manual restore commands with the snapshot values.
- Files: infra/chaos/drill.py, infra/chaos/test_drill_full_outage.py
- Depends: none
- Criteria: 1, 6, 7
- Tests (fake AWS and clock):
  - The task snapshot is taken before `update-service`, and every snapshotted task is stopped even when `list-tasks` returns empty after scale-down.
  - The hold starts at `zero_running_at`, not at the first stop; `hold_end − zero_running_at ≥ 180`; `--hold 120` is refused.
  - A task reappearing mid-hold sets `outage_complete = false`, triggers restore and exits 1.
  - A zero-wait timeout aborts and restores.
  - A desired-count restore failure still attempts the scaling restore, and the reverse also holds. Each case gives `restored = false`, exit 1 and printed commands.
  - A read-back mismatch gives `restored = false`.
  - On success, desired count and `SuspendedState` equal the snapshot and the result carries `seconds_to_alarm`, `objective_met` and `telegram_alarm_received = null`.
  - The preflight refuses while the alarm reads `AWS/Route53`.
  - Dry-run makes no AWS calls. Execution without `--confirm` returns 2.

### ci-wiring
- Goal: Make the required checks run the new offline tests.
  - In `.github/workflows/agent-checks.yml`, add `infra/pilot/test_probe_lambda.py` to the pilot unittest step.
  - Replace any reference to the retired `infra/chaos/test_outage_probe_tf.py`.
  - Add `infra/chaos/test_fast_probe_tf.py`, `infra/chaos/test_probe_ready.py` and `infra/chaos/test_drill_full_outage.py` to the chaos unittest step.
  - Change nothing else. The `terraform test` step in `security.yml` already picks up the new tftest file.
- Files: .github/workflows/agent-checks.yml
- Depends: probe-lambda, probe-terraform, probe-readiness, drill-full-outage
- Criteria: 15, 16
- Tests: No new test. All listed unittest commands and `terraform -chdir=infra/pilot test` pass locally.

### docs
- Goal: Document the detector, the staged rollout and the proof, using role names only.
  - `docs/infra/chaos-drills.md`:
    - Replace the Route 53 probe description with the 10 s probe, its slot rules and the alarm settings.
    - Add the `full-outage` procedure: run only after stage `switch`, in an announced window, with `--execute --confirm`; hold ≥ 180 s from zero running; independent restore.
    - Add two pending result rows, and how to record the stop time, Telegram receipt and difference (≤ 120 s) in #310.
  - `docs/infra/RUNBOOKS.md` (Production SLOs and alerts):
    - What the ALARM and OK states mean, and that missing probe data also alarms.
    - The three-stage rollout table with its gates (`probe_ready.py`), plan-review expectations and rollback.
    - Keeping `outage_probe_stage` in the production tfvars.
    - The empty `ONCALL_HOOK_URL` requirement and the reason for it (the 107 s bound).
    - How to check one release for no ALARM.
  - `docs/infra/finops.md`: the baseline and bound cost table from plan.md, the temporary shadow alarm, the removed health check, and the $10 ceiling.
  - `docs/HANDOFF.md`: update the "Outage alert and drills" row for #310 (stages, drills, follow-up to remove the stage variable).
- Files: docs/infra/chaos-drills.md, docs/infra/RUNBOOKS.md, docs/infra/finops.md, docs/HANDOFF.md
- Depends: none
- Criteria: 3, 4, 17, 18
- Tests: No code tests. The review checks that every number and name matches plan.md and ADR 0014.
