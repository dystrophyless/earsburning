History: describes the retired AWS setup. Current guide: [server.md](server.md).

# earsburning.app pilot operations

This deployment serves the approved Starter/Pro experiment for #36. The page and event endpoint share a hostname. No separate Vercel project, checkout, recruitment list or public report is involved. The older Discover experiment has a separate data model.

## Topology

Name.com delegates DNS to a public Route 53 zone. The Frankfurt ALB handles TLS and redirects the www host to the apex. The task security group allows TCP 8766 only from the ALB. Public task addresses provide outbound HTTPS without a NAT gateway. The default VPC needs two default subnets in different availability zones with internet access and DNS support.

ECS runs a non-root, read-only application container and an AWS Distro for OpenTelemetry collector in each Fargate task. Cloud Map registers web.pilot.earsburning.internal in a private zone. The target group and container check /healthz, including a DynamoDB read. CPU target tracking scales between one and three tasks at 60%. One baseline task does not provide redundant capacity. The deployment circuit breaker rolls back failed replacements after the first successful deployment.

The execution role pulls the private ECR image and writes logs. The task role can read invitations and the health key, put events into suite-v2 and qa and write pilot logs. It cannot issue invitations, list participants or run reports. The build role reads the separate source bucket, publishes images and writes build logs. Keep provisioning access separate from all three roles.

## Reproduce

Use Terraform 1.11+ with the checked-in provider locks, Python 3.12+ and an authorized, temporary AWS profile for eu-central-1. Do not put access keys, local plans, invitation lists or state in Git.

1. On a fresh account only, initialize infra/bootstrap, plan, review and apply the state bucket resources. Secure its local state separately. Reuse the existing bucket on subsequent runs. Initialize infra/pilot with the bucket name supplied through backend config. State uses S3 versioning, encryption and native locking.
2. Run the local tests, then build the source archive. Only allowlisted files enter CodeBuild.
3. For the first build in a new account, target the build project and its dependencies once. For subsequent releases, keep image_tag at the running release while applying the reviewed source archive change. Always follow a targeted bootstrap with a complete plan.
4. Start CodeBuild and check its status, Trivy results and ECR scan. Do not rebuild a tag already present in the immutable repository. Select the successful release by its source SHA-256. Terraform resolves its image digest.
5. For a fresh domain, apply the full plan with enable_https=false first. This creates the ALB and a temporary health-only rule on its AWS hostname. Check health and the zone's A and validation records, preserve any existing domain records, then delegate to the four name_servers at the registrar. Wait for ACM issuance. Enable HTTPS and apply the full reviewed plan, removing the temporary rule. Leave the ACM validation records in place for renewal.
6. Verify the checks below and run a final full plan. No release should change the domain or table unexpectedly.

```sh
python -m pip install --require-hashes -r pilot/requirements-pilot.txt
python -m pip install 'boto3[crt]==1.45.2' playwright
python -m unittest discover -s pilot
# Both browser checks use installed Google Chrome
python pilot/verify.py
python pilot/verify_public.py
python pilot/bundle.py

terraform -chdir=infra/pilot init -backend-config="bucket=$STATE_BUCKET"
# First bootstrap only
terraform -chdir=infra/pilot plan -target=aws_codebuild_project.pilot -out=build.tfplan
terraform -chdir=infra/pilot apply build.tfplan
terraform -chdir=infra/pilot output -raw release
aws codebuild start-build --project-name earsburning-pilot --region eu-central-1
# After checking the build and selecting the release
terraform -chdir=infra/pilot plan -var="image_tag=$RELEASE" -var="enable_https=$HTTPS" -out=deploy.tfplan
terraform -chdir=infra/pilot apply deploy.tfplan
```

## Measurement and checks

Only a private operator may run `python pilot/ops.py issue`. It prints one link once. Keep that output out of recordings, logs and public issues. The URL contains a bearer code, so a recipient can share it. No identity verification is implied. Run `python pilot/ops.py report` with Query access for aggregate counts. The public service validates exact event fields and monthly pricing, checks invitation expiry and ignores unknown invitations. Duplicate deliveries do not overwrite an earlier event. Event payloads use hashed participants. Invitations and events expire 30 days after issuance. DynamoDB TTL deletion is asynchronous. Export aggregates privately before expiry. Point-in-time recovery is enabled.

Check HTTP and www redirects, a verified HTTPS response, gzip, CSP, HSTS, noindex, /healthz and a 404 for /report. Run `python pilot/verify_live.py` with narrow operator access to create a disposable one-hour QA invitation and check replay, price and origin handling. After a rolling replacement, run `python pilot/verify_live.py --verify HASH` with the printed QA hash. Test rows are isolated from the cohort. Inspect the metrics stream in /earsburning/pilot and the earsburning/Pilot namespace for pilot_latency.

## Rollback and cost

For an application regression, select the previous known-good scanned image_tag, review the task definition and service changes and apply. Wait for a healthy replacement before retiring the old task. In an emergency, serve a fixed 503 at the HTTPS listener through Terraform while preserving DNS, the certificate, and event data. To retire the pilot, first move traffic away and wait for DNS caches. Review a teardown plan for compute, scaling, ALB, discovery and unused images, retaining the table and state. Avoid a blanket destroy. Restoring the registrar defaults would return the domain to parking.

Budget estimate for 730 hours in Frankfurt at one task, without credits. One 0.25 vCPU / 0.5 GB task is about $10.36, the ALB about $19.71, three public IPv4 addresses about $10.95, and two hosted zones about $1. Allow roughly **$42/month before usage**, plus ALB capacity units, traffic, DNS, discovery, metrics, logs, storage, builds, database requests, backups and tax. Each additional full-month task plus IPv4 adds about $14. Actual usage can exceed this estimate. Scaling down the task alone leaves the ALB running.

## Deployment record, 17 December 2026

- The default VPC was reused. Bootstrap created the protected state bucket with versioning and public access blocked. Reviewed pilot plans provisioned 13 foundation resources, 13 ingress resources and 11 runtime resources. HTTPS added validation, the listener and two host rules and removed the temporary health rule. Later build plans replaced the source archive and changed the builder, and release plans replaced the ECS task definition and updated its service. No invitation data or state was in the build archive.
- Name.com confirmed the delegation change. Registry RDAP showed all four assigned Route 53 servers. Route 53 and Google Public DNS returned the ALB addresses. Some recursive caches continued to return the previous parking address during rollout. Direct tests used the ALB addresses with the actual domain and normal certificate verification.
- ACM issued a certificate for the apex and www and reported both validation results successful and renewal eligibility. TLS 1.2 and 1.3 negotiated successfully on both ALB addresses for both names. HTTP and HTTPS www redirected to the HTTPS apex with 301. The apex returned 200 with gzip, HSTS, CSP and noindex. Health returned 200 and private paths returned 404.
- Chrome against the public ALB confirmed Pro with X at $68/month without page errors. A separate QA invitation confirmed Starter with X at $48/month. Invalid pricing returned 400 and a mismatched origin returned 403. A repeated confirmation counted once. CloudWatch received pilot_latency via ADOT. The private report had zero qualified participants.
- Local checks covered five unit and integration tests, 12 monthly price combinations, four viewport widths, Chrome with Waitress, Ruff, Terraform validation and five repository workflow tests. Gitleaks checked the Git history and staged changes.

