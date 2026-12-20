### signup-db-limiter
- Goal: Store signup slots in the shared database and admit a limited signup atomically with account creation, for one or more client keys (plan "Backend storage and admission").
  - Add migration `0006` (`signup_slots` plus the index) and the same table in `Auth._create`.
  - Add a module-level `_write(path)`. `Auth._write` stays as a wrapper.
  - Add `DatabaseSignupLimiter(limit=5, window=3600).admit(db, keys, now)`: prune once, refuse if any key is at the limit, else insert one row per key.
  - `Auth.signup(..., client=None | str | tuple[str, ...])`. Normalise `client` to a deduplicated tuple. Hash outside any lock.
    - `None`: today's path.
    - Default database admission: one `_write` transaction with `admit`, the `users` insert (`IntegrityError` becomes `KeyError`), attribution and `_session`. No release step.
    - Injected legacy limiter: reserve each key; on any refusal or failure, release the reserved keys.
  - Factor out `_insert_user`. Do not touch `discover/__main__.py`.
- Files: discover/migrations/0006_signup_slots.sql, discover/auth.py, discover/test_signup_slots.py
- Depends: none
- Criteria: 5, 6, 7, 8, 9, 10, 11
- Tests: (SQLite always. PostgreSQL with `EB_TEST_DATABASE_URL` and unique keys. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. `migrate` applies `0006`, and admission works on the migrated schema.
  2. Two HTTP instances on one database: 5 × `201`, then `429` from either.
  3. Ten barrier-released signups across two instances give exactly 5 successes.
  4. A taken email keeps the quota.
  5. `_session` raising after the user insert leaves no user and no slot, and 5 later signups succeed.
  6. Invalid input writes no slot.
  7. A second client is independent.
  8. Controlled clock: allowed after 3601 s, expired rows pruned.
  9. A two-key signup is refused when either key is at the limit and writes two slots when admitted.
  10. The legacy injected limiter with two keys releases the first key when the second is refused.
- Done when: the full `discover` suite passes with no existing test modified. The new file passes on PostgreSQL 17 with the pinned driver on CPython 3.13. `ruff check --isolated discover` is clean.

### account-guard-core
- Goal: Provide the account-row hold and the single classification of account-owned tables (plan "Account guard").
  - New `discover/account_guard.py`:
    - `USER_ACCOUNT` (`^u[0-9a-f]{16}$`);
    - `AccountGone(LookupError)`;
    - `hold_account(db, account)`: non-user accounts return at once; on SQLite, `BEGIN IMMEDIATE` if no transaction is open; on PostgreSQL, `SELECT ... FOR KEY SHARE`; otherwise a plain `SELECT 1 FROM users WHERE account=?`; `AccountGone` if the row is missing;
    - `fact_key_account(product)` for `profile:<account>:<n>`;
    - `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT` and `DATA_BY_ACCOUNT` exactly as in the plan;
    - `unclassified_tables(db)`, using `sqlite_master` with `PRAGMA table_info` on SQLite and `information_schema.columns` for `current_schema()` on PostgreSQL. It returns tables with an `account` or `email` column that aren't classified and aren't `users` or `product_facts`.
- Files: discover/account_guard.py, discover/test_account_guard.py
- Depends: none
- Criteria: 5, 26
- Tests: (SQLite and PostgreSQL)
  1. `hold_account` raises for a missing user, passes for an existing user and for `owner`.
  2. On PostgreSQL, a held row makes a concurrent `DELETE FROM users` wait until commit.
  3. On SQLite, `hold_account` opens the write transaction.
  4. `fact_key_account` parses and rejects correctly.
  5. On the full current schema (all stores created plus migrations applied), `unclassified_tables` returns nothing. An extra table with an `account` column is reported.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### proxy-client-ip
- Goal: Make the production proxy and app image a matched pair that turns on trusted mode (plan "Proxy and app image").
  - In `infra/app/nginx.conf`, add `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. No `X-Forwarded-For` override, nothing else.
  - Append `"--trust-proxy-client-ip"` to the `ENTRYPOINT` in `infra/app/Dockerfile`. `CMD` is unchanged.
  - The Docker test runs a stub upstream from `EB_PROXY_IMAGE` on `127.0.0.1:8767` that echoes the headers. The proxy joins it with `--network container:<stub>`. Requests go from the host to the bridge IP on port 8080. It is skipped without the image or Docker, but fails instead under `EB_REQUIRE_INTEGRATION=1`.
- Files: infra/app/nginx.conf, infra/app/Dockerfile, infra/app/test_proxy_conf.py, infra/app/test_app_image.py, infra/app/test_proxy_client_ip.py
- Depends: none
- Criteria: 1, 2, 5, 15, 16, 18, 22
- Tests:
  1. Static: the real-ip lines, server-level `X-Real-IP`, no `proxy_set_header` in a location, no `X-Forwarded-For` override.
  2. Static: the exact rate-limit lines and security headers.
  3. Static: the `ENTRYPOINT` has the flag.
  4. Docker: a forged `X-Real-IP` plus `X-Forwarded-For: 6.6.6.6, 203.0.113.7` arrives as `X-Real-IP: 203.0.113.7`.
- Done when: the static tests pass. On Linux, `docker build -f infra/app/Proxyfile -t eb-proxy:ci infra/app` followed by the Docker test with `EB_REQUIRE_INTEGRATION=1` passes without skips. `docker build -f infra/app/Dockerfile .` succeeds.

### terraform-off-switch
- Goal: Add the production off switch without changing the default task definition, and pin the load balancer's header mode (plan "Terraform").
  - In `infra/pilot/app.tf`, add `variable "trust_proxy_client_ip"` (bool, default `true`) and append `var.trust_proxy_client_ip ? [] : [{ name = "EB_TRUST_PROXY_CLIENT_IP", value = "0" }]` last in the `app` environment. The command and other containers are untouched.
  - In `infra/pilot/ingress.tf`, add `xff_header_processing_mode = "append"` to `aws_lb.pilot`.
- Files: infra/pilot/app.tf, infra/pilot/ingress.tf, infra/pilot/tests/signup_limit.tftest.hcl
- Depends: none
- Criteria: 5, 14, 17, 22
- Tests: (mocks copied from `fit_check.tftest.hcl`)
  1. Default: the `app` command is `["--sources", "hn,stackexchange,lemmy"]`, with no `EB_TRUST_PROXY_CLIENT_IP`.
  2. `false`: only `EB_TRUST_PROXY_CLIENT_IP = "0"` is added, and the command is unchanged.
  3. No run adds the flag to any command.
  4. The `app` and `proxy` images both come from `var.app_release`.
  5. `xff_header_processing_mode == "append"`.
- Done when: in `infra/pilot`, `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test` pass, including the unchanged `fit_check` and `model_drafts`.

### backend-trust-switch
- Goal: Combined client keys in trusted mode, the off switch, and `401` for deleted accounts (plan "Backend trust switch").
  - In `discover/__main__.py`, add `trusted_clients(headers) -> tuple[str, ...]`: the `real` key, plus the last `X-Forwarded-For` entry's key (or `"unknown"` if invalid) when `X-Forwarded-For` is present and the key differs.
  - The handler passes a single key as `str` and two keys as a tuple.
  - Add `trust_from(args, environ)`: unset, `"0"`, or `SystemExit`.
  - `main` uses it. Update the help text.
  - Map `AccountGone` from account-scoped handlers to `401 {"error": "Sign in again"}`.
  - `client_key` is unchanged.
- Files: discover/__main__.py, discover/test_trust_switch.py
- Depends: signup-db-limiter, account-guard-core
- Criteria: 3, 5, 12, 13, 21, 26
- Tests: (SQLite, HTTP)
  1. Rotating forged first entries with a consistent last entry give one key.
  2. With address `A` fixed, three matched plus three forged-rotating `X-Real-IP` requests give five `201`, then `429`, in both interleavings.
  3. A missing `X-Real-IP` with `X-Forwarded-For: A` counts against `A`.
  4. A fixed `X-Real-IP` with a rotating last entry stops at 5.
  5. A missing or invalid `X-Real-IP` without `X-Forwarded-For` shares `"unknown"`.
  6. Without the flag, or with `=0`, 6 or more signups return `201` and no slots are written. `=1` stops startup.
  7. A request whose store raises `AccountGone` returns `401`.
- Done when: the full `discover` suite passes with no existing test modified, including `test_redteam_regression` and `test_signup_reservation`. Ruff is clean.

### guard-request-writers
- Goal: Make request-path account writes hold the user row (plan "Guarded writers").
  - Call `hold_account(db, account)` first in the write transactions of `Store.configure`, `Store.setup` and `Store.decide` (`discover/feed.py`), `FactStore.save` after its `BEGIN IMMEDIATE` only when `fact_key_account(product)` returns an account (`discover/facts.py`), the profile upsert in `ProfileStore.confirm` (`discover/profile.py`), and `BrandSignals.save` (`discover/signals.py`, the class owning `brand_competitors`).
  - `AccountGone` propagates.
  - Add a test hook point: a module-level no-op `_after_hold` called right after `hold_account` in `Store.setup`, used by the cleanup concurrency test.
- Files: discover/feed.py, discover/facts.py, discover/profile.py, discover/signals.py, discover/test_guard_request_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. With the user deleted, each listed writer raises `AccountGone` and writes no rows.
  2. With an existing user, each writer stores the same rows as before.
  3. The `owner` account writes without a user row.
  4. A non-profile `FactStore.save` key isn't guarded.
- Done when: the full `discover` suite passes unchanged, the new tests pass on both databases, and ruff is clean.

### guard-worker-writers
- Goal: Make background account writes hold the user row and skip deleted accounts (plan "Guarded writers").
  - Call `hold_account` first in the `post_scores` upsert (`discover/scoring.py`; on `AccountGone`, log and skip the account's remaining posts), the `fit_matches` insert (`discover/fit_cache.py`; catch `AccountGone` like `database.Error` and log), and the `collected_status`, `collected_channels`, `collected_gone` and `collected_posts` inserts (`discover/reddit_collect.py`; the scheduler skips that product and logs).
  - Logs contain no client addresses or secrets.
- Files: discover/scoring.py, discover/fit_cache.py, discover/reddit_collect.py, discover/test_guard_worker_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. With the user deleted, each worker write leaves no row and logs a skip.
  2. Another existing account in the same run is still written.
  3. `owner` is unaffected.
- Done when: the full `discover` suite passes unchanged, the new tests pass on both databases, and ruff is clean.

### purge-tool
- Goal: Delete only the live check's own accounts, coordinated with product writers (plan "Cleanup tool").
  - `python -m discover.purge_accounts --domain D --run RUN --since EPOCH (--precheck | --email E... [--apply])`, with the plan's validation (exit 2) and precheck (exit 3).
  - The database target is read like `discover/migrate.py`.
  - In one `_write` transaction:
    1. Refuse on `unclassified_tables`.
    2. Lock the listed users in sorted order (`FOR UPDATE` on PostgreSQL).
    3. Check eligibility: exists, `created >= EPOCH`, zero rows in every existing `DATA_BY_ACCOUNT` table, zero `product_facts` under `profile:<account>:`, and the referral code unused by other accounts.
    4. Any ineligible email: roll back and exit 3.
    5. A dry run prints counts. `--apply` deletes `AUTH_BY_EMAIL`, then `AUTH_BY_ACCOUNT`, then `users`, and commits.
  - Never print secrets or addresses.
- Files: discover/purge_accounts.py, discover/test_purge_accounts.py
- Depends: signup-db-limiter, account-guard-core, guard-request-writers
- Criteria: 5, 24, 25
- Tests: (SQLite and PostgreSQL. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. Precheck exits 3 for an existing run email.
  2. A pre-existing matching account created before `--since` is preserved, with exit 3 and nothing deleted.
  3. An unlisted `409` account is untouched.
  4. Each `DATA_BY_ACCOUNT` table with one row refuses.
  5. An orphaned `profile:<account>:1` fact without a profile refuses.
  6. A referral code used by another account refuses.
  7. An unclassified account table refuses.
  8. Bad input exits 2, a dry run changes nothing, and `--apply` deletes exactly the listed rows.
  9. Concurrency (a): `Store.setup` paused at `_after_hold`, so cleanup blocks and then exits 3, with user, `feeds` and `setups` intact.
  10. Concurrency (b): cleanup paused after locking users, so `Store.setup` blocks and then raises `AccountGone`, with no `feeds` or `setups` left.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### ci-jobs
- Goal: Make CI run every PostgreSQL and proxy integration test and fail on any skip (plan "CI").
  - In `.github/workflows/agent-checks.yml`, add a new job `integration`:
    - `container: python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`;
    - a `postgres:17-alpine` service pinned by a digest you resolve, with `pg_isready`;
    - `EB_TEST_DATABASE_URL=postgresql://postgres:test@postgres:5432/postgres` and `EB_REQUIRE_INTEGRATION=1`;
    - the pinned checkout, then `pip install --require-hashes -r discover/requirements-postgres.txt`;
    - `unittest -v` over `discover.test_signup_slots`, `discover.test_account_guard`, `discover.test_guard_request_writers`, `discover.test_guard_worker_writers`, `discover.test_purge_accounts`, `discover.test_postgres`, `infra/app/test_proxy_conf.py` and `infra/app/test_app_image.py`, with `pipefail`, tee and a grep guard on `skipped`.
  - In `.github/workflows/security.yml`, add the Trivy matrix entry `image: proxy`, `file: infra/app/Proxyfile`, `context: infra/app`. Add a step with `if: matrix.image == 'proxy'` that runs `infra/app/test_proxy_client_ip.py` with `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1` and the same guard.
  - Keep existing job names and permissions. Pin like the existing steps.
- Files: .github/workflows/agent-checks.yml, .github/workflows/security.yml
- Depends: signup-db-limiter, account-guard-core, guard-request-writers, guard-worker-writers, purge-tool, proxy-client-ip
- Criteria: 23
- Tests: none new. The jobs run the dependent tasks' tests.
- Done when: the workflows pass the repository's workflow lint, existing job names are unchanged, and the PR's CI shows `integration` and `Trivy (proxy)` green with every listed test run and none skipped.

### docs-runbook
- Goal: Document the table, the account-write rule, the release, the live check, the cleanup and the rollback, and update the handoff (plan "Runbook outline").
  - In `docs/specs/DATA_MODEL.md`, add the `0006 | signup_slots` row (sequence key, client key as IPv4 or IPv6 /64, time, index on `(client, at)`, pruned after one hour). Add a paragraph: account-row creation holds the user row, new account-owned tables must be classified in `discover/account_guard.py`, and cleanup refuses unclassified tables.
  - In `docs/infra/pilot.md`, add the section "Per-client signup limit (#302)" with the plan's five steps.
  - In `docs/HANDOFF.md`, update the RT-1 and RT-2 row: the production code for #302 is in its PR, and the release, live check and cleanup are pending with the Platform, SRE & Load Lead per the section and ADR 0015.
  - Use role names only and lowercase "earsburning".
- Files: docs/specs/DATA_MODEL.md, docs/infra/pilot.md, docs/HANDOFF.md
- Depends: purge-tool, terraform-off-switch
- Criteria: 20
- Tests: none. Documentation only.
- Done when: the runbook's commands, flags, exit codes and variable name match the merged code, links resolve, and there are no account names or credentials.
