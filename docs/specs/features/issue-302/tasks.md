### account-guard-core
- Goal: Provide the user-row hold, the test hook, both-order test support and the single classification of account-owned tables (plan "Account guard").
  - `discover/account_guard.py`:
    - `USER_ACCOUNT`, `AccountGone(LookupError)`;
    - `hold_account(db, account)` and `hold_email(db, email) -> str`: non-user accounts pass; on SQLite, `BEGIN IMMEDIATE` if `not db.in_transaction`; on PostgreSQL, `FOR KEY SHARE`; `AccountGone` if missing; `_after_hold()` called after success;
    - `fact_key_account`;
    - `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT` and `DATA_BY_ACCOUNT` exactly as in the plan;
    - `unclassified_tables(db)`.
  - `discover/guardtest.py`:
    - `paused_writer(fn)` pauses `fn` in `_after_hold` in a thread;
    - `deleting(path, account)` holds a cleanup-style transaction (`_write`-equivalent lock, then `FOR UPDATE`, then delete the user) until released.
- Files: discover/account_guard.py, discover/guardtest.py, discover/test_account_guard.py
- Depends: none
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. `hold_account` and `hold_email` raise for a missing user and pass for an existing user and for `owner`.
  2. Inside an existing `BEGIN IMMEDIATE`, no nested transaction is opened.
  3. On PostgreSQL, a held row makes `deleting` wait until commit.
  4. `fact_key_account` cases.
  5. On the full schema at 5db48da plus migration 0007 and all stores, `unclassified_tables` returns nothing.
  6. An extra table with an `account` column is reported.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### signup-db-limiter
- Goal: Atomic database admission for one or more client keys, plus guarded auth writes (plan "Signup storage, admission and auth writers").
  - Add migration `discover/migrations/0007_signup_slots.sql` and the same table in `Auth._create`.
  - Module-level `_write(path)`.
  - `DatabaseSignupLimiter.admit(db, keys, now)`.
  - `signup(..., client=None | str | tuple)`: default atomic transaction; legacy injected limiter reserves and releases each key; hash outside the lock; factor out `_insert_user`.
  - `login`: `hold_email` right after `BEGIN IMMEDIATE` in the final `_write`, returning `None` on `AccountGone`.
  - `referral_code`: inside `_write`, `hold_account` first.
  - Do not touch `discover/__main__.py`.
