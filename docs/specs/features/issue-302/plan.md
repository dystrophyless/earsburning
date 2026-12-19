UI: none

## Approach

Production gets the same trusted-address pipeline as DEV, with three changes from ADR 0007.

1. **Shared counters, one transaction.** Counters live in the application database. A signup with a client key runs inside one write-locked transaction (`BEGIN IMMEDIATE` on SQLite; the transaction-scoped advisory lock `WRITE_LOCK` that `db.PgConnection` takes for `BEGIN IMMEDIATE` on PostgreSQL). The transaction prunes expired slots, counts the client's slots, refuses at 5, inserts the user, attribution and slot, and creates the session. It commits all of that or nothing. Password hashing happens before the transaction.
2. **The flag travels with the image.** The production image's `ENTRYPOINT` carries `--trust-proxy-client-ip`, like DEV. The proxy image of the same release sets `X-Real-IP`. A rollback to any older release brings back an app image without the flag, so it is safe by construction. The Terraform variable `trust_proxy_client_ip` (default `true`) is only an off switch. `true` adds nothing, so the command and environment stay exactly as before and the existing Terraform tests keep passing unchanged. `false` adds `EB_TRUST_PROXY_CLIENT_IP=0`, which the backend treats as "mode off" even when the flag is present.
3. **Proxy-consistency check.** In trusted mode, if the request carries `X-Forwarded-For`, the backend accepts `X-Real-IP` only when its normalised key equals the key of the last `X-Forwarded-For` entry, the one the load balancer appended. Otherwise the request counts under the shared fail-closed key. With the new proxy, the two always match, because `$remote_addr` is that last entry. Behind a proxy that forwards a client's `X-Real-IP` unchanged, a forged value can't match, so it fails closed. Requests without `X-Forwarded-For` (local runs and the existing tests) keep the ADR 0007 behaviour. The load balancer always adds `X-Forwarded-For`, and the pinned append mode guarantees which entry is last.

## Files and why

### Backend storage and admission (`signup-db-limiter`)
- `discover/migrations/0006_signup_slots.sql` (new):
  `CREATE TABLE IF NOT EXISTS signup_slots (id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);`
  `CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);`
  It is additive. The previous release never touches it.
- `discover/auth.py`:
  - `Auth._create` adds the same table and index for SQLite and the legacy unmanaged PostgreSQL path (`id INTEGER PRIMARY KEY AUTOINCREMENT`, which `db.translate` maps).
  - Move the transaction helper to a module-level `_write(path)` context manager. `Auth._write` stays as a wrapper.
  - New `class DatabaseSignupLimiter(limit=5, window=3600)` with `admit(db, key, now) -> None`. It must be called inside an open `_write` transaction. It runs `DELETE FROM signup_slots WHERE at <= ?` (now − window), counts the rows for `key` with `at > now − window`, raises `SignupLimited(key)` at the limit, and otherwise inserts `(key, now)`.
  - `Auth.__init__(path, clock=time.time, signup_limiter=None)`. With no limiter passed, it uses `DatabaseSignupLimiter()`. An explicitly injected limiter that has `reserve` and `release` (the in-memory `SignupLimiter`) keeps today's reserve, create and release path unchanged. That path is for tests only, and the docstring says so.
  - `signup(email, password, attribution=None, client=None)`. It validates input, then computes the salt and hash outside any lock. With `client is None`, it keeps today's non-locking insert path, so the behaviour without the flag is unchanged. With a client and the database limiter, it runs one `_write` transaction: `admit`, insert into `users` (an `IntegrityError` becomes `KeyError`), the attribution logic and `_session(db, email)`. Any exception rolls everything back, a crash leaves nothing committed, and no release step exists.
  - Split `_create_user` into the hashing and `_insert_user(db, email, account, salt, digest, attribution)` so both paths share the insert and attribution code.
- Lock scope: the lock covers pruning, counting and three or four single-row inserts. Hashing stays outside. It is the same global lock RT-1 uses, and signups are rare.