## earsburning app on production (#189)

`infra/pilot/app.tf` serves the earsburning app (sign-in, sign-up, onboarding, feed and its API) on earsburning.app next to the pilot landing. The HTTPS listener keeps `/`, `/index.html`, `/events/*` and `/healthz` on the pilot service (priority 5) and forwards every other path for the apex to the app target group (priority 10). The landing links Sign In to `/login` and Get Started to `/signup`. Until `app_release` is set, priority 10 still forwards to the pilot, so the first apply changes no routing.

- **Service.** `earsburning-app` runs one Fargate task with four read-only containers. Nginx proxies to Discover on loopback, PgBouncer pools database connections, and a worker runs collection from Hacker News, Stack Exchange and Lemmy. Terraform resolves all three image tags to immutable ECR digests. The execution role pulls images, writes `/earsburning/app` logs and reads the configured secrets. A non-essential `adot` collector sidecar forwards traces to X-Ray and app metrics to CloudWatch (#195); the task role writes only X-Ray traces, EMF metrics into `/earsburning/app` and the collection queue. See [production SLOs and alerts](RUNBOOKS.md#production-slos-and-alerts).
- **Database.** Private PostgreSQL 17 accepts 5432 from the app security group. The web app and worker use PgBouncer at `127.0.0.1:6432`. The pooler verifies the RDS hostname and certificate with the bundled Frankfurt trust chain and uses transaction pooling. ECS injects `PGPASSWORD` from `earsburning-app-db`. The one-off migration task uses the same secret and connects directly using verified TLS. Daily backups run at 20:00–20:30 UTC, outside Frankfurt's default maintenance block, and are retained for `db_backup_retention_days` days: 1 while the AWS account is on the free plan, which allows no more, and 7 after a plan upgrade (#236). See the [RDS maintenance windows](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_UpgradeDBInstance.Maintenance.html) and [restore drill](backup-restore-drill.md).
- **Collection.** Saving a product or profile and scheduled refreshes enqueue work. The worker acknowledges completed or superseded jobs. Source or database failures leave messages for redelivery, and SQS moves them to `earsburning-app-collection-dlq` after five receives. Monitor queue age, DLQ depth, worker logs and task memory after rollout. At-least-once delivery can repeat a collection. The queue role is scoped to the collection queue.
- **Scaling and discovery (#215).** Target tracking keeps `earsburning-app` between 1 and 6 tasks: average CPU 60% or 1,000 ALB requests per task per minute, scale-out after 60 s, scale-in after 300 s. Terraform ignores the desired count after creation. Each task registers as `app.pilot.earsburning.internal` in Cloud Map. Every task carries its own PgBouncer and worker, so six tasks stay within the `db.t4g.micro` connection limit. At 0.25 vCPU and 1 GB per task the scaling ceiling adds about $11 per task-month, so about $55/month above the single-task estimate when pinned at six tasks.
- **Optional keys.** Set `resend_secret_arn` (plus `mail_from`) to require emailed sign-up codes, and `model_secret_arn` (an OpenRouter API key; `model_id` defaults to `deepseek/deepseek-v4.1-flash-1214`) to enable AI profile and reply drafts. Without them sign-up is immediate and onboarding is filled in by hand. Create those secrets by hand in Secrets Manager; never put their values in variables files. See [Discover fit check](#discover-fit-check-226) for how the worker uses the drafts key.

### First release

1. With the reviewed plan and a temporary operator session, generate a password locally without printing it, for example `export TF_VAR_db_password="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"` and `export TF_VAR_db_password_version=1`. Plan and apply with `app_release` empty. This creates the repository, log group, security groups, secret and database. Review that no pilot resource, domain record, certificate or table changes, apart from the added ALB egress rule.
2. From the merged main revision, build the three images below for linux/amd64. Scan the images with Trivy (HIGH and CRITICAL fail), push the three tags, and check all ECR scans before continuing. Set `RELEASE` to the same short commit SHA for all three images and `REPO` to the `app_repository` Terraform output.
3. Follow the migration gate below. After applying the approved service plan, wait for the target group to report healthy. Verify `/`, `/login`, `/signup`, `/healthz`, and a disposable sign-up through onboarding to `/feed`. Confirm that the worker refreshes the feed and that the account survives a forced new deployment.

```sh
docker build --platform linux/amd64 -f infra/app/Dockerfile -t "$REPO:app-$RELEASE" .
docker build --platform linux/amd64 -f infra/app/Proxyfile -t "$REPO:proxy-$RELEASE" infra/app
docker build --platform linux/amd64 -f infra/app/Pgbouncerfile -t "$REPO:pgbouncer-$RELEASE" infra/app
```

### Migration gate for every release

Run the following in Bash with AWS CLI v2 and jq after the images pass scanning. Use the existing production Terraform backend, keep the deployed settings and add `app_release=$RELEASE`. Keep the password variable unset if its version is unchanged. Serialize releases so another operator cannot change the revision mid-deploy. Review the targeted plan before applying it. It registers the migrate revision and may reconcile its dependencies. Stop if the plan would change a running service, database or routing unexpectedly.

```bash
set -euo pipefail
export AWS_DEFAULT_REGION=eu-central-1
CLUSTER=earsburning-pilot
tf() { terraform -chdir=infra/pilot "$@"; }

tf plan -var="app_release=$RELEASE" -target=aws_ecs_task_definition.app_migrate -out=migrate.tfplan
# Apply after review.
tf apply migrate.tfplan
MIGRATE_ARN=$(tf output -raw app_migration_task_arn)
NETWORK=$(tf output -json app_task_network)

RUN=$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE \
  --task-definition "$MIGRATE_ARN" --network-configuration "$NETWORK" --output json)
TASK=$(jq -er 'select((.failures | length) == 0 and (.tasks | length) == 1) | .tasks[0].taskArn' <<< "$RUN")
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
RESULT=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --output json)
jq -e '(.failures | length) == 0 and
       ([.tasks[].containers[] | select(.name == "migrate") | .exitCode] == [0])' <<< "$RESULT"

tf plan -var="app_release=$RELEASE" -out=app-deploy.tfplan
# Apply only this reviewed plan, generated after the successful migration.
tf apply app-deploy.tfplan
aws ecs wait services-stable --cluster "$CLUSTER" --services earsburning-app
EXPECTED=$(tf output -raw app_service_task_arn)
ACTIVE=$(aws ecs describe-services --cluster "$CLUSTER" --services earsburning-app \
  --query 'services[0].taskDefinition' --output text)
test "$ACTIVE" = "$EXPECTED"
```

If registration, launch, wait or verification fails, stop before deployment. Inspect the stopped-task reason and the `ecs/migrate/<task-id>` stream in `/earsburning/app`. Resolve the failure before rerunning the gate. The runner applies SQL and records its number in the same transaction. Keep migrations append-only and compatible with the currently running revision during rollout. To correct a released schema change, add a new migration.

### Rollback and rotation

For an app regression, use the previous known-good release with all three images. An older release from before #196 needs its previous task definition, so let the deployment circuit breaker roll back the first failed #196 deployment. Keep forward migrations applied during rollback. To take the app off the domain while keeping data, apply with `app_release` empty. Terraform writes the database password only when it creates the database and secret, and ignores later version changes, so deploys run without it. To rotate the password, write a new value to a private file without printing it, run `aws rds modify-db-instance --db-instance-identifier earsburning-app --master-user-password file://<file> --apply-immediately` and `aws secretsmanager put-secret-value --secret-id earsburning-app-db --secret-string file://<file>`, delete the file, then force a new deployment so all containers read the new secret. Never disable deletion protection without a fresh manual snapshot. See the [cost estimate](finops.md#production-app-with-postgresql-189).

### AI profile drafts (#281)

After the owner merges the guardrail PR, the Platform, SRE & Load Lead follows this checklist for a separately approved production release. Use the [operator sequence in the plan](../specs/features/issue-281/plan.md#operator-sequence-after-the-merge) for the scoped queries and [ADR 0005](../adr/0005-bound-deploy-inputs-and-draft-suppression.md) for the release controls.

The web app's `OPENROUTER_API_KEY` enables both profile and reply drafts. Keep the fit check off, the worker without a key, and the model, spending limits and per-account draft limit unchanged. `suppress_model_drafts` defaults to `false`. Setting it to `true` requires the ARN, a non-empty effective model ID and the fit check off. It removes both web model settings while keeping the execution-role grant.

#### Preflight and recovery preparation

1. **A. Pin infrastructure and images for every forward and recovery run.** Pin the merged `main` tip as the infrastructure SHA used for dispatch. `terraform output -raw app_release` must match `^[0-9a-f]{12}$`. Substitute that release ID in `git fetch origin main && git rev-list origin/main | grep -E '^<release>'`. Require exactly one line matching `^[0-9a-f]{40}$`, an exact match of its first 12 characters with the release ID, and a successful `git merge-base --is-ancestor <sha> origin/main`. Pin the three running image digests and use the plan's ECR query to confirm `app-<release>`, `proxy-<release>` and `pgbouncer-<release>` resolve to them. Stop on any missing or mismatched pin.
2. **B. Read only scoped metadata.** Stop if required evidence is missing or Terraform state and IAM disagree. Keep scoped evidence private and keep credentials, private details and raw logs out of the handoff.

   - Use the plan's `describe-services` and `describe-task-definition` queries for the active service and deployments, the `app` image, command and secret names, and the images and secret names of all containers including the worker. Record the exact `EB_MODEL_ID` or `absent`. Inspect the worker command for `--fit-check`.
   - Record the migration image and secret names from the definition identified by `app_migration_task_arn`.
   - Run `describe-secret` for `earsburning/prod/openrouter-key` with `{deleted:DeletedDate,stages:VersionIdsToStages}`. Require an existing secret with `AWSCURRENT` and no scheduled deletion. Never call `get-secret-value` or create, rotate or copy a key.
   - Read `aws_iam_role_policy.app_exec` from Terraform state and IAM. Record yes or no in each for an exact `secretsmanager:GetSecretValue` grant to the designated ARN.

3. **C. Reconcile inputs and scopes.** Use the authoritative full record of the prior effective `PROD_TF_VARS`. Without it, confirm the secret is absent in every applicable scope and the prior run used the `{}` fallback. Otherwise stop. Candidate **E** is those prior inputs plus `model_secret_arn`. Candidate **R** adds the same ARN and `"suppress_model_drafts": true` to the prior inputs. Record each applicable scope as absent or with its exact `updated_at`. Check the `production` environment, repository and owner organization if applicable. Use the following write gate for both candidates.
4. **D. Check the baseline against the grant.** If the grant exists, record **Pre-existing** and use R with the existing default model ID, even if the prior inputs lacked the ARN. The service, migrate and policy plans must be no-op. Never revoke a pre-existing grant. If the grant is absent, use the prior authoritative inputs and require no-op targeted service and migrate plans with `-var="app_release=<release>"`. Stop on any conflict between the grant and plans.
5. **E. Add the grant only if absent.** Target `aws_iam_role_policy.app_exec` with `model_secret_arn` set. Review a saved plan whose sole change adds the designated ARN to the existing `secretsmanager:GetSecretValue` permissions. Apply it after owner approval. Record **Added by #281** only when state and IAM both show the grant. Reconcile any uncertain apply without retrying and stop if state and IAM disagree. Keep the recorded ownership through all retries and recovery.
6. **F. Classify the actual state and review both candidates.** Repeat the scoped reads in B and reconcile the active definition with Terraform state. For both candidates, require no-op migrate and policy plans, the same pins, and an unchanged worker and migration. Use the table below. Before dispatching E, confirm the offline suppression transitions and digest tests passed, and prepare the canonical recovery inputs and same-image recovery procedure.

| Actual state | Required service plans |
| --- | --- |
| **Not active**. `app` has neither model setting, including when R is active. | R is no-op. E adds only `OPENROUTER_API_KEY` and `EB_MODEL_ID` to `app` in a new task definition revision and updates the service pointer. |
| **E active**. `app` has both model settings. | E is no-op. R removes only those two `app` settings in a new task definition revision and updates the service pointer. |
| **Mixed or unknown**. Settings are partial, unexpected, or state differs from ECS. | Stop and report. |

Canonicalize each candidate from a private directory in Bash and hash the exact bytes, including the final LF. Repeat the commands with separate filenames for R. On Windows use `jq -bcS` to prevent CRLF conversion and keep Bash redirection. Stop if validation, canonicalization or hashing fails.

```bash
jq -es 'length == 1 and (.[0] | type == "object")' E.json >/dev/null &&
  jq -cS . E.json > E.canonical.json &&
  sha256sum E.canonical.json
```

Record the 64-character lowercase hex digests privately. Every #281 forward and recovery dispatch requires the matching `tf_vars_sha256`. The digest is visible in run metadata. Candidate files must contain no credential values.

#### Write gate and protected release

**Write gate (C).** Immediately before every E or R write, recheck all scopes against the last reconciled record, including this rollout's earlier writes, and confirm an exclusive single-writer window. Write the full canonical file to `PROD_TF_VARS` in the `production` environment. Confirm only that environment entry changed and record its new `updated_at`. Recheck all scopes before approval and after completion. Stop on drift or an uncertain write.

**G. Release.** Pass the write gate and write E. Dispatch [Deploy production](#deploy-and-rollback) from `main` with the full pinned release SHA as `ref` and E's digest as `tf_vars_sha256`. Before approval, a separate human reviewer checks that the run commit equals the infrastructure SHA, `ref` passes A, the digest equals E's, the scopes match the reconciled record, `main` has stayed at the pinned tip, and the ECR tags still match all three pinned digests. Never retry uncertain writes.

**H. Verify.** After the service stabilizes, repeat B. Check that `app_service_task_arn` equals the active definition, `app` has `OPENROUTER_API_KEY` by name only and the exact expected `EB_MODEL_ID`, and `--fit-check` is absent from the web and worker commands. Verify the worker, migration and pins again. With a test account, make one draft attempt at onboarding step 1 using a public website. Require a `ready` draft, leave it unsaved and make no second attempt. Stop and report if a check fails. Recheck the scopes and close the window after verification. Report evidence to the orchestrator for the handoff, with prepared after F, released after G succeeds and verified after H succeeds.

#### Drift, recovery and cleanup

- **Drift.** If `main` moves, a pin, scope, digest or tag changes, the guard rejects a plan, the run fails or automatic rollback runs, stop or reject the run and wait until no run is in progress. Reconcile the workflow outcome, active ECS service and task definitions, and Terraform state before any further action. Keep the original grant ownership and never rerun D or E blindly. Redo A through C, then use F on the actual state. Automatic rollback reuses the dispatch inputs, so a rollback that reused E counts as E active once ECS and state agree. Stop if anything is mixed, unknown or still drifting.
- **Recovery.** Require a separate human approval and F's **E active** result. Pass the write gate, write R and run the protected same-image deploy with R's digest and all G checks. Verify stability, matching ECS and state, both web settings absent, unchanged pins, worker and migration, and passing smoke checks. Recheck the scopes and close the window after recovery. Never remove IAM first, bypass the guard or apply a rejected plan as administrator.
- **Cleanup.** Grant removal is a separate owner-approved change after verified stability, only for **Added by #281**. Keep any **Pre-existing** grant.

### Discover fit check (#226)

In `infra/pilot`, the boolean `fit_check` defaults to `false`. Turning it on adds `--fit-check` to the web app and the queue worker. ECS also injects `OPENROUTER_API_KEY` into the worker through `model_secret_arn`, the reference to the drafts secret `earsburning/prod/openrouter-key`. The plan fails if either `model_secret_arn` or `model_id` is empty. AI profile and reply drafts share this key with the fit check, so spend and revocation affect both.

To provision the key, create `earsburning/prod/openrouter-key` in Secrets Manager if it is missing. For the initial value or a rotation, load the owner-provided key from a private file outside the checkout. With AWS CLI v2 from Bash, set `KEY_FILE` to that file's path and run:

```bash
aws secretsmanager put-secret-value --region eu-central-1 \
  --secret-id earsburning/prod/openrouter-key --secret-string "file://$KEY_FILE"
```

Keep the key out of terminal output, Terraform variables and logs. Run a normal production deploy after rotation. ECS injects the new value when tasks start, so the running tasks need to be replaced.

#### Switch on

The Platform, SRE & Load Lead follows these steps after owner approval.

1. Run a normal **Deploy production** from a `main` revision that includes PR #225, with `fit_check` off. The migrate task applies `0003_fit_matches.sql` before the service deploy. A migration failure stops the release.
2. If `model_secret_arn` is missing from `PROD_TF_VARS`, use the drafts ARN in an owner-approved administrator plan and apply targeted at `aws_iam_role_policy.app_exec`. Apply only a reviewed plan whose sole change is the execution role policy. The app service continues running on the previous task definition. Without this apply, the deploy guard stops a release that would change the policy with `Administrator apply required`.
3. Add `"fit_check": true` to `PROD_TF_VARS`, along with `model_secret_arn` if it was missing. Use a non-empty `model_id` or its default.
4. Run a normal **Deploy production**.

The fit check cost about $0.00014 per post on the #225 sample. Each refresh checks at most 100 posts. The cache checks a post once per product facts version. Outbound HTTPS on port 443 already permits access to `openrouter.ai`.

#### Verify the rollout

After the service stabilizes, read its active task definition. Limit the output to the `app` and `worker` commands and their secret names. Confirm both commands contain `--fit-check` and the worker has an `OPENROUTER_API_KEY` secret reference.

```bash
ACTIVE=$(aws ecs describe-services --region eu-central-1 \
  --cluster earsburning-pilot --services earsburning-app \
  --query 'services[0].taskDefinition' --output text)
aws ecs describe-task-definition --region eu-central-1 --task-definition "$ACTIVE" \
  --query "taskDefinition.containerDefinitions[?name=='app' || name=='worker'].{Container:name,Command:command,SecretNames:secrets[].name}" \
  --output json
```

Use an existing owner or team account with confirmed product facts. Trigger a refresh without creating an account or seeding data. Check `GET /api/discover` for a checked percentage. In `/earsburning/app`, confirm the per-attempt logs show the provider, tokens and cost and contain no key, post text or facts.

#### Switch off or recover a release

Set `"fit_check": false` in `PROD_TF_VARS` and run a normal deploy. Discover cards return to "Not checked yet" with the "fit check is off" tooltip. Drafts continue to work and the execution role retains the drafts secret permission.

Automatic rollback uses the current `PROD_TF_VARS` with the previous image release. For manual recovery, use the current settings in the administrator's variables file with the chosen previous image release. Both keep `--fit-check` while `fit_check` is true. To turn it off, explicitly set `"fit_check": false` in `PROD_TF_VARS` (or in the administrator's variables file for manual recovery) and redeploy.

While `fit_check` is true, deploy or roll back only to a release that includes #225. Older releases reject `--fit-check` and fail to start. If the step 4 deploy fails and rolls back, the step 1 release runs with the fit check on. Fix forward, or switch it off and redeploy.

### Per-client signup limit (#302)

The Platform, SRE & Load Lead runs this live check after separate owner approval. It runs against the deployed release and releases nothing. One client can start five signups and create five accounts in a rolling hour across all app tasks. See [ADR 0018](../adr/0018-shared-signup-limit-in-production.md) and [ADR 0022](../adr/0022-email-first-signup.md).

Production runs with `resend_secret_arn` set, so signup is email-first: `start`, `verify`, then `complete` under `/api/auth/signup/`. To confirm it, `GET https://earsburning.app/api/auth/signup/status` must return `"mode": "email-first"`.

**Prerequisites**

- The team catch-all mailbox on `test.earsburning.app` from [#356](https://github.com/dystrophyless/earsburning/issues/356). Read codes only from that mailbox, never from the database or the mail sender's dashboard. Keep the mailbox address out of the repository, Issues and PRs.
- Two networks with different public IPv4 addresses, for example an office connection and a phone hotspot. No one on the first network may have started or completed a signup in the preceding hour, and no one may sign up from it during the check. The second network needs room for one signup start.
- Bash with `curl`, `jq`, `python`, `sha256sum` and AWS CLI v2, in an initialized production Terraform checkout. Keep one shell session for the whole check. Turn off shell tracing and terminal recording.

**Timing**

| Limit | Value |
| --- | --- |
| Emailed code | 10 minutes, 5 attempts |
| Password step (`verify` to `complete`) | 15 minutes |
| Mail to one address | once a minute, 5 an hour |
| Per-client limits | 5 starts and 5 created accounts in a rolling hour |
| Sixth `complete` | within an hour of the first account created, or the limit has room again |
| Cleanup | within 24 hours of `SINCE` |

The sixth `start` must also run within an hour of the first one. The proxy limits signup requests from one address to 10 a minute after a burst of 10, so the helper below waits 6 seconds before each request. That proxy refusal is also a `429` but has no `signup_rate_limited` code, and it does not count as a pass.

1. **Preflight.** Confirm that `EB_TRUST_PROXY_CLIENT_IP` is absent from the active `app` container definition. Then set up the session.

   ```bash
   set +x +e +u
   BASE=https://earsburning.app
   DOMAIN=test.earsburning.app
   RUN=$(python -c 'import secrets; print(secrets.token_hex(6))' | tr -d '\r')
   SINCE=$(date +%s)
   created_entries=()
   cleanup_task() {
     local overrides
     overrides=$(jq -cn --args \
       '{containerOverrides: [{name: "migrate", command: $ARGS.positional}]}' \
       -- -m discover.purge_accounts --domain "$DOMAIN" --run "$RUN" --since "$SINCE" "$@") || return
     aws ecs run-task --cluster earsburning-pilot --launch-type FARGATE \
       --task-definition "$(terraform -chdir=infra/pilot output -raw app_migration_task_arn)" \
       --network-configuration "$(terraform -chdir=infra/pilot output -json app_task_network)" \
       --overrides "$overrides" --output json |
       jq -er 'select((.failures | length) == 0 and (.tasks | length) == 1) | .tasks[0].taskArn'
   }
   ```

   Each `cleanup_task` starts one Fargate task with the released migration task definition, network and database configuration. Its `migrate` container already uses the `python -B` entrypoint. The command prints the task ARN only. Wait for the task to stop and check the container's exit code and its CloudWatch output before going on.

   Make these three checks before any signup request. Stop if any of them fails.

   ```bash
   curl -sS "$BASE/api/auth/signup/status"; echo
   echo "rt2-$RUN-probe@$DOMAIN"
   cleanup_task --precheck
   ```

   - The status response has `"mode": "email-first"`.
   - A test message you send from your own mail client to the printed probe address reaches the team mailbox.
   - The precheck task exits `0` and logs `users 0`. Exit `2` means invalid arguments or unavailable database configuration or driver. Exit `3` means refusal or database failure. The precheck requires all classified account tables, including the `collected_*` tables that the Reddit collector creates outside the numbered migrations.

2. **Define the signup helpers.** Codes are typed at a hidden prompt. Request bodies go through standard input, and cookies stay in a private temporary directory, so none of them reach command history or the screen. The helpers print the address number, step, status and error code only.

   ```bash
   PRIVATE=$(mktemp -d) && chmod 700 "$PRIVATE"
   PASS=$(python -c 'import secrets; print(secrets.token_urlsafe(24))' | tr -d '\r')
   ENROLL=()
   field() {
     python -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' \
       "$PRIVATE/body" "$1" 2>/dev/null | tr -d '\r'
   }
   post() { # number step; JSON body on stdin
     sleep 6
     rm -f "$PRIVATE/body" "$PRIVATE/head"
     STATUS=$(curl -sS --max-time 60 -o "$PRIVATE/body" -D "$PRIVATE/head" \
       -b "$PRIVATE/jar$1" -c "$PRIVATE/jar$1" -w '%{http_code}' \
       -H 'Content-Type: application/json' -H "X-Forwarded-For: 192.0.2.$1" \
       -H "X-Signup-Enrollment-Id: ${ENROLL[$1]}" \
       --data-binary @- "$BASE/api/auth/signup/$2")
     echo "$1 $2 $STATUS $(field code)"
   }
   start() {
     post "$1" start <<< "{\"email\":\"rt2-$RUN-$1@$DOMAIN\"}"
     [ "$STATUS" = 202 ] && ENROLL[$1]=$(field enrollmentId)
   }
   verify() {
     local code
     read -rsp "Code for address $1: " code; echo
     post "$1" verify <<< "{\"code\":\"$code\"}"
     [ "$STATUS" = 200 ]
   }
   complete() {
     local cookie digest proof
     post "$1" complete <<< "{\"password\":\"$PASS\"}"
     [ "$STATUS" = 201 ] || return
     cookie=$(sed -n 's/^set-cookie: eb_session=\([^;]*\).*/\1/Ip' "$PRIVATE/head" | tr -d '\r')
     if [ -z "$cookie" ]; then echo "STOP: 201 without a session cookie"; return 1; fi
     digest=$(printf '%s' "$cookie" | sha256sum | cut -d' ' -f1)
     proof=$(printf 'earsburning-signup-cleanup:%s' "$digest" | sha256sum | cut -d' ' -f1)
     created_entries+=("rt2-$RUN-$1@$DOMAIN=$proof")
     rm -f "$PRIVATE/head" "$PRIVATE/jar$1"
     echo "recorded ${#created_entries[@]}"
   }
   ```

   `complete` records every `201` for cleanup, including an unexpected sixth one. Each request carries a different client-supplied `X-Forwarded-For` documentation address. If a client could choose the counted address that way, the sixth requests below would succeed. Keep the signup sessions active until cleanup: do not sign out or use these accounts.

3. **Verify.** On the first network, note the public address and run five signups. Each must print `202`, `200` and `201`.

   ```bash
   FIRST=$(curl -4 -sS https://checkip.amazonaws.com | tr -d '\r\n')
   for n in 1 2 3 4 5; do start $n && verify $n && complete $n || break; done
   ```

   After all five succeed, try the sixth start:

   ```bash
   start 6
   ```

   It must print `6 start 429 signup_rate_limited`. It creates no enrollment and sends no mail. After a `signup_code_wrong`, run `verify` again for that number, then `complete`, then continue with the next numbers. For any other unexpected status, stop and go to cleanup.

   Switch to the second network. Confirm that the address differs, then start and verify the sixth signup there. Both requests must succeed with `202` and `200`.

   ```bash
   SECOND=$(curl -4 -sS https://checkip.amazonaws.com | tr -d '\r\n')
   [ -n "$SECOND" ] && [ "$SECOND" != "$FIRST" ] && start 6 && verify 6
   ```

   Switch back to the first network within the 15-minute password step and before the first account is an hour old.

   ```bash
   [ "$(curl -4 -sS https://checkip.amazonaws.com | tr -d '\r\n')" = "$FIRST" ] && complete 6
   ```

   It must print `6 complete 429 signup_rate_limited` and create no account. A `201` means the limit failed; the helper has recorded that account.

   An uncertain response (status `000`, a `5xx`, or no status) stops the run. So does a `201` without a cookie. Send no further signup request, clean up the recorded accounts and reconcile with the final precheck in step 4 before any new run. A new run waits an hour and uses a new `RUN`. Publish only the printed status lines in #302.

4. **Cleanup.** Use the recorded entries even if the status sequence differed from the expected one. If `echo ${#created_entries[@]}` prints `0`, skip the two deletion commands. Run the dry run and require exit `0` with a `users` count equal to the number of entries. Then apply with the same entries and require exit `0` and the same `users` count. The tool rechecks the signup session proofs and the whole batch's eligibility in the deletion transaction. On exit `3`, stop and investigate the refusal or database failure.

   ```bash
   cleanup_task --email "${created_entries[@]}"
   # After reviewing the completed dry run:
   cleanup_task --email "${created_entries[@]}" --apply
   # Always finish with this, even when nothing was recorded:
   cleanup_task --precheck
   ```

   The final precheck must exit `0` with `users 0`. It covers all six run addresses. Exit `3` with a registered address means an account remains that has no recorded proof, so the tool cannot remove it. Keep `RUN`, `DOMAIN` and `SINCE`, record in #302 that an account remains, and agree the next step with the owner.

   The proofs are passed as task arguments, so ECS task details and the AWS `RunTask` audit event hold them. A proof cannot sign in and matches nothing after deletion. Do not copy those records anywhere.

   Then remove local secrets, and delete the probe and all of this run's messages from the team mailbox, including its trash.

   ```bash
   rm -rf "$PRIVATE"
   unset PASS PRIVATE ENROLL created_entries
   ```

5. **Rollback.** To disable the limit, set `"trust_proxy_client_ip": false` in `PROD_TF_VARS` (or `trust_proxy_client_ip = false` in the administrator's Terraform inputs) and redeploy. The app gets `EB_TRUST_PROXY_CLIENT_IP=0`. An image rollback to a release before #302 also runs with the limit off, including when automatic rollback reuses the current Terraform inputs. Keep `0008_signup_slots.sql` applied in either case.

## Production deploys from GitHub (#206)

### One-time administrator bootstrap

1. Start with the existing encrypted Terraform state bucket and the account's GitHub OIDC provider for `https://token.actions.githubusercontent.com` with audience `sts.amazonaws.com`. The standing DEV deployment uses the same provider. Bootstrap the pilot using [First release](#first-release) if needed. Reconcile `infra/pilot` with the current configuration and keep a healthy app release with all three immutable ECR tags. The automated release needs that baseline for rollback.
2. Use a temporary AWS administrator session and a temporary `GITHUB_TOKEN` for an authorized repository administrator. The GitHub provider needs access to manage environments and Actions variables. Supply the state bucket output and the numeric GitHub IDs of the required reviewers. The subject below matches the immutable format used by standing DEV. Use `repo:dystrophyless/earsburning` as the prefix only when the repository emits the legacy subject. Select the matching format without changing repository-wide OIDC settings or adding a second provider. See the [GitHub OIDC subject formats](https://docs.github.com/en/actions/reference/security/oidc).

   ```bash
   terraform -chdir=infra/cicd init -backend-config="bucket=$STATE_BUCKET"
   terraform -chdir=infra/cicd plan -out=cicd.tfplan \
     -var="state_bucket=$STATE_BUCKET" \
     -var='github_subject=repo:dystrophyless@211993896/earsburning@1495246269' \
     -var="production_reviewer_ids=$PRODUCTION_REVIEWER_IDS"
   # After reviewing the plan:
   terraform -chdir=infra/cicd apply cicd.tfplan
   ```

   Set `PRODUCTION_REVIEWER_IDS` to a JSON list of numeric user IDs. If the production environment or its branch policy and variables already exist, import them into this root before applying. Remove the local plan and unset the temporary token after bootstrap.
3. Verify that the GitHub `production` environment allows only the `main` branch, requires reviewers, prevents self-review and disallows admin bypass. The dispatching user needs a separate eligible reviewer.

| Where | Setting | Value |
| --- | --- | --- |
| `production` environment variables | `PROD_DEPLOY_ROLE_ARN`, `PROD_STATE_BUCKET` | Created by `infra/cicd` from the deploy role and the existing state bucket. |
| `production` environment secret | `PROD_TF_VARS` | JSON object with the deployed pilot inputs, such as `enable_https` and any configured mail or model settings. Set `fit_check` and `model_secret_arn` together when enabling the Discover fit check. Omit `app_release` and `db_password`. The deploy ignores `db_password_version`. |
| Repository variables | `TF_PLAN_ROLE_ARN`, `TF_PLAN_PILOT_STATE_BUCKET`, `TF_PLAN_STANDING_STATE_BUCKET` | Created by `infra/cicd`. The plan runs on pull requests from branches in this repository that change `infra/`. |
| Repository secrets | `TF_PLAN_PILOT_VARS`, `TF_PLAN_STANDING_VARS` | JSON objects with the relevant deployed inputs. Include the running `app_release` and pilot `image_tag` when configured, and `alert_email` for standing DEV. To see the switch-on changes in a PR plan, the owner adds `"fit_check": true` and the drafts `model_secret_arn` to `TF_PLAN_PILOT_VARS`. The plan summary lists each changed resource address and its actions. Omit `db_password`. |

Routine releases use OIDC and the existing ECS execution role to inject application secrets. Keep database creation and rotation in the administrator workflow. The deploy role writes the pilot state and its lock, publishes to `earsburning-app`, registers app and migration task definitions, launches migrations in `earsburning-pilot` and updates only the app service. Broad grants cover ECR authorization, regional ECS deregistration and discovery APIs without practical per-resource scoping. DNS and ACM refresh permissions cover hosted-zone and certificate IDs in the account. See the [ECS IAM action reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonelasticcontainerservice.html).

The PR plan role reads the pilot and standing state objects and the AWS metadata required to refresh them. Some inventory APIs require account-wide reads. The role has no state writes or secret-value API access. State can still contain sensitive values. Repository write access and workflow changes are part of the trust boundary for same-repository PRs. Keep write-token access disabled for fork PR workflows.

### Deploy and rollback

1. In GitHub Actions, run **Deploy production** from `main` with the full SHA of a commit on `main`. The runner builds all three Linux amd64 images and requires a clean Trivy CRITICAL scan before the production job can proceed. After reviewing the requested SHA, approve the production job. The first 12 SHA characters form the release suffix.
2. The job checks that Terraform and ECS agree on the current app task and verifies the three rollback image digests against ECR. If older state has no release output, it recovers the release from the running task's image digests. It then publishes the new tags and checks the targeted app service plan before any schema change (#279). It applies a saved plan for the migration task, and the app service apply runs after the migration container exits successfully. These targeted plans reject dependency changes, so a pending infrastructure change stops the run before the migration with `Administrator apply required for changes to: <addresses>`. Use a reviewed administrator apply for those addresses, then rerun the deploy. The service depends on the HTTPS listener through its routing rule, and the listener's Content-Security-Policy contains the hash of the inline script in `pilot/index.html`. Editing that script therefore needs an administrator apply of `aws_lb_listener.https[0]` before the next deploy.
3. The job waits for ECS to stabilize on the expected task definition and retries the HTTPS checks on the apex health and login paths and the app and API hosts. A failed service apply, stabilization check or smoke check triggers a saved apply for the recorded release and repeats the checks. If the run stopped before the service apply began and ECS still runs the recorded task definition, the rollback step only reports that production still runs the previous release. The original run remains failed. Find the previous release and rollback result in the run summary. Keep all three images for each rollback candidate.
4. If rollback fails or the run is canceled after the service apply begins, use administrator access to inspect ECS and Terraform state before retrying. Recover with a reviewed pilot plan for the known-good `app_release` and repeat the health checks. Keep applied SQL migrations in place and preserve compatibility with both app revisions during rollout.

## Production hosts and mail authentication (#194)

`infra/pilot/hosts.tf` adds the production hosts to the same ALB. A second ACM certificate (DNS-validated, attached to the HTTPS listener by SNI) covers app, api and obs, so the issued apex certificate is not replaced.

| Host | Purpose | Routing |
| --- | --- | --- |
| earsburning.app | Landing and app | Priorities 5 and 10 (unchanged) |
| www.earsburning.app | Alias | 301 to the apex |
| app.earsburning.app | Production frontend | Priority 30, all paths to the app target group (pilot until `app_release` is set) |
| api.earsburning.app | Production API | Priority 31, all paths to the app target group |
| obs.earsburning.app | Observability entry | Priority 32, a fixed page that forwards to the CloudWatch dashboard `obs_dashboard` (default `earsburning-prod`). It shows no data; the console requires an AWS IAM sign-in. |

The HTTP listener redirects every host to HTTPS on the same host with 301. The HTTPS listener uses `ELBSecurityPolicy-TLS13-1-2-Res-2021-06` (TLS 1.2 and 1.3 only) and adds `Strict-Transport-Security: max-age=31536000` to every response.

Mail for sign-in codes (Resend): `send.earsburning.app` and `rsend.earsburning.app` are CNAMEs to the Resend targets in `resend_send_target` and `resend_rsend_target`, which carry bounces and SPF. DKIM (`resend._domainkey`) holds the public key from `resend_dkim_public_key`. `_dmarc.earsburning.app` publishes `p=none` from `dmarc_policy`, with an optional `rua` from `dmarc_rua`; move to `quarantine` after reviewing reports. These records were first published by hand, and were imported into state once with `terraform import` (#242).

Live checks after apply:

```sh
for h in app api obs; do curl -sI "http://$h.earsburning.app/" | grep -iE '^(HTTP|location)'; done
for h in app api obs; do curl -sI "https://$h.earsburning.app/healthz" | grep -iE '^(HTTP|strict-transport)'; done
openssl s_client -connect app.earsburning.app:443 -servername api.earsburning.app -tls1_1 </dev/null  # must fail
openssl s_client -connect app.earsburning.app:443 -servername api.earsburning.app -tls1_2 </dev/null | grep -E 'subject|Verify return'
curl -s https://obs.earsburning.app/ | grep -o 'console.aws.amazon.com[^"]*'
dig +short MX send.earsburning.app; dig +short TXT send.earsburning.app
dig +short TXT resend._domainkey.earsburning.app; dig +short TXT _dmarc.earsburning.app
```

## Inbound mail for privacy@ (#357)

Mail to `privacy@earsburning.app` is forwarded through ImprovMX (free tier) to the owner's existing personal mailbox, which is the permanent destination. Only the owner can read it, so other team members cannot see privacy requests. The owner checks it, including spam, and answers privacy requests within 30 days. The alias and its destination exist only in the ImprovMX dashboard. Never write the mailbox address, credentials or keys into any file, Issue, PR, commit message or shared log. The free tier forwards at most 500 messages a day and keeps logs for 7 days.

### 1. Setup by hand

Do all of this before the DNS records are published:

1. Use the owner's existing personal mailbox as the destination. It must not be the #356 test mailbox.
2. Create the ImprovMX account and add `earsburning.app`.
3. Create the `privacy` alias to that mailbox.
4. Delete the default `*` catch-all alias.
5. Add a mailbox filter that keeps mail sent to `privacy@` out of spam.

Keep the credentials and the address outside the repository.

### 2. Records

Both records are on the apex, in `infra/pilot/hosts.tf`:

| Resource | Type | Values |
| --- | --- | --- |
| `aws_route53_record.mail_inbound_mx` | `MX` | `10 mx1.improvmx.com`, `20 mx2.improvmx.com` |
| `aws_route53_record.mail_inbound_spf` | `TXT` | `v=spf1 include:spf.improvmx.com ~all` |

If the ImprovMX dashboard asks for different values, stop and change the code first. Add no DKIM or DMARC record it suggests. Later apex TXT values join the same record set.

### 3. Before applying

Record the public answers for the records that must not change:

```sh
for h in earsburning.app www.earsburning.app app.earsburning.app api.earsburning.app obs.earsburning.app dev.earsburning.app; do echo "== $h A"; dig +short A "$h"; done
for h in send rsend; do echo "== $h CNAME"; dig +short CNAME "$h.earsburning.app"; done
for h in resend._domainkey _dmarc; do echo "== $h TXT"; dig +short TXT "$h.earsburning.app"; done
```

### 4. Targeted apply only

Get the owner's approval of the saved plan. Apply from an administrator session, on the reviewed commit. `STATE_BUCKET` is the production state bucket (`PROD_STATE_BUCKET`).

```sh
python -B pilot/bundle.py
terraform -chdir=infra/pilot init -input=false -backend-config="bucket=$STATE_BUCKET"
terraform -chdir=infra/pilot plan -target=aws_route53_record.mail_inbound_mx -target=aws_route53_record.mail_inbound_spf -out=mail.tfplan
terraform -chdir=infra/pilot show mail.tfplan
terraform -chdir=infra/pilot apply mail.tfplan
```

The plan must show exactly 2 to add, 0 to change and 0 to destroy, or the apply stops. A full plan would also pick up unrelated merged changes. Do not commit the plan file or lock file changes. After an uncertain apply, compare state with Route 53 and do not retry blindly.

Until the change is merged, run no full apply from `main`, because it would delete the two records.

### 5. Live checks

```sh
dig +short MX earsburning.app
dig +short TXT earsburning.app
curl -s -o /dev/null -w '%{http_code}\n' https://earsburning.app/healthz   # 200
```

1. Repeat the lookups from step 3 and compare the answers.
2. Wait up to 15 minutes for cached "no MX" answers to expire.
3. From an address other than the destination, send a message with a unique subject and no real user data to `privacy@earsburning.app`. Check the inbox and spam.
4. After it arrives, send a message to a random unused address at the domain. Expect a bounce or rejection, and nothing in the mailbox after 10 minutes.

Record only UTC times, subjects and results, then update [the handoff](../HANDOFF.md).

### 6. Rollback

Never destroy an apex record set without reading it, because it may hold unrelated values added later.

1. Read both sets (`ZONE_ID` is the `earsburning.app` hosted zone):

   ```sh
   aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" --query "ResourceRecordSets[?Name=='earsburning.app.' && (Type=='MX' || Type=='TXT')]"
   ```

2. For a set with only ImprovMX values, save a destroy plan targeted at its resource:

   ```sh
   terraform -chdir=infra/pilot plan -destroy -target=<resource address> -out=mail-rollback.tfplan
   ```

3. For a set with anything else, do not destroy it. Change `records` in code (and its test) to keep every other value, including values added by hand, and remove only ImprovMX's. In a shared SPF string, remove only `include:spf.improvmx.com`. Save a plan targeted at that address, which must show an in-place change:

   ```sh
   terraform -chdir=infra/pilot plan -target=<resource address> -out=mail-rollback.tfplan
   ```

4. Review the saved plan with `terraform -chdir=infra/pilot show mail-rollback.tfplan`. Only the intended addresses and values may change, and every value that must stay is there. Stop on anything else.
5. Get the owner's approval. Read the sets again just before applying, and start over if they changed. Apply the saved plan with `terraform -chdir=infra/pilot apply mail-rollback.tfplan`, then read the sets back.
6. Before any full apply, remove destroyed resources from the code through a tracked change, or they will be created again.

## Remaining project requirements

See the [public TLS proof](tls-proof.md), [incident runbooks](RUNBOOKS.md) and [monthly cost estimate](finops.md) for the running pilot.

The course owner confirmed on 17 December 2026 that [earsburning.app](https://earsburning.app) meets the domain requirement. A .kz purchase is unnecessary. See [project context](../PROJECT.md).

The [temporary DEV preview](../../infra/dev/README.md) for #62 served the pilot at dev.earsburning.app in a separate VPC with disposable SQLite storage. After the local operator stopped, the stack was removed manually. CloudFormation reported DELETE_COMPLETE, the DEV DNS record was absent and the production health check returned HTTP 200. This test did not establish permanent staging.

Persistent separated environments and ingress routes, observability portal, HA capacity, route-specific distributed rate limits, full traces and correlated logs, alerts, load and chaos tests, restore drill and an observed certificate renewal remain outside this pilot. There is no automated PR plan runner or GitHub OIDC deployment role yet. Terraform ran using an interactive temporary administrator session with root privileges. Replace that provisioning path with a scoped role before routine deployments. Registrar delegation was changed in Name.com. AWS DNS records are in Terraform. Never give a CI job the interactive account credentials.

## Repair the production refresh permissions (#273)

Run [50377421122](https://github.com/dystrophyless/earsburning/actions/runs/50377421122) stopped at EC2 VPC attribute discovery before migration. After merging, use a fresh PowerShell session in the updated checkout with Terraform 1.13.5 on PATH and the existing administrator login. Confirm the AWS account, state bucket and repository first. Approve only **0 to add, 1 to change, 0 to destroy**, with an in-place update of `aws_iam_role_policy.deploy`. Stop on any other diff. The command does not start a release.

```powershell
$ErrorActionPreference = 'Stop'
$env:AWS_PROFILE = 'earsburning'
$env:AWS_DEFAULT_REGION = 'eu-central-1'
$repo = (git remote get-url origin) -replace '^.*github\.com[:/]', '' -replace '\.git$', ''
$meta = gh api "repos/$repo" | ConvertFrom-Json
if (!$meta.id -or !$meta.owner.id) { throw 'Check origin and GitHub login' }
$env:TF_VAR_production_reviewer_ids = "[$($meta.owner.id)]"
$env:TF_VAR_github_subject = "repo:$($meta.owner.login)@$($meta.owner.id)/$($meta.name)@$($meta.id)"
$bucket = aws s3api list-buckets --query 'Buckets[?starts_with(Name, `earsburning-pilot-state-`)].Name' --output text
if ($bucket -notmatch '^earsburning-pilot-state-[a-z0-9]+$') { throw 'Check state bucket' }
$env:TF_VAR_state_bucket = $bucket
$env:GITHUB_TOKEN = gh auth token
try {
    $session = aws configure export-credentials --profile earsburning --format process | ConvertFrom-Json
    if (!$session.AccessKeyId) { throw 'Renew AWS login' }
    $env:AWS_ACCESS_KEY_ID = $session.AccessKeyId
    $env:AWS_SECRET_ACCESS_KEY = $session.SecretAccessKey
    $env:AWS_SESSION_TOKEN = $session.SessionToken
    terraform -chdir=infra/cicd init -backend-config="bucket=$bucket"
    if ($LASTEXITCODE) { throw 'init failed' }
    terraform -chdir=infra/cicd apply '-target=aws_iam_role_policy.deploy'
    if ($LASTEXITCODE) { throw 'apply failed' }
} finally {
    $session = $null
    $env:GITHUB_TOKEN = $env:AWS_ACCESS_KEY_ID = $env:AWS_SECRET_ACCESS_KEY = $env:AWS_SESSION_TOKEN = $null
}
```

### Evidence and limits

On 19 December 2026 the live role returned implicit deny for DescribeVpcAttribute. A full operator plan against the pilot S3 state and running release with WAF and budget enabled recorded 88 distinct AWS provider operations. The diagnostic plan used an ephemeral test value for the required write-only database input. It proposed 1 addition, 4 changes and 1 destruction and was discarded. Never apply that diagnostic plan. The migration target without a database input also reported missing write-only arguments. Resolve that separate configuration issue before retrying deployment.

The provider calls mapped to 87 distinct IAM actions including the dependent [ALB permission for WAF](https://docs.aws.amazon.com/service-authorization/latest/reference/list_awswafv2.html). [Budget descriptions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_awsbudgetservice.html) share ViewBudget. S3 HeadBucket and HeadObject require ListBucket and GetObject. The two simulations used the rendered candidate alone and as additional policy on the live deploy role. Each allowed 89 read checks and implicitly denied GetSecretValue, SendMessage, PutRolePolicy, AssociateWebACL and ModifyDBInstance on the corresponding pilot resources. Cloud Map tag listing and SNS subscription attribute reads returned implicit deny with specific resource ARNs in the simulator and allowed with regional wildcard scope. IAM Access Analyzer returned no findings. The preview policy rendered identically.

An operator plan plus IAM simulation cannot establish that the OIDC role has completed a deployment. After apply, verify both release plans through the protected workflow. To roll back, review the previous inline policy and apply the same target from the prior revision. This restores the original discovery failure.
