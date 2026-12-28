# Task cards for #377

### host-setup
- Goal: `infra/server/bootstrap.sh` prepares Ubuntu 24.04 as root from the clone at `/opt/earsburning`; safe to re-run, prints no secrets. It:
  - installs `docker.io`, `docker-compose-v2`, `git`; enables Docker; adds 2 GB swap;
  - sets journald `SystemMaxUse=500M`, `MaxRetentionSec=14day`;
  - creates `/etc/earsburning` (0700) with `app.env`, `db.env`, `backup.env`, `server.env` (0600) copied from the examples only if missing;
  - generates one database password for `PGPASSWORD` and `POSTGRES_PASSWORD`, and a random `EB_LOG_KEY`;
  - sets `EB_IMAGE_REPO` to lowercased `ghcr.io/<owner>/<repo>` from the `origin` remote;
  - creates `/var/lib/earsburning/backups` (0700);
  - installs and enables `eb-backup.timer`.

  `eb-backup.service` (oneshot, after `docker.service`, start timeout at least two hours) runs `/usr/bin/python3 /opt/earsburning/infra/server/backup.py`. Timer: daily 20:00 UTC, `Persistent=true`.

  Plain `KEY=VALUE` keys:
  - app: `RESEND_API_KEY`, `EB_MAIL_FROM`, `OPENROUTER_API_KEY`, `PGPASSWORD`, `EB_LOG_KEY`;
  - db: `POSTGRES_PASSWORD`;
  - backup: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `EB_BACKUP_BUCKET`, `EB_BACKUP_PING_URL`;
  - server: `EB_DOMAIN`, `EB_ACME_EMAIL`, `EB_IMAGE_REPO`, optional `EB_ACME_SERVER`.

  Example values are empty except `EB_DOMAIN=earsburning.app`, `AWS_DEFAULT_REGION=eu-central-1`, `EB_MAIL_FROM=earsburning <noreply@earsburning.app>`. Add `/infra/server/*.env` to `.gitignore`. No account names or mailbox addresses.
- Files: `infra/server/bootstrap.sh`, `infra/server/eb-backup.service`, `infra/server/eb-backup.timer`, `infra/server/app.env.example`, `infra/server/db.env.example`, `infra/server/backup.env.example`, `infra/server/server.env.example`, `.gitignore`
- Depends: none
- Criteria: 16, 24
- Tests: none of its own; covered by `app-stack` and `stack-test`.

### web-front
- Goal: Build the nginx image and make the landing page record nothing.

  `Proxyfile` (context: repository root) uses the `nginxinc/nginx-unprivileged:alpine` digest and `brotli-libs` upgrade from `infra/app/Proxyfile`, `USER root`. It removes `conf.d/default.conf` and installs `nginx.conf`, `site.conf.template` (in `/etc/nginx/templates/`), `reload.sh` (executable, `/docker-entrypoint.d/40-reload.sh`) and `pilot/index.html` (in `/usr/share/nginx/landing/`). Keep the base `/docker-entrypoint.sh` so `${EB_DOMAIN}` is substituted.

  `nginx.conf`: `user nginx`, pid and temp paths in `/tmp`, `access_log off`, `server_tokens off`, the gzip types and two rate zones from `infra/app/nginx.conf`, plus a total connection zone.

  Servers:
  - Port 80: `/.well-known/acme-challenge/` from `/var/www/acme`; else 301 to `https://${EB_DOMAIN}$request_uri`; unknown hosts 444.
  - Port 443: TLS 1.2/1.3, certificates in `/etc/letsencrypt/live/${EB_DOMAIN}/`; `www` 301 to apex with HSTS; default server `ssl_reject_handshake on`.
  - Apex: `limit_conn` 60, `client_max_body_size 64k`, `proxy_read_timeout 180s`, HSTS `max-age=31536000`, `X-Frame-Options DENY`.
  - `= /` and `= /index.html`: the landing with those headers plus `nosniff`, `Referrer-Policy no-referrer`, `Cache-Control no-store` and CSP `default-src 'none'; script-src 'sha256-<hash>'; style-src 'unsafe-inline'; connect-src 'none'; img-src 'self' data:; font-src data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'`.
  - `/events/`: 404. Other routes keep the current location blocks (auth limits, signup-status GET exception, `/healthz`, general), proxying to `127.0.0.1:8767`.
  - Proxy headers: `Host 127.0.0.1:8767`, `X-Real-IP $remote_addr`, `X-Forwarded-For $remote_addr` (overwrite, never append); no `real_ip_*`.

  `reload.sh` reloads nginx every 6 h in the background.

  Landing, text and script only (no layout or CSS change):
  - `#disclosure`: "Early access hasn’t opened yet. This is a price preview: nothing is recorded and you won’t be charged."
  - `#continue-plan`: "See summary — $N/month"; `#thanks-title`: "Your plan summary."
  - Remove the hidden `#invitation` paragraph, event sending, invitation parsing, the `pilot-event` dispatch and the observer that only fed them.
