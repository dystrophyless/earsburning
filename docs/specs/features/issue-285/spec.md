## Goal

Platform on-call needs to learn within two minutes when production stops serving. In the 18 December 2026 drill, earsburning had a full outage of its only app task and no page went out. That gap is recorded in `docs/infra/postmortem-01.md`. The upstream-503 drill has a gap too. It checked only `/healthz`, so it never showed that a signed-in user's feed refresh keeps working while every external source fails.

After this work:
- An independent external probe checks the production app often enough that stopping the only app task should put an alarm in `ALARM` and send a Telegram message within two minutes of the stop.
- The upstream-503 drill proves, from a real signed-in refresh, that the app keeps serving when the upstream sources guarded by the fault switch fail (a partial upstream outage).
- Baseline app capacity is a configurable choice.
- The owner has one operator script and checklist. It runs both drills and collects the required artifacts: dashboard screenshots, an X-Ray trace, logs without PII, and SSL Labs grades for `app.`, `api.`, `dev.` and `obs.earsburning.app`.

The two-minute claim counts as proven only when a real drill run records both the alarm time and the Telegram receipt time.

## Acceptance criteria

- [ ] Terraform defines an HTTPS health check that probes `https://app.earsburning.app/healthz` every 10 seconds and marks the endpoint unhealthy after 3 consecutive failures.
- [ ] Terraform defines a CloudWatch alarm in `us-east-1` on that health check's status. It goes to `ALARM` when the check is unhealthy, treats missing data as breaching, and sends both ALARM and OK notifications.
- [ ] Notifications from the new alarm go through an SNS topic in `us-east-1` to the existing Telegram alert relay. Telegram receives them in the same format as the existing production alarms, with no new secret.
- [ ] The `us-east-1` provider alias is declared inside the track's files. Apart from adding the single line `mock_provider "aws" { alias = "us_east_1" }` to `infra/pilot/tests/fit_check.tftest.hcl` and to `infra/pilot/tests/model_drafts.tftest.hcl`, no other Terraform file changes and no existing assertion or run block changes.
- [ ] Like the existing production alarms, the health check, the new alarm and the `us-east-1` topic exist only while the app service is enabled.
- [ ] The existing `earsburning-prod-down` and `earsburning-prod-5xx` alarms keep their names and their current notification paths.
- [ ] `terraform fmt -check` and `terraform validate` pass for `infra/pilot`.
- [ ] A new variable `app_min_capacity` sets the autoscaling minimum. It defaults to 1, and setting it to 2 makes the minimum 2.
- [ ] `app_min_capacity` rejects values below 1 or above the autoscaling maximum (6), with a clear validation message.
- [ ] With `app_min_capacity` left at its default, the plan shows no capacity change from current production.
- [ ] The task-kill drill reads the history of both the new health-check alarm and `earsburning-prod-down`. For each alarm the result JSON records the first ALARM time, the OK time and the seconds from injection to ALARM.
- [ ] The task-kill result reports the two-minute objective as met only when the health-check alarm reaches ALARM within 120 seconds of injection. A later ALARM or no ALARM reports it as not met.
- [ ] The task-kill result has empty fields for the Telegram ALARM receipt time and the AI On-Call reply time, which the operator fills in from the phone. The script never fills them itself.
- [ ] During the upstream-503 hold, the drill signs in with a dedicated drill account. The account's credentials come only from operator environment variables.
- [ ] Still within the hold, the drill triggers a real feed refresh and records the HTTP status.
- [ ] The upstream-503 drill passes only when all three of these hold:
  - the refresh returns HTTP 200;
  - after the refresh finishes, the feed API returns HTTP 200 with a valid feed-level state (`ready`, `empty`, `stale` or `unavailable`, not `pending`);
  - `/earsburning/app` has a `source_failed` JSON event for every source the fault switch guards in production (Stack Exchange and Lemmy), timestamped no earlier than the drill's own refresh request and no later than the end of the hold plus a 120-second log-delay allowance.
