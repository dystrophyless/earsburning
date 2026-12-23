# Pilot incident runbooks

Use the Frankfurt (`eu-central-1`) pilot resources described in [pilot operations](pilot.md). The ECS cluster, service, ALB, target group and DynamoDB table are named `earsburning-pilot`. The application and ADOT collector are both essential containers. The ALB checks `/healthz` on port 8766, and the application's health check reads DynamoDB.

Record incident times in UTC, along with the last change, release and affected request paths. Inspect AWS through an authorized operator session. Keep invitation URLs, event payloads and raw logs in private incident records. For a rollback, have the operator review and apply a saved Terraform plan as described in [pilot operations](pilot.md). Verify that the plan preserves DNS, ACM validation, the DynamoDB table and state unless the incident requires a specifically reviewed change.

## 1. Task crash

- **Detect.** Check for a drop in ECS running tasks, ALB `HealthyHostCount`, public `/healthz` failures or elevated ALB 5xx. A crash at the one-task baseline can interrupt service until ECS replaces it.
- **Diagnose.** Inspect ECS service events and the stopped task's reason, container exit codes and health. Check both containers in `/earsburning/pilot` for startup errors, memory exhaustion or health timeouts. Check target health reasons and confirm the task security group allows ALB traffic on 8766. If replacements fail the same dependency check, follow the DynamoDB runbook below.
- **Recover.** Let ECS replace an isolated failed task. If the current release repeatedly crashes, use the failed deploy rollback below. Confirm that the service reaches its desired count, a replacement is healthy in the target group and the public health endpoint returns 200.

## 2. Failed deploy

- **Detect.** Check ECS deployment rollout state and events for failures, a replacement that remains unhealthy or an automatic rollback. Track healthy targets and the public health endpoint throughout the deployment.
- **Diagnose.** Compare the failed task definition and image digest with the last healthy revision. Review CodeBuild results, Trivy and ECR scan results, image pull permissions and container logs. Use target health reasons to distinguish a startup grace period from repeated readiness failures. The circuit breaker can roll back to an earlier completed deployment.
- **Roll back.** If ECS already reverted, confirm which revision is serving and reconcile Terraform's release input before applying again. Otherwise set `image_tag` to the previous known-good scanned source SHA-256, review and apply the resulting plan. Keep the prior healthy task serving while the replacement becomes ready. Verify ECS stability, the serving digest, ALB target health and public `/healthz`. Use the authorized QA procedure in [pilot operations](pilot.md) if event handling was affected.

## 3. Certificate or DNS problem

- **Detect.** Check public DNS and certificate verification for both `earsburning.app` and `www.earsburning.app`. Look for resolution failures, unexpected DNS answers, expiry or hostname errors, or redirects that miss the HTTPS apex. Use the requests in [TLS proof](tls-proof.md).
- **Diagnose.** Compare the registrar delegation with the four Route 53 nameservers. Compare authoritative answers with multiple recursive resolvers to identify stale caching. Verify both A aliases target the pilot ALB. In Frankfurt, check the ACM certificate status, names, expiry, renewal status and validation CNAMEs. Confirm that the HTTPS listener serves the intended certificate and that the host rules forward the apex and redirect www.
- **Roll back.** Revert a recent bad DNS record or listener change through a reviewed plan. If delegation was accidentally changed, restore the last working Route 53 nameservers at the registrar and allow caches to expire. For a certificate regression, restore the previous valid certificate if it is still available, or repair validation and wait for ACM issuance before switching. Preserve the validation CNAMEs. Recheck authoritative and recursive answers, verified TLS, redirects and public health.

## 4. DynamoDB errors

