UI: none

# Plan for #310: detect a full app outage within 120 s

Spec unchanged. No acceptance criterion changes are needed. The staged rollout, slot rules and drill rules below are implementation detail of criteria 1, 6–11 and 14.

## Approach

1. **Probe Lambda in us-east-1** (`earsburning-prod-app-probe`: python3.12, arm64, 128 MB, timeout 70 s).
   - An EventBridge rule `cron(* * * * ? *)` invokes it at the start of every minute.
   - The EventBridge target has `retry_policy { maximum_retry_attempts = 0, maximum_event_age_in_seconds = 60 }`, and the Lambda async config has `maximum_retry_attempts = 0` and `maximum_event_age_in_seconds = 60`. Late redeliveries never pile up.
2. **Slot rules.** These guarantee one probe per 10-second slot under any start offset, jitter or overlap.
   - Slots are the wall-clock grid `[10n, 10n+10)` in UTC seconds.
   - An invocation that starts at time `t` owns minute `M = floor((t + 10) / 60)`. It is responsible for slots `60M + 10i`, `i = 0..5`.
   - For each owned slot in order:
     - If `now ≥ slot_end`, the slot is skipped and no datapoint is written. Missing data counts as breaching, so a skip is conservative.
     - Otherwise wait until `max(now, slot_start)`, probe, and write one datapoint whose timestamp is the probe start. The timestamp is always inside the slot, so each datapoint lands in its own 10-second bucket.
   - **Bounds.** Probe ≤ 5 s (timeout). Metric write ≤ 2 s: botocore `connect_timeout=1`, `read_timeout=1`, `total_max_attempts=1`, and a failed write is logged and dropped. The wait is ≤ 10 s because `t ≥ 60M − 10`. The last probe starts ≤ 60M + 59.9, so a run ends by about `t + 70` s worst case, inside the 70 s timeout. A normal start at second 0–5 runs about 57 s.
   - **Coverage.** Consecutive cron firings about 60 s apart own consecutive minutes. Slot 0 of a minute is covered whenever the firing lands before `M + 10 s`, and EventBridge delivery is normally within a few seconds. A firing 10 s late or more loses only the slots already over. It never shifts later slots.
   - **Overlap.** Two invocations own the same minute only on a duplicate delivery, since EventBridge is at least once. Both then probe the same slots at nearly the same instant. The alarm statistic `Maximum` makes such a slot fail only when every probe of it failed. A duplicate can therefore delay an alarm by a slot at most and can never create one. Outside duplicates there is exactly one datapoint per slot, so "three consecutive failed slots" equals "three consecutive failed probes" (criteria 9 and 10).
3. **Probe result** (criteria 8, 16):
   - 2xx is success, value 1.
   - Anything else is failure, value 0: non-2xx including 3xx (redirects are not followed), timeout, DNS, TLS or connection error.
   - Generic User-Agent `earsburning-probe`, no credentials, no body logged. One log line per failed probe (reason only, ≤ 200 bytes). Successes are not logged.
4. **Staged rollout** with a Terraform variable `outage_probe_stage` = `"probe"` (default) | `"switch"` | `"retire"`, with validation. The operator sets it in the production tfvars, the same file the production workflow reads, and plans, reviews and applies one stage at a time. Production deploy applies are targeted at app resources and never touch these resources.

| Stage | Terraform changes | Gate before applying | Verification after applying |
| --- | --- | --- | --- |
| `probe` | Creates the probe Lambda, schedule, IAM and log group, plus a **shadow alarm** `earsburning-prod-unreachable-shadow` with the final settings and **no actions**. `earsburning-prod-unreachable` and the Route 53 health check stay unchanged. | Reviewed plan contains only creations. | `python infra/chaos/probe_ready.py --stage probe --window 60` passes: every 10 s bucket in the last 60 min has Maximum 1; the newest bucket is ≤ 30 s old; probe Lambda Errors and Throttles are 0; the shadow alarm is OK with zero ALARM history items in the window; the relay's `ONCALL_HOOK_URL` is empty. |
| `switch` | In-place update of `aws_cloudwatch_metric_alarm.unreachable` to the probe metric and neutral description. The shadow alarm is destroyed and the dashboard widget repointed. The health check stays. | `probe_ready --stage probe --window 60` passed within the last 10 minutes, and `earsburning-prod-unreachable` is OK. | `probe_ready --stage switch --window 30` passes: the live alarm reads `earsburning/Probe`, is OK and has no ALARM since the apply. PutMetricAlarm keeps the current alarm state, so an OK alarm stays OK and no Telegram message is sent. |
| `retire` | Destroys `aws_route53_health_check.app`. | `probe_ready --stage switch --window 30` passes. | The health check is gone from `aws route53 list-health-checks`, and the alarm is still OK. |

   - Rollback: set the previous stage value and apply.
   - At no point is production without a live outage alarm, and the live alarm moves only after the probe has proved fresh, gap-free healthy data and a clean shadow history (criterion 14).
   - Removing the variable after `retire` is follow-up work, recorded in the PR and in HANDOFF.
