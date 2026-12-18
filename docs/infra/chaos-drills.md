# Production chaos drills

Two controlled failures prove self-healing and the phone alert path (#207). The script is `infra/chaos/drill.py` (Python 3.11+, AWS CLI, no other dependencies). Run it from an operator session with write access to ECS and read access to ELB and CloudWatch, in region `eu-central-1`.

```sh
python infra/chaos/drill.py task-kill                 # dry run: prints the plan, no AWS calls
python infra/chaos/drill.py task-kill --execute --confirm earsburning-prod
python infra/chaos/drill.py upstream-503 --execute --confirm earsburning-prod [--hold 300]
```

Safety checks: dry run is the default; `--execute` needs `--confirm earsburning-prod`; the drill refuses to start unless the service is `ACTIVE`, running equals desired, there is a single deployment and every ALB target is healthy; the upstream drill always attempts its revert in a `finally` block. Each run writes a JSON result (start, injected, ALARM time, OK time, recovered, alarm history summary) to `infra/chaos/results/` (gitignored) and prints a markdown row for the table below.

## Drill 1: task kill

- **Hypothesis.** Stopping the only running `earsburning-app` task makes ECS start a replacement. The service is healthy again in under 5 minutes, `earsburning-prod-down` goes to ALARM and a Telegram message arrives within 2 minutes of the breach, and an OK message follows on recovery.
- **Blast radius.** Full app outage for the replacement time (about 1 to 3 minutes). No data loss: state is in RDS and SQS. Run outside peak hours and announce it to the team.
- **Procedure.** Dry run, then `--execute`. The script stops one RUNNING task, polls until the service and ALB target are healthy, then reads `earsburning-prod-down` history.
- **Abort and rollback.** Nothing to revert. If the service has not recovered after 10 minutes, run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --force-new-deployment` and follow the runbook "Task crash".

## Drill 2: upstream 503

- **Hypothesis.** When every external source (Reddit, Stack Exchange, Lemmy through `discover/live.py` and `discover/reddit.py`) returns HTTP 503, collection reports the source as unavailable after its retries, the app keeps serving its feed and pages with HTTP 200, and `earsburning-prod-5xx` stays OK. An alarm here would show missing graceful degradation.
- **Mechanism.** `discover/fault.py` makes the HTTP opener raise a 503 while the task environment variable `EB_FAULT_UPSTREAM=503` is set. It is read on every request and only that exact value enables it; it is unset in normal task definitions. The script registers a temporary task definition revision with the variable on container `app`, rolls the service onto it, holds for `--hold` seconds (default 300), then points the service back at the original revision and deregisters the temporary one. No ECS Exec is needed.
- **Blast radius.** One rolling deployment each way (a short blip with a single task) plus degraded collection for the hold window. Reads and sign-in are unaffected.
- **Abort and rollback.** Ctrl-C triggers the revert. If the script dies, run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original ARN printed at start or in the result JSON>`. Confirm with `aws ecs describe-services` that the service uses the original revision.
- **During the hold.** Trigger a collection from the app (onboarding or refresh) and confirm the UI shows the source as unavailable rather than failing.

## Evidence to capture

1. Telegram screenshot of the `ALARM` and `OK` messages with their timestamps (task kill).
2. The `earsburning-prod` dashboard for the drill window: healthy targets dropping to 0 and returning, running tasks, 5xx.
3. The result JSON, the alarm history item (`aws cloudwatch describe-alarm-history`) and the AI on-call diagnosis message for the task kill.
4. For the upstream drill, a log excerpt from `/earsburning/app` showing the source unavailable messages and HTTP 200 responses.

## Results

| Drill | Start | Injected | Alert (ALARM) | Recovered | Alert ref |
| --- | --- | --- | --- | --- | --- |
| task-kill | 2026-12-18 17:46:48 UTC | 17:46:59 | None | 17:48:39 | [Missed alarm](postmortem-01.md) |
| upstream-503 | 2026-12-18 17:52:03 UTC | 17:52:26 | None | 18:01:03 | 5xx history |

The 120-second hold used app revision 4. During its completed deployment the app host returned HTTP 200 on /healthz. The script reported reverted=true and ECS confirmed revision 3 COMPLETED. No authenticated refresh or source failure log was captured, so the end-user degradation hypothesis remains open.
