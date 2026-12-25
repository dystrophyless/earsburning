UI: minor

# Plan for #377: production on one Lightsail server

## Approach

- New setup lives in `infra/server/`, still a restricted area. All other `infra/` folders are removed.
- One Compose project: `postgres`, `app`, `proxy` (nginx) and `certbot`. All but `postgres` use the host network; PostgreSQL publishes only on `127.0.0.1:5432`. The app keeps its loopback bind and Host check, so no application code changes.
- Without `QUEUE_URL` the app already collects on save and every 900 s, so there is no queue or worker container. No connection pooler: `max_connections=200`, and nginx caps concurrent requests at 60.
- A manually started workflow builds, scans and pushes images to GHCR. GitHub gets no AWS credential or SSH key.
- The owner releases with `sudo python3 /opt/earsburning/infra/server/release.py <sha>`.
- One operations lock keeps release, backup and restore from overlapping.
- AWS resources come from Terraform in `infra/server/aws` with local state. The backup access key is created by hand.
- DNS uses Name.com's free DNS. `pilot/index.html` stays in place and nginx serves it.
- One free external monitor covers uptime and the backup heartbeat (default Better Stack; confirm its terms).

## Files

**New in `infra/server/`**

- Images and web: `Dockerfile`, `Proxyfile` (each with `.dockerignore`), `nginx.conf`, `site.conf.template`, `reload.sh`.
- Services: `compose.yaml`, `compose.test.yaml`.
- Operations: `common.py`, `release.py`, `backup.py`, `restore.py`, `bootstrap.sh`, `eb-backup.service`, `eb-backup.timer`, `{app,db,backup,server}.env.example`.
- Tests: `test_{image,nginx,landing,compose,release,backup,restore,stack}.py`.
- AWS: `aws/main.tf`, `aws/versions.tf`, `aws/.terraform.lock.hcl`, `aws/tests/server.tftest.hcl`.

**Other new:** `.github/workflows/release-images.yml`, `docs/infra/server.md` (the only current operating guide).

**Changed**

- `pilot/index.html`, `.github/workflows/agent-checks.yml`, `security.yml`.
- `.env.example`, `.gitignore`, `README.md`, `discover/README.md`, `discover/events.py` (comment), `loadtest/README.md`.
- `docs/PROJECT.md`, `HANDOFF.md`, `specs/ARCHITECTURE.md`, `product/pilot-results.md`, `legal/privacy.md`, `legal/data-deletion.md`, `agents/PHONE.md`, `agents/SKILLS_INVENTORY.md`.
- History banner only: `docs/infra/{README,pilot,RUNBOOKS,backup-restore-drill,chaos-drills,finops,postmortem-01,tls-proof,5xx-replay-2026-12-21}.md`, `docs/load-testing/REPORT.md`, `docs/agents/DEV_CONTRACT.md`.

**Removed**

- `infra/{app,bootstrap,chaos,cicd,dev,loadtest,pilot,standing}/`.
- `pilot/` except `index.html`; `loadtest/stand/` except `options.test.mjs` and `plan.test.mjs` (they test the retained local suite).
- `.github/workflows/{deploy-production,provision-dev,standing-dev}.yml`, `.github/scripts/deploy-tf-vars.test.mjs`.

## Interfaces

### Server layout and settings

| Path | Content |
| --- | --- |
| `/opt/earsburning` | Repository clone at the released commit |
| `/etc/earsburning/*.env` | Root-only (0600), filled by the owner |
| `/var/lib/earsburning/` | `release.env` (`EB_IMAGE_TAG`), `operations.lock`, temporary `backups/` |