5. **Final alarm `earsburning-prod-unreachable`** (same address, same name, same us-east-1 topic):
   - Namespace `earsburning/Probe`, metric `AppHealthz`, `dimensions = { Host = local.hosts.app }`, statistic `Maximum`, period 10, evaluation periods 3, datapoints to alarm 3, threshold 1, `LessThanThreshold`, `treat_missing_data = "breaching"`, and both actions on `aws_sns_topic.alerts_us_east_1[0].arn`.
   - Description: "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: 3 consecutive probes failed, the app host is unreachable. OK: probes succeed. Runbook: Production SLOs and alerts."
   - The shadow alarm uses identical settings with empty action lists.
6. **Relay unchanged** (criteria 5, 13). `infra/pilot/alert_lambda/handler.py` is not modified.
7. **Drill `full-outage`** in `infra/chaos/drill.py`. It is a new mode; `task-kill` and `upstream-503` stay unchanged.
   1. Preflight: the service is healthy, and `earsburning-prod-unreachable` already reads `earsburning/Probe`. Otherwise refuse with "finish stage switch first".
   2. Snapshot: the service `desiredCount`; the app scalable target's `MinCapacity`, `MaxCapacity` and `SuspendedState`; and the task ARNs from `list-tasks --desired-status RUNNING`. All of this happens **before** any change.
   3. Suspend scaling: dynamic scale-in, scale-out and scheduled scaling.
   4. `update-service --desired-count 0`, then `stop-task` on every snapshotted ARN. An "already stopped" response is recorded, not fatal. `injected` = time of the first `stop-task` call. This is the measurement start, which is conservative.
   5. Wait for zero: poll `describe-services` until `runningCount == 0` and `pendingCount == 0` (timeout 300 s, then abort). `zero_running_at` = first zero observation, and the **hold starts here**.
   6. Hold until `zero_running_at + hold` (default and minimum 180 s), polling every 10 s. If any poll shows running or pending > 0, the outage is broken: mark `outage_complete = false` and abort to restore. While holding, also read the probe alarm history.
   7. Restore in `finally`, catching `BaseException` so Ctrl-C also restores. Two **independent** attempts, each in its own try:
      - (a) `update-service --desired-count <original>`;
      - (b) `register-scalable-target` with the original suspended state, leaving min and max unchanged.

      Then read both back and compare with the snapshot, and wait for healthy. `restored = true` only if both read-backs match and the service is healthy.
   8. Result JSON: `drill`, `start`, `tasks_snapshot`, `tasks_stopped`, `injected`, `zero_running_at`, `hold_seconds`, `hold_end`, `outage_complete`, `alarm`, `alert_alarm`, `alert_ok`, `seconds_to_alarm` (from `injected`), `objective_met` (alarm ≤ 120 s and `outage_complete`), `restore_errors`, `restored`, `recovered`, `telegram_alarm_received = null`, `objective_note`.
   9. Exit codes: 1 if the outage was broken, the zero wait timed out or the restore failed. In those cases print the exact manual restore commands with the snapshot values.