- Files: `infra/server/Proxyfile`, `infra/server/Proxyfile.dockerignore`, `infra/server/nginx.conf`, `infra/server/site.conf.template`, `infra/server/reload.sh`, `pilot/index.html`, `infra/server/test_nginx.py`, `infra/server/test_landing.py`
- Depends: none
- Criteria: 1, 2, 3, 9, 10, 11, 12, 13, 25
- Tests: `test_nginx.py` pins TLS, redirects, headers, header overwrite, limits, `/events/` 404, `access_log off`. `test_landing.py` checks the script's LF-normalised hash against the CSP, no `fetch`, `sendBeacon`, endpoint or `pilot-event`, and new and removed strings.

### app-stack
- Goal: The app image and `infra/server/compose.yaml` (`name: earsburning`).

  `Dockerfile` copies `infra/app/Dockerfile` without the RDS certificate and `requirements-sqs.txt`, keeping the entrypoint `--auth --secure-cookies --port 8767 --trust-proxy-client-ip`.

  Env files come from `${EB_CONFIG_DIR:-/etc/earsburning}`. All services log to `journald`; long-running ones `restart: unless-stopped`.
  - `postgres`: `postgres:17-alpine` at the `agent-checks.yml` digest, `db.env`, user and database `discover`, volume `pgdata`, `max_connections=200`, published on `127.0.0.1:5432` only, `pg_isready` health check.
  - `migrate` (profile `tools`): app image, host network, `python -B -m discover.migrate`, `app.env`, `EB_MANAGED_SCHEMA=1`.
  - `app`: `${EB_IMAGE_REPO}-app:${EB_IMAGE_TAG}`, host network, `init: true`, read-only with tmpfs `/tmp`, `app.env`, command `--sources hn,stackexchange,lemmy --verify-email`, `EB_MANAGED_SCHEMA=1`, `/healthz` check, waits for healthy `postgres`. No queue, fit check or payments.
  - `proxy`: `${EB_IMAGE_REPO}-proxy:${EB_IMAGE_TAG}`, host network, `EB_DOMAIN`, `letsencrypt` and `acme` volumes read-only.
  - `certbot`: digest-pinned, host network, both volumes, `certbot renew --webroot -w /var/www/acme --quiet` every 12 h.
  - `awscli` (profile `tools`): digest-pinned `amazon/aws-cli`, `backup.env`, `${EB_STATE_DIR:-/var/lib/earsburning}/backups` read-only at `/backups`.

  `migrate` and `app` use `EB_DATABASE_URL=postgresql://discover@127.0.0.1:5432/discover`. Only `awscli` gets `backup.env`. Resolve digests from the registry.
- Files: `infra/server/Dockerfile`, `infra/server/Dockerfile.dockerignore`, `infra/server/compose.yaml`, `infra/server/test_image.py`, `infra/server/test_compose.py`
- Depends: host-setup
- Criteria: 4, 5, 6, 7, 8, 16, 17, 24
- Tests (standard library only): `test_image.py` pins entrypoint and dependencies; `test_compose.py` pins sources, `--verify-email`, loopback PostgreSQL, restart and log settings, `backup.env` isolation and the persistent timer. Criterion 7: cite existing `discover` failure tests.

