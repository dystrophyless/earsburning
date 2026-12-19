# ADR 0014. Detect app outages with a 10-second Lambda probe instead of a Route 53 health check

Status: Proposed. Issue #310. Supersedes the detection part of ADR 0008.

## Context
ADR 0008 alarmed on the Route 53 `HealthCheckStatus` metric. Route 53 publishes it only at one-minute resolution. The 2026-12-20 task-kill drill raised ALARM 186.6 s after the fault, after the site had already recovered. The owner requires a Telegram ALARM within 120 s of a full outage, with a detector outside the app's infrastructure, no new secret, the existing relay and format, and a cost of at most $10 a month. The owner chose a scheduled probe in us-east-1 that writes a high-resolution metric, alarmed on 10-second periods, with three consecutive failures and missing data treated as breaching.

## Decision
- A Lambda in us-east-1, invoked each minute by an EventBridge rule, probes `https://app.earsburning.app/healthz` every 10 s with a 5 s timeout and no redirects.
- After each probe it writes `earsburning/Probe` `AppHealthz` (`Host=app.earsburning.app`) at one-second storage resolution: 1 for success, 0 for failure.
- The existing alarm resource and name `earsburning-prod-unreachable` switch to this metric: `Maximum`, 10 s period, 3 of 3 datapoints, below 1, missing data breaching. It keeps the existing us-east-1 SNS topic and Telegram relay.
- The alarm description explains both states and never asserts a current failure.
- The Route 53 health check is removed in the same apply, after the alarm has switched.
- The probe may write only its own namespace and its own logs. It reads no secret.
- A `full-outage` drill (all tasks stopped, scaling suspended, hold ≥ 180 s, guaranteed restore) is the proof method. `task-kill` remains for single-task recovery.

## Alternatives
- **Keep Route 53 and retune.** Not possible: the metric has no sub-minute resolution.
- **CloudWatch Synthetics canary.** One-minute minimum, about $52 a month, still a 60 s alarm period.
- **Third-party uptime service.** It needs the Telegram bot token outside AWS, which is a new secret.
- **New alarm name alongside the old alarm.** It sends duplicate alerts during transition, needs a two-step apply and breaks the drill and its tests that use the existing name.
- **Lambda that pages Telegram directly.** It bypasses the relay, the on-call summary and the uniform alarm history the drill reads.

## Consequences
- Expected detection to Telegram is about 60–85 s, inside 120 s including the relay's 20 s on-call wait.
- Worst-case cost is about $7.70 a month, partly offset by the removed health check.
- The probe is a single location in us-east-1. A us-east-1 network or Lambda problem raises ALARM, since missing data counts as breaching. That is a possible false positive, never a silent miss.
- The first apply can send one false ALARM and OK. Apply off-peak.
- `infra/pilot` now owns Lambda code in two regions, and every tftest file still needs the aliased `us_east_1` mock (ADR 0008).
- The ADR 0008 offline test file that asserted the Route 53 check is retired, and its still-valid checks move to the new test file.
- The 120 s objective remains a claim until two recorded full-outage drills prove it.
