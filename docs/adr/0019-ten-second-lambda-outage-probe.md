# ADR 0019. Detect app outages with a 10-second Lambda probe instead of a Route 53 health check

Status: Proposed. Issue #310. Supersedes the detection part of ADR 0008.

## Context
ADR 0008 alarmed on Route 53 `HealthCheckStatus`, which is published only at one-minute resolution. The 2026-12-20 task-kill drill raised ALARM 186.6 s after the fault, after the site had already recovered.

The owner requires:
- a Telegram ALARM within 120 s of a full outage, proven by two drills;
- a detector outside the app's infrastructure;
- no new secret;
- the existing relay and message format;
- a cost of at most $10 a month.

The owner chose a scheduled probe in us-east-1 that writes a high-resolution metric, with a 10-second alarm, three consecutive failures and missing data treated as breaching. The new detector must be live before the old one is removed. EventBridge gives no precise delivery-time guarantee for scheduled rules.

## Decision
- **Probe.** A Lambda in us-east-1, fired every 10 minutes by an EventBridge cron rule, covers 72 consecutive 10-second wall-clock slots (720 s) starting with the slot that contains its start time.
  - Each probe starts inside its own slot: at the boundary, or after it when a late start or the previous probe delays it.
  - Later probes return to the absolute schedule within at most four slots.
  - Each probe has a 5 s timeout, no redirects, and one single-attempt datapoint written within 2 s to `earsburning/Probe` `AppHealthz` (`Host=app.earsburning.app`) at one-second resolution, timestamped inside its slot.
  - The 120 s overlap with the next run keeps coverage contiguous for delivery delay differences up to at least 110 s.
  - In the overlap, `Maximum` keeps duplicate probes of one slot from ever creating an ALARM.
- **Alarm.** The existing alarm `earsburning-prod-unreachable` keeps its name and topic and switches to this metric: `Maximum`, 10 s period, 3 of 3, below 1, missing data breaching. Its description covers both a failed host and a probe that stopped reporting. The relay is unchanged.
- **Staged rollout (completed)** ran through `outage_probe_stage`:
  - `probe` added the probe and an action-less shadow alarm.
  - `switch` moved the live alarm only after a read-only gate proved at least 60 minutes of clean data and shadow history, with the shadow configuration at least that old.
  - `retire` removed the Route 53 health check only after the live alarm's configuration was at least 30 minutes old and the alarm had stayed OK with full coverage for that whole time.
  - The gate enforced these minimum windows and always used the real current time.
  - The rollout finished on 21 Dec 2026. #353 then removed the variable and the gate script.
- **IAM.** The probe role may call only `cloudwatch:PutMetricData` (namespace condition `earsburning/Probe`) and write its own log group.
- **Proof.** A `full-outage` drill is the proof method:
  - it snapshots tasks and scaling, suspends scaling, scales to zero (the measurement start) and stops the snapshotted tasks;
  - it holds at least 180 s from the first zero-running observation and aborts if a task reappears;
  - it restores desired count and scaling in independent attempts and verifies both.
- **Acceptance.** The 120 s objective is accepted only from measured drill results. The timing model is an estimate.

## Alternatives
- **Keep Route 53 and retune.** There is no sub-minute resolution.
- **One-minute invocations of about 60 s each.** Any variation in delivery delay leaves gaps, and the overlap needed to absorb it pushes cost over $10.
- **CloudWatch Synthetics canary.** One-minute minimum, about $52 a month, still a 60 s alarm period.
- **Third-party uptime service.** It needs the Telegram token outside AWS, which is a new secret.
- **A new alarm name alongside the old one.** Duplicate pages and broken drill tooling. The shadow alarm gave the same evidence without actions.
- **A single apply ordered by `depends_on`.** It proves creation, not metric delivery.
- **Statistic `Minimum`.** In the overlap, one failed duplicate probe could mark a slot failed and help raise a false ALARM.
- **Changing the relay to bound its own wait.** The spec puts it out of scope. Its failure modes are documented and exposed by the drills.

## Consequences
- The estimated successful path is about 45–90 s from scale-down to Telegram. Relay failure modes can exceed 120 s: an on-call transport retry, a slow Telegram API, or a relay timeout with async retry. A run hit by one of them fails, and acceptance rests on the two measured runs.
- **Estimated operating cost** is about $8.95 a month healthy and about $9.12 with every run at its timeout (about $9.42 while the shadow alarm existed). Duplicate EventBridge deliveries add up to about $0.0019 each, so the actual cost is checked after the first month against the $10 ceiling.
- **Limitation.** `PutMetricData` cannot be scoped to a metric name. The probe role could write other metrics inside `earsburning/Probe`, but no other namespace.
- **"Stopped reporting" ALARMs.** A delivery slip beyond the tolerance, a lost invocation or a us-east-1 outage raises one. That is a false positive about the app, never a silent miss.
- Operators carried `outage_probe_stage` in the production tfvars until #353 removed it.
- The ADR 0008 offline test file is retired with the owner's exception, and its valid checks move verbatim.
- Every tftest file still needs the aliased `us_east_1` mock (ADR 0008).