| Env file | Keys |
| --- | --- |
| `app.env` | `RESEND_API_KEY`, `EB_MAIL_FROM`, `OPENROUTER_API_KEY`, `PGPASSWORD`, `EB_LOG_KEY` |
| `db.env` | `POSTGRES_PASSWORD` |
| `backup.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `EB_BACKUP_BUCKET`, `EB_BACKUP_PING_URL` |
| `server.env` | `EB_DOMAIN`, `EB_ACME_EMAIL`, `EB_IMAGE_REPO`, optional `EB_ACME_SERVER` |

All but `EB_ACME_SERVER` are required to release. The app never receives `backup.env`. `bootstrap.sh` generates the passwords and log key without printing them and derives the image repository from the clone's remote, so no account name is written into new files.

### Compose (`name: earsburning`)

- `postgres`: `postgres:17-alpine` at the digest CI pins; database `discover`; volume `pgdata`.
- `app` and `proxy`: `${EB_IMAGE_REPO}-{app,proxy}:${EB_IMAGE_TAG}`. The app runs `--sources hn,stackexchange,lemmy --verify-email` with `EB_MANAGED_SCHEMA=1`, keeping the entrypoint `--auth --secure-cookies --port 8767 --trust-proxy-client-ip`.
- `certbot` renews every 12 h; `migrate` and `awscli` are on-demand tools. Third-party images are pinned by digest.
- Long-running services use `restart: unless-stopped`. All log to journald, limited to 500 MB and 14 days.

### nginx

- Port 80: ACME challenges; everything else 301 to the HTTPS apex.
- Port 443: TLS 1.2/1.3 only; `www` 301s to the apex; unknown hosts are rejected.
- `/` and `/index.html`: the static landing page with HSTS, `X-Frame-Options DENY`, `nosniff`, no referrer, no store and a CSP that allows only the page's one script (by hash) and no connections.
- `/events/`: 404. All other paths proxy to `127.0.0.1:8767` with the current rate limits, 64k body limit and 180 s timeout.
- Headers to the app: `Host 127.0.0.1:8767`; both `X-Real-IP` and `X-Forwarded-For` are **overwritten** with the connecting address. The app counts a forwarded value as a second limit key, so a visitor's value must never pass through.
- Certificates are picked up by a reload every 6 h.

### Scripts

`common.py` provides `Refused`, `Busy(Refused)`, `Settings(repo_dir, config_dir, state_dir, domain, image_repo)`, `load_settings`, `read_env`, `missing_keys`, `operations_lock(settings, wait=0.0)`, `compose(settings, tag, *args)`, `current_release` and `healthy(settings, tag)`. `healthy` requires the app container to run `tag` and a verified HTTPS `/healthz` 200 through nginx. Error output names keys, never values.

**Lock.** An OS file lock, freed when its process exits. Release and restore do not wait (exit 2 when taken). The backup command waits up to `EB_BACKUP_LOCK_WAIT` (3600 s), then fails without a ping. `release` calls `backup()` in-process under its own lock.

**`release.py`**
1. Lock; require a 40-hex `sha` on `origin/main` and every key.
2. Check out, pull images, back up if a release exists, run migrations.
3. Issue the certificate if missing, start services, check health, record `release.env`.

Exit 0 released; 2 refused before switching (running version unchanged); 1 new version failed and the previous one is restored (first release: app stopped); 3 restoring the previous version failed.

**`backup.py`** dumps `discover`, checks the dump with `pg_restore --list`, uploads it to `s3://<bucket>/db/earsburning-<UTC>.dump`, then pings. It deletes the local file in every case and never pings after a failure. It runs daily at 20:00 UTC, `Persistent=true`.

**`restore.py <file>`** never drops a database.
1. Lock; require a release and a dump that passes `pg_restore --list`. Otherwise exit 2 with nothing changed.
2. Stop `app`. It stays stopped for the whole restore: app pages return a normal error and nothing can be written.
3. Rename `discover`, if present, to `discover_before_<UTC>`.
4. Create an empty `discover_restore_<UTC>`, restore into it, migrate it and query `users`.
5. Rename it to `discover`, start `app`, check health. Print the user count and the set-aside name for the owner to check. Exit 0.

Any failure after step 1 exits 1 with `app` stopped, and the message states which case applies:

| Failure | `discover` | Backups and release |
| --- | --- | --- |
| Before the rename in step 3 | Present and untouched | Work as usual on it |
| After the rename | Absent: a restored copy already named `discover` is renamed aside again | The nightly backup fails with no success ping; a release is refused at its backup step |

The state is in PostgreSQL and survives reboots. If renaming the restored copy aside fails, the message says that `discover` is the unverified copy.

### AWS (`infra/server/aws`)

- Variables: `admin_cidrs` (required, not `0.0.0.0/0`), `budget_email` (required), `region` (`eu-central-1`), `budget_probe_usd` (`null`).
- Lightsail `ubuntu_24_04`, `small_3_0`, IPv4, static IP. Ports 80 and 443 public; 22 from `admin_cidrs` and the Lightsail console.
- S3 bucket: private, AES256, TLS only, versioned, Object Lock governance 14 days, expiry 14 days, old versions removed one day later.
- IAM user `earsburning-backup`: only `s3:PutObject` on `db/*`.
- $20 monthly budget emailing at 100% of actual spend, with credits and refunds excluded. A temporary test budget exists only when `budget_probe_usd` is set.

### Workflows