- [ ] If any of those three checks fails, the upstream-503 drill still reverts to the original task definition, records which check failed, and exits non-zero.
- [ ] `upstream-503 --execute` refuses to start, before any AWS call, when the drill-account environment variables are missing. It names the missing variables but never shows their values.
- [ ] Drill credentials, session cookies and other auth material never appear in stdout, stderr or the result JSON.
- [ ] Log excerpts saved by the drill keep only the event name, source, reason and timestamp. They contain no email addresses or user identifiers.
- [ ] Dry-run stays the default for both drills. A dry run makes no AWS or HTTP calls and prints the updated plan, including the authenticated refresh and the log check.
- [ ] Offline unit tests in a new test file in `infra/chaos/` cover the auth, refresh, API and log checks, the 120-second objective, the missing-credentials refusal and revert-on-failure, using fakes and no network. The existing `infra/chaos/test_drill.py` passes unchanged.
- [ ] One operator entry point runs both drills in order, each in dry run by default. Each needs the explicit production confirmation, and the script stops after the first drill fails.
- [ ] The operator checklist states:
  - the planned outage window and the expected outage of about 1–3 minutes at `app_min_capacity=1`;
  - the announcement step;
  - the abort and recovery commands for each drill.
- [ ] The checklist lists every artifact to capture, each with the exact place to save it:
  - the Telegram ALARM and OK messages with their times;
  - the AI On-Call reply time;
  - CloudWatch `earsburning-prod` dashboard screenshots for the drill window, covering RED (rate, errors, duration) and USE (utilization, saturation, errors);
  - one end-to-end X-Ray trace of an app request;
  - a JSON log excerpt from `/earsburning/app` with no PII;
  - SSL Labs results for `app.`, `api.`, `dev.` and `obs.earsburning.app`.
- [ ] `docs/infra/chaos-drills.md` describes the new alarm, the authenticated upstream check and the operator script. Its results table gets pending rows that are filled only from real runs.
- [ ] `docs/infra/postmortem-01.md` records the follow-up as implemented and waiting for a verification drill. It does not claim the gap is closed until real drill evidence exists.
- [ ] The upstream-503 result and `docs/infra/chaos-drills.md` both state that the Hacker News source does not honour `EB_FAULT_UPSTREAM` today, so the drill proves partial-upstream degradation only. The docs recommend a follow-up Issue to make Hacker News honour the fault switch.
- [ ] `docs/infra/chaos-drills.md` and the task-kill result state that `objective_met` (alarm within 120 seconds) is necessary but not sufficient. The two-minute objective stays unproven until the operator records the Telegram ALARM receipt time.
- [ ] The drill signs in once and never retries the sign-in. A 401 or 429 response stops the remaining app checks immediately, while the hold and revert still run. The operator checklist warns that repeated failed sign-ins lock the drill account and gives the recovery steps. It also warns that the first `terraform apply` of the probe can send a false ALARM followed by OK, and says to apply off-peak before the drill.
- [ ] The upstream-503 fault revision sets `EB_FAULT_UPSTREAM=503` on every container that makes upstream calls (`app`, and `worker` when present) and on no other container. The revert returns the service to the original task definition, which has no fault variable in any container.
- [ ] The upstream-503 drill confirms that the fault revision is the task definition the service is running, both before the authenticated checks and at the end of the hold, and confirms that the original revision is running before it reports recovery. If ECS rolled back the fault revision or the revert did not take effect, the result names the revision actually running, recovery is not reported, the temporary revision is not deregistered, the manual revert command is printed and the drill exits non-zero.
- [ ] The upstream-503 drill refuses before registering anything when the original task definition already sets `EB_FAULT_UPSTREAM` in any container.

## Out of scope

- Applying Terraform to AWS, running drills in production and capturing real artifacts. The owner does these from the checklist.
- Changing the AI On-Call Responder (`oncall.tf`, `oncall_lambda/`) or setting a target for its reply time.
- Changing application code, including adding a new log field.
- Raising baseline production capacity, or raising a new DEV stand.
- CloudWatch Synthetics canaries.
- Editing `docs/HANDOFF.md` (Track F syncs it).

## Constraints

- Edit only `infra/pilot/observability.tf`, `infra/pilot/app_scaling.tf`, `infra/chaos/**`, `docs/infra/chaos-drills.md` and `docs/infra/postmortem-01.md`, plus the one-line aliased mock in `infra/pilot/tests/fit_check.tftest.hcl` and `infra/pilot/tests/model_drafts.tftest.hcl` (owner-approved exception to "never modify existing tests").
- Issue labels are `infra` and `security`. Follow the repository's Issue → branch → PR workflow.
- Keep the pinned AWS provider version. The new monitoring may add at most about $3 a month.
- Drill code uses the Python 3.11 standard library plus the AWS CLI, as now.
- Never fabricate metrics, screenshots, traces, logs, alarm times or SSL grades. Missing evidence stays visibly pending.
- No credentials, tokens, cookies or personal data in the repository, test fixtures, outputs or results. Drill results stay in the gitignored results folder.
- Repository text uses role names only and the lowercase brand name "earsburning".
