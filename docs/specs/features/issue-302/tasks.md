### signup-db-limiter
- Goal: Move signup limit counters into the shared database so one client gets at most 5 successful signups per rolling hour across every app instance.
  - Add the additive migration `discover/migrations/0006_signup_slots.sql` with `CREATE TABLE IF NOT EXISTS signup_slots (id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);` and `CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);`.
  - In `Auth._create`, create the same table for SQLite and the legacy path: `id INTEGER PRIMARY KEY AUTOINCREMENT`, the same index.
  - Move `Auth._write` to a module-level context manager `_write(path)`. `Auth._write` stays as a thin wrapper.
  - Add `class DatabaseSignupLimiter(path, limit=5, window=3600, clock=time.time)`:
    - `reserve(key) -> int | None`. In one `_write` transaction (the SQLite write lock, or the PostgreSQL advisory lock through `BEGIN IMMEDIATE`) it deletes every row with `at <= now - window`, counts the rows for `key` with `at > now - window`, returns `None` at the limit, and otherwise runs `INSERT ... RETURNING id` and returns the id. Database errors propagate.
    - `release(key, token) -> None`. `DELETE ... WHERE id=? AND client=?`. A no-op if the row is gone.
  - Change `Auth.__init__(path, clock=time.time, signup_limiter=None)` so the default is `DatabaseSignupLimiter(path, clock=clock)`. An explicitly passed limiter is still honoured. Keep `SignupLimiter` unchanged, as an injectable test double only, and say so in its docstring.
  - In `signup`, if `release` raises during cleanup, the original exception still propagates.
  - Without a client key (flag off), the limiter is never called.
  - Update only the help text of `--trust-proxy-client-ip` in `discover/__main__.py` to mention counting across instances. `client_key` stays unchanged.
- Files: discover/migrations/0006_signup_slots.sql, discover/auth.py, discover/__main__.py, discover/test_signup_slots.py
- Depends: none
- Criteria: 5, 6, 7, 8, 9, 10, 11, 12, 13
- Tests: (in `discover/test_signup_slots.py`. SQLite always. PostgreSQL when `EB_TEST_DATABASE_URL` is set, with the `discover/test_postgres.py` skip pattern and a unique client per run)
  1. The migration has the next number. PostgreSQL `migrate` applies it, and the limiter works on the migrated schema.
  2. Two `ThreadingHTTPServer` instances with `trust_client_ip=True` share one database and alternate signups: 5 × `201`, then `429` from either.
  3. Ten simultaneous signups for one client across two instances, released by a barrier, give exactly 5 successes.
  4. A taken email and an injected user-insert error leave the quota intact. Invalid input writes no row.
  5. A second client gets `201` after the first client is limited.
  6. With a controlled clock: allowed again after 3601 s, and expired rows are pruned.
  7. A missing or invalid `X-Real-IP` shares one key and is limited after 5.
  8. Without the flag, 6 or more signups all return `201` and the table stays empty.
  9. The SQLite version is at least 3.35.
- Done when: `python -B -m unittest discover -s discover -p "test_*.py"` passes with no existing test modified. The new file also passes against a disposable `postgres:17-alpine`. `ruff check --isolated` is clean on the changed files.

### proxy-client-ip
- Goal: Make the production proxy pass the trusted client address to the backend, like DEV, without changing anything else.
  - In `infra/app/nginx.conf`, add `real_ip_recursive off;` next to `real_ip_header X-Forwarded-For;` and `set_real_ip_from 172.16.0.0/12;`.
  - Add `proxy_set_header X-Real-IP $remote_addr;` at server level, next to `proxy_set_header Host`. No `proxy_set_header` may appear inside a location.
  - Keep every zone, rate, burst, header and timeout unchanged.
  - Add a static test and a behavioural test. The behavioural test is skipped unless `EB_PROXY_IMAGE` is set and Docker is available. It works like this:
    1. Run a stub upstream from the same image, with a small config listening on `127.0.0.1:8767` that returns the received `X-Real-IP` as the body.
    2. Start the proxy container from `EB_PROXY_IMAGE` with `--network container:<stub>`.
    3. Send requests from the host to the container's bridge address on port 8080. The source is in `172.16.0.0/12`.
- Files: infra/app/nginx.conf, infra/app/test_proxy_conf.py, infra/app/test_proxy_client_ip.py
- Depends: none
- Criteria: 1, 3, 5, 15, 16, 18
- Tests:
  1. Static: the real-ip lines, server-level `X-Real-IP` and no `proxy_set_header` inside a location.
  2. Static: the exact unchanged `limit_req_zone` lines (`app` 10r/s, `auth` 10r/m), `limit_req zone=auth burst=10 nodelay`, `limit_req zone=app burst=60 nodelay`, and the HSTS and X-Frame-Options lines.
  3. Docker: `X-Forwarded-For: 6.6.6.6, 203.0.113.7` plus a forged `X-Real-IP: 1.2.3.4` reaches the upstream as `203.0.113.7`. Rotating the forged first entries doesn't change it.
- Done when: `python -B -m unittest infra/app/test_proxy_conf.py` passes. `docker build -f infra/app/Proxyfile -t eb-proxy:ci infra/app`, then `EB_PROXY_IMAGE=eb-proxy:ci python -B -m unittest infra/app/test_proxy_client_ip.py`, passes on Linux. `nginx -t` inside the image accepts the configuration.

