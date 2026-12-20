# ADR 0014. Detect app outages with a 10-second Lambda probe instead of a Route 53 health check

Status: Proposed. Issue #310. Supersedes the detection part of ADR 0008.

## Context
ADR 0008 alarmed on Route 53 `HealthCheckStatus`, which is published only at one-minute resolution. The 2026-12-20 task-kill drill raised ALARM 186.6 s after the fault, after the site had already recovered. The owner requires:
- a Telegram ALARM within 120 s of a full outage;
- a detector outside the app's infrastructure;
- no new secret;
- the existing relay and message format;
- a cost of at most $10 a month.

The owner chose a scheduled probe in us-east-1 that writes a high-resolution metric, with a 10-second alarm, three consecutive failures and missing data treated as breaching. The new detector must be live before the old one is removed.

## Decision
- **Probe.** A Lambda in us-east-1, fired every minute by an EventBridge cron rule with no retries, probes `https://app.earsburning.app/healthz` once per 10-second wall-clock slot (5 s timeout, no redirects).
  - An invocation owns the six slots of minute `floor((start + 10) / 60)`. It skips slots already over and never writes two datapoints for one slot.
  - Each probe writes one datapoint to `earsburning/Probe` `AppHealthz` (`Host=app.earsburning.app`) at one-second storage resolution, timestamped inside its slot. Writes are single-attempt and bounded to 2 s.
- **Alarm.** The existing alarm `earsburning-prod-unreachable` keeps its name and us-east-1 topic and switches to this metric: `Maximum`, 10 s period, 3 of 3, below 1, missing data breaching. Its description explains both states and never asserts a current failure. The relay is unchanged.
- **Staged rollout.** It is controlled by `outage_probe_stage`:
  - `probe` adds the probe and an action-less shadow alarm;
  - `switch` moves the live alarm after a read-only gate proves 60 minutes of fresh, gap-free healthy data and a clean shadow history;
  - `retire` removes the Route 53 health check after the live alarm has stayed OK for 30 minutes.
- **IAM.** The probe role may call only `cloudwatch:PutMetricData` (namespace condition `earsburning/Probe`) and write its own log group.
- **Proof.** A `full-outage` drill is the proof method:
  - it snapshots tasks and scaling, suspends scaling, scales to zero and stops the snapshotted tasks;
  - it holds ≥ 180 s from the first zero-running observation and aborts if a task reappears;
  - it restores desired count and scaling in two independent attempts and verifies both.

## Alternatives
- **Keep Route 53 and retune.** Not possible: there is no sub-minute resolution.
- **CloudWatch Synthetics canary.** One-minute minimum, about $52 a month, and still a 60 s alarm period.
- **Third-party uptime service.** It needs the Telegram token outside AWS, which is a new secret.
- **A new alarm name alongside the old one.** Duplicate pages during transition and broken drill tooling. The shadow alarm gives the same evidence without actions.
- **A single apply with Terraform `depends_on`.** It proves resource creation, not metric delivery, and risks a false ALARM on the live alarm.
- **Statistic `Minimum` or `SampleCount`-based rules.** With slot ownership there is one probe per slot. On a rare duplicate delivery, `Maximum` can only delay an alarm, while `Minimum` could raise one from a single failed probe.

## Consequences
- Worst-case fault-to-Telegram is about 107 s and typical about 50–70 s. This holds only while the relay's `ONCALL_HOOK_URL` is empty, because its fallback could otherwise add about 40 s. The stage gate checks it.
- Cost: baseline about $7.40 a month; bound about $8.39 with every run at its 70 s timeout (plus $0.30 while the shadow alarm exists).
- **Limitation.** `PutMetricData` cannot be scoped to a metric name. The probe role could write other metrics inside `earsburning/Probe`, though no other namespace.
- **Single location.** A us-east-1 Lambda or EventBridge problem raises ALARM because missing data counts as breaching. That is a possible false positive, never a silent miss.
- **Undocumented evaluation lag.** CloudWatch's evaluation lag for the newest bucket is not documented. The shadow alarm measures it before the live switch.
- Operators carry `outage_probe_stage` in the production tfvars until a follow-up removes the variable. A stale value would show up as a backwards plan.
- `infra/pilot` owns Lambda code in two regions. Every tftest file still needs the aliased `us_east_1` mock (ADR 0008).
- The 120 s objective remains a claim until two recorded full-outage drills prove it.
