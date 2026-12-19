### signup-db-limiter
- Goal: Store signup slots in the shared database and admit a limited signup atomically with account creation (plan "Backend storage and admission").
  - Add the migration `discover/migrations/0006_signup_slots.sql` (`signup_slots(id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL)` plus the index on `(client, at)`) and the same table in `Auth._create` (`id INTEGER PRIMARY KEY AUTOINCREMENT`).
  - Move the transaction helper to a module-level `_write(path)`. `Auth._write` stays as a wrapper.
  - Add `DatabaseSignupLimiter(limit=5, window=3600).admit(db, key, now)`: prune `at <= now - window`, count `at > now - window` for the key, raise `SignupLimited` at the limit, else insert.
  - `Auth(path, clock=time.time, signup_limiter=None)` defaults to database admission. An injected limiter with `reserve`/`release` keeps today's path unchanged (test double; docstring).
  - In `signup`, hash outside any lock. With `client is None`, keep today's non-locking insert. With a client and the database limiter, use one `_write` transaction: `admit`, insert into `users` (`IntegrityError` becomes `KeyError`), attribution, `_session`. No release step.
  - Factor out `_insert_user(db, email, account, salt, digest, attribution)`.
  - Do not touch `discover/__main__.py`.
- Files: discover/migrations/0006_signup_slots.sql, discover/auth.py, discover/test_signup_slots.py
- Depends: none
- Criteria: 5, 6, 7, 8, 9, 10, 11
- Tests: (in `discover/test_signup_slots.py`. SQLite always. PostgreSQL with `EB_TEST_DATABASE_URL` and a unique client per run. Fails instead of skipping when `EB_REQUIRE_INTEGRATION=1`)
  1. `migrate` applies `0006` and admission works on the migrated schema.
  2. Two `ThreadingHTTPServer` instances (`trust_client_ip=True`, `X-Real-IP` only) on one database: 5 × `201`, then `429` from either.
  3. Ten barrier-released signups across two instances give exactly 5 successes.
  4. A taken email keeps the quota.
  5. `_session` patched to raise after the user insert leaves no user and no slot, and 5 later signups succeed.
  6. Invalid input writes no slot.
  7. A second client is independent.
  8. With a controlled clock, the client is allowed after 3601 s and expired rows are pruned.
- Done when: `python -B -m unittest discover -s discover -p "test_*.py"` passes with no existing test modified. The new file passes against disposable PostgreSQL 17 with the pinned driver on CPython 3.13. `ruff check --isolated discover` is clean.

### backend-trust-switch
- Goal: Make trusted mode fail closed behind any proxy and add the off switch (plan "Backend trust switch").
  - In `discover/__main__.py`, add `trusted_client(headers) -> str`. Without `X-Forwarded-For`, it returns `client_key(X-Real-IP)`. With it (all values joined), it returns the `X-Real-IP` key only when it equals the key of the last entry and isn't `"unknown"`. Otherwise it returns the shared `client_key(None)`.
  - The signup handler uses it when trusted.
  - Add `trust_from(args, environ) -> bool`. `EB_TRUST_PROXY_CLIENT_IP` unset means the flag decides, `"0"` means off, any other value raises `SystemExit`.
  - `main` passes `trust_client_ip=trust_from(args, os.environ)`.
  - Update the `--trust-proxy-client-ip` help text.
  - Keep `client_key` unchanged.
- Files: discover/__main__.py, discover/test_trust_switch.py
- Depends: none
- Criteria: 3, 5, 12, 13, 21
- Tests:
  1. Rotating forged first entries of `X-Forwarded-For` with a consistent last entry give one key.
  2. Old-proxy simulation: an `X-Forwarded-For` real address with 10 rotating forged `X-Real-IP` values gives at most 5 × `201`, then `429`.
  3. A consistent `X-Real-IP` counts per client.
  4. A missing or garbage `X-Real-IP`, with and without `X-Forwarded-For`, gives the shared key.
  5. Without the flag, and with the flag plus `EB_TRUST_PROXY_CLIENT_IP=0`, 6 or more signups return `201` with no slots written.
  6. `EB_TRUST_PROXY_CLIENT_IP=1` stops startup.
- Done when: the full `discover` suite passes with no existing test modified, including `test_redteam_regression` and `test_signup_reservation`. Ruff is clean.