## Time budget (fault → Telegram), worst case
| Step | Bound |
| --- | --- |
| Fault to the start of the first probe that fails | ≤ 10 s |
| Three failed slots: third probe starts | ≤ 30 s after the fault |
| Third probe result (5 s timeout) + write (≤ 2 s) | ≤ 37 s |
| High-resolution alarm evaluation (every 10 s) + ingestion | about ≤ 20 s → ALARM ≤ about 57 s |
| SNS cross-region delivery to the relay | about ≤ 5 s → about 62 s |
| Relay: `read_secret` (boto defaults, normally < 1 s) | about 1 s |
| Relay: `ask_function` → on-call Lambda (relay handler line 68: `read_timeout=20`, `connect_timeout=3`, `max_attempts=1`; responder timeout 19 s) | ≤ 23 s |
| Relay: fallback `ask_oncall` (POST, 20 s per blocking operation), runs only if `ONCALL_HOOK_URL` is set **and** the function returned nothing | 0 s in production (gate: empty hook URL); otherwise up to about 40 s |
| Relay: Telegram `sendMessage` (10 s per blocking operation) | normally < 1 s, ≤ 20 s |
| **Relay total** | capped by its 45 s Lambda timeout |

   - Worst case is about 62 + 45 = **107 s**, under 120 s. Typical is about 50–70 s.
   - The bound holds only with an empty `ONCALL_HOOK_URL`. `probe_ready` checks it as a gate, and the runbook states it.
   - If the relay invocation fails or times out, SNS and Lambda retry it a minute or more later. That is outside the 120 s budget, and the drills would expose it as a failed run.

## Cost (criterion 17)
The bound assumes one invocation per minute (43,800 per month), every invocation running the full 70 s timeout, every probe failing and logging, and no write retries.
| Item | Baseline (typical, about 57 s per run, healthy) | Bound |
| --- | --- | --- |
| Lambda compute, arm64 128 MB at $0.0000133334 per GB-s | 312,075 GB-s → $4.16 | 383,250 GB-s → $5.11 |
| PutMetricData, 6 per run, single attempt, $0.01 per 1,000 | $2.63 | $2.63 |
| High-resolution alarm | $0.30 | $0.30 |
| Custom metric | $0.30 | $0.30 |
| Lambda requests, EventBridge scheduled rule | $0.01 | $0.01 |
| Logs (REPORT lines plus ≤ 200 B per failed probe, 14-day retention) | < $0.01 | ≈ $0.04 |
| **Total** | **≈ $7.40** | **≈ $8.39** |
| Shadow alarm (only between stages `probe` and `switch`) | +$0.30 prorated | +$0.30 |

The bound stays under $10 with or without the shadow alarm. Duplicate EventBridge deliveries add about $0.0002 each. The removed Route 53 health check saves its own charge. These numbers assume free tiers are exhausted.

## Files to change and why
- `infra/pilot/probe_lambda/handler.py` (new): slot rules, classification and bounded write.
- `infra/pilot/test_probe_lambda.py` (new): unit tests.
- `infra/pilot/probe.tf` (new): `outage_probe_stage` variable with validation, archive, log group, IAM, Lambda, async invoke config, EventBridge rule and target, invoke permission, shadow alarm (`count` = 1 only in stage `probe` with the app on), and output `outage_probe_stage`.
- `infra/pilot/observability.tf`: stage-conditional `unreachable` alarm (Route 53 settings in `probe`, probe settings otherwise); health check `count` = 0 in `retire`; `depends_on` the probe; dashboard widget follows the stage.
- `infra/pilot/tests/outage_probe.tftest.hcl` (new): one `run` per stage.
- `infra/chaos/test_outage_probe_tf.py`: retire, if the owner grants the exception (pending, review item 4). Its still-valid tests move verbatim to `infra/chaos/test_fast_probe_tf.py`.
- `infra/chaos/probe_ready.py` and `infra/chaos/test_probe_ready.py` (new): the stage gate.
- `infra/chaos/drill.py` and `infra/chaos/test_drill_full_outage.py` (new test file): the full-outage mode.
- `.github/workflows/agent-checks.yml`: run the new unittest files.
- `docs/infra/chaos-drills.md`, `docs/infra/RUNBOOKS.md`, `docs/infra/finops.md`, `docs/HANDOFF.md`: documentation.

