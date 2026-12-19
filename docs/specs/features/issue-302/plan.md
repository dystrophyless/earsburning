UI: none

## Approach

Production gets the same trusted-address pipeline that DEV has. The load balancer appends the peer address. The proxy trusts only the load balancer's range, takes the last `X-Forwarded-For` entry and overwrites `X-Real-IP`. The backend counts signups by that header, but only when started with `--trust-proxy-client-ip`.

Unlike DEV, the counters move from process memory into the application database. Then every app instance sharing the database enforces one limit of 5 successful signups per client per rolling hour. One reservation row is written per signup. The row is taken before the account is created and deleted if account creation fails. The check and the insert run in one transaction under the existing database write lock: `BEGIN IMMEDIATE` on SQLite, and the transaction-scoped advisory lock `WRITE_LOCK` that `db.PgConnection` already takes for `BEGIN IMMEDIATE` on PostgreSQL. RT-1's login-failure limit uses the same pattern. So no interleaving of threads or instances can pass the count at the same time.

A Terraform variable switches the flag in the task definition command. The load balancer's `X-Forwarded-For` mode is pinned to `append`.

## Files and why

### Backend
- `discover/migrations/0006_signup_slots.sql` (new). Additive PostgreSQL migration:
  `CREATE TABLE IF NOT EXISTS signup_slots (id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);`
  `CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);`
  The table is safe while the previous release serves, because old code never touches it. Image rollback and switching the variable off need no schema rollback.
- `discover/auth.py`.
  - `Auth._create` adds the same table for SQLite and the legacy unmanaged PostgreSQL path: `id INTEGER PRIMARY KEY AUTOINCREMENT` (the `db.translate` type mapping turns it into `BIGSERIAL`), plus the same index.
  - New `class DatabaseSignupLimiter` with the same interface as `SignupLimiter`:
    - `__init__(self, path, limit=5, window=3600, clock=time.time)`. Uses wall-clock time, so instances agree.
    - `reserve(self, key: str) -> int | None`. In one write-locked transaction it deletes every row with `at <= now - window` (global pruning), counts the rows for `key` with `at > now - window`, returns `None` at the limit, and otherwise runs `INSERT ... RETURNING id` and returns the id (always ≥ 1, so truthy).
    - `release(self, key: str, token: int) -> None`. `DELETE FROM signup_slots WHERE id=? AND client=?`. It's a no-op if the row has already expired or been pruned, and it never frees another reservation.
    - Database errors raised by `reserve` propagate. The signup fails with the existing server-error path and no account is created, so it fails closed.
  - Move the transaction helper `Auth._write` to a module-level `_write(path)` context manager used by `Auth` and the limiter. `Auth._write` stays as a thin wrapper.
  - `Auth.__init__(path, clock=time.time, signup_limiter=None)`: the default becomes `DatabaseSignupLimiter(path, clock=clock)`. An explicitly passed limiter is still honoured.
  - `signup`. If `release` itself raises during the cleanup after a failed account creation, the original exception still propagates. The leaked slot expires within the window and stays conservative, which is fail-closed.
  - The in-memory `SignupLimiter` stays only as an explicitly injected test double. Existing tests construct it, and they must not be modified. No production or CLI path selects it. The docstring says so.
- `discover/__main__.py`. No behaviour change: `Auth(args.db)` now gets the database limiter by default, and without `--trust-proxy-client-ip` the client is `None`, so the limiter is never called and no rows are written. Only the `--trust-proxy-client-ip` help text changes to "per client across instances (database counters)". `client_key` is unchanged, including fail-closed for a missing or invalid value.
- `discover/purge_accounts.py` (new). An operator tool for the live-check cleanup: `python -m discover.purge_accounts --domain <test-domain> --email a@x ... [--apply]`.
  - Each email must end with `@<domain>`. Otherwise the tool exits with status 2.
  - The default is a dry run that prints only row counts per table.
  - `--apply` deletes in one transaction: `sessions`, `email_codes` and `login_failures` by email, then `signup_attribution` and `referral_codes` by the user's account, then `users`.
  - It refuses (exit status 3, nothing deleted) if the account has rows in `profiles`, `setups`, `feeds` or `decisions`, because then it isn't a fresh test account.
  - It reads the database target the same way as the migration image.

### Proxy
- `infra/app/nginx.conf`. Add `real_ip_recursive off;` next to the existing `real_ip_header` and `set_real_ip_from` lines. Add `proxy_set_header X-Real-IP $remote_addr;` at server level, next to `proxy_set_header Host`, because nginx inherits `proxy_set_header` only when a location sets none. Nothing else changes: zones, rates, bursts, headers and timeouts stay as they are.

### Terraform
- `infra/pilot/app.tf`.
  - Add `variable "trust_proxy_client_ip" { type = bool, default = true, description = "Count signups per client from the proxy's X-Real-IP (#302). false and redeploy to roll back." }`.
  - The `app` container `command` gets `var.trust_proxy_client_ip ? ["--trust-proxy-client-ip"] : []` appended. The worker, migrate and other containers are unchanged.
