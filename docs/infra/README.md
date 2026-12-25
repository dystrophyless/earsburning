History: describes the retired AWS setup. Current guide: [server.md](server.md).

# Part 3 infrastructure: requirements and evidence

This page maps each Part 3 requirement of the course to its code, documentation and evidence. **Code** means merged Terraform, workflows or application code that passes CI. **Live** means the evidence was observed on AWS or the public internet. Update the status column in the PR that records new evidence.

Production runs in AWS `eu-central-1` on ECS Fargate behind an Application Load Balancer. The domain is earsburning.app, which the course owner accepted instead of a `.kz` domain.

## Requirement map

| Requirement | Implementation | Issue | Status |
| --- | --- | --- | --- |
| 3.1 Domain and DNS: apex, `app.`, `api.`, `dev.`, `obs.` | Route 53 zone and records in [ingress.tf](../../infra/pilot/ingress.tf) and [hosts.tf](../../infra/pilot/hosts.tf); DEV in [infra/standing](../../infra/standing/) | #194, #164 | Apex, www and DEV live. `app.`, `api.`, `obs.`: code, pending apply |
| 3.1 SPF, DKIM, DMARC | [hosts.tf](../../infra/pilot/hosts.tf) | #194 | Code, pending apply and the Resend DKIM value |
| 3.2 TLS everywhere, HTTP→HTTPS, TLS 1.2/1.3, HSTS, A rating | ACM with DNS validation, ALB policy `ELBSecurityPolicy-TLS13-1-2-Res-2021-06`, ALB HSTS header | #36, #194 | Apex A+ live ([TLS proof](tls-proof.md), [18 December A+ screenshot](tls-proof.png)). New hosts pending SSL Labs |
| 3.3 Reverse proxy, host and path routing, rate limits | ALB listener rules plus an nginx sidecar with request limits in [infra/app](../../infra/app/) | #189, #194 | Code; apex routing live |
| 3.4 Registry and orchestration (ECS Fargate equivalent) | Immutable, scan-on-push ECR; Fargate services with autoscaling, Cloud Map discovery and an ADOT sidecar ([app.tf](../../infra/pilot/app.tf), [app_scaling.tf](../../infra/pilot/app_scaling.tf), [observability.tf](../../infra/pilot/observability.tf)) | #189, #195, #215 | Code, pending apply |
| 3.4 Image scanning that blocks critical CVEs | Trivy for app, proxy, PgBouncer and DEV images in [security.yml](../../.github/workflows/security.yml) and the deploy workflow | #197, #206 | Live in CI on every PR |
| 3.4 Requests and limits, HPA, PDB equivalents | Per-container CPU and memory, target tracking 1–6 tasks, `minimum_healthy_percent = 100` and the deployment circuit breaker | #215 | Code, pending apply |
| 3.5 Traces, metrics, logs through a collector | ADOT sidecar to X-Ray and CloudWatch; JSON logs with `trace_id` and a hashed `user_id` ([telemetry.py](../../discover/telemetry.py)) | #195 | Code and unit tests; pending apply |
| 3.5 Dashboards and protected portal | CloudWatch dashboard `earsburning-prod`; `obs.earsburning.app` forwards to it behind an AWS sign-in | #194, #195 | Code, pending apply |
| 3.5 SLO alerts to phones and an AI on-call responder | Alarms → SNS → Lambda → Telegram; read-only responder Lambda ([oncall.tf](../../infra/pilot/oncall.tf)) | #195, #208 | [Synthetic alarm and Lambda timings](postmortem-01.md). Telegram receipt: [test alert #247 with the on-call summary](../../presentation/evidence/telegram-slo-alert-test-1746utc.png) (delivery latency not measured) |
| 3.6 Infrastructure as code with remote state locking and PR plans | Terraform roots `bootstrap`, `cicd`, `pilot`, `standing`; S3 backend with lock files; validate on every PR and a read-only plan through OIDC | #197, #206 | Validate live in CI. Plan pending the plan role |
| 3.6 Zero-downtime CI/CD with automatic rollback | [Deploy production](../../.github/workflows/deploy-production.yml): approval gate, migrations first, rolling deploy, smoke checks and automatic re-apply of the previous release | #206 | [First dispatch](https://github.com/dystrophyless/earsburning/actions/runs/50356630610) stopped at Trivy (#263) |
| 3.6 Managed PostgreSQL with pooling | RDS PostgreSQL 17 (encrypted, private, deletion protection) behind a PgBouncer sidecar | #189, #196 | Code, pending apply |
| 3.6 Async queue | SQS with a dead-letter queue and a worker container | #196 | Code and unit tests; pending apply |
| 3.6 Daily backups and restore drill | Daily automated backups (1-day retention on the AWS free plan, configurable); [restore drill](backup-restore-drill.md) | #196 | PITR verified, 3/3 cutoff users, temporary instance deleted |
| 3.6 Forward-only migrations before deploy | `python -m discover.migrate` as a one-off task, run by the deploy workflow | #196, #206 | Code; pending first run |
| 3.6 Secrets and keyless CI | Secrets Manager for database, mail, model and Telegram secrets; GitHub OIDC roles; Gitleaks on every PR | #164, #197, #206 | Gitleaks live in CI. DEV OIDC live. Production OIDC pending bootstrap |
| 3.6 Two controlled failure drills | [Chaos drills](chaos-drills.md): task kill and upstream 503 | #207 | Both executed. Task replacement took 100 s and the down alarm missed it |
| 2.6 Load tests across seven tiers | [loadtest/](../../loadtest/) and the [report](../load-testing/REPORT.md) | #198 | Local 1K completed. SQLite reached its limit at 5K |