- `release-images.yml`: manual, a `main` SHA; build, fail on critical Trivy findings, push `ghcr.io/<repository>-{app,proxy}:<sha>`.
- `security.yml`: Trivy on the two images; Terraform validate and test for `infra/server/aws` only; the AWS plan job is removed.
- `agent-checks.yml`: old infra tests removed; `infra/server` linted and tested; new `server-stack` job with skips forbidden.

### Landing text (no layout or style change)

| Place | New text |
| --- | --- |
| `#disclosure` | "Early access hasn’t opened yet. This is a price preview: nothing is recorded and you won’t be charged." |
| `#continue-plan` | "See summary — $N/month" |
| `#thanks-title` | "Your plan summary." |
| `#invitation` (hidden) | Removed |

Event sending, invitation parsing and their observer are removed from the script.

### Privacy documents

Processors: AWS Frankfurt, Resend, OpenRouter and its model provider, ImprovMX. Backups deleted within 17 days, logs within 14. Landing visits no longer collected. No Secrets Manager. A restore keeps the replaced database on the server until the owner deletes it, and deletion requests cover such copies too.

### DNS records

Copy from `infra/pilot/hosts.tf` before deleting it: `@` and `www` A to the static IP; `@` MX `10 mx1.improvmx.com`, `20 mx2.improvmx.com`; `@` TXT `v=spf1 include:spf.improvmx.com ~all`; `send` CNAME `send.forge.rmta.net`; `rsend` CNAME `rsend-euw1.forge.rmta.net`; `resend._domainkey` TXT (the DKIM default); `_dmarc` TXT `v=DMARC1; p=none; adkim=r; aspf=r`.

## Owner actions

1. Check the AWS account is on the paid plan (the free plan closes the account).
2. Apply Terraform, create the backup key, run `bootstrap.sh`, fill the env files.
3. Set up the monitors and DNS.
4. Build images, make both GHCR packages public once, release.
5. Run the renewal rehearsal, a backup, a restore and the live checks.
6. **Criterion 23:** evidence is the configured $20 budget (before credits, owner's email) and a received test email from a temporary lower threshold. Once the month shows spend with credits excluded, apply with `budget_probe_usd` below it, wait for the email (a day or more), then apply without it. No extra spending. It stays pending until the email arrives.

## Risks

- Rollback is image-only, so the previous version must work on the newer schema.
- A restore takes the app down until it succeeds; after a failure it stays down until the owner acts.
- A failure before the rename leaves `discover` as it was, so backups keep running on it, even if it was the empty database of a fresh server.
- Saved database copies hold personal data and stay until the owner deletes them.
- Manual Compose commands bypass the lock.
- Host network exposes the server's loopback to containers; the page fetcher already refuses non-public addresses.
- Releasing before DNS works fails at certificate issuance; repeated retries hit Let's Encrypt limits.
- IPv4 only: add no AAAA records.
- Third-party images are not scanned by Trivy.
- Keep a private copy of the Terraform state.
- The old account still holds personal data; the owner may ask AWS Support to close it.

## Verification by criterion

| Criteria | How |
| --- | --- |
| 1, 2 | Stack test for redirects, TLS and HSTS; live browser, `curl`, `openssl` |
| 3 | Stack test with a local ACME server (issue and forced renewal); `renew --dry-run` on the server |
| 4–6 | Live journey; CI browser journey offline |
| 7 | Existing onboarding and reply-draft failure tests |
| 8 | `test_release.py`, `test_compose.py` |
| 9, 10 | `test_nginx.py`; stack test with forged headers and PostgreSQL stopped |
| 11–13 | `test_landing.py`, stack test, before/after screenshots at 360 and 1440 px |
| 14 | Review against recorded figures |
| 15 | Terraform test; stack test for loopback binds |
| 16, 17 | Stack test saves an account and a product and checks both after a second release and a Docker restart; live reboot |
| 18, 19 | `test_backup.py`, Terraform test, captured upload; live upload, refused read and delete |
| 20 | Stack test restores the exact uploaded bytes into an empty database and signs in; a failed load leaves the app stopped and no backup succeeds. `test_restore.py` covers failures before and after the rename; live restore from S3 |
| 21 | Live: stop the proxy briefly |
| 22 | `test_backup.py`; live paused heartbeat |
| 23 | Terraform test; live budget and test email |
| 24, 25 | `test_compose.py`, `bootstrap.sh` review, stack test log search |
| 26 | Workflow review |
| 27, 28 | `test_release.py` |
| 29, 30 | Live messages and headers |
| 31, 32 | `git grep` for AWS sign-in actions and removed paths |
| 33 | PR checks |
| 34 | Document and link review |
