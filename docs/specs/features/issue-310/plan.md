UI: none

# Plan for #310: detect a full app outage within 120 s

Criteria 9 and 10 use "slots" (owner-approved 2026-12-20), because overlapping invocations may probe one slot twice. Everything else in the spec is unchanged.

## Approach

### 1. Probe Lambda in us-east-1
- `earsburning-prod-app-probe`: python3.12, arm64, 128 MB, timeout 730 s.
- An EventBridge rule `cron(0/10 * * * ? *)` invokes it every 10 minutes.
- The target has `retry_policy { maximum_retry_attempts = 2, maximum_event_age_in_seconds = 300 }`. The Lambda async config has `maximum_retry_attempts = 0` and `maximum_event_age_in_seconds = 300`. The handler never raises, so function-error retries never happen.

### 2. Scheduling contract
- **Slots** are the UTC wall-clock grid `[10n, 10n + 10)`.
- **Coverage.** An invocation that starts at `t` covers the 72 consecutive slots `s_i = floor10(t) + 10i`, `i = 0..71`. That is 720 s, two minutes longer than the 600 s firing period.
- **Per-slot rule.** For each slot in order:
  1. Wait until the planned start `max(s_i, now)`. Later slots are scheduled by their absolute boundary, never relative to the previous probe.
  2. Probe only if `now < s_i + 10`, so the probe start, and therefore the datapoint timestamp, lies inside its own slot. Otherwise skip the slot (count it in `skipped`, write nothing).
  3. Write one datapoint with timestamp = probe start.
  4. Stop the loop if the Lambda context has less than 10 s left.
- **Bounds.** Probe ≤ 5 s (timeout). Write ≤ 2 s: CloudWatch client with `connect_timeout = 1`, `read_timeout = 1`, `total_max_attempts = 1`. A failed write is logged and dropped. One probe plus its write takes at most 7 s.
- **Late start.** Slot 0 is probed at `t`, which may be up to 9.99 s after its boundary.
  - Let the lateness `L_i` be the probe start minus `s_i`. Then `L_{i+1} = max(0, L_i + 7 − 10) = max(0, L_i − 3)`.
  - So lateness shrinks by at least 3 s per slot and stays below 10 s. **Every probe starts inside its own slot, no slot is ever skipped because of a late start, and the schedule is back on the absolute boundaries within at most four slots.**
  - Example: a start at 9.9 s probes at 9.9 → 16.9 → 23.9 → 30.9 → 40.0 → 50.0 …
  - Skips can happen only if a call overruns its configured bound, which is a defensive path.
- **Run length.** Lateness is 0 well before the last slot, so the last probe starts at `floor10(t) + 710 ≤ t + 710` and ends ≤ `t + 717`, inside the 730 s timeout.
- **Delay tolerance.** Firing `k` is scheduled at `600k` and delivered at `600k + d_k`.
  - Coverage is contiguous when `floor10(600(k+1) + d_{k+1}) ≤ floor10(600k + d_k) + 720`.
  - That is guaranteed whenever `d_{k+1} − d_k ≤ 110 s`. Depending on rounding it can hold up to just under 130 s.
  - Examples: delays (0, 121) are still contiguous, because slot 720 directly follows the previous run's last slot at 710. (0, 130) leaves exactly one empty slot (720). (0, 150) leaves three (720, 730, 740) and therefore raises ALARM.
  - With delays (50, 0), run A covers 50…760 and run B starts at 600, an overlap of 170 s.
  - Empty slots count as breaching. Three or more consecutive empty slots raise ALARM: the spec's "probe stopped reporting" behaviour (criterion 11), and the description says so.
- **Overlap.** While two runs overlap they probe the same slots. The statistic `Maximum` marks a slot failed only when every probe in it failed, so overlap can never create an ALARM. In a real outage every probe fails, so overlap does not delay detection.

### 3. Probe result (criteria 8, 16)
- 2xx is success, value 1.
- Anything else is failure, value 0: non-2xx including 3xx (redirects are not followed), timeout, DNS, TLS or connection error.
- Generic User-Agent `earsburning-probe`, no credentials, no body logged. One log line of ≤ 200 bytes per failed probe; successes are not logged.