### release
- Goal: Shared helpers, backup and release, standard library only; run as `python3 infra/server/<name>.py`, siblings imported by bare name.

  `common.py`:
  - `Refused`, `Busy(Refused)`, frozen `Settings(repo_dir, config_dir, state_dir: Path, domain, image_repo: str)`;
  - `load_settings(environ=os.environ)` (honours `EB_CONFIG_DIR`, `EB_STATE_DIR`), `read_env(path)`;
  - `missing_keys(config_dir) -> list[str]` as `app.env: RESEND_API_KEY`, never values; required keys are all keys in the `*.env.example` files except `EB_ACME_SERVER`;
  - context manager `operations_lock(settings, wait=0.0)`: OS lock on `<state>/operations.lock` (`fcntl`, `msvcrt` on Windows), raises `Busy`;
  - `compose(settings, tag, *args) -> list[str]`: `env EB_IMAGE_TAG=<tag> docker compose --env-file <config>/server.env -f <repo>/infra/server/compose.yaml …`, extra `-f` from `EB_COMPOSE_EXTRA`;
  - `current_release(settings) -> str|None` from `<state>/release.env` (`EB_IMAGE_TAG=<sha>`);
  - `healthy(settings, tag, run=subprocess.run, attempts=24, delay=5.0) -> bool`: the app container runs `tag`, and `https://<domain>/healthz` via `127.0.0.1:443` (SNI = domain, verified, `EB_CA_FILE` override) is 200.

  `backup.py`: `backup(settings, run, ping, now) -> str` (object key); the caller holds the lock.
  - `compose exec -T postgres pg_dump -U discover -Fc discover` into `<state>/backups/earsburning-<UTC>.dump`; verify with `pg_restore --list`;
  - `compose run --rm --no-deps -T awscli s3 cp /backups/<name> s3://$EB_BACKUP_BUCKET/db/<name>`;
  - ping `EB_BACKUP_PING_URL` only after success; delete the local file always; any failure raises with no ping.

  The command takes the lock, waiting `EB_BACKUP_LOCK_WAIT` seconds (3600), and exits non-zero on timeout or failure.

  `release.py`: `release(sha, settings, run=subprocess.run, check=healthy, take_backup=backup.backup) -> int`.
  1. Lock without waiting; require 40-hex `sha` and all keys.
  2. `git fetch`, require `sha` on `origin/main`, check out (all git via `run`; no self re-exec).
  3. Pull `app`, `proxy`. If a release exists, `take_backup` under the held lock.
  4. `up -d postgres`, wait; `run --rm --no-deps migrate`.
  5. No certificate: `certbot certonly --standalone` for domain and `www` (`--server` if `EB_ACME_SERVER`).
  6. `up -d app proxy certbot`; check health.
  7. Write `release.env`; remove this repository's images except current and previous.

  Exit 0 released; 2 busy or refused before step 6 (running version unchanged, checkout restored); 1 new version failed, previous restored and healthy, or first release with `app` stopped; 3 restoring the previous version failed. Never print env values or resolved Compose config.
- Files: `infra/server/common.py`, `infra/server/release.py`, `infra/server/backup.py`, `infra/server/test_release.py`, `infra/server/test_backup.py`
- Depends: none
- Criteria: 8, 10, 18, 22, 25, 26, 27, 28
- Tests (fake runner, Windows and Linux):
  - `test_release.py`: missing keys exit 2 with no Compose change; failed backup or migration exits 2; failed health restores the previous version (1); failed first release stops the app (1); failed restore of the previous version (3); held lock (2); pre-release backup without deadlock; success writes `release.env`; no secrets in output.
  - `test_backup.py`: ping only after upload; none on failed dump, check or upload; local file removed; held lock makes it wait, or time out without dump or ping.

