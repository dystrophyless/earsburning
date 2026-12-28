# Single-server production guide

This is the current operating guide for `earsburning` in production. Everything runs on one AWS Lightsail instance (`ubuntu_24_04`, `small_3_1`, Mumbai `ap-south-1`, IPv4 only, about $12/month) using Docker Compose: `postgres`, `app`, `proxy` (nginx) and `certbot`. Backups go daily to an encrypted, versioned S3 bucket in `ap-south-1`.

Do not commit secrets, Terraform state, env files, AWS account names or personal mailbox addresses. Live checks on the real server remain pending until recorded with evidence in the checklist below.

## 1. AWS account and sign-in

The account is signed in with **AWS Builder ID**, and only the Mumbai region (`ap-south-1`) is allowed.

1. Install AWS CLI **2.32.0 or later**.
2. Sign in to create a session (valid for up to 12 hours):

```sh
aws login --profile earsburning
```

3. In the same terminal where you will run Terraform, export temporary credentials from that session.

PowerShell:

```powershell
aws configure export-credentials --profile earsburning --format powershell | Invoke-Expression
```

POSIX shell:

```sh
eval "$(aws configure export-credentials --profile earsburning --format env)"
```

The exported credentials are short-lived: run the export command again if Terraform reports they expired. Never save or paste exported credentials. After each setup session, run `aws logout` (and `aws sso logout` if used) so no unattended AWS sign-in stays on the laptop.

Do not use the root user or create an administrator access key.

**Free plan:** when the credits or the term end, AWS closes the account, the site stops, and the server and backups become unreachable. Before then, upgrade the account plan, or download the latest database backup (see section 8) and keep a private encrypted copy of `terraform.tfstate`.

## 2. Provision AWS resources

Terraform lives in [infra/server/aws](../../infra/server/aws) with local state. Sign in and export temporary credentials (section 1) before running Terraform.

Required variables:

- `admin_cidrs`: list of IPv4 CIDRs allowed on port 22 (`0.0.0.0/0` is rejected; Lightsail console SSH is also allowed).
- `budget_email`: email address for AWS budget alerts (enter privately, never commit).

Optional variables:

- `region`: defaults to `ap-south-1`.
- `budget_probe_usd`: defaults to `null`; used only during the budget email test in section 10.

```sh
cd infra/server/aws
terraform init
terraform plan -var='admin_cidrs=["<your-ip>/32"]' -var='budget_email=<your-budget-email>'
```

**Stop here for a read-only check.** Confirm `terraform plan` completes without a sign-in or region error and review the planned changes before creating anything; `terraform plan` creates no AWS resources.

When you are ready to provision the resources:

```sh
terraform apply -var='admin_cidrs=["<your-ip>/32"]' -var='budget_email=<your-budget-email>'
terraform output
```

Note the `static_ip` and `backup_bucket` outputs. Store a private encrypted copy of `terraform.tfstate` outside the repository.

In IAM, open the `earsburning-backup` user (which allows only `s3:PutObject` on `db/*` in the backup bucket) and create one access key by hand. Save its access key ID and secret key for `backup.env` in section 3. The `earsburning-backup` key stays the only access key created.

## 3. Prepare the server

SSH to the server as `ubuntu` through the Lightsail browser console, or with a passphrase-protected SSH key that is not loaded into an SSH agent so no unattended SSH access stays on the laptop. Clone the repository to `/opt/earsburning`, and run `bootstrap.sh` as root:

```sh
sudo git clone <repository-url> /opt/earsburning
sudo bash /opt/earsburning/infra/server/bootstrap.sh
```

`bootstrap.sh` is safe to re-run, prints no secrets, and never starts, stops or restarts `eb-release.service`. It installs `docker.io`, `docker-compose-v2` and `git`, enables Docker, creates a 2 GB swap file, caps journald at `500M` and `14day`, creates `/etc/earsburning` (`0700`), `/var/lib/earsburning` (`0700`), `/var/lib/earsburning/backups` (`0700`) and `/var/lib/earsburning/public` (`0755`), clones `/opt/earsburning-releaser` from the `origin` URL of `/opt/earsburning` (`--branch main --single-branch`) if its `.git` directory is missing, copies missing env templates with mode `0600`, generates matching random `PGPASSWORD` and `POSTGRES_PASSWORD` values plus `EB_LOG_KEY`, derives `EB_IMAGE_REPO` from the `origin` remote (`ghcr.io/<owner>/<repo>` in lowercase), installs `eb-backup.{service,timer}` and `eb-release.{service,timer}`, runs `daemon-reload`, and enables `eb-backup.timer` (daily at `20:00 UTC`, `Persistent=true`) and `eb-release.timer` (`OnBootSec=5min`, `OnUnitInactiveSec=5min`).

