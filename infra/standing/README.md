# Standing Discover DEV

This service replaces the disposable pilot preview for Discover. Keep the old
preview off. Only one deployment owns dev.earsburning.app. Production still
serves the pilot. Do not attach production data, API keys or mail credentials.
The test SQLite file in /tmp is disposable. Every replacement starts empty.
Use synthetic accounts and a unique password. One Fargate task is intentional
because local SQLite is not shared. Rolling replacement can temporarily serve
two copies. This is not a persistent user database or a load-test cluster.

## Installation

Use the Platform account and an independently reviewed main revision. Keep
production host rules intact. The main workflow uses an expiring installer role
with GitHub OIDC, separate from the release role. Supply DEV_INSTALL_ROLE,
DEV_STATE_BUCKET (the existing encrypted state bucket) and DEV_BUDGET_EMAIL
as temporary Actions secrets. Require the AWS provider lock, existing GitHub
OIDC provider, pilot ALB with priority 164 free, dedicated DEV ECS cluster created by Terraform, delegated public
zone and a free DEV hostname. The state key is standing/terraform.tfstate.

Run Provision DEV without an approval. Compare every listed creation to
main.tf and check that the pilot and all other resources are unchanged.
Enter the printed fingerprint on a second dispatch of the same commit.
Changes to the plan or commit block apply. Never retry an uncertain apply.
Read state and reconcile the ALB, DNS and service first. Remove the installer
role and temporary secrets after verification. Set the Actions variable
DEV_ROLE_ARN to the standing release role. No other role is needed for releases.
The service starts at zero until the first trusted release.

## Release and recovery

From the trusted runner run `python -B -m infra.standing.attest ISSUE` after
managed QA reaches await_dev with an exact matching head. The owner account
publishes the QA commit status. An updated branch needs fresh evidence.
A trusted operator must run this step until integrated into the agent runner.
Only the owner can attest. The default-branch workflow responds to QA status
and CI completion. A manual revision dispatch uses the same checks.
It builds only regular Discover blobs using pinned recipes. No PR shell,
workflow, build instruction or script runs with cloud credentials. The ECS
execution role is reserved for pulls and logging. Tasks have no AWS task role.
Both running container digests must match before success. The release role can update only DEV and write only the DEV image repository.

Confirm deployment success for the PR head, including HTTPS / and /healthz
and X-Preview-SHA, before resuming the managed run. The live revision stays
available until replaced. Check production /healthz independently. On a
rollout failure the workflow restores the previous verified manifests recorded in SSM and forces a
redeployment. The initial failure scales down. Inspect deployment status,
task events, target health and the last working image digests if rollback
fails or a job stops. Reconcile the two tags and running service before retry.
Never report a successful deployment from CI alone. Keep deployments serialized.

## Cost and verification

Budget target is USD 25 per month incremental. The pilot estimate gives
about USD 14 per month for one task with IPv4 before traffic, logs, DNS,
storage and builds. AWS Budgets emails at 80% and 100% of actual tagged cost.
Stage=dev may include other projects and miss untagged and shared ALB costs.
Tag activation and billing can lag. The alert is not a hard cap. If necessary
set desired count to zero and pause releases, retaining state for review.

Run terraform fmt -check and validate after init -backend=false, actionlint,
and python -B -m unittest infra.standing.test_deploy. Test the proxy with
an isolated web container, signup and authenticated /api/auth/me. Local
smoke and Terraform validation do not establish live deployment. Record
the deployment URL, SHA, pilot health and any pending work in the linked PR.

Eligible revisions are persisted as dev-pending deployments before entering
the shared concurrency group. A replacement runner drains all outstanding
entries oldest first, checking PR, QA and CI again. A manual dispatch of
an approved SHA restarts draining after an interrupted job. Reconcile any
uncertain AWS operation first. Queue entries are distinct from live dev
deployment records. Do not provision during an active deployment queue.

## Threads and X sources

Issue #192. The same image serves every environment. Enabling a source is configuration only.

| Setting | DEV value | Production |
| --- | --- | --- |
| `var.sources` → `EB_SOURCES` | `hn` (default), set `hn,threads,x` to enable both | Same variable on the production task |
| `var.x_daily_cap` → `EB_X_DAILY_CAP` | 200 billed Post reads per UTC day, all instances | Same |
| `EB_X_INTERVAL_SECONDS`, `EB_THREADS_INTERVAL_SECONDS`, `EB_THREADS_DAILY_CAP`, `EB_THREADS_RENEW_DAYS` | 21600, 3600, 2000, 7 (defaults in code) | Same |
| `THREADS_TOKEN_SECRET_ID` | `earsburning/dev/threads-token` | Production secret of the same shape |
| `X_BEARER_SECRET_ID` | `earsburning/dev/x-bearer` | Production secret of the same shape |

Secrets. Terraform creates both secrets without values. Set the values out of band and never in a
command line that is logged:

- Threads: JSON `{"access_token": "<long-lived token>", "expires_at": "<ISO time with zone>"}`. A bare token
  is accepted and treated as expiring 60 days after first use. The service renews it within
  `EB_THREADS_RENEW_DAYS` of expiry and writes the new token back.
- X: the app Bearer Token as a plain string.

Permissions. The task role reads both secrets and may write only the Threads secret. The execution
role is unchanged.

## AI drafts

Issue #218. AI profile drafts during onboarding and Draft with AI on feed cards call OpenRouter.

| Setting | DEV value | Production |
| --- | --- | --- |
| `var.model_id` → `EB_MODEL_ID` | `deepseek/deepseek-v4.1-flash-1214` | `var.model_id` in `infra/pilot`, same default |
| `OPENROUTER_SECRET_ID` | `earsburning/dev/openrouter-key` | `var.model_secret_arn` injected as `OPENROUTER_API_KEY` |

Terraform creates the DEV secret without a value. Set the OpenRouter API key as a plain string out of
band. The service reads it at startup, so restart the task after setting it. Until then the app hides
the AI steps and the founder fills everything in by hand. The task role may read the secret.

Alarms. Metric filters on `/earsburning/dev` match `eb_event` for `threads_token_renewal_failed`,
`threads_credential_rejected`, `x_credential_rejected`, `x_daily_cap_reached` and
`source_secret_missing`. Each alarm notifies the alert email topic. A missing secret for an enabled
source stops the container at startup, so the deployment circuit breaker rolls back.

Operator status. `python -m discover --source-status --db <database>` prints each source's last success
and last error. Users never see it.

Owner steps outside the code: add the Threads tester and permissions in the Meta app, set the X
console spend cap, and fund X credits.

Limits. The task definition change replaces a resource, so `plan.py` refuses it. The Platform, SRE &
Load Lead applies it after review. DEV stores its database in `/tmp`, so the X day counter and the
round robin reset when a task is replaced. They persist across instances and replacements only on
the PostgreSQL database of production (#188, #189). The X console spend cap is the outer guard.