### 4. Staged rollout
- A Terraform variable `outage_probe_stage` takes `"probe"` (default), `"switch"` or `"retire"`, with validation.
- The operator sets it in the production tfvars, the file the production workflow reads, then plans, reviews and applies one stage at a time.
- Production deploy applies are targeted at app resources and never touch these resources.

| Stage | Terraform changes | Gate before applying the stage | Verification after applying |
| --- | --- | --- | --- |
| `probe` | Creates the probe Lambda, schedule, IAM and log group, and the shadow alarm `earsburning-prod-unreachable-shadow` (final settings, **no actions**). The live alarm and the Route 53 health check stay unchanged. | Reviewed plan contains only creations. | Wait at least 60 min. |
| `switch` | In-place update of `aws_cloudwatch_metric_alarm.unreachable` to the probe metric and new description. The shadow alarm is destroyed, the dashboard widget repointed, the health check kept. | `probe_ready.py --before switch` passes within the last 10 minutes. | `probe_ready.py --before retire` starts passing once 30 min have elapsed. |
| `retire` | Destroys `aws_route53_health_check.app`. | `probe_ready.py --before retire` passes within the last 10 minutes. | The health check is absent from `aws route53 list-health-checks`, and the alarm is OK. |

**Gate rules** (read-only, against live AWS, always using the real current time):
- **Window.** W = `--window` minutes, which must be at least the minimum: 60 for `switch`, 30 for `retire`. A smaller value is refused with exit 2. Larger values are allowed.
- **No time override.** There is no CLI option to change "now". Tests inject a clock only through the Python function signature, which the CLI never exposes.

Checks:
1. **Configuration age.** The gated alarm's `AlarmConfigurationUpdatedTimestamp` ≤ `now − W`, and its configuration reads `earsburning/Probe` `AppHealthz` with `Maximum`, period 10, 3 of 3 and missing data breaching. The gated alarm is the shadow alarm for `switch` and the live alarm for `retire`.
2. **Alarm state and history.** The alarm is OK and has zero ALARM history items since `now − W`, a window that by check 1 lies entirely after the configuration update.
3. **Metric coverage.** Every 10 s bucket in the window has Maximum 1, and the newest bucket is ≤ 30 s old. Duplicate buckets (SampleCount 2) are reported but do not fail the gate.
4. **Probe health.** The probe Lambda's `Errors` and `Throttles` are 0 in the window.
5. **Relay hook.** The relay's `ONCALL_HOOK_URL` is empty. Only emptiness is reported.

- PutMetricAlarm leaves the current state unchanged, so an OK alarm stays OK through `switch` and no Telegram message is sent.
- Rollback: set the previous stage and apply.
- Production always has exactly one live outage alarm. It moves only after an hour of clean shadow evidence, and the old check is removed only after 30 minutes of the live alarm on its new configuration (criterion 14).
- Removing the variable afterwards is follow-up work, recorded in the PR and in HANDOFF.

### 5. Final alarm `earsburning-prod-unreachable`
- Same address, same name, same us-east-1 topic.
- Settings: `earsburning/Probe` `AppHealthz`, `dimensions = { Host = local.hosts.app }`, statistic `Maximum`, period 10, evaluation periods 3, datapoints to alarm 3, threshold 1, `LessThanThreshold`, `treat_missing_data = "breaching"`, both actions on `aws_sns_topic.alerts_us_east_1[0].arn`.
- Description: "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: every probe failed in 3 consecutive 10 s slots or the probe stopped reporting; the app host is unreachable or unmonitored. OK: probes succeed. Runbook: Production SLOs and alerts."
- The shadow alarm has identical settings and empty actions.

### 6. Relay unchanged
`infra/pilot/alert_lambda/handler.py` is not modified (criteria 5, 13; the spec puts relay behaviour out of scope). Its timing is modelled below.

