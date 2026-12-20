# Tasks for #310

Live evidence is operator work after merge, done stage by stage: the gate verdicts, two full-outage drill runs (criteria 1, 6, 7), one release without a false ALARM (criterion 4), and the Telegram screenshots (criteria 3, 12, 13).

### probe-lambda
- Goal: Create `infra/pilot/probe_lambda/handler.py`, standard library plus boto3 only. It implements the scheduling contract from plan.md.
  - `covered_slots(start, count=72) -> list[float]` returns `floor10(start) + 10i`, `i = 0..count−1`.
  - `classify(url, opener, timeout=5) -> tuple[bool, str]`:
    - `(True, "ok")` for 2xx;
    - `(False, "http_<code>")` for other statuses, including 3xx (the default opener does not follow redirects);
    - `(False, "timeout")` for timeouts;
    - `(False, "error")` for DNS, TLS or connection errors.
    - Never raises. User-Agent `earsburning-probe`, no credentials, body never logged.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict`. For each covered slot `s_i`:
    1. Wait until `max(s_i, now)`, using absolute boundaries, never relative to the previous probe.
    2. Probe only if `now < s_i + 10`; otherwise count the slot as skipped and write nothing.
    3. Call `PutMetricData` once: value 1 or 0, `StorageResolution=1`, `Timestamp` = probe start, dimension `Host`. The client uses `connect_timeout=1`, `read_timeout=1`, `total_max_attempts=1`. A write error is logged and dropped.
    4. Stop if the context has less than 10 s left.
    - One log line of ≤ 200 bytes per failed probe.
    - Returns `{"probes", "failures", "skipped", "write_errors"}`.
    - Reads `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME` and `METRIC_HOST` from the environment.
- Files: infra/pilot/probe_lambda/handler.py, infra/pilot/test_probe_lambda.py
- Depends: none
- Criteria: 2, 8, 9, 10, 11, 16
- Tests:
  - Classification: 200 and 204 succeed; 301, 404 and 503 fail with their codes; timeout and connection or TLS error map to their reasons; timeout=5 is passed.
  - Starts at seconds 0, 50 and 59.9 with fast probes write 72 datapoints, one per slot, each timestamp inside its slot. The last probe starts ≤ start + 710 and the run ends ≤ start + 717.
  - **Late start:** start at 9.9 with every probe taking 5 s and every write 2 s.
    - Probe starts are 9.9, 16.9, 23.9, 30.9, 40.0, 50.0 and so on; each start is inside its own slot.
    - Zero skipped, 72 datapoints.
    - From slot 4 onward every probe starts exactly on its boundary.
    - The run ends ≤ start + 717.
  - Adjacent runs, with run k at `d_k` and run k+1 at `600 + d_{k+1}`:
    - (0, 0), (0, 50), (59.9, 0), (0, 110) and (0, 121) give a contiguous union with no empty slot.
    - (50, 0) gives a 170 s overlap (slots 600…760 hold exactly two datapoints).
    - (0, 130) leaves exactly one empty slot (720); (0, 150) leaves exactly three (720, 730, 740).
  - A 5 s probe plus a 2 s delayed write on every slot never shifts later probes off their boundaries once lateness is 0.
  - A write exception does not stop later probes.
  - A context with 5 s remaining stops the loop.
  - One failure among successes never gives three consecutive slots with Maximum 0.

### probe-terraform
- Goal: Implement the staged Terraform from plan.md.
  - **New `infra/pilot/probe.tf`:**
    - `variable "outage_probe_stage"` (string, default `"probe"`, validation one of `probe`, `switch`, `retire`) and an output with its value.
    - Resources in us-east-1 via `aws.us_east_1`, each with `count = local.alarm_count`:
      - `archive_file` of `probe_lambda/handler.py`;
      - log group `/aws/lambda/earsburning-prod-app-probe` with 14-day retention;
      - IAM role and policy with exactly two statements: `cloudwatch:PutMetricData` on `*` with `StringEquals cloudwatch:namespace = "earsburning/Probe"`, and `logs:CreateLogStream` plus `logs:PutLogEvents` on `"${log_group_arn}:*"`;
      - Lambda `earsburning-prod-app-probe`: python3.12, arm64, 128 MB, timeout 730, environment `PROBE_URL = "https://${local.hosts.app}/healthz"`, `METRIC_NAMESPACE = "earsburning/Probe"`, `METRIC_NAME = "AppHealthz"`, `METRIC_HOST = local.hosts.app`;
      - `aws_lambda_function_event_invoke_config` with retries 0 and max age 300;
      - EventBridge rule `cron(0/10 * * * ? *)`, a target with `retry_policy` (2 attempts, 300 s age) and an invoke permission.
    - Shadow alarm `earsburning-prod-unreachable-shadow` in us-east-1, `count` 1 only when the app is on and the stage is `probe`. Final settings from plan.md, empty `alarm_actions` and `ok_actions`.
  - **Changes in `infra/pilot/observability.tf`:**
    - `aws_cloudwatch_metric_alarm.unreachable` keeps its address and name. In stage `probe` every attribute stays exactly as today. In `switch` and `retire` it uses the final probe settings and the exact description from plan.md, with unchanged actions. Add `depends_on` the probe target and permission.
    - `aws_route53_health_check.app` gets `count = 0` in stage `retire`.
    - The dashboard widget follows the stage.
    - Nothing else changes; `alert_lambda` is untouched.
  - **New `infra/pilot/tests/outage_probe.tftest.hcl`.** Its first lines are `mock_provider "aws" {}`, then `mock_provider "aws" { alias = "us_east_1" }`, then `mock_provider "archive" {}`. Reuse the variables and overrides that `fit_check.tftest.hcl` needs.
  - **Exception approved by the owner:** delete `infra/chaos/test_outage_probe_tf.py`, because the approved spec removes the Route 53 health check it asserts. Move verbatim into the new `infra/chaos/test_fast_probe_tf.py`: `test_cross_region_relay`, `test_existing_alarm_paths`, `test_terraform_tests_mock_the_aliased_provider`, and `test_probe_resources_follow_app_gating` without the health-check entry.
- Files: infra/pilot/probe.tf, infra/pilot/observability.tf, infra/pilot/tests/outage_probe.tftest.hcl, infra/chaos/test_outage_probe_tf.py (delete), infra/chaos/test_fast_probe_tf.py
- Depends: probe-lambda
- Criteria: 2, 3, 5, 9, 11, 12, 13, 14, 15
- Tests:
  - tftest, one run per stage:
    - `probe`: the Route 53 alarm attributes are unchanged; the health check and the shadow alarm exist; the shadow alarm has period 10, 3 of 3, `Maximum`, `breaching` and no actions.
    - `switch`: the live alarm has period 10, 3 of 3, `Maximum`, threshold 1, `LessThanThreshold`, `breaching`, both actions equal to the us-east-1 topic and an unchanged name; the shadow alarm is gone; the health check exists.
    - `retire`: no health check.
    - An invalid stage fails validation.
    - The probe policy has exactly the two allowed statements and scopes.
    - Lambda timeout 730, cron every 10 minutes, retry settings as specified.
  - `test_fast_probe_tf.py`:
    - The final description holds both state explanations, including "stopped reporting".
    - Relay `format_alarm` with that description gives the existing format: ALARM contains "unreachable" plus the summary, and OK does not claim a current failure.
    - The moved tests pass unchanged.

### probe-readiness
- Goal: Add the read-only gate `infra/chaos/probe_ready.py --before {switch,retire} [--window MIN]`. It uses the AWS CLI through subprocess, like `drill.py`, and issues no write calls.
  - **Minimum windows:** 60 minutes for `switch` and 30 for `retire`. `--window` defaults to the minimum. A smaller value is refused with exit 2 before any AWS call. Larger values are allowed.
  - **No time override:** the CLI has no option that changes the current time. The entry point is `main(argv=None, aws=run_aws, clock=now)`. `aws` and `clock` exist only for tests and cannot be set from the command line. A live run always uses the real UTC clock.
  - The gated alarm is `earsburning-prod-unreachable-shadow` for `switch` and `earsburning-prod-unreachable` for `retire`.
  - Checks:
    1. `AlarmConfigurationUpdatedTimestamp` ≤ `now − window`, and the configuration is `earsburning/Probe` `AppHealthz`, `Maximum`, period 10, 3 of 3, breaching.
    2. State is OK, with zero ALARM history items since `now − window`.
    3. Every 10 s bucket of the metric in the window has Maximum 1, and the newest bucket is ≤ 30 s old. Duplicate buckets are reported but do not fail.
    4. The probe Lambda's `Errors` and `Throttles` sums are 0 in the window.
    5. The eu-central-1 relay `earsburning-prod-alerts` has an empty `ONCALL_HOOK_URL`. Only emptiness is reported; values are never printed.
  - Prints a JSON verdict with one entry per check. Exit 0 if all pass, 1 otherwise, 2 for bad arguments.
- Files: infra/chaos/probe_ready.py, infra/chaos/test_probe_ready.py
- Depends: none
- Criteria: 4, 14
- Tests (fake AWS and injected clock):
  - A complete healthy window with an old enough configuration passes.
  - A live alarm switched 5 minutes ago, with 30 minutes of healthy OK history before that, is rejected for `retire`.
  - `--window 10` for `retire` and `--window 59` for `switch` exit 2 with no AWS call. `--window 90` for `switch` is accepted.
  - Argument parsing rejects any `--now` (or similar time) option. A CLI run without an injected clock uses the real current time (assert the default `clock` is the module's UTC `now`).
  - A live alarm still on `AWS/Route53` is rejected.
  - A shadow alarm created 20 minutes ago is rejected for `switch`.
  - One missing bucket, one failed bucket, or a newest bucket older than 30 s each fail with a named reason.
  - Lambda errors fail. An ALARM history item in the window fails.
  - A set hook URL fails and its value never appears in output.
  - No write commands are ever issued.

### drill-full-outage
- Goal: Add the `full-outage` mode to `infra/chaos/drill.py`, following step 7 of plan.md exactly. `task-kill`, `upstream-503`, `PROBE_ALARM`, `PROBE_REGION` and `run_drills.py` behaviour stay unchanged.
  - Preflight: the service is healthy and the live alarm reads `earsburning/Probe`. Otherwise exit 2.
  - Snapshot before any change: desired count, scalable target min, max and `SuspendedState`, and the RUNNING task ARNs.
  - Suspend all scaling. `update-service --desired-count 0`, recording `injected` at this call. Then `stop-task` on each snapshotted ARN ("already stopped" is recorded, not fatal).
  - Wait until `runningCount == 0` and `pendingCount == 0` (timeout 300 s, then abort). `zero_running_at` starts the hold.
  - Hold ≥ `--hold` (default and minimum 180) from `zero_running_at`, polling every 10 s. Any running or pending task sets `outage_complete = false` and aborts. Also read the probe alarm history.
  - `finally` (catching `BaseException`): attempt (a) the desired-count restore and (b) the scaling-state restore independently, each in its own try. Collect `restore_errors`, read both back against the snapshot, and wait for healthy. `restored` is true only when both match and the service is healthy.
  - Result fields as in plan.md. Exit 1 on a broken outage, a zero-wait timeout or a failed restore, printing manual restore commands with the snapshot values.
- Files: infra/chaos/drill.py, infra/chaos/test_drill_full_outage.py
- Depends: none
- Criteria: 1, 6, 7
- Tests (fake AWS and clock):
  - `injected` equals the time of the `update-service --desired-count 0` call, before any `stop-task`.
  - The task snapshot is taken before `update-service`, and every snapshotted task is stopped even when `list-tasks` returns empty after scale-down.
  - The hold starts at `zero_running_at`; `hold_end − zero_running_at ≥ 180`; `--hold 120` is refused.
  - A task reappearing mid-hold sets `outage_complete = false`, triggers restore and exits 1.
  - A zero-wait timeout aborts and restores.
  - A desired-count restore failure still attempts the scaling restore, and the reverse also holds. Each case gives `restored = false`, exit 1 and printed commands.
  - A read-back mismatch gives `restored = false`.
  - On success, desired count and `SuspendedState` equal the snapshot and the result carries `seconds_to_alarm` from `injected`, `objective_met` and `telegram_alarm_received = null`.
  - The preflight refuses while the alarm reads `AWS/Route53`.
  - Dry-run makes no AWS calls. Execution without `--confirm` returns 2.

### ci-wiring
- Goal: Make the required checks run the new offline tests.
  - In `.github/workflows/agent-checks.yml`, add `infra/pilot/test_probe_lambda.py` to the pilot unittest step.
  - Replace any reference to the deleted `infra/chaos/test_outage_probe_tf.py`.
  - Add `infra/chaos/test_fast_probe_tf.py`, `infra/chaos/test_probe_ready.py` and `infra/chaos/test_drill_full_outage.py` to the chaos unittest step.
  - Change nothing else. The `terraform test` step in `security.yml` already picks up the new tftest file.
- Files: .github/workflows/agent-checks.yml
- Depends: probe-lambda, probe-terraform, probe-readiness, drill-full-outage
- Criteria: 15, 16
- Tests: No new test. All listed unittest commands and `terraform -chdir=infra/pilot test` pass locally.

### docs
- Goal: Document the detector, the staged rollout and the proof, using role names only.
  - `docs/infra/chaos-drills.md`:
    - Replace the Route 53 probe description with the 10 s probe: 72-slot runs every 10 minutes, 120 s overlap, delay tolerance of at least 110 s, late-start catch-up, "stopped reporting" ALARM, and the alarm settings.
    - Add the `full-outage` procedure: run only after stage `switch`, in an announced window, with `--execute --confirm`; measurement starts at scale-down; hold ≥ 180 s from zero running; independent restore.
    - Add two pending result rows and how to record `injected`, the Telegram receipt and the difference (≤ 120 s) in #310.
    - State that acceptance is measured, and list the relay failure modes that fail a run.
  - `docs/infra/RUNBOOKS.md` (Production SLOs and alerts):
    - The ALARM and OK meaning, including "stopped reporting".
    - The three-stage rollout table with `probe_ready.py --before switch|retire` gates, including the minimum windows, the configuration-age rule, and the fact that the gate always uses the real time.
    - Plan-review expectations and rollback.
    - Keeping `outage_probe_stage` in the production tfvars.
    - The empty `ONCALL_HOOK_URL` requirement.
    - How to check one release for no ALARM.
  - `docs/infra/finops.md`: the estimated operating cost table from plan.md (healthy and all-failing estimates), the note that duplicate deliveries add up to about $0.0019 each, the first-month Cost Explorer check, the temporary shadow alarm, the removed health check, and the $10 ceiling.
  - `docs/HANDOFF.md`: update the "Outage alert and drills" row for #310 (stages, drills, follow-ups: remove the stage variable, and a possible Issue to bound the relay wait).
- Files: docs/infra/chaos-drills.md, docs/infra/RUNBOOKS.md, docs/infra/finops.md, docs/HANDOFF.md
- Depends: none
- Criteria: 3, 4, 17, 18
- Tests: No code tests. The review checks that every number and name matches plan.md and ADR 0014.