### restore-aws
- Goal: The restore command and AWS resources.

  `infra/server/restore.py`: `restore(dump: Path, settings, run=subprocess.run, check=healthy) -> int`, CLI `restore.py <file>`, using `common.py`. SQL runs via `compose exec -T postgres psql -U discover -d postgres -v ON_ERROR_STOP=1`. **Never drop a database.**
  1. Lock without waiting; require a release and a non-empty file passing `pg_restore --list`. Else exit 2, nothing changed.
  2. `stop app`.
  3. If `discover` exists, rename it to `discover_before_<UTC>`.
  4. Create `discover_restore_<UTC>`; `pg_restore --exit-on-error --no-owner` into it; `run --rm --no-deps -e EB_DATABASE_URL=postgresql://discover@127.0.0.1:5432/discover_restore_<UTC> migrate`; count its `users` rows (the query must succeed).
  5. Rename it to `discover`, `up -d app`, `check`. On success print the user count and set-aside name; exit 0.

  Any failure after step 1: `stop app`; if the restored copy is already named `discover`, rename it back to `discover_restore_<UTC>`; exit 1 and say that `app` is stopped, list the databases and state which case applies:
  - failed before the step 3 rename: `discover` is untouched;
  - failed after it: `discover` is absent; name the saved `discover_before_*`, if any;
  - renaming the copy back failed: `discover` is the unverified restored copy.

  Terraform `infra/server/aws` (local state):
  - Variables: `admin_cidrs: list(string)` (required, rejects `0.0.0.0/0`), `budget_email` (required), `region` (`eu-central-1`), `budget_probe_usd: number` (`null`).
  - `ubuntu_24_04`, `small_3_0`, IPv4 only, static IP; 80 and 443 open; 22 from `admin_cidrs` and `lightsail-connect`.
  - Bucket: public access blocked, AES256, TLS only, versioning, Object Lock governance 14 days, expiry 14 days, old versions removed after 1 day, incomplete uploads aborted.
  - IAM user `earsburning-backup`: only `s3:PutObject` on `db/*`; no access key resource.
  - $20 monthly budget emailing at 100% actual, `cost_types` `include_credit = false`, `include_refund = false`; an otherwise identical test budget only when `budget_probe_usd` is set.
  - Outputs `static_ip`, `backup_bucket`; lock file with `linux_amd64` and `windows_amd64`.
- Files: `infra/server/restore.py`, `infra/server/test_restore.py`, `infra/server/aws/main.tf`, `infra/server/aws/versions.tf`, `infra/server/aws/.terraform.lock.hcl`, `infra/server/aws/tests/server.tftest.hcl`
- Depends: release
- Criteria: 15, 18, 19, 20, 23
- Tests:
  - `test_restore.py`: bad file or held lock exits 2 with nothing changed; `app` is stopped before any database step and started only after restore and migration; a failure before the rename leaves `discover` untouched and says so; a failure after it leaves no `discover`, keeps the saved database and says so; both exit 1 with `app` stopped; no drop command ever.
  - `server.tftest.hcl` (mock provider): ports, encryption, lock and retention, single-action policy, budget cost types, test budget only when set, open admin CIDR rejected.

### stack-test
- Goal: `test_stack.py` proves the real stack on Linux Docker with host networking. It skips unless `EB_STACK_TEST=1` and fails rather than skips when `EB_REQUIRE_INTEGRATION=1`.

  Setup: domain `earsburning.test` (with `www`) mapped to 127.0.0.1; temporary config and state with fake keys; images `eb-app:<sha>`, `eb-proxy:<sha>`. `compose.test.yaml` adds digest-pinned Pebble (host network, HTTP validation on 80), makes `certbot` trust it, and replaces `awscli` with a shell uploader in the pinned PostgreSQL image that, for `s3 cp <source> <url>`, copies the exact bytes to a mounted temporary directory and fails on anything else. Call `release.release()` with a runner ignoring git and pulls, `EB_ACME_SERVER` and `EB_CA_FILE` set; a local HTTP server receives pings.

  Assert:
  - certificate issue and `renew --force-renewal --webroot`; HTTP and `www` redirects; TLS 1.1 refused; HSTS;
  - landing 200 with `?p=…`; `/events/suite-v2` 404;
  - forged forwarding headers reach a temporary echo upstream on 8767 as the real address;
  - PostgreSQL and app listen on loopback only; `/healthz` 200, then 503 with PostgreSQL stopped;
  - an account made in the app container signs in and saves a product; after a second release, and again after a Docker restart (if `EB_ALLOW_DOCKER_RESTART=1`), it still signs in and the product is unchanged;
  - create account A, run `backup.py` (one new upload, no local dump, ping received), create account B, empty the database, restore **that uploaded file**: A signs in, B does not;
  - restore a truncated copy that passes `pg_restore --list` but fails to load (a failure after the rename): exit 1, app stopped, signup over HTTPS fails, no `discover` database, the set-aside one remains, and `backup.py` fails with no upload or ping;
  - restoring the good file again succeeds;
  - logs contain no test password, session token or key.

  Failure before the rename is covered by `test_restore.py`. Report defects in other cards' files instead of editing them.