## First production release

Run these steps from a temporary administrator session, in order. Each links the detailed runbook.

1. Apply `infra/pilot` with `app_release` empty to create the database, repositories, queue, roles, hosts, alarms and responder. See [first release](pilot.md#first-release).
2. Apply `infra/cicd` once. Create the GitHub environment `production` with required reviewers and set the repository variables and secrets. See [production deploys from GitHub](pilot.md).
3. Store the Telegram bot token and chat id in `earsburning-alerts-telegram`. The Resend records are already in Terraform (#242). See [production SLOs and alerts](RUNBOOKS.md#production-slos-and-alerts).
4. Dispatch **Deploy production** for the current `main` commit and approve it.
5. Send a test alarm and confirm the Telegram message carries the on-call summary within two minutes.

## Evidence to collect

| Evidence | Where to record it |
| --- | --- |
| `curl` and `openssl` checks for every host, SSL Labs grades | [TLS proof](tls-proof.md), #194 |
| Deploy run with the approval, migration and smoke steps | #206 |
| Telegram alert with the on-call summary and its delivery time | #195, #208 |
| Dashboard screenshots under load | [Load test report](../load-testing/REPORT.md) |
| Seven-tier load results | [Load test report](../load-testing/REPORT.md), #198 |
| Both drill results | [Chaos drills](chaos-drills.md), #207 |
| Restore drill result | [Restore drill](backup-restore-drill.md), #196 |

Close each Issue when its evidence is recorded.


## Operator handoff, 18 December 2026

Run [50356630610](https://github.com/dystrophyless/earsburning/actions/runs/50356630610) stopped before AWS access on libsqlite3-0 and zlib1g. No migration or rollout ran. Production now requires owner review, disallows self-review and admin bypass, and restricts deployment to main. The environment variables reference the intended role and state bucket. Complete IAM bootstrap before retrying.

Use Bash from the merged checkout with the existing AWS profile. The DEV OIDC trust uses immutable repository IDs. Keep the generated subject and reviewer ID outside version control. This targets only the deploy role and inline policy. Import the existing environment, branch policy and variables before a subsequent full cicd apply.

```bash
set -euo pipefail
export AWS_PROFILE=earsburning AWS_DEFAULT_REGION=eu-central-1
bucket=$(aws s3api list-buckets --query 'Buckets[?starts_with(Name, `earsburning-pilot-state-`)].Name' --output text)
[[ "$bucket" =~ ^earsburning-pilot-state-[a-z0-9]+$ ]]
export TF_VAR_state_bucket="$bucket"
export TF_VAR_production_reviewer_ids="$(gh api 'repos/{owner}/{repo}' --jq '[.owner.id]')"
export TF_VAR_github_subject="$(gh api 'repos/{owner}/{repo}' --jq '"repo:"+.owner.login+"@"+(.owner.id|tostring)+"/"+.name+"@"+(.id|tostring)')"
terraform -chdir=infra/cicd init -backend-config="bucket=$bucket"
terraform -chdir=infra/cicd apply -target=aws_iam_role_policy.deploy
gh api 'repos/{owner}/{repo}/environments/production' --jq '.protection_rules'
gh api 'repos/{owner}/{repo}/environments/production/variables' --jq '.variables[].name'
```

For the pilot, preserve the deployed inputs in private configuration, including the release. The shared listener sets DENY, nosniff and a common CSP including the landing script hash. Check the hash against the deployed landing before applying. This policy replaces per-host CSPs and allows same-origin scripts and inline styles across hosts. Review this trade-off before rollout. DEV nginx forwards /healthz to the database-backed probe. Deploy the DEV image and check its body after rollout.

```bash
python -B pilot/bundle.py
terraform -chdir=infra/pilot init -backend-config="bucket=$bucket"
export TF_VAR_enable_waf=true
read -rp 'Budget notification email: ' TF_VAR_production_budget_email
export TF_VAR_production_budget_email
terraform -chdir=infra/pilot apply -target=aws_wafv2_web_acl_association.ingress -target=aws_budgets_budget.production -target=aws_lb_listener.https
curl -fsSi https://dev.earsburning.app/healthz
curl -fsSI https://obs.earsburning.app/
```

The targeted apply created the production budget, regional ACL and ALB association on 18 December 2026. Listener and DEV rollout remain pending. Keep both inputs in future administrator applies. The monthly USD 30 budget emails at 80% and 100% of actual Stage=production spend. Activate the Stage allocation tag. Shared pilot costs are outside this filter. WAF applies the AWS common rules and blocks IPs above 3,000 requests per five minutes across the shared ALB. Monitor blocked requests and registration flows. For false positives set TF_VAR_enable_waf=false and review a targeted plan for the association and ACL before applying. For listener regressions restore the prior listener attributes from the previous revision. Keep the budget email configured to retain alerts.