## Shared interfaces
- `probe_lambda/handler.py`:
  - `owned_slots(start: float) -> list[float]` returns the six slot starts of minute `floor((start + 10) / 60)`.
  - `classify(url, opener, timeout=5) -> tuple[bool, str]` returns `ok`, `http_<code>`, `timeout` or `error`, and never raises.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict` returns `{"probes", "failures", "skipped", "write_errors"}`.
  - Environment: `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME`, `METRIC_HOST`.
- IAM policy of the probe role, exactly two statements and nothing else:
  - `cloudwatch:PutMetricData` on `*` with `Condition = { StringEquals = { "cloudwatch:namespace" = "earsburning/Probe" } }`;
  - `logs:CreateLogStream` and `logs:PutLogEvents` on `"${probe_log_group_arn}:*"`.
  - **Limitation (documented in ADR 0014):** `PutMetricData` supports no resource or metric-name scoping. The role could write other metric names inside `earsburning/Probe`, but no other namespace. Only this Lambda uses the namespace.
- `probe_ready.py --stage {probe,switch} [--window MIN]`: read-only AWS CLI calls, a JSON verdict on stdout, and exit 0 for pass or 1 for fail with a reason per check. It reports only whether `ONCALL_HOOK_URL` is empty and never prints environment values.
- Drill CLI: `drill.py full-outage [--hold N≥180] [--execute --confirm earsburning-prod]`. Exit 2 on a confirmation problem or a refused preflight, exit 1 on a failed run or restore.

## Risks and edge cases
1. **Existing test file.** Retiring `test_outage_probe_tf.py` waits on the owner's exception. If it is refused, the Route 53 resources cannot be removed without failing that test, and the `retire` stage would move to a follow-up Issue.
2. **Alarm name reuse versus criterion 14.** The reviewer will judge it. Staging keeps exactly one live alarm throughout.
3. **CloudWatch evaluation lag on the newest bucket under missing-breaching.** It is not fully documented by AWS. The shadow alarm measures it empirically for 60 min before the live switch. Any shadow ALARM blocks the switch.
4. **us-east-1 Lambda or EventBridge failure** means no data, which counts as breaching, so ALARM fires. That is a possible false positive, never a silent miss. The runbook names it.
5. **Stale tfvars.** A full apply with an older stage value would plan a step backwards. The plan review shows it, and the runbook requires the stage in the production tfvars.
6. **Drill restore failure** leaves production down. The drill prints the manual commands. Both restores are always attempted, and the result says `restored = false`.
7. **Relay hook.** A configured `ONCALL_HOOK_URL` breaks the 120 s bound. The gate refuses until it is empty.
8. **AI on-call summary** for us-east-1 alarms may stay thin. This is out of scope.

## Verification per criterion
| # | How |
| --- | --- |
| 1, 6, 7 | Live: two `full-outage --execute` runs after stage `switch`, recorded in #310 (stop time, Telegram receipt, difference ≤ 120 s, `outage_complete = true`, hold ≥ 180 s from `zero_running_at`). Offline drill tests: tasks are snapshotted before scale-down; the hold is measured from zero running; a task reappearing aborts; restores are independent; read-back mismatches are detected. |
| 2 | The tftest asserts the probe is in us-east-1 and the policy has exactly the allowlisted actions and scopes, with no secret access. |
| 3, 12 | The source test feeds the final description into relay `format_alarm` for OK and ALARM. Live: Telegram screenshots. |
| 4 | The alarm history over one production release after `switch` shows no ALARM (runbook step). |
| 5, 13 | Empty diff for `alert_lambda`. The moved test confirms the other alarm paths. Live: Telegram ALARM shows the summary. |
| 8, 16 | Probe unit tests. |
| 9, 10 | Unit tests of slot ownership over start offsets, jitter and duplicate runs, showing exactly one datapoint per slot except on duplicates; tftest asserts 3 of 3 with `Maximum`. |
| 11, 15 | tftest per stage: period, threshold, missing data and actions; the shadow alarm has no actions. |
| 14 | tftest per stage: `probe` keeps the health check and the Route 53 alarm; `switch` keeps the health check; `retire` has none. Live: `probe_ready` gates recorded in #310. |
| 17 | The finops table equals this cost table. |
| 18 | Doc review. |

Local checks:
- `terraform -chdir=infra/pilot test`
- `python3.12 -B -m unittest infra/pilot/test_alert_lambda.py infra/pilot/test_oncall_lambda.py infra/pilot/test_probe_lambda.py infra/chaos/test_drill.py infra/chaos/test_drill_probe.py infra/chaos/test_run_drills.py infra/chaos/test_fast_probe_tf.py infra/chaos/test_probe_ready.py infra/chaos/test_drill_full_outage.py`