- Files: `infra/server/compose.test.yaml`, `infra/server/test_stack.py`
- Depends: host-setup, web-front, app-stack, release, restore-aws
- Criteria: 1, 2, 3, 9, 10, 13, 15, 16, 17, 18, 20, 25
- Tests: as above, in as few test methods as practical.

### server-guide
- Goal: Write `docs/infra/server.md`, the only current operating guide, matching the finished scripts and Terraform. Keep it short.
  1. AWS account on the paid plan (the free plan closes it).
  2. Terraform apply; keep a private state copy; create the backup key by hand.
  3. Clone to `/opt/earsburning` from `<repository-url>`, `bootstrap.sh`, env files.
  4. Free external monitor: `/healthz` down and recovery, daily backup heartbeat (Better Stack by default; confirm terms).
  5. Name.com default nameservers and records: `@`/`www` A to the static IP (no AAAA); `@` MX `10 mx1.improvmx.com`, `20 mx2.improvmx.com`; `@` TXT `v=spf1 include:spf.improvmx.com ~all`; `send` CNAME `send.forge.rmta.net`; `rsend` CNAME `rsend-euw1.forge.rmta.net`; `resend._domainkey` TXT with the full `resend_dkim_public_key` default from `infra/pilot/hosts.tf`; `_dmarc` TXT `v=DMARC1; p=none; adkim=r; aspf=r`. Check Resend values in its dashboard.
  6. `release-images.yml`, make both GHCR packages public once, release, exit codes, rollback (old code must run on the new schema).
  7. `certbot renew --dry-run`; backup.
  8. Restore. These steps never delete a database.
     - Download a dump with your own AWS access; run `restore.py <file>`; the app is down meanwhile.
     - Success: sign in and check. The replaced database stays saved on the server.
     - Failure: the app stays stopped; follow what the script says (give the command that lists databases).
       - `discover` untouched (failed before the rename): rename nothing; start the app with `sudo docker start earsburning-app-1` and check, or rerun the restore.
       - `discover` absent (failed after the rename): the nightly backup reports failure. Rerun with a good dump, or, only because `discover` is absent, rename the newest `discover_before_*` to `discover` (give the `psql` command), start the app and check.
       - `discover` is the unverified copy: rename it to `discover_restore_<time>` first, then follow the absent case.
  9. A separate section, "Saved database copies", outside the restore steps: `discover_before_*` and `discover_restore_*` hold personal data and nothing deletes them automatically. After verifying the restored site, the owner may delete them later by their own decision (give the command). A data-deletion request also applies to these copies, within the period in `docs/legal/data-deletion.md`.
  10. Budget test (criterion 23: configured $20 alert before credits plus a received test email from a temporary lower threshold): once the month shows spend with credits excluded, apply with `budget_probe_usd` below it, wait a day or more for the email, apply without it, confirm the $20 budget remains. No extra spending; pending until the email arrives.
  11. Privacy mail test, SPF/DKIM/DMARC header check, live-criteria checklist with evidence, monthly cost about $12.

  Also update `README.md`, `docs/PROJECT.md`, `docs/HANDOFF.md` (old rows historical; live checks pending), `docs/specs/ARCHITECTURE.md`, `discover/README.md`, `.env.example` (drop variables only removed code used; add new ones), `docs/agents/PHONE.md`. Claim no live evidence; no account names or mailbox addresses.
- Files: `docs/infra/server.md`, `README.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`, `docs/specs/ARCHITECTURE.md`, `discover/README.md`, `.env.example`, `docs/agents/PHONE.md`
- Depends: host-setup, release, restore-aws
- Criteria: 1, 20, 21, 22, 23, 29, 30, 34
- Tests: none; reviewed against the scripts.

### policy-docs
- Goal:
  - `privacy.md` (new effective date): processors AWS Frankfurt, Resend, OpenRouter and its model provider (replaces "Anthropic"), ImprovMX; backups deleted within 17 days, logs within 14; landing visits no longer collected; keys in restricted server files, not Secrets Manager. Under retention, state that restoring from a backup keeps the replaced database on the server until we delete it, and that deletion requests cover such copies too.
  - `data-deletion.md`: same periods; deletion also covers database copies saved on the server by a restore.
  - `pilot-results.md`: counting ended before 31 December 2026 because old data is unreachable; recorded figures only; remove the pending re-run.
  - `SKILLS_INVENTORY.md`: drop or correct removed-setup references.
  - `DEV_CONTRACT.md`, 5xx replay, load-test report: only add a top banner "History: describes the retired AWS setup. Current guide: docs/infra/server.md" (relative link).