- Files: discover/migrations/0007_signup_slots.sql, discover/auth.py, discover/test_signup_slots.py, discover/test_auth_guard.py
- Depends: account-guard-core
- Criteria: 5, 6, 7, 8, 9, 10, 11, 25, 26
- Tests: (SQLite and PostgreSQL. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. `migrate` applies `0007` after `0006`, and admission works.
  2. Two HTTP instances: 5 × `201`, then `429`.
  3. Ten concurrent signups give exactly 5 successes.
  4. A taken email keeps the quota.
  5. `_session` raising leaves no user and no slot.
  6. Invalid input writes no slot.
  7. A second client is independent.
  8. Controlled clock: allowed after 3601 s, pruned.
  9. Two-key admission is refused if either key is at the limit.
  10. The legacy two-key path releases the first key.
  11. `test_auth_guard.py`, both orders through `guardtest`: login paused after the hold makes `deleting` wait, and the session is deleted with the account; `deleting` first makes login return `None` with no session. The same two orders for `referral_code`, which raises `AccountGone` with no row.
- Done when: the full `discover` suite passes with no existing test modified, the new tests pass on both databases, and ruff is clean.

### guard-request-writers
- Goal: Make request-path account writes hold the user row, following the lock-order rule (plan "Request-path writers").
  - `Store.configure`: `hold_account` first.
  - `Store.setup`: for `reset=False`, the existing `BEGIN IMMEDIATE` stays first and `hold_account` comes right after; for `reset=True`, `hold_account` first.
  - `Store.decide`: `hold_account` first.
  - `FactStore.save`: `hold_account` after its `BEGIN IMMEDIATE`, only for profile keys.
  - `ProfileStore.confirm` profile upsert: `hold_account` first.
  - `Competitors.save` (`discover/signals.py:222`): `hold_account` first.
  - `verify._issue`: `hold_email` first, with no row and no mail on `AccountGone`.
  - `AccountGone` propagates.
- Files: discover/feed.py, discover/facts.py, discover/profile.py, discover/signals.py, discover/verify.py, discover/test_guard_request_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. For each writer, including `setup` with both `reset` values: deleted user means `AccountGone` and no rows; an existing user behaves as before; `owner` is unaffected.
  2. Both orders through `guardtest` for `setup` (both `reset` values), `FactStore.save`, `Competitors.save` and `verify._issue`.
  3. With `reset=False` on SQLite, no "transaction within a transaction" error.
- Done when: the full `discover` suite passes unchanged, the new tests pass on both databases, and ruff is clean.

### guard-worker-writers
- Goal: Make background account writes hold the user row and skip deleted accounts (plan "Background writers").
  - The `post_scores` upsert (`discover/scoring.py`) logs and skips the account.
  - `fit_cache._save` catches `AccountGone` like `database.Error`.
  - The `reddit_collect` inserts make the scheduler skip the product and log.
  - No addresses or secrets in logs.
- Files: discover/scoring.py, discover/fit_cache.py, discover/reddit_collect.py, discover/test_guard_worker_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. A deleted user means no rows and a logged skip.
  2. Another existing account in the same run is still written.
  3. Both orders through `guardtest` for one write per module.
  4. `owner` is unaffected.
- Done when: the full `discover` suite passes unchanged, the new tests pass on both databases, and ruff is clean.

### guard-billing-writers
- Goal: Make billing, free-check and trial-reminder writes respect the account hold (plan "Billing and free-check writers").
  - `Access._ensure`: `hold_account` before the insert, inside the `write=True` connection after `BEGIN IMMEDIATE`. Move any caller outside a write transaction into one. `AccountGone` in `state` and `sync` means no access, logged; request paths propagate.
  - `FreeChecks.start`: `hold_account` right after its `BEGIN IMMEDIATE`.
  - `FreeChecks.save_draft`: `hold_account` first.
  - `trial_reminder._due`: join `users` in the `INSERT ... SELECT`.
- Files: discover/access.py, discover/free_check.py, discover/trial_reminder.py, discover/test_guard_billing_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. A deleted user means no `billing_access`, `free_checks`, `free_check_drafts` or `trial_reminders` rows.
  2. Existing users behave as before.
  3. Both orders through `guardtest` for `_ensure` (via `sync`), `start` and `save_draft`.
  4. `_due` creates no reminder for a `billing_access` row whose user is gone.
  5. With an existing user, `_due` creates the same reminders as before.
- Done when: the full `discover` suite passes unchanged, including the billing, free-check and trial tests. The new tests pass on both databases, and ruff is clean.

### backend-trust-switch
- Goal: Combined client keys in trusted mode, the off switch, and `401` for deleted accounts (plan "Backend trust switch").
  - `trusted_clients(headers)`: a single key as `str`, two keys as a tuple.
  - `trust_from(args, environ)`.
  - `main` uses it. Update the help text.
  - Map `AccountGone` from request handlers to `401 {"error": "Sign in again"}`.
  - `client_key` is unchanged.
- Files: discover/__main__.py, discover/test_trust_switch.py
- Depends: signup-db-limiter, account-guard-core
- Criteria: 3, 5, 12, 13, 21, 26
- Tests: (SQLite, HTTP)
  1. Rotating forged first entries with a consistent last entry give one key.
  2. With `A` fixed, three matched plus three forged-rotating requests in both interleavings give 5 × `201`, then `429`.
  3. A missing `X-Real-IP` with `X-Forwarded-For: A` counts against `A`.
  4. A fixed `X-Real-IP` with a rotating last entry stops at 5.
  5. Missing or invalid without `X-Forwarded-For` shares `"unknown"`.
  6. Without the flag or with `=0`, no limit and no slots. `=1` stops startup.
  7. A handler `AccountGone` returns `401`.
- Done when: the full `discover` suite passes with no existing test modified. Ruff is clean.

### proxy-client-ip
- Goal: Make the production proxy and app image a matched pair that turns on trusted mode (plan "Proxy and app image").
  - In `infra/app/nginx.conf`, add `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. Nothing else.
  - In `infra/app/Dockerfile`, append `"--trust-proxy-client-ip"` to the `ENTRYPOINT`.
  - Docker test with a stub upstream from the same image, joined with `--network container:`. It fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`.
- Files: infra/app/nginx.conf, infra/app/Dockerfile, infra/app/test_proxy_conf.py, infra/app/test_app_image.py, infra/app/test_proxy_client_ip.py
- Depends: none
- Criteria: 1, 2, 5, 15, 16, 18, 22
- Tests:
  1. Static: the real-ip lines, server-level `X-Real-IP`, nothing in locations, no `X-Forwarded-For` override.
  2. Static: the exact rate limits and headers.
  3. Static: the `ENTRYPOINT` flag.
  4. Docker: a forged `X-Real-IP` plus `X-Forwarded-For: 6.6.6.6, 203.0.113.7` arrives as `203.0.113.7`.
- Done when: the static tests pass. On Linux, `docker build -f infra/app/Proxyfile -t eb-proxy:ci infra/app` and the Docker test pass without skips. `docker build -f infra/app/Dockerfile .` succeeds.

### terraform-off-switch
- Goal: The production off switch without changing the default task definition, and the pinned header mode (plan "Terraform").
  - `variable "trust_proxy_client_ip"` (bool, default `true`). The `app` environment gets `EB_TRUST_PROXY_CLIENT_IP=0` appended last, only when `false`. The command is untouched.
  - `xff_header_processing_mode = "append"` on `aws_lb.pilot`.
- Files: infra/pilot/app.tf, infra/pilot/ingress.tf, infra/pilot/tests/signup_limit.tftest.hcl
- Depends: none
- Criteria: 5, 14, 17, 22
- Tests: (mocks from `fit_check.tftest.hcl`)
  1. Default: the command is `["--sources", "hn,stackexchange,lemmy"]`, with no `EB_TRUST_PROXY_CLIENT_IP`.
  2. `false`: only `EB_TRUST_PROXY_CLIENT_IP = "0"` is added.
  3. No run adds the flag.
  4. `app` and `proxy` both come from `var.app_release`.
  5. The mode is `append`.
- Done when: in `infra/pilot`, `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test` pass, including the unchanged `fit_check` and `model_drafts`.

### purge-tool
- Goal: Delete only the live check's own accounts, coordinated with every account writer (plan "Cleanup tool").
  - CLI, validation (exit 2) and precheck (exit 3) as in the plan.
  - One `_write` transaction: refuse on `unclassified_tables`; lock users in sorted order (`FOR UPDATE`); check eligibility against every existing `DATA_BY_ACCOUNT` table, `profile:<account>:` facts, the referral code and `created >= EPOCH`; all or nothing (exit 3); dry run or `--apply` deleting `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT`, then `users`.
  - Never print secrets or addresses.
- Files: discover/purge_accounts.py, discover/test_purge_accounts.py
- Depends: signup-db-limiter, account-guard-core, guard-request-writers
- Criteria: 5, 24, 25
- Tests: (SQLite and PostgreSQL. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. Precheck exits 3 for an existing run email.
  2. A pre-existing matching account created before `--since` is preserved, with exit 3 and nothing deleted.
  3. An unlisted `409` account is untouched.
  4. One refusal test per `DATA_BY_ACCOUNT` table, including the four billing and free-check tables.
  5. Orphaned profile facts refuse.
  6. A shared referral code refuses.
  7. An unclassified table refuses.
  8. Bad input exits 2, a dry run changes nothing, and `--apply` deletes exactly the listed rows.
  9. Concurrency through `guardtest`: `Store.setup` paused after the hold makes cleanup refuse with the data intact; cleanup first makes setup get `AccountGone` with no rows; `login` paused after the hold leaves its session deleted with the account and no orphan.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### ci-jobs
- Goal: Make CI run every PostgreSQL and proxy integration test and fail on any skip (plan "CI").
  - In `.github/workflows/agent-checks.yml`, add a new job `integration`: the pinned `python:3.13-slim-trixie` container, a digest-pinned `postgres:17-alpine` service with `pg_isready`, `EB_TEST_DATABASE_URL` and `EB_REQUIRE_INTEGRATION=1`, the pinned checkout, `pip install --require-hashes -r discover/requirements-postgres.txt`, then `unittest -v` over every module listed in the plan's CI section, with `pipefail`, tee and the skip guard.
  - In `.github/workflows/security.yml`, add the Trivy matrix entry `proxy` (`infra/app/Proxyfile`, context `infra/app`) and the proxy test step with `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1` and the guard.
  - Keep existing job names and permissions.
- Files: .github/workflows/agent-checks.yml, .github/workflows/security.yml
- Depends: account-guard-core, signup-db-limiter, guard-request-writers, guard-worker-writers, guard-billing-writers, purge-tool, proxy-client-ip
- Criteria: 23
- Tests: none new.
- Done when: the workflow lint passes, existing job names are unchanged, and the PR's CI shows `integration` and `Trivy (proxy)` green with every listed test run and none skipped.

### docs-runbook
- Goal: Document the table, the account-write rule, the release, the live check, the cleanup and the rollback, and update the handoff (plan "Runbook outline").
  - In `docs/specs/DATA_MODEL.md`, add the `0007 | signup_slots` row. Add a paragraph: account-row writes hold the user row after any database write lock, new account-owned tables must be classified in `discover/account_guard.py`, cleanup refuses unclassified tables, and login-throttling rows are exempt.
  - In `docs/infra/pilot.md`, add the section "Per-client signup limit (#302)" with the plan's five steps.
  - In `docs/HANDOFF.md`, update the RT-1 and RT-2 row: the production code for #302 is in its PR, and the release, live check and cleanup are pending with the Platform, SRE & Load Lead per the section and ADR 0015.
  - Use role names only and lowercase "earsburning".
- Files: docs/specs/DATA_MODEL.md, docs/infra/pilot.md, docs/HANDOFF.md
- Depends: purge-tool, terraform-off-switch
- Criteria: 20
- Tests: none. Documentation only.
- Done when: the commands, flags, exit codes, migration number and variable name match the merged code, links resolve, and there are no account names or credentials.