### 7. Drill `full-outage` in `infra/chaos/drill.py`
A new mode; `task-kill`, `upstream-503`, `PROBE_ALARM`, `PROBE_REGION` and `run_drills.py` stay unchanged.

1. **Preflight.** The service is healthy, and `earsburning-prod-unreachable` reads `earsburning/Probe`. Otherwise exit 2.
2. **Snapshot**, before any change: `desiredCount`; the scalable target's `MinCapacity`, `MaxCapacity` and `SuspendedState`; the RUNNING task ARNs.
3. **Suspend scaling**: dynamic scale-in, scale-out and scheduled scaling. This is not disruptive.
4. **Scale down.** `update-service --desired-count 0`. **`injected` = the time this call is made**, the first disruptive call.
5. **Stop tasks.** `stop-task` on every snapshotted ARN. "Already stopped" is recorded, not fatal.
6. **Wait for zero.** Poll `describe-services` until `runningCount == 0` and `pendingCount == 0`; abort after 300 s. `zero_running_at` = the first zero observation, and the hold starts there.
7. **Hold** until `zero_running_at + hold`. The default and minimum hold is 180 s. Poll every 10 s; any running or pending task sets `outage_complete = false` and aborts. Read the probe alarm history during the hold.
8. **Restore** in `finally`, catching `BaseException`. Two independent attempts, each in its own try:
   - (a) `update-service --desired-count <snapshot>`;
   - (b) `register-scalable-target` with the snapshot suspended state.

   Then read both back against the snapshot and wait for healthy. `restored = true` only when both match and the service is healthy.
9. **Result** fields: `drill`, `start`, `tasks_snapshot`, `tasks_stopped`, `injected`, `zero_running_at`, `hold_seconds`, `hold_end`, `outage_complete`, `alarm`, `alert_alarm`, `alert_ok`, `seconds_to_alarm` (from `injected`), `objective_met` (alarm ≤ 120 s and `outage_complete`), `restore_errors`, `restored`, `recovered`, `telegram_alarm_received = null`, `objective_note`.
10. **Exit codes.** Exit 1 on a broken outage, a zero-wait timeout or a failed restore, printing manual restore commands with the snapshot values. Exit 2 on a refused preflight or a confirmation problem.

## Timing: estimate versus acceptance

**Acceptance is measured, not derived.** The objective counts as met only when two recorded full-outage drills each show the Telegram ALARM receipt within 120 s of `injected` (criteria 1, 7). The figures below are an estimate for the successful path, not a guaranteed worst case.

**Estimated successful path:**
| Step | Estimate |
| --- | --- |
| `injected` to the first failing probe | 0–10 s. ECS stops the tasks and the ALB answers 503 once no target is healthy. |
| Third consecutive failed slot reported | first failure + 20 s + up to 7 s (probe 5 s, write 2 s) |
| High-resolution alarm evaluation and ingestion | about 10–20 s → ALARM about 40–60 s after `injected` |
| SNS cross-region delivery to the relay | a few seconds |
| Relay: secret read + on-call Lambda (responder timeout 19 s, so the invoke returns within about 20 s) + Telegram send | about 2–22 s |
| **Total** | **about 45–90 s** |

**Failure modes that can exceed 120 s.** The relay is unchanged, so these are documented, not fixed:
- **On-call invoke transport error.** `Config(retries={"max_attempts": 1})` at `alert_lambda/handler.py:72` allows one retry. Two attempts of up to 3 s connect plus 20 s read can use about 46 s, more than the relay's 45 s Lambda timeout. The invocation then fails before posting to Telegram.
- **Telegram API slow or failing.** 10 s per blocking operation. An exception fails the invocation.
- **Hook fallback.** It runs only if `ONCALL_HOOK_URL` is set; it is empty in production and checked by the gate. It would add up to about 40 s.
- **Relay failure or timeout.** Lambda's async retries re-run the relay after about 1 minute and then about 2 minutes, so the Telegram ALARM arrives late or, after the retries, not at all. The CloudWatch alarm state is still ALARM.
- **Probe delivery slip, or a lost invocation.** Slips beyond the tolerance above produce a "stopped reporting" ALARM. It is a false positive about the app, never a silent miss.