### proxy-client-ip
- Goal: Make the production proxy and app image a matched pair that turns on trusted mode (plan "Proxy and app image").
  - In `infra/app/nginx.conf`, add `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. Add no `X-Forwarded-For` override and no other change.
  - Append `"--trust-proxy-client-ip"` to the `ENTRYPOINT` in `infra/app/Dockerfile`. `CMD` is unchanged.
  - The Docker test runs a stub upstream from `EB_PROXY_IMAGE` on `127.0.0.1:8767` that echoes `X-Real-IP` and `X-Forwarded-For`. The proxy container joins it with `--network container:<stub>`. Requests go from the host to the container's bridge IP on port 8080. The test is skipped without `EB_PROXY_IMAGE` or Docker, but fails instead under `EB_REQUIRE_INTEGRATION=1`.
- Files: infra/app/nginx.conf, infra/app/Dockerfile, infra/app/test_proxy_conf.py, infra/app/test_app_image.py, infra/app/test_proxy_client_ip.py
- Depends: none
- Criteria: 1, 2, 5, 15, 16, 18, 22
- Tests:
  1. Static: the real-ip lines, server-level `X-Real-IP`, no `proxy_set_header` in a location, no `X-Forwarded-For` override.
  2. Static: the exact unchanged `limit_req_zone` and `limit_req` lines (`app` 10r/s burst 60, `auth` 10r/m burst 10), HSTS and X-Frame-Options.
  3. Static: the production `ENTRYPOINT` contains `--trust-proxy-client-ip`.
  4. Docker: `X-Forwarded-For: 6.6.6.6, 203.0.113.7` plus `X-Real-IP: 1.2.3.4` arrives as `X-Real-IP: 203.0.113.7`, with `X-Forwarded-For` ending in `203.0.113.7`.
- Done when: `python -B -m unittest infra/app/test_proxy_conf.py infra/app/test_app_image.py` passes. On Linux, `docker build -f infra/app/Proxyfile -t eb-proxy:ci infra/app`, then `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1 python -B -m unittest -v infra/app/test_proxy_client_ip.py`, passes without skips. `docker build -f infra/app/Dockerfile .` succeeds.

### terraform-off-switch
- Goal: Add the production off switch without changing the default task definition, and pin the load balancer's header mode (plan "Terraform").
  - In `infra/pilot/app.tf`, add `variable "trust_proxy_client_ip"` (bool, default `true`, with the plan's description).
  - Append `var.trust_proxy_client_ip ? [] : [{ name = "EB_TRUST_PROXY_CLIENT_IP", value = "0" }]` last in the `app` container's `environment` concat.
  - The command and all other containers are untouched.
  - In `infra/pilot/ingress.tf`, add `xff_header_processing_mode = "append"` to `aws_lb.pilot`.
- Files: infra/pilot/app.tf, infra/pilot/ingress.tf, infra/pilot/tests/signup_limit.tftest.hcl
- Depends: none
- Criteria: 5, 14, 17, 22
- Tests: (mocks copied from `fit_check.tftest.hcl`)
  1. With the default, the `app` command is `["--sources", "hn,stackexchange,lemmy"]` and the environment has no `EB_TRUST_PROXY_CLIENT_IP`.
  2. With `false`, the environment gains only `EB_TRUST_PROXY_CLIENT_IP = "0"` and the command is unchanged.
  3. No run puts `--trust-proxy-client-ip` in any container command.
  4. The `app` and `proxy` images both resolve from `var.app_release`.
  5. `aws_lb.pilot.xff_header_processing_mode == "append"`.
- Done when: in `infra/pilot`, `terraform fmt -check -recursive`, `terraform init -backend=false -lockfile=readonly`, `terraform validate` and `terraform test` all pass, including the unchanged `fit_check` and `model_drafts` tests.

### purge-tool
- Goal: Let operators delete only the accounts the live check created (plan "Cleanup tool").
  - `python -m discover.purge_accounts --domain D --run RUN --since EPOCH (--precheck | --email E... [--apply])`.
  - Validation, exit 2 on failure: `RUN` matches `^[0-9a-f]{12}$`. Every `E` equals `rt2-{RUN}-{1..6}@{D}`. `EPOCH` is at most 300 s in the future and at most 24 h old. Exactly one mode is given.
  - The database target is read like `discover/migrate.py`.
  - `--precheck` exits 3 if any `rt2-{RUN}-%@{D}` user exists.
  - Dry run and `--apply` use one `_write` transaction. Eligibility for each email: the user exists, `created >= EPOCH`, and the account has no rows in `profiles`, `setups`, `feeds` or `decisions`. Any ineligible email means roll back, print the reasons and exit 3. A dry run prints counts and rolls back. `--apply` deletes `sessions`, `email_codes` and `login_failures` by email, then `signup_attribution` and `referral_codes` by account, then `users`, and commits.
  - It never prints secrets or addresses.
- Files: discover/purge_accounts.py, discover/test_purge_accounts.py
- Depends: none
- Criteria: 5, 24
- Tests: (SQLite always, PostgreSQL with `EB_TEST_DATABASE_URL`, fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. Precheck exits 3 when a run email exists.
  2. A pre-existing matching account created before `--since` is preserved, and the run exits 3 with nothing deleted.
  3. An unlisted account that returned `409` is untouched.
  4. An account with a profile is refused.
  5. A wrong domain, a bad run id or a foreign email exits 2.
  6. A dry run changes nothing.
  7. `--apply` deletes exactly the listed accounts' rows.
- Done when: `python -B -m unittest discover.test_purge_accounts` and the full `discover` suite pass. The PostgreSQL path passes against disposable PostgreSQL 17 with the pinned driver. Ruff is clean.

### ci-jobs
- Goal: Make CI run the PostgreSQL and proxy integration tests and fail on any skip (plan "CI").
  - In `.github/workflows/agent-checks.yml`, add a new job `integration`:
    - `container: python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`;
    - a `postgres:17-alpine` service pinned by a digest you resolve, with a `pg_isready` health check;
    - `EB_TEST_DATABASE_URL=postgresql://postgres:test@postgres:5432/postgres` and `EB_REQUIRE_INTEGRATION=1`;
    - the pinned checkout, then `pip install --require-hashes -r discover/requirements-postgres.txt`;
    - `unittest -v` over `discover.test_signup_slots`, `discover.test_purge_accounts`, `discover.test_postgres`, `infra/app/test_proxy_conf.py` and `infra/app/test_app_image.py`, with `pipefail`, tee and a grep guard that fails on `skipped`.
  - In `.github/workflows/security.yml`, add the Trivy matrix entry `image: proxy`, `file: infra/app/Proxyfile`, `context: infra/app`. Add a step with `if: matrix.image == 'proxy'` that runs `infra/app/test_proxy_client_ip.py` with `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1` and the same skip guard.
  - Keep existing job names and permissions. Pin everything like the existing steps.