### Backend trust switch (`backend-trust-switch`)
- `discover/__main__.py`:
  - New `trusted_client(headers) -> str`. `real = headers.get("X-Real-IP")`. `forwarded = ",".join(headers.get_all("X-Forwarded-For") or [])`. If `forwarded.strip()` is empty, return `client_key(real)`. Otherwise `last = forwarded.split(",")[-1]`, and if `client_key(real) == client_key(last) != "unknown"`, return that key. In every other case return `client_key(None)`, the shared key.
  - The signup handler uses `trusted_client(self.headers)` instead of `client_key(self.headers.get("X-Real-IP"))` when trusted.
  - New `trust_from(args, environ) -> bool`. `EB_TRUST_PROXY_CLIENT_IP` absent means `args.trust_proxy_client_ip`. `"0"` means `False`. Any other value raises `SystemExit("EB_TRUST_PROXY_CLIENT_IP must be 0 or unset")` at startup.
  - `main` passes `trust_client_ip=trust_from(args, os.environ)`.
  - The `--trust-proxy-client-ip` help text mentions database counters and the off switch.
  - `client_key` is unchanged.

### Proxy and app image (`proxy-client-ip`)
- `infra/app/nginx.conf`: add `real_ip_recursive off;`, and `proxy_set_header X-Real-IP $remote_addr;` at server level next to `proxy_set_header Host`. Nothing else changes. `X-Forwarded-For` is passed through as received, with no override.
- `infra/app/Dockerfile`: append `"--trust-proxy-client-ip"` to the `ENTRYPOINT` array. `CMD` is unchanged. The worker and migrate containers override `entryPoint` (`infra/pilot/app_data.tf:49,119`), so they are unaffected.
- `infra/app/test_proxy_conf.py`: static proxy configuration checks.
- `infra/app/test_app_image.py`: static `ENTRYPOINT` check.
- `infra/app/test_proxy_client_ip.py`: Docker behavioural test. Skipped without `EB_PROXY_IMAGE`, but fails instead of skipping when `EB_REQUIRE_INTEGRATION=1`.

### Terraform (`terraform-off-switch`)
- `infra/pilot/app.tf`:
  - `variable "trust_proxy_client_ip" { type = bool, default = true, description = "Per-client signup limit (#302). The image enables it; false adds EB_TRUST_PROXY_CLIENT_IP=0 to switch it off. Redeploy after changing." }`
  - The `app` container's `environment` concat gets `var.trust_proxy_client_ip ? [] : [{ name = "EB_TRUST_PROXY_CLIENT_IP", value = "0" }]` appended last.
  - The command is untouched.
- `infra/pilot/ingress.tf`: `xff_header_processing_mode = "append"` on `aws_lb.pilot`. This equals the current default, so there is no real change.
- `infra/pilot/tests/signup_limit.tftest.hcl` (new; same mocks as `fit_check.tftest.hcl`).

### Cleanup tool (`purge-tool`)
- `discover/purge_accounts.py` (new). `python -m discover.purge_accounts --domain D --run RUN --since EPOCH (--precheck | --email E [--email E ...] [--apply])`.
  - Validation, exit 2 on failure: `RUN` matches `^[0-9a-f]{12}$`. Every `E`, lowercased, equals `rt2-{RUN}-{n}@{D}` with `n` from 1 to 6. `EPOCH` is a number no more than 300 s in the future and no more than 24 h in the past. Exactly one mode is given.
  - The database target is read like `discover/migrate.py`: `EB_DATABASE_URL`, with `PGPASSWORD` from the environment.
  - `--precheck`, run before the signups: counts users whose email matches `rt2-{RUN}-%@{D}`. It exits 3 if any exist. The run identifier must be fresh.
  - Without `--apply` (dry run) and with `--apply`, everything happens in one `_write` transaction:
    1. For each listed email, load `(account, created)`. An email is eligible only if the user exists, `created >= EPOCH`, and the account has no rows in `profiles`, `setups`, `feeds` or `decisions`.
    2. If any email is ineligible, roll back, print `email: reason` for each, and exit 3 having deleted nothing.
    3. Otherwise, for a dry run, print counts per table and roll back.
    4. For `--apply`, delete `sessions`, `email_codes` and `login_failures` by email, then `signup_attribution` and `referral_codes` by account, then `users`. Commit, print counts and exit 0.
  - It never prints tokens, hashes or client addresses.