### terraform-flag-xff
- Goal: Let Terraform turn the production signup limit on by default and pin the load balancer's header mode.
  - In `infra/pilot/app.tf`, add `variable "trust_proxy_client_ip"` (bool, default `true`, description "Count signups per client from the proxy's X-Real-IP (#302). Set false and redeploy to roll back.").
  - Append `var.trust_proxy_client_ip ? ["--trust-proxy-client-ip"] : []` to the `app` container `command` only. Worker, migrate, proxy and other containers stay unchanged.
  - In `infra/pilot/ingress.tf`, add `xff_header_processing_mode = "append"` to `aws_lb.pilot`.
  - Add a Terraform test that reuses the mocks, variables and overrides of `infra/pilot/tests/fit_check.tftest.hcl` and targets the app task definition and `aws_lb.pilot`.
- Files: infra/pilot/app.tf, infra/pilot/ingress.tf, infra/pilot/tests/signup_limit.tftest.hcl
- Depends: none
- Criteria: 2, 5, 14, 17
- Tests:
  1. With the default, the `app` command contains `--trust-proxy-client-ip`.
  2. With `trust_proxy_client_ip = false`, the flag is absent and the rest of the command equals the default.
  3. `aws_lb.pilot.xff_header_processing_mode == "append"`.
- Done when: in `infra/pilot`, `terraform fmt -check -recursive`, `terraform init -backend=false -lockfile=readonly`, `terraform validate` and `terraform test` all pass, including the existing tests.

### purge-tool
- Goal: Give operators a safe way to delete the live-check test accounts.
  - Add `python -m discover.purge_accounts --domain <d> --email <e> [--email ...] [--apply]`.
  - Read the database target the same way as `discover/migrate.py`.
  - Every email must end with `@<domain>`. Otherwise exit 2 and delete nothing.
  - The default is a dry run that prints only row counts per table. It never prints tokens, hashes or addresses beyond the given emails.
  - Exit 3 and delete nothing if any given account has rows in `profiles`, `setups`, `feeds` or `decisions`.
  - `--apply` deletes in one transaction: `sessions`, `email_codes` and `login_failures` by email, then `signup_attribution` and `referral_codes` by the user's account, then `users`.
  - Exit 0 on success.
- Files: discover/purge_accounts.py, discover/test_purge_accounts.py
- Depends: none
- Criteria: 5, 20
- Tests (SQLite):
  1. A dry run counts rows and changes nothing.
  2. `--apply` removes only the listed test accounts' rows and leaves another account intact.
  3. A wrong domain exits 2.
  4. An account with a profile exits 3, and nothing is deleted.
- Done when: `python -B -m unittest discover.test_purge_accounts` and the full `discover` suite pass. Ruff is clean.

### ci-jobs
- Goal: Make CI actually run the PostgreSQL, proxy-configuration and proxy-image tests without renaming existing jobs.
  - In `.github/workflows/agent-checks.yml`, add a new job with a `postgres:17-alpine` service and `EB_TEST_DATABASE_URL`. It runs `python3.12 -B -m unittest discover.test_signup_slots discover.test_postgres` and `python3.12 -B -m unittest infra/app/test_proxy_conf.py`.
  - In `.github/workflows/security.yml`, in the image job and only for the `proxy` matrix entry, run `EB_PROXY_IMAGE=eb-proxy:ci python3 -B -m unittest infra/app/test_proxy_client_ip.py` after the build.
  - Pin actions and images the same way the existing steps do. Grant no new permissions.
- Files: .github/workflows/agent-checks.yml, .github/workflows/security.yml
- Depends: signup-db-limiter, proxy-client-ip
- Criteria: 5, 6, 7, 8, 16
- Tests: none new. The workflows run the tests from the dependent tasks.
- Done when: both workflows parse (actionlint or the existing workflow check passes), existing job names are unchanged, and the PR's CI run shows the new steps executed and passed with no tests skipped.

### docs-runbook
- Goal: Document the new table, the production release, the live check, the cleanup and the rollback, and update the handoff.
  - In `docs/specs/DATA_MODEL.md`, add the row `| 0006 | signup_slots | Sequence primary key, client key (IPv4 address or IPv6 /64) and time. Index on (client, at). Rows older than one hour are pruned. |`.
  - In `docs/infra/pilot.md`, add the section "Per-client signup limit (#302)":
    1. Preflight: pinned `main`, only `0006` pending at the migration gate, the pending administrator apply of `aws_lb_listener.https[0]` done first, and a plan that shows only the new task definition revision and a no-op load balancer.
    2. Release after separate owner approval through Deploy production.
    3. Verify: the `app` command contains the flag. Run six `POST /api/auth/signup` requests from one machine outside the team office, with addresses on the test domain or the owner's mailbox and rotating `X-Forwarded-For`. Expect 5 × `201`, then `429`. Attach only the status lines to #302.
    4. Clean up with `discover.purge_accounts` as a one-off task of the migration task definition: a dry run first, then `--apply`.
    5. Roll back by setting `trust_proxy_client_ip = false` and redeploying. No schema rollback is needed.
  - In `docs/HANDOFF.md`, update the "Red-team RT-1 and RT-2" row: the production code for #302 is in its PR, and the release, live check and cleanup are pending with the Platform, SRE & Load Lead per the new section and ADR 0013.
  - Use role names only and lowercase "earsburning".
- Files: docs/specs/DATA_MODEL.md, docs/infra/pilot.md, docs/HANDOFF.md
- Depends: purge-tool, terraform-flag-xff
- Criteria: 20
- Tests: none. Documentation only.
- Done when: the runbook commands and the variable name match the merged code of the dependencies, all links resolve, and the docs contain no account names or credentials.