- `infra/pilot/ingress.tf`. Add `xff_header_processing_mode = "append"` to `aws_lb.pilot`. This equals the current default, so the plan shows no real change.

### Tests (new files only)
- `discover/test_signup_slots.py`. SQLite always. PostgreSQL when `EB_TEST_DATABASE_URL` is set, using the `test_postgres.py` skip pattern with a unique client key per run.
- `infra/app/test_proxy_conf.py`. Static checks of `infra/app/nginx.conf`.
- `infra/app/test_proxy_client_ip.py`. A behavioural test against the built proxy image. It is skipped unless `EB_PROXY_IMAGE` is set and Docker is available.
- `infra/pilot/tests/signup_limit.tftest.hcl`. Uses the same mocks and overrides as `fit_check.tftest.hcl`.
- `discover/test_purge_accounts.py`. Tests the cleanup tool on SQLite.

### CI
- `.github/workflows/agent-checks.yml`. Add a job with a `postgres:17-alpine` service that runs `python3.12 -B -m unittest discover.test_signup_slots discover.test_postgres` with `EB_TEST_DATABASE_URL`, plus `python3.12 -B -m unittest infra/app/test_proxy_conf.py`. Existing job names stay as they are, so required checks are unaffected.
- `.github/workflows/security.yml`. In the image job, only for the `proxy` matrix entry, run `EB_PROXY_IMAGE=eb-proxy:ci python3 -B -m unittest infra/app/test_proxy_client_ip.py` after the build.

### Documentation
- `docs/adr/0013-shared-signup-limit-in-production.md` (new, draft below). `docs/adr/0007-trusted-proxy-signup-limit.md`: only the status line changes, to `Superseded by 0013`.
- `docs/specs/DATA_MODEL.md`. Add a row for `0006 | signup_slots`.
- `docs/infra/pilot.md`. New section "Per-client signup limit (#302)" (see runbook below).
- `docs/HANDOFF.md`. Update the "Red-team RT-1 and RT-2" row: production code is merged, and the release and live check are pending with the Platform, SRE & Load Lead.

## Behaviour details and edge cases

- Window semantics match the in-memory limiter: a slot counts while `at > now - window`. Pruning deletes `at <= now - window`. The row count is bounded by the signups of the last hour.
- Lock scope: the lock is held only for prune, count and insert, or for a single delete. Password hashing runs outside it. The lock is the same global write lock RT-1 uses. Signups are rare, so contention is negligible.
- PgBouncer: the advisory lock is transaction-scoped, so it works in transaction pooling.
- Clock skew between Fargate tasks is milliseconds, which is negligible against a one-hour window.
- Mixed rollout: while old tasks without the flag still serve during a deploy, some signups go uncounted for a few minutes. Proxy and app ship in the same task definition, so a new task never runs the flag without the header-setting proxy.
- Misconfiguration: the flag without the proxy header gives every client one shared key, which is fail-closed.
- Privacy: the stored key is an IPv4 address or an IPv6 `/64` prefix. It never appears in a response, log or analytics, and it is deleted after the window.
- Shared addresses (offices, carrier NAT) share 5 per hour. Accepted per the owner's answer.

## Shared interfaces

| Interface | Location | Contract |
| --- | --- | --- |
| `DatabaseSignupLimiter.reserve(key) -> int \| None` | `discover/auth.py` | Atomic. `None` at the limit. Database errors propagate. |
| `DatabaseSignupLimiter.release(key, token) -> None` | `discover/auth.py` | Deletes only its own row. No-op if the row is gone. |
| `Auth(path, clock=time.time, signup_limiter=None)` | `discover/auth.py` | The default limiter is database-backed. |
| `signup_slots(id, client, at)` | migration 0006 and `Auth._create` | Index on `(client, at)`. |
| `var.trust_proxy_client_ip` (bool, default `true`) | `infra/pilot/app.tf` | Adds or removes `--trust-proxy-client-ip` in the `app` command. |
| `aws_lb.pilot.xff_header_processing_mode = "append"` | `infra/pilot/ingress.tf` | Pinned. |
| `python -m discover.purge_accounts` | `discover/purge_accounts.py` | Exit 0 ok, 2 bad input, 3 refused. Dry run by default. |

## Verification per criterion