- `discover/test_purge_accounts.py` (new). SQLite always, PostgreSQL with `EB_TEST_DATABASE_URL`, and fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`.

### CI (`ci-jobs`)
- `.github/workflows/agent-checks.yml`. New job `integration`. Existing job names are unchanged.
  - `runs-on: ubuntu-24.04`, `container: python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`, the same image as the production Dockerfile.
  - `services.postgres`: `postgres:17-alpine` pinned by digest (Dev resolves and records the digest), `POSTGRES_PASSWORD: test`, and a `pg_isready` health check.
  - `env`: `EB_TEST_DATABASE_URL=postgresql://postgres:test@postgres:5432/postgres`, `EB_REQUIRE_INTEGRATION=1`.
  - Steps: pinned checkout (same SHA as the existing jobs), `pip install --disable-pip-version-check --no-cache-dir --require-hashes -r discover/requirements-postgres.txt`, then `python -B -m unittest -v discover.test_signup_slots discover.test_purge_accounts discover.test_postgres infra/app/test_proxy_conf.py infra/app/test_app_image.py 2>&1 | tee "$RUNNER_TEMP/it.log"`, then fail if `grep -E "skipped|SKIP" "$RUNNER_TEMP/it.log"` matches. Use `set -o pipefail`.
- `.github/workflows/security.yml`.
  - Add the matrix entry `- image: proxy`, `file: infra/app/Proxyfile`, `context: infra/app` to the Trivy job. The deploy workflow already scans this image, so the scan is expected to pass.
  - Add a step with `if: matrix.image == 'proxy'` that runs `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1 python3 -B -m unittest -v infra/app/test_proxy_client_ip.py`, with the same tee-and-grep skip guard.

### Documentation (`docs-runbook`, plus the orchestrator for ADRs)
- `docs/specs/DATA_MODEL.md`: add a row for `0006 | signup_slots`.
- `docs/infra/pilot.md`: new section "Per-client signup limit (#302)" (outline below).
- `docs/HANDOFF.md`: update the RT-1 and RT-2 row.
- ADR 0013 (below) and the status line of ADR 0007 ("Superseded by 0013") are saved by the orchestrator. They are not task files.

## Shared interfaces

| Interface | Location | Contract |
| --- | --- | --- |
| `DatabaseSignupLimiter.admit(db, key, now) -> None` | `discover/auth.py` | Only inside an open `_write` transaction. Raises `SignupLimited`. |
| `Auth(path, clock=time.time, signup_limiter=None)` | `discover/auth.py` | Database admission by default. An injected `reserve`/`release` limiter keeps the legacy path. |
| `signup_slots(id, client, at)` | migration 0006 and `Auth._create` | Index on `(client, at)`. |
| `trusted_client(headers) -> str` | `discover/__main__.py` | The key from `X-Real-IP` only if it is consistent with the last `X-Forwarded-For` entry, or if no `X-Forwarded-For` is present. Otherwise the shared key. |
| `trust_from(args, environ) -> bool` | `discover/__main__.py` | `EB_TRUST_PROXY_CLIENT_IP`: unset means the flag decides, `0` means off, anything else stops startup. |
| `--trust-proxy-client-ip` in the production `ENTRYPOINT` | `infra/app/Dockerfile` | Present. |
| `var.trust_proxy_client_ip` (bool, default `true`) | `infra/pilot/app.tf` | Adds `EB_TRUST_PROXY_CLIENT_IP=0` only when `false`. |
| `aws_lb.pilot.xff_header_processing_mode = "append"` | `infra/pilot/ingress.tf` | Pinned. |
| `python -m discover.purge_accounts` | `discover/purge_accounts.py` | Exit 0 ok, 2 bad input, 3 refused (nothing deleted). |
| `EB_REQUIRE_INTEGRATION=1` | new test modules | Turns integration skips into failures. |

## Rollback safety

- The deploy workflow's automatic rollback re-applies the previous release's app, proxy and PgBouncer images with the current Terraform inputs. A release before #302 has no flag in its `ENTRYPOINT` and ignores `EB_TRUST_PROXY_CLIENT_IP`, so it runs without per-client counting. That is exactly today's production behaviour, and it never trusts client headers.
- Between two releases that both include #302, both proxies set `X-Real-IP`. The consistency check also fails closed if a future proxy ever drops the override.
- Terraform can only add the off value. It can never pair an enabled flag with an image that lacks it.
- The table stays in place on rollback. Old code ignores it.

