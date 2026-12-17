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

Production is the `earsburning-app` service behind the pilot ALB (#195). Terraform in `infra/pilot/observability.tf` creates the `earsburning-prod` CloudWatch dashboard, the alarms below and the alert path: alarm -> SNS topic `earsburning-prod-alerts` -> Lambda `earsburning-prod-alerts` -> the team Telegram bot. Alarms also notify on recovery (`OK`). All alarms use 60-second periods, so a breach reaches the phone in under two minutes after its evaluation window.

| SLO | Target | Alarm | Fires when |
| --- | --- | --- | --- |
| Availability | at least one healthy app target at all times; 99.5% monthly | `earsburning-prod-down` | `HealthyHostCount` minimum < 1 for 1 minute (missing data counts as down) |
| Errors | 5xx below 5% of requests | `earsburning-prod-5xx` | (target 5xx + ALB 5xx) / requests > 5% for 2 of 2 minutes |
| Latency | p95 `TargetResponseTime` at most 1 s | `earsburning-prod-p95-latency` | p95 > 1 s for 3 of 3 minutes |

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

**AI on-call hook.** Set the Terraform variable `oncall_hook_url` to an HTTPS endpoint of the read-only on-call responder. The Lambda POSTs `{"alarm": <CloudWatch alarm JSON>}` to it before alerting and appends the returned `summary` to the Telegram message. A failing or slow hook (20 s timeout) never blocks the alert.

**Respond.** For `earsburning-prod-down` follow the task crash and failed deploy runbooks above with the `earsburning-app` service and `/earsburning/app` logs. For 5xx or latency, find the failing paths and trace ids in the JSON logs, correlate with the last release and database connections, and roll back with the previous `app_release` if the release is the cause.

## Chaos drills

Controlled failure drills (task kill, upstream 503) with procedure, rollback and results: [chaos drills](chaos-drills.md).