- **Detect.** Check for time-correlated `/healthz` failures, application 5xx and DynamoDB errors. A failed health read can make otherwise running tasks unhealthy. A healthy read alone only verifies the health path.
- **Diagnose.** Match the failing operation and error in the application logs with DynamoDB system errors or throttling. Check the table name, region, connectivity and task-role policy. The on-demand table permits the application to read the invitation and health partitions and write pilot or QA events through its scoped role. Inspect access-denied errors separately from expired invitations and duplicate event deliveries.
- **Recover.** Revert the bad application release or restore the last working table setting or scoped IAM policy from Terraform, depending on the cause. If data was corrupted, use point-in-time recovery to a separate table, verify the restored data privately and review a separate cutover plan. Preserve the original table for reconciliation. Verify healthy targets, then use the authorized QA procedure to check invitation reads and event writes without touching cohort data.

## 5. Cost spike

- **Detect.** Check the AWS bill or Cost Explorer daily by service and usage type for spend above the [FinOps baseline](finops.md). Use the pilot tags where billing supports them and allow for reporting lag.
- **Diagnose.** Compare task count and public IPv4 hours, ALB LCU usage and traffic, CloudWatch ingestion, DynamoDB requests and backups, and CodeBuild/ECR/S3 usage against the last normal period. Correlate the increase with releases, retries or an approved load window.
- **Recover.** End the triggering test or revert a release that drives excess requests or logging. Confirm target tracking returns the service toward one task when CPU drops. For a persistent compute spike, review a temporary capacity cap and restore it when traffic and health are stable. Terraform ignores direct changes to desired count, so use the managed scaling bounds for a lasting cap. Recheck task and target health, usage stabilizing and the next billing update. Retain data and state.

## Production SLOs and alerts