## Edge cases

- Window semantics: a slot counts while `at > now − window`. Pruning deletes `at <= now − window`.
- Several `X-Forwarded-For` headers are joined before taking the last entry. Whitespace is stripped. IPv6 values are compared by their `/64` key, and IPv4-mapped IPv6 by the IPv4 key.
- Clock skew between Fargate tasks is milliseconds, negligible against one hour.
- During a rolling deploy, old tasks without the flag serve briefly, and those signups are uncounted for minutes.
- Any other stand that runs the production app image behind a proxy without the override counts all its HTTP signups under one shared key. The load-test stand seeds users directly through `Auth.signup` without a client key (`loadtest/fixtures.py:46`), so it is unaffected. Other stands can set the off switch.
- Shared public addresses share 5 per hour. Accepted.
- `INSERT` inside the transaction needs no `RETURNING`, so there is no SQLite version dependency.

## Verification per criterion

1. `test_proxy_conf.py`: `real_ip_header X-Forwarded-For;`, `set_real_ip_from 172.16.0.0/12;`, `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`, with no `proxy_set_header` inside any location and no `X-Forwarded-For` override.
2. `test_app_image.py`: the last `ENTRYPOINT` line of `infra/app/Dockerfile` contains `--trust-proxy-client-ip`. Criterion 1's test covers the proxy part.
3. The Docker test (16), plus `test_trust_switch.py`: a rotating forged first entry of `X-Forwarded-For` with a consistent last entry gives the same key.
4. Live check after release, per the runbook. The output is attached to #302, and the PR says `Refs #302` until then.
5. The existing suites pass unmodified: `discover`, orchestrator and `infra/pilot` `terraform test`, including `fit_check` and `model_drafts`. The static tests pin the unchanged proxy lines.
6. `test_signup_slots.py`: migration `0006` exists, `migrate` applies it on PostgreSQL, and admission works on the migrated schema. On SQLite, `Auth` creates the table.
7. Two `ThreadingHTTPServer` instances with `trust_client_ip=True` share one database. Alternating signups give 5 × `201`, then `429` from either. Run on SQLite and PostgreSQL.
8. Ten barrier-released threads across two instances give exactly 5 successes. SQLite and PostgreSQL.
9. A taken email leaves the quota at 5. `_session` patched to raise after the user insert leaves no `users` row and no slot, and the next 5 signups succeed. Invalid input writes no slot. SQLite and PostgreSQL.
10. A second client gets `201` after the first is limited.
11. Controlled clock: limited at t, `201` at t+3601, expired rows pruned.
12. `test_trust_switch.py`: a missing or garbage `X-Real-IP`, with or without `X-Forwarded-For`, gives the shared key. The sixth signup returns `429`.
13. `test_trust_switch.py`: without the flag, or with the flag and `EB_TRUST_PROXY_CLIENT_IP=0`, 6 or more signups return `201` and `signup_slots` is empty. An invalid value stops startup.
14. `signup_limit.tftest.hcl`: by default the `app` command and environment equal the literal maps already asserted in `fit_check.tftest.hcl`. With `false`, the environment equals that map plus `EB_TRUST_PROXY_CLIENT_IP = "0"` and the command is unchanged. No value of the variable adds the flag to any command.
15. Same as 1.
16. `test_proxy_client_ip.py`: production proxy image plus a stub upstream from the same image, joined with `--network container:`, echoing `X-Real-IP` and `X-Forwarded-For`. A request from the Docker bridge (inside `172.16.0.0/12`) with `X-Forwarded-For: 6.6.6.6, 203.0.113.7` and `X-Real-IP: 1.2.3.4` arrives with `X-Real-IP: 203.0.113.7`, and `X-Forwarded-For` ends with `203.0.113.7`.
17. `signup_limit.tftest.hcl` asserts `aws_lb.pilot.xff_header_processing_mode == "append"`. A missing value is random under the mock provider.
18. `test_proxy_conf.py`: the exact `limit_req_zone` lines (`app` 10r/s, `auth` 10r/m), `limit_req zone=auth burst=10 nodelay`, `limit_req zone=app burst=60 nodelay`, and the HSTS and X-Frame-Options lines.
19. The reviewer checks ADR 0013 and the status line of ADR 0007.
20. The reviewer checks the runbook section against the tool's interface.
21. `test_trust_switch.py` simulates an old proxy: trusted server, `X-Forwarded-For: <real>` from the "load balancer" and a forged `X-Real-IP` rotated over 10 values. At most 5 × `201`, then `429`. A consistent `X-Real-IP` equal to the last entry is counted per client.
22. `signup_limit.tftest.hcl`: the `app` image and the `proxy` image references resolve to the same `var.app_release` tags, and the variable can't add the flag (see 14). `test_app_image.py` shows the flag is in the image.
23. The CI `integration` job and the proxy step run with `EB_REQUIRE_INTEGRATION=1`, and the skip guard fails on any skip. Verified on the PR's CI run.
24. `test_purge_accounts.py`, SQLite and PostgreSQL:
    - precheck exits 3 when a run email already exists;
    - an account created before `--since` with a matching email is preserved and causes exit 3 with nothing deleted;
    - an account not listed, for example one that returned `409`, is untouched;
    - an account with a profile is refused;
    - a wrong domain, malformed run id or foreign email exits 2;
    - a dry run changes nothing;
    - `--apply` removes exactly the listed accounts' rows.