- Files: `docs/legal/privacy.md`, `docs/legal/data-deletion.md`, `docs/product/pilot-results.md`, `docs/agents/SKILLS_INVENTORY.md`, `docs/agents/DEV_CONTRACT.md`, `docs/infra/5xx-replay-2026-12-21.md`, `docs/load-testing/REPORT.md`
- Depends: none
- Criteria: 14, 34
- Tests: none.

### history-banners
- Goal: Add at the top of each: "History: describes the retired AWS setup. Current guide: [server.md](server.md)." Keep all content and headings.
- Files: `docs/infra/README.md`, `docs/infra/pilot.md`, `docs/infra/RUNBOOKS.md`, `docs/infra/backup-restore-drill.md`, `docs/infra/chaos-drills.md`, `docs/infra/finops.md`, `docs/infra/postmortem-01.md`, `docs/infra/tls-proof.md`
- Depends: server-guide
- Criteria: 34
- Tests: none.

### cleanup-infra
- Goal: Remove the tracked files of the old infrastructure folders (no commit). First confirm `docs/infra/server.md` holds the full DKIM value and `infra/server/` images exist. Leave untracked local Terraform state alone and report it.
- Files: `infra/app/` (delete), `infra/bootstrap/` (delete), `infra/chaos/` (delete), `infra/cicd/` (delete), `infra/dev/` (delete), `infra/loadtest/` (delete), `infra/pilot/` (delete), `infra/standing/` (delete)
- Depends: web-front, app-stack, server-guide
- Criteria: 32
- Tests: none.

### cleanup-tooling
- Goal: Delete the old pilot service, cloud load-test runner and AWS workflows. Keep `pilot/index.html`, `loadtest/stand/options.test.mjs`, `loadtest/stand/plan.test.mjs`; run both with `node --test`. Remove the cloud stand section of `loadtest/README.md`. Fix the `discover/events.py` comment naming removed files, without changing code.
- Files: `pilot/` except `index.html` (delete), `loadtest/stand/` except those two tests (delete), `.github/workflows/deploy-production.yml` (delete), `.github/workflows/provision-dev.yml` (delete), `.github/workflows/standing-dev.yml` (delete), `.github/scripts/deploy-tf-vars.test.mjs` (delete), `loadtest/README.md`, `discover/events.py`
- Depends: web-front
- Criteria: 31, 32
- Tests: none new.

### workflows
- Goal: Automation that touches no AWS.
  - `agent-checks.yml`: lint `infra/server`; remove `infra/pilot`, `infra/chaos`, `infra/app` and deploy-input tests; run `python3.12 -B -m unittest discover -s infra/server`; add job `server-stack` (ubuntu-24.04, 20 min) mapping `earsburning.test` and `www.earsburning.test` to 127.0.0.1, running `test_stack.py` with `EB_STACK_TEST=1`, `EB_REQUIRE_INTEGRATION=1`, `EB_ALLOW_DOCKER_RESTART=1`, failing on any skip.
  - `security.yml`: Trivy matrix `app` (`infra/server/Dockerfile`) and `proxy` (`infra/server/Proxyfile`), context `.`; remove the old proxy test, pilot bundle step and `terraform-plan`; Terraform fmt, `init -backend=false -lockfile=readonly`, validate, test for `infra/server/aws` only; Gitleaks and Semgrep unchanged.
  - New `release-images.yml`: `workflow_dispatch` only, input `ref` (40-hex SHA on `main`); `contents: read`, `packages: write`; build linux/amd64, fail on critical Trivy, push `ghcr.io/<lowercased github.repository>-{app,proxy}:<sha>`; actions pinned by SHA; deploy nothing.
- Files: `.github/workflows/agent-checks.yml`, `.github/workflows/security.yml`, `.github/workflows/release-images.yml`
- Depends: stack-test, cleanup-infra, cleanup-tooling
- Criteria: 26, 31, 33
- Tests: none new; PR checks are the proof. Run `node --test .github/scripts/issue-workflow.test.mjs`.