A drill run hit by any of these fails its objective and is recorded as failed. Bounding the relay's own wait is a candidate follow-up Issue and stays out of scope here.

## Estimated operating cost (criterion 17)
Assumptions: 4,380 scheduled invocations per month (every 10 minutes), arm64 128 MB at $0.0000133334 per GB-s, free tiers exhausted, no duplicate deliveries.
| Item | Estimate, healthy (about 711 s per run) | Estimate, every run at the 730 s timeout and every probe failing and logging |
| --- | --- | --- |
| Lambda compute | 389,272 GB-s → $5.19 | 399,675 GB-s → $5.33 |
| PutMetricData: 72 per run, single attempt, $0.01 per 1,000 | 315,360 → $3.15 | $3.15 |
| High-resolution alarm | $0.30 | $0.30 |
| Custom metric | $0.30 | $0.30 |
| Requests and EventBridge scheduled rule | < $0.01 | < $0.01 |
| Logs (≤ 200 B per failed probe, 14-day retention) | < $0.01 | ≈ $0.03 |
| **Total** | **≈ $8.95** | **≈ $9.12** |
| Shadow alarm (only between `probe` and `switch`) | +$0.30 prorated | +$0.30 → ≈ $9.42 |

- These are estimates, not a bound. EventBridge delivers at least once, and each duplicate delivery adds up to about $0.0019 (730 s of compute plus 72 writes). Target retries replace failed deliveries rather than add runs.
- About 30 duplicates a month would still stay under $10 even with the shadow alarm.
- The finops page records the estimate, and the operator checks Cost Explorer for the probe after the first full month.
- The removed Route 53 health check saves its own charge.

## Files to change and why
- `infra/pilot/probe_lambda/handler.py` (new): scheduling contract, classification, bounded write.
- `infra/pilot/test_probe_lambda.py` (new): unit tests.
- `infra/pilot/probe.tf` (new): the stage variable with validation and output, archive, log group, IAM, Lambda, async invoke config, EventBridge rule, target and permission, and the shadow alarm (`count` = 1 only in stage `probe` with the app on).
- `infra/pilot/observability.tf`: stage-conditional `unreachable` alarm, health check `count = 0` in `retire`, `depends_on` the probe, dashboard widget.
- `infra/pilot/tests/outage_probe.tftest.hcl` (new): one `run` per stage.
- `infra/chaos/test_outage_probe_tf.py`: **deleted, with the owner's approved exception**. Its still-valid tests move verbatim to `infra/chaos/test_fast_probe_tf.py` (new).
- `infra/chaos/probe_ready.py` and `infra/chaos/test_probe_ready.py` (new): stage gates.
- `infra/chaos/drill.py` and `infra/chaos/test_drill_full_outage.py` (new test file): full-outage mode.
- `.github/workflows/agent-checks.yml`: run the new unittest files and drop the deleted one.
- `docs/infra/chaos-drills.md`, `docs/infra/RUNBOOKS.md`, `docs/infra/finops.md`, `docs/HANDOFF.md`: documentation.

## Shared interfaces
- `probe_lambda/handler.py`:
  - `covered_slots(start: float, count: int = 72) -> list[float]` returns `floor10(start) + 10i`.
  - `classify(url, opener, timeout=5) -> tuple[bool, str]` returns `ok`, `http_<code>`, `timeout` or `error`, and never raises.
  - `handler(event, context, *, opener=None, cloudwatch=None, clock=time.time, sleep=time.sleep, environ=os.environ) -> dict` returns `{"probes", "failures", "skipped", "write_errors"}`. It uses `context.get_remaining_time_in_millis()` when present.
  - Environment: `PROBE_URL`, `METRIC_NAMESPACE`, `METRIC_NAME`, `METRIC_HOST`.
