# Production chaos drills

These drills test ECS recovery, Telegram delivery during a full app outage and the signed-in feed during a partial upstream outage (#207, #285, #310).

## External outage detector

The `earsburning-prod-app-probe` Lambda in `us-east-1` checks the public `https://app.earsburning.app/healthz` endpoint from outside the app infrastructure, using a 5 s timeout and no credentials. A 2xx response records 1. A timeout, connection error or any other HTTP status, including a redirect, records 0. Each result goes to the high-resolution CloudWatch metric `earsburning/Probe` / `AppHealthz` with `Host=app.earsburning.app`, timestamped at the start of the probe.

EventBridge fires every 10 minutes. Each run covers 72 consecutive 10 s UTC slots, starting in the slot that contains its start time. A late start catches up to the absolute slot boundaries within four slots under the configured probe and write timeouts. The 720 s coverage gives 120 s of overlap on schedule and tolerates at least 110 s of additional delivery delay between consecutive runs without leaving a gap.

After the [rollout switches the live alarm](RUNBOOKS.md#external-outage-probe-rollout), `earsburning-prod-unreachable` evaluates `Maximum < 1` over 10 s periods, with 3 of 3 periods required and missing data treated as breaching. In an overlap, any success makes the slot healthy. Three consecutive failed or missing slots can raise ALARM. Missing reports can page even when the app is healthy. ALARM and OK go through `earsburning-prod-alerts-us-east-1` to the existing Telegram relay.

## Drill 1. Task kill

- **Hypothesis.** When a running `earsburning-app` task stops, ECS starts a replacement and the service is healthy again in under 5 minutes.
- **Blast radius.** Expect a full app outage during replacement (about 1 to 3 minutes at `app_min_capacity=1`). State stays in RDS and SQS.
- **Procedure.** The drill stops one running task and waits for the service and ALB targets to recover. It reads the histories of `earsburning-prod-unreachable` and `earsburning-prod-down`. The result JSON records the first ALARM time, OK time and seconds from injection to ALARM for each.

## Drill 2. Upstream 503

### Drill account

Create the drill account once through normal sign-up with a dedicated mailbox and verify it. Export `EB_DRILL_EMAIL` and `EB_DRILL_PASSWORD` only in the operator shell. Never commit or paste their values. You can optionally set `EB_DRILL_BASE_URL` in the same shell to override the default `https://app.earsburning.app`. Use HTTPS.

The drill signs in once without retrying. A 401 (wrong credentials) or 429 (locked account) stops the remaining app checks. The hold and revert still run. Repeated failed sign-ins lock the account. Follow the checklist for recovery.

### Mechanism and blast radius

Before registering anything, the drill checks every container in the original task definition and refuses if any already sets `EB_FAULT_UPSTREAM`. The temporary revision sets `EB_FAULT_UPSTREAM=503` on `app` and on `worker` when present. In production, `app` only queues refreshes through `QUEUE_URL`, and `worker` runs collection.

The ECS deployment circuit breaker can roll back a deployment without returning an error. The drill verifies that the fault revision is serving before the authenticated checks and again after the hold. Expect one rolling deployment each way and degraded collection for all users during the hold. The fault can stay active while the drill waits for log evidence after the hold.

Once the temporary revision is registered, the drill always attempts to revert in a `finally` block. It confirms the original revision is serving before reporting recovery or deregistering the temporary revision. If restoration is unconfirmed, the result records `restored=false` and the running revision. The drill keeps the temporary revision, prints `RESTORE NOT CONFIRMED` with the manual revert command, and exits 1. If the script dies before reverting, use the original ARN printed at startup to run the upstream recovery command in the checklist.

### Hypothesis

With the fault set, Stack Exchange and Lemmy calls guarded by `discover/live.py` return HTTP 503 and log `source_failed` after the drill's refresh. The app keeps serving. Refresh returns HTTP 200, the feed API returns HTTP 200 with a valid feed state, and `earsburning-prod-5xx` stays OK.

Hacker News (`discover/feed.py`) does not honour `EB_FAULT_UPSTREAM` today and keeps collecting. The drill proves only partial upstream degradation. Reddit is guarded and is enabled only with `reddit_enabled`. Open a follow-up Issue to make Hacker News honour the fault switch.

### Checks

| Check | Pass condition |
| --- | --- |
| `fault_revision_serving` | The healthy service is running the fault revision in a single deployment before the authenticated checks and again after the hold. |
| `login` | The dedicated drill account signs in successfully on its single attempt. |
| `refresh_200` | The authenticated refresh returns HTTP 200. |
| `feed_state_valid` | After the refresh finishes, the feed API returns HTTP 200 with feed state `ready`, `empty`, `stale` or `unavailable`. |
| `log_source_failed` | `/earsburning/app` contains a `source_failed` event for each of Stack Exchange and Lemmy within the log window. |
| `original_revision_restored` | The healthy service is running the original revision in a single deployment after the revert. |

The log window starts at the drill's own refresh request and ends at the end of the hold plus 120 seconds of log delay. Another user's refresh in that window can also produce a matching event. The drill exits 1 if any check fails and still attempts the revert. The drill records the 5xx alarm history alongside the six checks.

## Drill 3. Full outage

The Platform, SRE & Load Lead runs this drill in an announced window after completing stage `switch`. Use Python 3.11+ and an authorized AWS CLI session with permission to read and update the ECS service and its scalable target, stop app tasks, read target health and read the probe alarm and its history.

```sh
python infra/chaos/drill.py full-outage
python infra/chaos/drill.py full-outage --hold 180 --execute --confirm earsburning-prod
```

1. Review the dry run. On execution, preflight requires a healthy service and the live alarm on `earsburning/Probe`. The drill snapshots desired count, scalable-target min/max and suspension state, and every running app task ARN.
2. The drill suspends dynamic scale-in, dynamic scale-out and scheduled scaling. It requests desired count zero and records `injected` at the start of that call. It then stops every task from the snapshot.
3. The drill waits up to 300 s to observe zero running and zero pending tasks. The hold begins at that first observation, `zero_running_at`. Hold for at least 180 s. The drill checks every 10 s and aborts if a running or pending task appears. It reads the probe alarm history during the hold.
4. On completion or failure, the drill independently attempts to restore the original desired count and scaling configuration. It reads back both and waits for service health. Require `restored=true` before another run. If restoration fails, use the printed manual restore commands and confirm the original settings, healthy targets and public `/healthz`.

### Measure Telegram delivery

Run twice and record each result in [Issue #310](https://github.com/dystrophyless/earsburning/issues/310). Use UTC for `injected`, `zero_running_at` and the Telegram receipt. Capture the actual receipt of the matching `earsburning-prod-unreachable` ALARM in the team chat with seconds precision, and fill in `telegram_alarm_received` in the full-outage result JSON under `infra/chaos/results/`. Record the elapsed seconds from `injected` to that receipt, along with `outage_complete`, the hold duration and restoration. Save the recovery OK message and confirm it describes successful probes. Capture the ALARM's on-call summary when present.

Both runs must show a complete outage held for at least 180 s and Telegram receipt within 120 s of `injected`. The result's `seconds_to_alarm` and `objective_met` use the CloudWatch transition time. Acceptance uses the measured Telegram receipt.

Record a run as failed when delivery is missing or late. An on-call invoke transport error can consume the relay's 45 s Lambda timeout through a retry. A slow or failing Telegram API, an enabled HTTP hook fallback (up to about 40 s extra), or a relay failure or timeout followed by asynchronous retries can also cause late or missing delivery.

## Running task-kill and upstream-503 together

Use `infra/chaos/run_drills.py` with Python 3.11+ and the AWS CLI. The operator session needs ECS write access and read access to ELB, CloudWatch and CloudWatch Logs. ECS and the app logs are in `eu-central-1`. The probe alarm is in `us-east-1`.

```sh
python infra/chaos/run_drills.py
python infra/chaos/run_drills.py --execute --confirm earsburning-prod
```

Dry run is the default. It prints the checklist and both plans without making AWS or HTTP calls. Execution requires the confirmation shown above. Preflight prints the AWS account ID, checks that both required drill-account variables are set, and checks that the probe alarm exists. Before injecting either failure, the drill requires an `ACTIVE` service with running count equal to desired count, a single deployment and healthy ALB targets.

The entry point runs task-kill followed by upstream-503 and stops on the first non-zero exit. Use `--hold` to change the upstream hold from its 300-second default. The result JSON files and an unchecked copy of the [production drill checklist](#production-drill-checklist) go in a UTC-stamped directory under the gitignored `infra/chaos/results/`.

## Results

| Drill | Start | Injected | Alert (ALARM) | Recovered | Alert ref | Objective / checks passed |
| --- | --- | --- | --- | --- | --- | --- |
| task-kill | 2026-12-18 17:46:48 UTC | 17:46:59 | None | 17:48:39 | [Missed alarm](postmortem-01.md) | — |
| upstream-503 | 2026-12-18 17:52:03 UTC | 17:52:26 | None | 18:01:03 | 5xx history | — |
| task-kill (probe, #285) | pending | pending | pending | pending | pending | pending |
| upstream-503 (authenticated, #285) | pending | pending | pending | pending | pending | pending |

The 120-second hold used app revision 4. During its completed deployment the app host returned HTTP 200 on /healthz. The script reported reverted=true and ECS confirmed revision 3 COMPLETED. No authenticated refresh or source failure log was captured, so the end-user degradation hypothesis remains open.

Fill the pending rows from real runs. For task-kill, record service recovery and the alarm history. For upstream-503, use the six checks in the result JSON.

| Full-outage run (#310) | `injected` (UTC) | `zero_running_at` (UTC) | Hold / complete | Telegram ALARM received (UTC) | Receipt minus `injected` (s) | Restored | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | pending | pending | pending | pending | pending | pending | pending |
| 2 | pending | pending | pending | pending | pending | pending | pending |

# Production drill checklist

## Before

- [ ] For full-outage, complete stage `switch` and confirm the live alarm uses the probe metric and is OK before starting.
- [ ] Announce the planned window to the team and run off-peak. At `app_min_capacity=1`, task-kill can interrupt service for about 1–3 minutes. Full-outage holds the service down for at least 180 s plus time to stop tasks and recover. Upstream-503 degrades collection while the fault is held on the `app` and `worker` containers.
- [ ] Confirm the drill-account password once in the browser. Never retry failed sign-ins. Repeated failures can lock the account.

## Abort and recovery

- [ ] Task-kill. Run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --force-new-deployment`.
- [ ] Full-outage. Restore both desired count and scaling using the snapshot values and commands printed by the drill. Verify the scalable-target settings, healthy ECS service and public health endpoint.
- [ ] Upstream-503. Run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original ARN from the result JSON>`, then `aws ecs describe-services --cluster earsburning-pilot --services earsburning-app`. Confirm that `taskDefinition` equals the original ARN and there is a single deployment.
- [ ] If the drill printed `RESTORE NOT CONFIRMED` (`restored=false` in the result), run the printed command and confirm the original revision as above. Only then run `aws ecs deregister-task-definition --task-definition <fault_task_definition from the result>`.
- [ ] Locked drill account (429). Wait for the lock to expire, check the password, then rerun once. Do not retry in a loop.

## Artifacts

Save each file alongside `CHECKLIST.md` in the run directory.

- [ ] `telegram-alarm.png` and `telegram-ok.png` with receipt times. For full-outage, record the ALARM receipt in the full-outage result's `telegram_alarm_received` and compare it with `injected`.
- [ ] `oncall-reply.txt` with the AI On-Call reply and its receipt time. Record the time in the task-kill result's `oncall_reply_received`.
- [ ] `dashboard-red.png` and `dashboard-use.png` from the `earsburning-prod` dashboard for the drill window. Capture rate, errors and duration for RED and utilization, saturation and errors for USE.
- [ ] `xray-trace.png` and `xray-trace-id.txt` for one end-to-end app request. Find the trace with `aws xray get-trace-summaries --start-time <start> --end-time <end> --filter-expression 'service("earsburning-app")' --region eu-central-1`.
- [ ] `app-log-excerpt.json` from `/earsburning/app`. Run the Logs Insights query `fields @timestamp, eb_event, source, reason | filter eb_event = "source_failed"` for the drill window. Exclude `@message` and personal data.
- [ ] `ssllabs-app.png` from https://www.ssllabs.com/ssltest/analyze.html?d=app.earsburning.app&hideResults=on
- [ ] `ssllabs-api.png` from https://www.ssllabs.com/ssltest/analyze.html?d=api.earsburning.app&hideResults=on
- [ ] `ssllabs-dev.png` from https://www.ssllabs.com/ssltest/analyze.html?d=dev.earsburning.app&hideResults=on
- [ ] `ssllabs-obs.png` from https://www.ssllabs.com/ssltest/analyze.html?d=obs.earsburning.app&hideResults=on