Fill the remaining empty values in `/etc/earsburning/*.env` (`0600`). Live keys (`RESEND_API_KEY`, `OPENROUTER_API_KEY`) must be new keys typed straight into the server at first setup, never kept on the laptop or in the browser (see [PAID_SERVICES.md](../agents/PAID_SERVICES.md)):

| File | Keys | Notes |
| --- | --- | --- |
| `app.env` | `RESEND_API_KEY`, `EB_MAIL_FROM`, `OPENROUTER_API_KEY`, `PGPASSWORD`, `EB_LOG_KEY` | `PGPASSWORD` and `EB_LOG_KEY` are generated by `bootstrap.sh`. Default `EB_MAIL_FROM`: `earsburning <noreply@earsburning.app>`. |
| `db.env` | `POSTGRES_PASSWORD` | Generated to match `PGPASSWORD`. |
| `backup.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `EB_BACKUP_BUCKET`, `EB_BACKUP_PING_URL` | Use the `earsburning-backup` key and `backup_bucket` output. Default region: `ap-south-1`. |
| `server.env` | `EB_DOMAIN`, `EB_ACME_EMAIL`, `EB_IMAGE_REPO`, optional `EB_ACME_SERVER` | Default `EB_DOMAIN`: `earsburning.app`. Leave `EB_ACME_SERVER` empty for Let's Encrypt production. |

All keys except `EB_ACME_SERVER` are required before `release.py` will run.

Versioned settings belong in `compose.yaml` or code, not in `*.env.example`. The env templates only seed first setup and hold secret names; the automatic releaser never edits `/etc/earsburning/*.env`. A new required secret blocks releases (waiting state) until the owner types it into the server. Changes under `infra/server/aws` are not released automatically.

## 4. External monitoring

Set up a free external monitor (Better Stack by default; confirm its current free-tier terms before relying on it):

1. **Uptime check:** poll `https://earsburning.app/healthz` and alert on down and recovery.
2. **Backup heartbeat:** create a daily heartbeat matching `eb-backup.timer` (`20:00 UTC`, plus grace period) and copy its ping URL into `EB_BACKUP_PING_URL` in `/etc/earsburning/backup.env`.

`backup.py` pings this URL only after `pg_dump`, `pg_restore --list` and the S3 upload all succeed.

## 5. DNS records (Name.com)

Use Name.com default nameservers. The server is IPv4 only: **do not add AAAA records**.

| Host | Type | Value |
| --- | --- | --- |
| `@` | `A` | `<static_ip>` |
| `www` | `A` | `<static_ip>` |
| `@` | `MX` | `10 mx1.improvmx.com` |
| `@` | `MX` | `20 mx2.improvmx.com` |
| `@` | `TXT` | `v=spf1 include:spf.improvmx.com ~all` |
| `send` | `CNAME` | `send.forge.rmta.net` |
| `rsend` | `CNAME` | `rsend-euw1.forge.rmta.net` |
| `resend._domainkey` | `TXT` | `p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQC9GaIuYIqy52b7urvL8uH6uHkSHkTAfLclRVO+melEO63eL8tsKU7vmAyg0f+aorgci+K+wVuUukZnMiujQK57IX1kNABaBx+ReVY67NAGLgGtI3YGSln+g+nDwFEnZN9R+enfTjXzRaLF08NtC/NZndB04IYCiDQxG1ViVMHMUwIDAQAB` |
| `_dmarc` | `TXT` | `v=DMARC1; p=none; adkim=r; aspf=r` |

Check the `send`, `rsend` and `resend._domainkey` values in the Resend dashboard and update them if Resend shows different values. In ImprovMX, configure only the `privacy` alias pointing to the owner's personal mailbox; never record that destination address in the repository.

Wait until `earsburning.app` and `www.earsburning.app` resolve to `<static_ip>` before the first release, otherwise Let's Encrypt issuance fails and repeated retries hit rate limits.

## 6. Automatic release, status and recovery

First production setup has not been done yet, so the site is not live. Once setup is complete, merging to `main` publishes images and the server releases them automatically within minutes, one release at a time.

### Image build

Every push to `main` runs `.github/workflows/release-images.yml` (also runnable via `workflow_dispatch` with `ref` set to a 40-hex commit SHA on `main`). It verifies the SHA is on `main`, builds `linux/amd64` images, fails on critical Trivy findings and pushes `<EB_IMAGE_REPO>-app:<sha>` and `<EB_IMAGE_REPO>-proxy:<sha>` to GHCR. It references no secrets, holds no cloud or server credential, and has no deploy step.

### Timer and releaser copy

`eb-release.timer` fires 5 minutes after boot (`OnBootSec=5min`) and 5 minutes after the previous run finishes (`OnUnitInactiveSec=5min`). It starts `eb-release.service`, which:

- runs from a separate copy at `/opt/earsburning-releaser` (not `/opt/earsburning`),
- removes `/opt/earsburning-releaser/.git/index.lock` if present, fetches `origin main` and resets to `origin/main` (each `ExecStartPre` has a `-` prefix so a failed fetch still starts the releaser to count and report it),
- runs `python3 /opt/earsburning-releaser/infra/server/autorelease.py` with `Type=oneshot`, `TimeoutStartSec=1h`, `UMask=0077` and journal output,
- uses `Wants=docker.service network-online.target` (never `Requires=docker.service`, so a Docker upgrade does not stop an active release).

`autorelease.py` targets the live checkout `/opt/earsburning`. Changes merged close together go out in one release.

### First release only

Before `/var/lib/earsburning/release.env` exists, `autorelease.py` does nothing. For the first release only (after the first images are built and both GHCR packages are set to **public**), run:

```sh
sudo python3 /opt/earsburning/infra/server/release.py <40-hex-commit-sha>
```

After `release.env` is recorded, do not run `release.py` by hand; the timer handles subsequent releases.

### How each tick works

1. Read `EB_IMAGE_TAG` from `/var/lib/earsburning/release.env`. If missing, exit `0`.
2. Retry any unsent alert email stored in `/var/lib/earsburning/autorelease.json`.
3. Fetch `origin main` in `/opt/earsburning` and read `origin/main` as the target commit.
4. If the target was already handled, refresh `release.json` and stop.
5. Every new head of `main` is released (with backup and health check); there is no path filter. If `recover` is unset, diff `<running>..<target>` with `git diff --name-only --no-renames -z` (split on NUL) only to decide whether to run `bootstrap.sh`. If the diff fails, enter `waiting`.
6. Save `recover` (`"broken"` if already `"broken"`, else `"interrupted"`) to `/var/lib/earsburning/autorelease.json` (mode `0600`, replaced atomically), then call `release.release()`. Pass `prepare` (running `bash /opt/earsburning/infra/server/bootstrap.sh`) if `recover` was already set or the diff touches `infra/server/bootstrap.sh` or any `*.service` or `*.timer` file under `infra/server/` (excluding `infra/server/aws/`).

Inside `release.py`, under `/var/lib/earsburning/operations.lock`:

1. Verify the 40-hex SHA, required env keys and that the SHA is an ancestor of `origin/main`.
2. If a release is already recorded, delete `/opt/earsburning/.git/index.lock` if present and run `git checkout --force --detach <recorded commit>`. **Once a release is recorded, local edits in `/opt/earsburning` are discarded.** Later restores and rollbacks return to that recorded commit rather than whatever HEAD an interrupted run left.
3. Check out `<target>`, pull both images (`app` and `proxy`), take a pre-release backup (if a release is already recorded), run `prepare` if passed, start `postgres`, run `migrate`, issue the TLS certificate if missing (`certbot certonly --standalone`), start `app`, `proxy` and `certbot`, and check `https://<domain>/healthz` via `127.0.0.1:443` with the running container matching `<target>`.
4. On success, write `/var/lib/earsburning/release.env` (`0600`) and prune older images from this repository (keeping current and previous).
5. If `prepare` ran (even if it raised) and the outcome is not `0`, run `prepare` once more after restoring the checkout (and on rollback, after the previous containers are started and checked). On rollback, a failure in this second call returns `3` so the owner gets the attention alert (never "previous version restored"). On earlier refusal paths, it logs a warning without command output and keeps exit `2`; the automatic releaser then keeps `recover` set, so the next attempt runs `prepare` again.
6. If the checkout of the previous commit fails, `prepare` is not run again, because it would apply the failed target's host configuration. The exit code is `3` on rollback (the previous containers are still started if possible), on a first release, and on a refusal after `prepare` ran. A refusal before `prepare` keeps exit `2` and logs a warning; the next release checks out the recorded commit first.

`release.py` exit codes:

| Code | Meaning |
| --- | --- |
| `0` | Released and healthy. |
| `2` | Busy (lock held) or refused before switching services; running version unchanged. A failed checkout restore is logged as a warning. |
| `1` | New version failed; previous version restored and healthy (or on the first release, `app` is stopped). |
| `3` | Restoring the previous version, its checkout or its host configuration failed, or a failed first release could not stop `app`; inspect immediately. |

### Status file (`release.json`)

`proxy` mounts `${EB_STATE_DIR:-/var/lib/earsburning}/public:/usr/share/nginx/status:ro` (read-only, `proxy` only). `site.conf.template` serves `location = /release.json` with `Cache-Control: no-store`, `Strict-Transport-Security: max-age=31536000`, `X-Frame-Options: DENY` and `X-Content-Type-Options: nosniff` (all `always`), with no proxying or directory listing (`404` when missing).

`bootstrap.sh` creates `/var/lib/earsburning/public` with mode `0755` and is the only owner of the directory's permissions. If the directory is missing, `autorelease.py` does not create it: it logs a message, skips the status file and carries on; run `bootstrap.sh` to restore it. `autorelease.py` writes `release.json` there atomically with mode `0644` and keys `live` (always read from `release.env` after the attempt), `target`, `state`, `reason` (fixed text, never command output, paths or config values) and `at` (UTC timestamp).

| State | When it is set | `recover` and handling | Email |
| --- | --- | --- | --- |
| `live` | Exit `0`. | Cleared; target marked handled. | None. |
| `failed` | Exit `1` (previous version restored and healthy), or unexpected exception while the running version still passes the health check and the state is not already `broken`. | Cleared on exit `1`; kept as `"interrupted"` on unexpected exception; target marked handled. | Sent once. |
| `broken` | Exit `3` (rollback failed), unexpected exception with failing health check, or any unexpected exception while already `"broken"`. | Set to `"broken"`; target marked handled. While `"broken"`, reported state stays `broken` (including during waiting) until an attempt returns `0` or `1`. | Sent in the same tick. |
| `waiting` | Fetch failed, diff failed or exit `2` (for example busy lock, missing key/secret, failed pull, backup or `prepare`). | Restored to its value before the tick, or `"interrupted"` if restoring the host configuration failed; target retried. | Sent once at attempt 6. |

### Alert emails and retry timing

- `autorelease.send_alert()` posts to `https://api.resend.com/emails` with `User-Agent: earsburning-release`, using `RESEND_API_KEY` and `EB_MAIL_FROM` from `/etc/earsburning/app.env` and sending to `EB_ACME_EMAIL` from `/etc/earsburning/server.env`. It never raises or prints secrets.
- Each problem is emailed once. Unsent alerts are kept in `pending_alerts` in `autorelease.json` until sent (a later alert never overwrites or drops an earlier one) and are retried on the next tick.
- Waiting retries on every tick (5 minutes) for `6` attempts, then every `12`th tick (hourly). A different target commit resets the wait counter.
- A run killed during a release (for example by `TimeoutStartSec`) is counted as an attempt on the next tick, so it also backs off and emails at attempt 6.

### Recovery and rollback

- **Undo a bad change:** merge a revert through a new Issue. Rollback restores images, `compose.yaml` and host configuration; database changes stay, and packages or files added by `bootstrap.sh` are not removed.
- **Broken releaser:** merge a fix to `main`. Because `eb-release.service` resets `/opt/earsburning-releaser` to `origin/main` each tick, the fix applies automatically.
- **Broken release unit, host or database:** if a merged change breaks `eb-release.service`, `eb-release.timer`, the host, or leaves PostgreSQL down so no backup can be taken, the server cannot repair itself and needs manual server repair.
- **Test alert email (pending live check):**

```sh
sudo python3 -c "import sys; sys.path.insert(0, '/opt/earsburning-releaser/infra/server'); import autorelease, common; print(autorelease.send_alert(common.load_settings(), 'earsburning release alert test', 'Test email from the automatic releaser.'))"
```

Prints `True` when Resend accepts the email and `False` otherwise, without printing secrets.

### One-time actions only the owner can do

1. Sign in to the new AWS account, run Terraform (starts the server at about $12/month) and create the upload-only backup key.
2. Add the website address and email records at Name.com.
3. Create new Resend and OpenRouter keys and type them straight into the server.
4. Set up the free external monitor and the backup heartbeat.
5. After the #384 PR merges and the first images are built, make both GHCR image packages public.
6. On the server: download the code to `/opt/earsburning`, run `bootstrap.sh`, fill in `/etc/earsburning/*.env` and run `release.py` once.
7. Sign out of AWS and leave no unlocked server key on the laptop.

## 7. Certificate renewal rehearsal and backup

Test renewal without touching live certificates:

```sh
sudo docker exec earsburning-certbot-1 certbot renew --dry-run --webroot -w /var/www/acme
```

`certbot` renews every 12 hours, and `proxy` reloads nginx every 6 hours to pick up new certificates.

Run a backup on demand (the timer runs this daily at `20:00 UTC`):

```sh
sudo python3 /opt/earsburning/infra/server/backup.py
```

`backup.py` waits up to `EB_BACKUP_LOCK_WAIT` seconds (default `3600`) for `operations.lock`, dumps `discover`, verifies with `pg_restore --list`, uploads to `s3://<EB_BACKUP_BUCKET>/db/earsburning-<UTC>.dump`, deletes the local dump file in every case and pings `EB_BACKUP_PING_URL` only after success.

## 8. Restore from backup

These steps **never delete a database**. The app stays stopped during the restore.

1. Download the chosen dump from S3 with your signed-in AWS session (not the server's write-only backup key):

```sh
aws s3 cp s3://<bucket>/db/<file> . --profile earsburning --region ap-south-1
```

Copy it to the server (for example `/tmp/restore.dump` with mode `0600`).
2. Run:

```sh
sudo python3 /opt/earsburning/infra/server/restore.py /tmp/restore.dump
```

`restore.py` takes `operations.lock`, verifies a release exists and the file passes `pg_restore --list` (otherwise exits `2` with nothing changed), stops `app`, renames an existing `discover` database to `discover_before_<UTC>`, creates `discover_restore_<UTC>`, restores with `--exit-on-error --no-owner`, runs `migrate` on it, verifies `SELECT count(*) FROM users`, renames it to `discover`, starts `app` and checks health.

- **Success (exit `0`):** the script prints the user count and the `discover_before_<UTC>` name. Sign in on the site and verify your data. The replaced database stays saved on the server.
- **Failure (exit `1`):** `app` stays stopped. Follow the script's message. To list databases:

```sh
sudo docker exec earsburning-postgres-1 psql -U discover -d postgres -c '\l'
```

Handle the reported case:

- **`discover` is untouched (failed before the rename):** rename nothing. Start the app with `sudo docker start earsburning-app-1` and check the site, or rerun the restore with a good dump.
- **`discover` is absent (failed after the rename):** the nightly backup fails with no success ping until `discover` exists again. Either rerun `restore.py` with a good dump, or — only because `discover` is absent — rename the newest `discover_before_<UTC>` back to `discover`:

```sh
sudo docker exec earsburning-postgres-1 psql -U discover -d postgres -v ON_ERROR_STOP=1 -c "ALTER DATABASE discover_before_<UTC> RENAME TO discover;"
sudo docker start earsburning-app-1
```

- **`discover` is the unverified restored copy:** rename it aside first, then follow the absent case above:

```sh
sudo docker exec earsburning-postgres-1 psql -U discover -d postgres -v ON_ERROR_STOP=1 -c "ALTER DATABASE discover RENAME TO discover_restore_<UTC>;"
```

Remove the temporary downloaded dump file from `/tmp` once finished.

## 9. Saved database copies

`discover_before_*` and `discover_restore_*` databases hold personal data and nothing deletes them automatically. After verifying the restored site, the owner may delete them later by their own decision:

```sh
sudo docker exec earsburning-postgres-1 psql -U discover -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE discover_before_<UTC>;"
```

Use the same command with `discover_restore_<UTC>` for failed restore copies. Any data-deletion request also applies to these saved copies within the period stated in [docs/legal/data-deletion.md](../legal/data-deletion.md).

## 10. Budget email test

Criterion 23 requires both the configured $20 monthly budget (before credits and refunds, emailing the owner) and a received test email triggered by a temporary lower threshold.

1. Wait until the current month shows positive AWS spend with credits excluded.
2. Sign in and export temporary credentials again (section 1), then apply Terraform with `budget_probe_usd` set just below that spend (no extra spending):

```sh
terraform apply -var='admin_cidrs=["<your-ip>/32"]' -var='budget_email=<your-budget-email>' -var='budget_probe_usd=<amount>'
```

3. Wait a day or more for the test email to arrive and record it as evidence.
4. Apply Terraform again without `budget_probe_usd` to remove the probe budget, and confirm the $20 `earsburning-monthly` budget remains.

This criterion stays pending until the test email arrives.

## 11. Mail checks, live checklist and monthly cost

**Privacy mail check:** send one message to `privacy@earsburning.app` and one to an unused address on `earsburning.app`. Confirm the first arrives in the owner's mailbox and the second does not.

**SPF / DKIM / DMARC check:** trigger a sign-up verification email, inspect the received message's raw headers (`Authentication-Results`), and confirm SPF or DKIM passes together with DMARC.

### Live-criteria checklist

Every item below is **pending** until verified on the real server with recorded evidence (command output, screenshots or received message headers, with secrets redacted).

- [ ] **1:** `https://earsburning.app/` serves the landing page with a trusted certificate.
- [ ] **2:** HTTP and `www.earsburning.app` redirect 301 to `https://earsburning.app`; TLS 1.0/1.1 refused; HSTS header present.
- [ ] **3:** `certbot renew --dry-run --webroot -w /var/www/acme` succeeds.
- [ ] **4:** New visitor signs up with emailed code, completes onboarding, reaches feed, signs out and signs in again.
- [ ] **5:** Onboarding produces an AI-drafted profile and competitor suggestions; a feed post offers an AI reply draft.
- [ ] **6:** Saved product receives feed items from free sources after save and on the next scheduled refresh, with no Reddit, social or payment keys.
- [ ] **16 / 17:** After a server reboot, the site, database, scheduled collection and backup timer resume automatically, and accounts and products persist.
- [ ] **18 / 19:** Daily backup uploads to S3; using the server's backup key, reading and deleting objects are denied.
- [ ] **20:** A backup downloaded from S3 restores via `restore.py` and an account from before the backup can sign in.
- [ ] **21:** Briefly stopping `proxy` triggers down and recovery alerts from the external monitor.
- [ ] **22:** Pausing the backup heartbeat triggers a missed-backup alert.
- [ ] **23:** $20 monthly budget (credits and refunds excluded) is active, and a test email from `budget_probe_usd` has been received.
- [ ] **29:** Mail to `privacy@earsburning.app` arrives; mail to an unused address does not.
- [ ] **30:** Received sign-up code email passes SPF or DKIM together with DMARC.
- [ ] **SSH (#381):** `ssh -o BatchMode=yes ubuntu@<host> true` is refused from the laptop (no unattended SSH access remains).
- [ ] **Auto-release (#384):** A small merged change appears in `https://earsburning.app/release.json` with `live` containing that commit and state `live`.
- [ ] **Release alert email (#384):** One test email sent with the `autorelease.send_alert` command in section 6 arrives in the owner's mailbox (`EB_ACME_EMAIL`).
- [ ] **No local server or AWS credentials (#384):** Owner confirms no unlocked server SSH key or active AWS session remains on the laptop.

### Estimated monthly cost

- AWS Lightsail `small_3_1` (Mumbai `ap-south-1`, 2 GB RAM, IPv4): about **$12/month**.
- S3 backup storage (14-day retention, small PostgreSQL dumps): under **$1/month**.
- DNS (Name.com), ImprovMX free tier, Let's Encrypt and external monitor free tier: **$0**.
- Email (Resend) and AI (OpenRouter) are billed separately by their providers.