- Files: .github/workflows/agent-checks.yml, .github/workflows/security.yml
- Depends: signup-db-limiter, purge-tool, proxy-client-ip
- Criteria: 23
- Tests: none new. The jobs run the dependent tasks' tests.
- Done when: both workflows pass the repository's workflow lint, existing job names are unchanged, and the PR's CI run shows `integration` and `Trivy (proxy)` green, with the logs listing the PostgreSQL and Docker tests as run and none skipped.

### docs-runbook
- Goal: Document the table, the release, the live check, the cleanup and the rollback, and update the handoff (plan "Runbook outline").
  - In `docs/specs/DATA_MODEL.md`, add `| 0006 | signup_slots | Sequence primary key, client key (IPv4 address or IPv6 /64) and time. Index on (client, at). Rows older than one hour are pruned. |`.
  - In `docs/infra/pilot.md`, add the section "Per-client signup limit (#302)" with the plan's five steps: preflight including the pending `aws_lb_listener.https[0]` administrator apply, release, verify with `RUN`, `SINCE` and the precheck, cleanup with only the `201` emails and stop on exit 3, and rollback by the variable or by image.
  - In `docs/HANDOFF.md`, update the "Red-team RT-1 and RT-2" row: the production code for #302 is in its PR, and the release, live check and cleanup are pending with the Platform, SRE & Load Lead per the section and ADR 0013.
  - Use role names only and lowercase "earsburning".
- Files: docs/specs/DATA_MODEL.md, docs/infra/pilot.md, docs/HANDOFF.md
- Depends: purge-tool, terraform-off-switch
- Criteria: 20
- Tests: none. Documentation only.
- Done when: the runbook's commands, flags, exit codes and variable name match the merged code, links resolve, and the docs contain no account names or credentials.