Production is the `earsburning-app` service behind the pilot ALB (#195). Terraform in `infra/pilot/observability.tf` creates the `earsburning-prod` CloudWatch dashboard and the regional alarms below. They use 60-second periods and send ALARM and OK through SNS topic `earsburning-prod-alerts` to Lambda `earsburning-prod-alerts` and the team Telegram bot. The external outage alarm uses 10-second periods after the switch described below.

| SLO | Target | Alarm | Fires when |
| --- | --- | --- | --- |
| Availability | at least one healthy app target at all times; 99.5% monthly | `earsburning-prod-down` | `HealthyHostCount` minimum < 1 for 1 minute (missing data counts as down) |
| Errors | 5xx below 5% of handled requests | `earsburning-prod-5xx` | (app 5xx + load-balancer 5xx) / (app responses plus load-balancer 5xx) > 5% for 2 of 2 minutes |
| Latency | p95 `TargetResponseTime` at most 1 s | `earsburning-prod-p95-latency` | p95 > 1 s for 3 of 3 minutes |

The load balancer is shared, so load-balancer 5xx for other sites on it also count towards the Errors rate. An administrator must apply the `earsburning-prod-5xx` alarm and the dashboard with Terraform, because the deploy workflow does not.

Alarms exist only while `app_release` is set. The dashboard shows requests per minute, p50/p95/p99 latency, 5xx counts and rate, healthy targets and running tasks, database connections and the app's own latency metric from ADOT.

**Logs and traces.** The app writes one JSON object per request to `/earsburning/app` with `ts`, `level`, `msg`, `trace_id`, `span_id`, `user_id` (a keyed hash, never the email), `method`, `path` (no query string), `status` and `duration_ms`. The trace id comes from the ALB's `X-Amzn-Trace-Id` or an incoming `traceparent`. The ADOT sidecar forwards spans to X-Ray and the `app_latency` metric to the `earsburning/App` namespace. To follow one request, open its trace in X-Ray, or query Logs Insights: `fields @timestamp, status, duration_ms, path | filter trace_id = "<id>"`.

**Set up the Telegram secret once.** Terraform creates only the empty secret container. With an operator session, write the existing bot's token and the team chat id without saving them in shell history or files:

```sh
read -rs BOT_TOKEN; read -r CHAT_ID
aws secretsmanager put-secret-value --region eu-central-1 --secret-id earsburning-alerts-telegram \
  --secret-string "$(printf '{"bot_token":"%s","chat_id":"%s"}' "$BOT_TOKEN" "$CHAT_ID")"
unset BOT_TOKEN CHAT_ID
```

**Send a test alert.** Force an alarm state; CloudWatch returns it to the real state at the next evaluation, which also sends an `OK` message:

```sh
aws cloudwatch set-alarm-state --region eu-central-1 --alarm-name earsburning-prod-5xx \
  --state-value ALARM --state-reason "Test alert from the runbook"
```

If no message arrives within two minutes, check the Lambda's `/aws/lambda/earsburning-prod-alerts` log group for secret or Telegram errors, then the SNS subscription.

**AI on-call hook.** Keep the Terraform variable `oncall_hook_url` empty in production. The optional HTTP fallback runs only when the relay's `ONCALL_HOOK_URL` is set and can delay Telegram delivery. Production uses the direct Lambda invocation described below.

**Respond.** For `earsburning-prod-down` follow the task crash and failed deploy runbooks above with the `earsburning-app` service and `/earsburning/app` logs. For 5xx or latency, find the failing paths and trace ids in the JSON logs, correlate with the last release and database connections, and roll back with the previous `app_release` if the release is the cause.

**AI on-call responder (#208).** Lambda `earsburning-prod-oncall` (`infra/pilot/oncall.tf`, code in `infra/pilot/oncall_lambda/handler.py`) is invoked by the alert Lambda for every alarm notification (`ONCALL_FUNCTION`; `ONCALL_HOOK_URL` remains as a fallback). Within about 17 seconds it reads the last 15 minutes of evidence: Logs Insights on `/earsburning/app` (top errors, 5xx paths, slow requests with trace ids), X-Ray slow and faulty trace summaries, the alarm metric, the ECS service deployments with the release SHA from the task definition image tag, and the last five commits on `main` from the public GitHub API. Emails, tokens, cookies, long hex or base64 strings and query strings are redacted before any model call. If the Terraform variable `oncall_model_secret_arn` points to a secret with JSON `{"model_id": "...", "key": "...", "url": "<optional>"}`, the model returns a packet (suspected root cause, affected endpoint, recent commit summary, recommended rollback or fix, confidence); otherwise the Telegram message carries a deterministic evidence summary. The summary is capped at about 1500 characters and a failed responder never blocks the alert.

*Read-only scope.* The role may only run `logs:StartQuery`, `GetQueryResults` and `FilterLogEvents` on the app log group, `xray:GetTraceSummaries` and `BatchGetTraces`, `cloudwatch:GetMetricData` and `DescribeAlarms`, `ecs:DescribeServices` and `DescribeTaskDefinition`, `secretsmanager:GetSecretValue` on the optional model secret, and write its own log stream. It never rolls back or changes anything; the operator decides from the recommendation. A unit test fails if a write verb appears in its policy.

*Trigger a test diagnosis.* Invoke the responder directly with a sample alarm:

```sh
aws lambda invoke --region eu-central-1 --function-name earsburning-prod-oncall \
  --cli-binary-format raw-in-base64-out \
  --payload '{"alarm": {"AlarmName": "earsburning-prod-5xx", "NewStateValue": "ALARM"}}' out.json && cat out.json
```

Or run the full path with the `aws cloudwatch set-alarm-state` command above and look for the `On-call summary:` section in Telegram. If it is missing, read `/aws/lambda/earsburning-prod-oncall` for a timeout or permission error.

### External outage probe rollout

Once switched, `earsburning-prod-unreachable` in `us-east-1` uses the [external 10-second probe](chaos-drills.md#external-outage-detector). **ALARM** means the app host is unreachable or unmonitored because the probe stopped reporting. Check the public health endpoint and ECS/ALB health, then check `AppHealthz` coverage and the probe Lambda's errors, throttles and logs. **OK** means probes succeed. Both states go through `earsburning-prod-alerts-us-east-1` to the existing Telegram relay. The alarm description labels the possible states, so the recovery message describes success without claiming an active outage.

After merge, the Platform, SRE & Load Lead sets `outage_probe_stage` in the production tfvars used by the production deploy workflow. Keep the active value in those inputs, including `retire` after rollout. Use a reviewed administrator plan and apply for each stage. Routine production deploys target app resources and do not advance these stages. Review the saved plan for the expected changes below and investigate any other resource change before applying.

| Stage | Gate and expected plan | Verify after apply |
| --- | --- | --- |
| `probe` (default) | Plan only creations for the probe Lambda, schedule, permissions, log group and `earsburning-prod-unreachable-shadow`. The shadow has the final settings with no actions. The live alarm and Route 53 health check remain in place. | Wait at least 60 minutes before gating `switch`. |
| `switch` | Run `python infra/chaos/probe_ready.py --before switch` and apply within 10 minutes of a pass. The plan updates `aws_cloudwatch_metric_alarm.unreachable` in place, repoints the dashboard widget, removes the shadow alarm and keeps the Route 53 health check. | Confirm the live alarm uses the probe metric and is OK. Allow at least 30 minutes on the new configuration before gating `retire`. |
| `retire` | Run `python infra/chaos/probe_ready.py --before retire` and apply within 10 minutes of a pass. The plan removes `aws_route53_health_check.app` and keeps the live alarm on the probe. | Confirm the retired check is absent from `aws route53 list-health-checks` and the live alarm is OK. |

Run the gate from the repository root with an authorized read-only AWS CLI session. It uses the real current time. The optional `--window MIN` can extend the default window of 60 minutes for `switch` (shadow alarm) or 30 minutes for `retire` (live alarm). The gated alarm's configuration must have been in place for that whole window and must match the new probe settings. The gate requires uninterrupted OK for the whole window. It checks that the alarm is currently OK and rejects any state transition in the window. It also requires every 10 s bucket to have `Maximum=1` with the newest bucket at most 30 s old, zero probe Lambda errors or throttles, and the relay's `ONCALL_HOOK_URL` to be empty. Keep each passing gate verdict with the rollout record in #310.

For rollback, set the production tfvars to the previous stage, review and apply the reverse plan, then verify that the live alarm is OK and uses the expected metric. From `retire`, return to `switch` to recreate the Route 53 check while the live alarm still uses the probe. Verify that the recreated check is healthy before returning to `probe` if needed.

After `switch`, record the start and completion times in UTC for one normal rolling release. Inspect the live alarm's state history across that interval, then record the release SHA, the UTC window and whether there were any ALARM transitions in #310. Run the release and full-outage drills in separate windows so the alarm history can be attributed to each event.

```sh
aws cloudwatch describe-alarm-history --region us-east-1 \
  --alarm-name earsburning-prod-unreachable --history-item-type StateUpdate \
  --start-date '<release-start-UTC>' --end-date '<release-completion-UTC>'
```

## Chaos drills

See procedures, rollback and results for the task-kill, upstream-503 and full-outage drills. [Chaos drills](chaos-drills.md)

## X, Threads, LinkedIn and G2 through Monid

Issue #239 (replacing the official APIs of #192 and #212). The code collects these sources on a shared schedule: one round-robin queue per source in PostgreSQL, and every call is charged to the same Monid daily budget as Reddit (`monid_daily_usd`, default $2). Production collects none of them until `social_sources` is set.

Enable:

1. Set the value of `earsburning/prod/monid-key` (see Reddit below). One key serves every Monid source.
2. Apply `infra/pilot` with `social_sources`, a comma-separated list of `x`, `threads`, `linkedin` and `g2` (for example `"x,threads,linkedin,g2"`). Roll out a release that contains #239 and migration `0002`. G2 reads the competitors of confirmed profiles.

Alarms go to the production alert topic:

| Alarm | Meaning | Action |
| --- | --- | --- |
| `earsburning-prod-source_secret_missing` | A Monid source is enabled and the key is unreadable at startup. Other sources continue to refresh. | Check the secret value and task role access. |
| `earsburning-prod-monid_key_rejected` | A Monid source has a missing or rejected key and retains its previous results. | Check the key in the Monid console and replace the secret. |
| `earsburning-prod-monid_daily_budget_reached` | A request could not fit the shared UTC daily budget, or Monid's wallet rejected it. The event is logged once per database per UTC day. Hacker News, Stack Exchange and Lemmy continue. | Check the wallet and `monid_daily_usd`. The database budget resets at 00:00 UTC. |

Status: `python -m discover --source-status --db "$EB_DATABASE_URL"` in a one-off task prints each source's last success and last error.

Disable: set `social_sources = ""` and apply. Posts already collected stay in the feeds.

## Reddit through Monid

Issues #187 and #230. Reddit posts come from Monid, a paid data marketplace: each community's newest posts every 15 minutes and Reddit-wide searches at most hourly. Spending is counted per UTC day in the database and stops at `monid_daily_usd` (default $2, shared with the sources above) across every task. Neither environment collects Reddit until it is enabled.

DEV first:

1. Set the value of `earsburning/dev/monid-key` to the Monid API key as a plain string, out of band and never in a logged command line.
2. Apply `infra/standing` with `reddit` added to `sources` (for example `sources = "hn,reddit"`) and, if needed, `monid_daily_usd`. The web container runs the Reddit collector because DEV has no work queue.
3. Check after 15 minutes with `python -m discover.reddit_collect status --db <DEV database>`: each confirmed product shows `state` `ready` and `source` `monid`, and `sources` shows `monid` `ready`. In the logs, `reddit provider key fault reason=key_missing` means the secret is empty or unreadable, and `reddit provider paused reason=daily_limit` means the daily limit cannot fit the next request. The info lines are confirmed visible only in the production worker, so on DEV check the `monid:hold` row in the status output (see Pauses and key faults below).

Production, after the first production release:

1. Set the value of `earsburning/prod/monid-key` the same way.
2. Apply `infra/pilot` with `reddit_enabled = true` and, if needed, `monid_daily_usd`. Collection sources then include `reddit`; the SQS worker runs the Reddit collector and refreshes each product whose posts changed. The web container does not collect Reddit when a queue is configured.
3. Run the same status check in a one-off task.

Pauses and key faults (Issue #350). The scheduler logs these lines only when the state changes, and the state survives restarts:

| Log line | Level | When checking resumes |
| --- | --- | --- |
| `reddit provider paused reason=limit_zero` | Info | Once a higher `monid_daily_usd` is deployed. |
| `reddit provider paused reason=daily_limit` | Info | At 00:00 UTC, or once a raised limit is deployed. |
| `reddit provider paused reason=wallet_empty` | Info | One check at most every hour. |
| `reddit provider key fault reason=key_missing` or `reason=key_rejected` | Warning | One check at most every hour. |
| `reddit provider resumed previous=<cause>` | Info | Collection has resumed. |

The scheduler no longer writes `reddit request failed source=monid reason=key` or `reason=budget` for a pause or key fault. The manual `once` command still does, and it also shows the AWS lookup error type.

While a hold is active, `python -m discover.reddit_collect status --db <database>` also prints a `monid:hold` source row. Its `failures` value is the daily limit in micro-dollars, not a count.

When Reddit is a source, `monid_key_rejected` is raised at most once per UTC day across startup and collection. If the database cannot record the claim, the log shows `monid key alert claim failed` instead, and the event is raised after the next successful claim. `source_secret_missing` is still raised on every start. Social sources are unchanged.

After a release, the production worker log must show no `AmbiguousColumn` warnings for one hour.

Disable: remove `reddit` from `sources` or set `reddit_enabled = false` and apply. Posts already collected stay in the feeds. To pause spending without an apply, set `monid_daily_usd` to 0.
