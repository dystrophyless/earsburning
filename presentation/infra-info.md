History: describes the retired AWS setup. Current guide: [server.md](../docs/infra/server.md).

# earsburning · Infrastructure

Issue [#246](https://github.com/dystrophyless/earsburning/issues/246). Snapshot of 18 December 2026. **Live** means observed on AWS or the public internet. **Code** means merged Terraform, workflows or application code that passes CI but has not been applied. Pending items carry no numbers. The full map is in the [requirement page](../docs/infra/README.md).

## AWS diagram (eu-central-1)

```text
                 Route 53: earsburning.app, www  (app., api., obs., dev.: code)
                              │  ACM certificate, DNS-validated
                              ▼
   Internet ──HTTP 301──► ALB (TLS 1.2/1.3, HSTS, policy TLS13-1-2-Res-2021-06)
                              │ host and path rules
            ┌─────────────────┼────────────────────────────┐
            ▼                 ▼                            ▼
   ECS Fargate: landing   ECS Fargate: app task        Cloud Map discovery
   + pilot (live)         nginx sidecar (rate limit)
                          app container · PgBouncer · ADOT collector
                          target tracking 1–6 tasks (code)
                              │                │                │
                              ▼                ▼                ▼
                     RDS PostgreSQL 17   SQS + DLQ → worker   X-Ray · CloudWatch
                     encrypted, private                       logs, metrics, dashboard
                                                                     │ alarms
                                                                     ▼
                                     SNS → Lambda → Telegram (owner's phone)
                                     + read-only AI on-call Lambda packet
   CI/CD: GitHub Actions ─OIDC─► ECR (immutable, scan on push) ─► approval gate
          → migrations → rolling deploy → smoke → automatic rollback (code)
   State: Terraform roots bootstrap, cicd, pilot, standing; S3 backend with lock files
```

Sources: [ingress.tf](../infra/pilot/ingress.tf), [hosts.tf](../infra/pilot/hosts.tf), [app.tf](../infra/pilot/app.tf), [app_scaling.tf](../infra/pilot/app_scaling.tf), [observability.tf](../infra/pilot/observability.tf), [oncall.tf](../infra/pilot/oncall.tf), [deploy workflow](../.github/workflows/deploy-production.yml).

## TLS: A+ (live)

Qualys SSL Labs on **17 Dec 2026, 04:46:56 UTC**: both apex endpoints **A+**, TLS 1.2 and 1.3, HSTS `max-age=31536000`. HTTP and `www` return 301 to `https://earsburning.app/`. The certificate covers apex and www, valid until 2 Jul 2027. ([TLS proof](../docs/infra/tls-proof.md)). New hosts `app.`, `api.`, `obs.` are code and still need their own grade (#194).

## Observability and alerts

| Item | State | Source |
| --- | --- | --- |
| Traces, metrics, logs through an ADOT collector to X-Ray and CloudWatch; JSON logs with `trace_id` and a hashed `user_id` | Code and unit tests | [telemetry.py](../discover/telemetry.py), #195 |
| Dashboard `earsburning-prod`, protected portal `obs.earsburning.app` behind AWS sign-in | Code | #194, #195 |
| SLO alarms → SNS → Lambda → Telegram | Code and unit tests; test alert received in Telegram (screenshot below) | [runbook](../docs/infra/RUNBOOKS.md#production-slos-and-alerts), #195 |
| AI on-call responder: read-only diagnostic packet attached to each alert | Code and unit tests | #208 |
| Alert proof | Telegram screenshot below: test alarm and OK with the on-call summary. No delivery latency was measured, so none is claimed | #195, #208, #247 |

Production SLO test alert #247 as received in Telegram: ALARM at 2026-12-18 17:46:43 UTC and OK at 17:47:33 UTC. Each message carries the AI on-call responder's diagnosis (alarm, 5xx rate series, deploy state, recent `main` commits). The second image is an earlier run (runbook test #195, ALARM 17:01:17 UTC).

| Test #247 (17:46 UTC) | Earlier run (runbook test #195) |
| --- | --- |
| <img src="evidence/telegram-slo-alert-test-1746utc.png" alt="Telegram: earsburning-prod-5xx ALARM and OK with on-call summary, test 247" width="280"> | <img src="evidence/telegram-slo-alert-oncall.png" alt="Telegram: earlier earsburning-prod-5xx ALARM and OK with on-call summary" width="280"> |

## Load test 1K → 100K users

The [suite](../loadtest/README.md) runs k6 protocol and browser scenarios together. Model: 10% of users in session at peak, 60 s think time, 7.35 requests per session. Production is blocked by the suite; runs need an isolated fixture deployment under a $30 budget. ([report](../docs/load-testing/REPORT.md), #198)

| Users | Concurrent sessions | Protocol VUs | Target RPS | Measured |
| ---: | ---: | ---: | ---: | --- |
| 1,000 | 100 | 125 | 12.25 | <!-- LOAD-1K --> Pending |
| 5,000 | 500 | 625 | 61.25 | Pending |
| 10,000 | 1,000 | 1,250 | 122.50 | Pending |
| 25,000 | 2,500 | 3,125 | 306.25 | Pending |
| 50,000 | 5,000 | 6,250 | 612.50 | Pending |
| 75,000 | 7,500 | 9,375 | 918.75 | Pending |
| 100,000 | 10,000 | 12,500 | 1,225.00 | Pending |

Measured so far: a local SQLite fixture smoke with Docker k6 1.4.0 and Chromium completed two sign-in and feed-filter journeys plus one creator session with zero journey errors, protocol errors or dropped iterations; a single async session passed all ten API checks. The AWS tiers need operator credentials.

## Chaos drills and postmortem

[Chaos drills](../docs/infra/chaos-drills.md) (#207), script [`infra/chaos/drill.py`](../infra/chaos/drill.py), dry run by default, `--execute --confirm earsburning-prod` required, refuses to start unless the service is healthy.

| Drill | Hypothesis | Result |
| --- | --- | --- |
| Task kill | ECS replaces the only app task in under 5 minutes; `earsburning-prod-down` alarms within 2 minutes and sends OK on recovery | <!-- CHAOS-KILL --> Pending |
| Upstream 503 | With every source returning 503, collection reports the source unavailable, pages keep HTTP 200, the 5xx alarm stays OK | Pending |

Postmortem from a real incident on standing DEV ([handoff](../docs/HANDOFF.md), #164, #185): the first standing DEV run rolled back to zero tasks because the non-root containers could not read staged files. DEV only, no users. Fix: #185. Follow-up: one rerun on PR #168, then close or narrow #62 and #140.

Restore drill: [procedure](../docs/infra/backup-restore-drill.md) written (#196), first drill pending.

## FinOps

Modeled monthly cost in USD for eu-central-1, 730 hours, no credits ([FinOps](../docs/infra/finops.md)):

| Scenario | Monthly |
| --- | ---: |
| Pilot baseline, one task (Fargate $10.36, ALB $19.71, public IPv4 $10.95, Route 53 $1.00) | $42.02 |
| Pilot at the scaling ceiling of three tasks | $70.04 |
| Production app additions (RDS db.t4g.micro ~$12.4, gp3 20 GB ~$2.3, task $10.36, IPv4 $3.65, secrets $0.40) | ~$29 |
| Pilot plus production app, idle | ~$71 |
| Load test of H hours at three tasks | $42.02 + $28.02 × H / 730 |

Spend controls: one on-demand baseline task, target tracking at 60% CPU, Fargate Spot only for interruptible test tasks, Monid sources under a shared daily cap, and model calls capped at $0.10 input / $0.50 output per million tokens ([ADR 0003](../docs/adr/0003-openrouter-fit-check.md)). Measured AWS bill: pending Cost Explorer export.