- Probe IAM policy, exactly two statements:
  - `cloudwatch:PutMetricData` on `*` with `StringEquals cloudwatch:namespace = "earsburning/Probe"`;
  - `logs:CreateLogStream` and `logs:PutLogEvents` on `"${log_group_arn}:*"`.
  - Documented limitation: no metric-name scoping exists for `PutMetricData`.
- `probe_ready.py --before {switch,retire} [--window MIN]`:
  - `MIN` must be ≥ 60 (`switch`) or ≥ 30 (`retire`), otherwise exit 2. There is no time-override option.
  - Python entry point `main(argv=None, aws=run_aws, clock=now)`. `aws` and `clock` are for tests only and are not reachable from the command line.
  - Read-only AWS CLI, a JSON verdict, exit 0 for pass, 1 for fail, 2 for bad arguments.
- Drill CLI: `drill.py full-outage [--hold N≥180] [--execute --confirm earsburning-prod]`.

## Risks and edge cases
1. **Alarm name reuse versus criterion 14.** The reviewer will judge it. Staging keeps one live alarm throughout.
2. **Criteria 9 and 10 wording.** With overlap, one slot can hold two probes. The proposed wording "slots" makes the criteria match the alarm exactly.
3. **CloudWatch evaluation lag on the newest bucket with missing-breaching.** It is undocumented. The shadow alarm measures it for at least 60 minutes, spanning six run overlaps, before the switch.
4. **us-east-1 Lambda or EventBridge failure, or a delivery slip beyond the tolerance,** produces a "stopped reporting" ALARM. That is never a silent miss, and the description names it.
5. **Stale tfvars** would plan a step backwards. The plan review catches it; the runbook requires the stage in the production tfvars.
6. **Drill restore failure** leaves production down. Both restores are always attempted, manual commands are printed and `restored = false`.
7. **Relay failure modes** can push one run past 120 s. The acceptance runs expose them; the relay stays out of scope.
8. **Code updates to the probe Lambda** take effect at the next firing. A running invocation finishes on the old code.
9. **Duplicate deliveries** raise the operating cost above the estimate. They are rare and small, and they are checked after the first month.

## Verification per criterion
| # | How |
| --- | --- |
| 1, 6, 7 | Live: two `full-outage --execute` runs after `switch`, recorded in #310: `injected`, Telegram receipt, difference ≤ 120 s, `outage_complete`, hold ≥ 180 s from `zero_running_at`. Offline drill tests listed in the drill card. |
| 2 | tftest: the probe is in us-east-1, the policy holds exactly the allowed actions and scopes, there is no secret access. |
| 3, 12 | Source test feeds the final description into relay `format_alarm` for OK and ALARM. Live: Telegram screenshots. |
| 4 | Alarm history over one production release after `switch` shows no ALARM. |
| 5, 13 | Empty diff for `alert_lambda`. The moved tests check the other alarm paths. Live: the ALARM message carries the summary. |
| 8, 16 | Probe unit tests: classification, cadence and late start. |
| 9, 10 | Probe unit tests: contiguous coverage across adjacent runs with delays, one datapoint per slot outside overlap. tftest: 3 of 3 with `Maximum`. |
| 11, 15 | tftest per stage: settings, missing-breaching, actions, shadow alarm without actions. Probe tests: delays (0, 130) and (0, 150) leave one and three empty slots. |
| 14 | tftest per stage (health check present in `probe` and `switch`, absent in `retire`). Gate tests: recent switch rejected, minimum windows enforced, no time override. Live: gate verdicts recorded in #310. |
| 17 | The finops estimate equals this cost table. |
| 18 | Doc review. |

Local checks:
- `terraform -chdir=infra/pilot test`
- `python3.12 -B -m unittest infra/pilot/test_alert_lambda.py infra/pilot/test_oncall_lambda.py infra/pilot/test_probe_lambda.py infra/chaos/test_drill.py infra/chaos/test_drill_probe.py infra/chaos/test_run_drills.py infra/chaos/test_fast_probe_tf.py infra/chaos/test_probe_ready.py infra/chaos/test_drill_full_outage.py`
