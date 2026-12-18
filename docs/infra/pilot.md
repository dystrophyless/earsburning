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

- **Service.** `earsburning-app` runs one Fargate task in the pilot cluster with two read-only containers: `proxy` (nginx on 8080, rewrites Host for the Discover server and serves the ALB health check) and `app` (`python -m discover --auth --secure-cookies` on 127.0.0.1:8767, sources Hacker News, Stack Exchange and Lemmy). A third, non-essential `adot` collector sidecar forwards traces to X-Ray and app metrics to CloudWatch (#195). Both images live in the immutable, scan-on-push ECR repository `earsburning-app` as `app-<release>` and `proxy-<release>`; Terraform pins their digests. The execution role pulls images, writes `/earsburning/app` logs and reads only the listed secrets. The task role only writes X-Ray traces and EMF metrics into `/earsburning/app`. See [production SLOs and alerts](RUNBOOKS.md#production-slos-and-alerts) for the dashboard, alarms and Telegram alert setup.
- **Database.** A private, encrypted PostgreSQL 17 instance (`db.t4g.micro`, 20 GB gp3, single AZ) accepts 5432 only from the app security group. Backups are kept seven days, deletion protection is on and a final snapshot is taken on deletion. The app connects with `sslmode=verify-full` against the RDS CA bundle baked into the image. The password is a write-only value: it reaches RDS and the `earsburning-app-db` secret but never Terraform state or Git. ECS injects it as `PGPASSWORD`.
- **Optional keys.** Set `resend_secret_arn` (plus `mail_from`) to require emailed sign-up codes, and `model_secret_arn` with `model_id` to enable AI profile drafts during onboarding. Without them sign-up is immediate and onboarding is filled in by hand. Create those secrets by hand in Secrets Manager; never put their values in variables files.

### First release

1. With the reviewed plan and a temporary operator session, generate a password locally without printing it, for example `export TF_VAR_db_password="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"`. Plan and apply with `app_release` empty. This creates the repository, log group, security groups, secret and database. Review that no pilot resource, domain record, certificate or table changes, apart from the added ALB egress rule.
2. From the merged main revision, build `infra/app` images for linux/amd64, scan them (Trivy, HIGH and CRITICAL fail) and push both tags with the same release (the short commit SHA). Wait for the ECR scan.
3. Plan with `-var app_release=<release>` and without `TF_VAR_db_password` (the version did not change). Apply. Wait for the target group to report healthy, then verify `/`, `/login`, `/signup`, `/healthz`, a disposable sign-up through onboarding to `/feed`, and that the account survives a forced new deployment.

### Rollback and rotation

For an app regression, apply the previous known-good `app_release`; the deployment circuit breaker also rolls back a replacement that never becomes healthy. To take the app off the domain while keeping data, apply with `app_release` empty: routing returns to the pilot and the service is removed, while the database and images remain. To rotate the database password, set a new `TF_VAR_db_password`, increase `db_password_version`, apply, then force a new deployment so tasks read the new secret. Never disable deletion protection without a fresh manual snapshot. See the [cost estimate](finops.md#production-app-with-postgresql-189): about $29/month for the app before usage.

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

Mail for sign-in codes (Resend): `send.earsburning.app` has an MX to `feedback-smtp.<resend_region>.amazonses.com` and SPF `v=spf1 include:amazonses.com ~all`. `_dmarc.earsburning.app` publishes `p=quarantine` with an optional `rua` from `dmarc_rua`. DKIM (`resend._domainkey`) is created only when `resend_dkim_public_key` holds the public `p=...` value from the Resend domain page; it is public, not a secret. Set `resend_region` to the region chosen when adding the domain in Resend.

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

## Remaining project requirements

See the [public TLS proof](tls-proof.md), [incident runbooks](RUNBOOKS.md) and [monthly cost estimate](finops.md) for the running pilot.

The course owner confirmed on 17 December 2026 that [earsburning.app](https://earsburning.app) meets the domain requirement. A .kz purchase is unnecessary. See [project context](../PROJECT.md).

The [temporary DEV preview](../../infra/dev/README.md) for #62 served the pilot at dev.earsburning.app in a separate VPC with disposable SQLite storage. After the local operator stopped, the stack was removed manually. CloudFormation reported DELETE_COMPLETE, the DEV DNS record was absent and the production health check returned HTTP 200. This test did not establish permanent staging.

Persistent separated environments and ingress routes, observability portal, HA capacity, route-specific distributed rate limits, full traces and correlated logs, alerts, load and chaos tests, restore drill and an observed certificate renewal remain outside this pilot. There is no automated PR plan runner or GitHub OIDC deployment role yet. Terraform ran using an interactive temporary administrator session with root privileges. Replace that provisioning path with a scoped role before routine deployments. Registrar delegation was changed in Name.com. AWS DNS records are in Terraform. Never give a CI job the interactive account credentials.