## Runbook outline (docs/infra/pilot.md, "Per-client signup limit (#302)")

1. **Preflight.**
   - Pin merged `main`.
   - Apply the pending administrator apply of `aws_lb_listener.https[0]` first.
   - The migration gate shows only `0006` pending.
   - The `infra/pilot` plan shows a new task definition revision only because of the new image tags, with an unchanged command and environment and a no-op load balancer.
2. **Release.** After separate owner approval, dispatch Deploy production. The migration runs before the service update through the existing gate.
3. **Verify.**
   - `describe-task-definition` shows no `EB_TRUST_PROXY_CLIENT_IP` in the environment.
   - Generate `RUN=$(openssl rand -hex 6)` and record `SINCE=$(( $(date +%s) - 300 ))`.
   - Run `purge_accounts --precheck` as a one-off task of the migration task definition. It must report 0.
   - From one machine outside the team office, run six `POST /api/auth/signup` with `rt2-$RUN-<n>@<test domain or owner mailbox domain>` and rotating `X-Forwarded-For`. Record which emails returned `201`. Expect 5 × `201`, then `429`.
   - Attach only the status lines to #302.
4. **Cleanup.** Run `purge_accounts --run $RUN --since $SINCE --email <only the 201 emails>`: a dry run first, then `--apply`. If it exits 3, stop and investigate. Never widen the list.
5. **Rollback.** Set `trust_proxy_client_ip` to `false` in the production inputs and redeploy. An image rollback to a release before #302 also disables the mode. No schema rollback is needed.

## Order

1. Wave 1, in parallel: `signup-db-limiter`, `backend-trust-switch`, `proxy-client-ip`. Then `terraform-off-switch` and `purge-tool` as Devs free up. All five are independent.
2. Wave 2: `ci-jobs` (needs the test modules from wave 1) and `docs-runbook` (needs the tool and variable names).
3. The orchestrator saves ADR 0013 and the status line of ADR 0007 in the Issue branch.
4. Offline QA of every criterion except 4. The owner merges with `Refs #302`. Then the separately approved release, live check and cleanup, and then `Closes #302`.

## Risks

- New CI job and matrix entry. Existing job names are unchanged, so required checks are unaffected. The new Trivy (proxy) scan may surface image vulnerabilities. The deploy workflow already scans the same image, so this is expected to pass.
- The container job needs JavaScript actions to run inside a Debian slim image. That is supported, and checkout is the only action.
- The Docker proxy test relies on Linux bridge addressing (`172.17.0.0/16`, inside `172.16.0.0/12`). It runs only in CI or on Linux.
- The global write lock now also covers user insertion for limited signups. Hashing stays outside, so the lock is held for milliseconds.