1. `test_proxy_conf.py` asserts `real_ip_header X-Forwarded-For;`, `set_real_ip_from 172.16.0.0/12;`, `real_ip_recursive off;`, server-level `proxy_set_header X-Real-IP $remote_addr;` and no `proxy_set_header` inside any location.
2. `signup_limit.tftest.hcl`: by default the `app` command contains the flag. Criterion 14 covers removal. Criterion 1's test fails if the nginx part is missing.
3. `test_proxy_client_ip.py` runs the production image with a stub upstream from the same image that answers with the received `X-Real-IP`. The request comes from the Docker bridge (`172.17.0.0/16`, inside the trusted range) with `X-Forwarded-For: 6.6.6.6, 203.0.113.7` and a forged `X-Real-IP: 1.2.3.4`. The upstream sees `203.0.113.7`. Rotating the forged first entries doesn't change it.
4. Live check after release (runbook). Its output is attached to the Issue. The PR says `Refs #302` until then.
5. The full existing suites pass unmodified: `unittest discover -s discover`, the orchestrator checks and `terraform test` in `infra/pilot`. Criterion 18's test pins the unchanged proxy lines.
6. `test_signup_slots.py`: the migration file exists with the next number. On PostgreSQL, `migrate` applies it and the limiter works on the migrated schema. On SQLite, `Auth` creates the table.
7. Two `Auth` instances, each behind its own `ThreadingHTTPServer` with `trust_client_ip=True`, share one database. Alternating signups give 5 × `201`, then `429` from either server. Run on SQLite and PostgreSQL.
8. Ten threads spread over two instances sign up at the same moment, released by a barrier. Exactly 5 succeed and 5 are refused. SQLite and PostgreSQL.
9. A taken email and an injected database error during user creation each leave the quota at 5 remaining. Invalid input creates no row.
10. Client A reaches the limit, then client B gets `201`.
11. With a controlled clock: limited at t, `201` at t+3601. Rows older than the window are gone after the next reserve.
12. A missing, garbage or forged-format `X-Real-IP` value from many requests shares one key and hits the limit after 5 (through `client_key`).
13. Server without the flag: 6 or more signups from one client all return `201`, and `signup_slots` is empty.
14. `signup_limit.tftest.hcl` with `trust_proxy_client_ip = false` asserts the flag is absent and the rest of the command is identical to the default.
15. Same as 1.
16. Same as 3.
17. `signup_limit.tftest.hcl` asserts `aws_lb.pilot.xff_header_processing_mode == "append"`. With the mock provider an unset value is random, so removing the line fails the test.
18. `test_proxy_conf.py` asserts the exact existing `limit_req_zone` lines (`app` 10r/s, `auth` 10r/m), `limit_req zone=auth burst=10 nodelay`, `limit_req zone=app burst=60 nodelay`, and the HSTS and X-Frame-Options lines.
19. The reviewer checks that ADR 0013 exists and that ADR 0007's status changed.
20. The reviewer checks the runbook section. `test_purge_accounts.py` covers the dry run, apply, domain refusal and the refusal for an account with data.

## Runbook outline (docs/infra/pilot.md, "Per-client signup limit (#302)")

1. **Preflight.** Merged `main` is pinned. The migration gate shows `0006` pending only. The pending administrator apply of `aws_lb_listener.https[0]` noted in the handoff is done first. The plan for `infra/pilot` shows only the new task definition revision with the flag and a no-op load balancer.
2. **Release.** After separate owner approval, dispatch Deploy production. The migration runs before the service update through the existing gate.
3. **Verify.** `describe-task-definition` shows `--trust-proxy-client-ip` in the `app` command. From one machine that isn't the team office, run six `POST /api/auth/signup` requests with addresses `rt2-<n>-<date>@<test-domain or owner mailbox>` and rotating `X-Forwarded-For`. Expect `201` five times, then `429`. Attach the status lines only, without tokens or cookies, to #302.
4. **Cleanup.** Run `python -m discover.purge_accounts --domain <test domain> --email ...` as a one-off task of the migration task definition: a dry run first, then `--apply`. Record the counts.
5. **Rollback.** Set `trust_proxy_client_ip` to `false` in the production inputs and redeploy. The table stays. An image rollback needs no schema change.

## Order

1. Backend storage, limiter and migration, with their tests.
2. Proxy configuration, with the static and Docker tests. Can run in parallel with step 1.
3. Terraform variable and load balancer pin, with the Terraform test. Can run in parallel with steps 1 and 2.
4. Cleanup tool and its test. Can run in parallel.
5. CI jobs (after steps 1 and 2 exist), documentation, ADR, data model, runbook and handoff.
6. Offline QA of every criterion, then the owner merges with `Refs #302`. After that comes the separately approved release, the live check and cleanup, and then `Closes`.

## Risks

- Adding CI jobs touches workflow files. Keep the existing job names so branch-protection required checks don't change.
- The Docker-based proxy test depends on Linux bridge addressing (`172.17.0.1` inside `172.16.0.0/12`). It is skipped locally without Docker. CI on `ubuntu-24.04` provides Docker.
- `INSERT ... RETURNING` needs SQLite 3.35 or later. The Python 3.13 images ship newer versions. The test asserts the SQLite version.
- If any existing test relied on the default in-memory limiter's monotonic clock, it now uses `Auth.clock`. Dev confirms the existing suite passes without changes.
