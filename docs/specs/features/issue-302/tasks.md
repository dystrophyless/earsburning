### account-guard-core
- Goal: The user-row hold that respects database layout, test hooks and support, and the single table classification (plan "Account guard").
  - `discover/account_guard.py`:
    - `USER_ACCOUNT`, `AccountGone`;
    - `has_users(db)`, not cached;
    - `hold_account`, `hold_email -> str | None` and `hold_existing -> set`: on SQLite, `BEGIN IMMEDIATE` if no transaction is open; the user check only when `has_users`; `FOR KEY SHARE` on PostgreSQL; `account` order for several accounts; `_after_hold()` after success;
    - `fact_key_account`;
    - the classification lists exactly as in the plan;
    - `unclassified_tables` and `missing_tables`.
  - `discover/guardtest.py`: `paused_writer`, `deleting`, `replacing`.
- Files: discover/account_guard.py, discover/guardtest.py, discover/test_account_guard.py
- Depends: none
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL. Fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`)
  1. The holds raise for a missing user, pass for an existing user and `owner`, and pass without a `users` table.
  2. No nested transaction inside an existing `BEGIN IMMEDIATE`.
  3. On PostgreSQL, a held row makes `deleting` wait.
  4. `hold_existing` returns only living accounts, locking in order.
  5. On the full 5db48da schema plus `0008`, `unclassified_tables` and `missing_tables` are empty.
  6. An extra account table is reported.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### signup-db-limiter
- Goal: Atomic database admission for one or more client keys, a session only for the verified account, and guarded referral issuance (plan "Signup storage, admission and auth writers").
  - Migration `0008_signup_slots.sql` and the same table in `Auth._create`.
  - `_write(path)`, `DatabaseSignupLimiter.admit`.
  - `signup` with `client=None | str | tuple`.
  - `login`: read `(salt, hash, account)`; after verification call `_after_verify()`; in the final `_write`, right after `BEGIN IMMEDIATE`, `held = hold_email(db, email)`; return `None` on `AccountGone` or when `held` differs from the verified account.
  - `referral_code` holds first inside `_write`.
  - Do not touch `discover/__main__.py`.
- Files: discover/migrations/0008_signup_slots.sql, discover/auth.py, discover/test_signup_slots.py, discover/test_auth_guard.py
- Depends: account-guard-core
- Criteria: 5, 6, 7, 8, 9, 10, 11, 25, 26, 27
- Tests: (SQLite and PostgreSQL)
  1. `0008` applies after `0007`.
  2. Two instances: 5 × `201`, then `429`.
  3. Ten concurrent signups give exactly 5 successes.
  4. A taken email keeps the quota.
  5. An injected `_session` failure leaves no user and no slot.
  6. Invalid input writes no slot.
  7. Independent clients.
  8. Window and pruning.
  9. Two-key admission.
  10. The legacy two-key release.
  11. `test_auth_guard.py`, both orders through `guardtest`: login paused after the hold has its session deleted with the account; `deleting` first makes login return `None`. The same for `referral_code`.
  12. The replacement interleaving at `_after_verify`: login returns `None`, no session exists, and the new account signs in with its own password.
- Done when: the full `discover` suite passes with no existing test modified, the new tests pass on both databases, and ruff is clean.

### guard-request-writers
- Goal: Make request-path account writes hold the user row, following the lock-order rule (plan "Request-path writers").
  - `Store.configure`: hold first.
  - `Store.setup`: for `reset=False`, the existing `BEGIN IMMEDIATE` comes first and the hold right after; for `reset=True`, the hold comes first.
  - `Store.decide`: the hold comes right after its `BEGIN IMMEDIATE` (`discover/feed.py:269`), before the feed read.
  - `FactStore.save`: the hold comes after `BEGIN IMMEDIATE`, profile keys only.
  - `ProfileStore.confirm` upsert: hold first.
  - `Competitors.save`: hold first.
  - `verify._issue`: `hold_email` first; with `users` present and no such user, `AccountGone`, no row and no mail; without `users`, unchanged.
- Files: discover/feed.py, discover/facts.py, discover/profile.py, discover/signals.py, discover/verify.py, discover/test_guard_request_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. For each writer, including `setup` with both `reset` values and `decide`: deleted user means `AccountGone` and no rows; an existing user behaves as before; `owner` is unaffected.
  2. Both orders through `guardtest` for `setup` (both values), `decide`, `FactStore.save`, `Competitors.save` and `verify._issue`.
  3. No nested-transaction error for `setup(reset=False)` or `decide` on SQLite.
  4. `verify._issue` in a database without `users` issues as before.
- Done when: the full `discover` suite passes unchanged, including `test_postgres` and `test_email_code`. The new tests pass on both databases, and ruff is clean.

### guard-worker-writers
- Goal: Make background account writes hold the user row and skip deleted accounts (plan "Background writers").
  - The `post_scores` upsert (`discover/scoring.py`) logs and skips the account.
  - `fit_cache._save` catches `AccountGone` like `database.Error`.
  - The `reddit_collect` inserts make the scheduler skip the product.
- Files: discover/scoring.py, discover/fit_cache.py, discover/reddit_collect.py, discover/test_guard_worker_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL)
  1. A deleted user means no rows and a logged skip.
  2. Another account is still written.
  3. Both orders through `guardtest` for one write per module.
  4. `owner` is unaffected.
- Done when: the full `discover` suite passes unchanged, the new tests pass on both databases, and ruff is clean.

### guard-billing-writers
- Goal: Make billing, free-check and reminder writes respect the account hold in single-database deployments, and keep split-file layouts unchanged (plan "Billing and free-check writers", "Deployment layouts").
  - `Access._ensure`: `hold_account` inside the write connection after `BEGIN IMMEDIATE`. Move callers outside a write transaction into one. `AccountGone` in `state` and `sync` means no access, logged.
  - `FreeChecks.start`: hold after its `BEGIN IMMEDIATE`.
  - `FreeChecks.save_draft`: hold first.
  - `trial_reminder._due`: on SQLite, `BEGIN IMMEDIATE`; select candidate accounts; `alive = hold_existing(conn, accounts)`; the existing insert restricted to `alive`, skipped if empty.
- Files: discover/access.py, discover/free_check.py, discover/trial_reminder.py, discover/test_guard_billing_writers.py
- Depends: account-guard-core
- Criteria: 5, 25, 26
- Tests: (SQLite and PostgreSQL. Single database holding `users`, unless stated)
  1. A deleted user means no `billing_access`, `free_checks`, `free_check_drafts` or `trial_reminders` rows.
  2. Existing users behave as before.
  3. Both orders through `guardtest` for `_ensure` (via `sync`), `start`, `save_draft` and `_due`. For `_due`: (a) paused after `hold_existing`, so `deleting` waits and the reminder exists only while the user does; (b) `deleting` first, so no reminder is created for the deleted account and other accounts still get theirs.
  4. A split layout (users in `auth.sqlite`, billing in `store.sqlite`) syncs and creates reminders exactly as before.
- Done when: the full `discover` suite passes unchanged, including `test_trial_reminder`, `test_trial_reminder_recovery`, `test_access_state`, the billing and free-check tests. The new tests pass on both databases, and ruff is clean.

### backend-trust-switch
- Goal: Combined client keys in trusted mode, the off switch, and `401` for deleted accounts (plan "Backend trust switch").
  - `trusted_clients(headers)` (a single key as `str`), `trust_from`, the help text, and `AccountGone` mapped to `401 {"error": "Sign in again"}`.
  - `client_key` is unchanged.
- Files: discover/__main__.py, discover/test_trust_switch.py
- Depends: signup-db-limiter, account-guard-core
- Criteria: 3, 5, 12, 13, 21, 26
- Tests: (SQLite, HTTP)
  1. Rotating forged first entries give one key.
  2. Matched plus forged mixes in both interleavings give 5 × `201`, then `429`.
  3. A missing `X-Real-IP` with `X-Forwarded-For: A` counts against `A`.
  4. A fixed `X-Real-IP` with a rotating last entry stops at 5.
  5. Missing or invalid without `X-Forwarded-For` shares `"unknown"`.
  6. Without the flag or with `=0`, no limit and no slots. `=1` stops startup.
  7. A handler `AccountGone` gives `401`.
- Done when: the full `discover` suite passes with no existing test modified. Ruff is clean.

### proxy-client-ip
- Goal: Make the production proxy and app image a matched pair that turns on trusted mode (plan "Proxy and app image").
  - `infra/app/nginx.conf`: `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. Nothing else.
  - `infra/app/Dockerfile`: the flag in the `ENTRYPOINT`.
  - Docker test with a stub upstream from the same image, joined with `--network container:`. It fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`.
- Files: infra/app/nginx.conf, infra/app/Dockerfile, infra/app/test_proxy_conf.py, infra/app/test_app_image.py, infra/app/test_proxy_client_ip.py
- Depends: none
- Criteria: 1, 2, 5, 15, 16, 18, 22
- Tests:
  1. Static: the real-ip lines, server-level `X-Real-IP`, nothing in locations, no `X-Forwarded-For` override.
  2. Static: the exact rate limits and headers.
  3. Static: the `ENTRYPOINT` flag.
  4. Docker: a forged `X-Real-IP` plus `X-Forwarded-For: 6.6.6.6, 203.0.113.7` arrives as `203.0.113.7`.
- Done when: the static tests pass. On Linux, the proxy image build and the Docker test pass without skips. The app image builds.

### terraform-off-switch
- Goal: The production off switch without changing the default task definition, and the pinned header mode (plan "Terraform").
  - `variable "trust_proxy_client_ip"` (default `true`). `EB_TRUST_PROXY_CLIENT_IP=0` is appended last to the `app` environment only when `false`. The command is untouched.
  - `xff_header_processing_mode = "append"`.
- Files: infra/pilot/app.tf, infra/pilot/ingress.tf, infra/pilot/tests/signup_limit.tftest.hcl
- Depends: none
- Criteria: 5, 14, 17, 22
- Tests:
  1. Default literals.
  2. `false` adds only the off value.
  3. The flag is never added.
  4. `app` and `proxy` both come from `var.app_release`.
  5. The `append` mode.
- Done when: in `infra/pilot`, `fmt`, `init -backend=false -lockfile=readonly`, `validate` and `test` pass, including the unchanged `fit_check` and `model_drafts`.

### purge-tool
- Goal: Delete only the live check's own accounts in a single database, coordinated with every account writer (plan "Cleanup tool").
  - CLI, validation (exit 2) and precheck (exit 3).
  - One `_write` transaction:
    1. Refuse (exit 3) without `users`, with missing classified tables, or with unclassified tables.
    2. Read the accounts, lock them in `account` order with `FOR UPDATE`, and re-read.
    3. Check eligibility against `created >= EPOCH`, every `DATA_BY_ACCOUNT` table, `profile:<account>:` facts and the referral code.
    4. All or nothing.
    5. Dry run, or `--apply` deleting `AUTH_BY_EMAIL`, then `AUTH_BY_ACCOUNT`, then `users`.
  - Never print secrets or addresses.
- Files: discover/purge_accounts.py, discover/test_purge_accounts.py
- Depends: signup-db-limiter, account-guard-core, guard-request-writers
- Criteria: 5, 24, 25
- Tests: (SQLite and PostgreSQL)
  1. Precheck.
  2. A pre-existing account is preserved.
  3. An unlisted `409` account is untouched.
  4. One refusal per `DATA_BY_ACCOUNT` table.
  5. Orphaned facts.
  6. A shared referral code.
  7. An unclassified table.
  8. A database without `users` and a split layout are refused.
  9. Bad input exits 2, dry run, `--apply`.
  10. Concurrency through `guardtest`: `Store.setup` paused after the hold makes cleanup refuse; cleanup first makes setup get `AccountGone`; login paused after the hold has its session deleted with the account.
- Done when: the new tests pass on both databases, the full `discover` suite passes, and ruff is clean.

### ci-jobs
- Goal: Make CI run every PostgreSQL and proxy integration test and fail on any skip (plan "CI").
  - In `.github/workflows/agent-checks.yml`, add a new job `integration`: the pinned `python:3.13-slim-trixie` container, a digest-pinned `postgres:17-alpine` service with `pg_isready`, `EB_TEST_DATABASE_URL` and `EB_REQUIRE_INTEGRATION=1`, `pip install --require-hashes -r discover/requirements-postgres.txt`, then `unittest -v` over `discover.test_account_guard`, `discover.test_signup_slots`, `discover.test_auth_guard`, `discover.test_guard_request_writers`, `discover.test_guard_worker_writers`, `discover.test_guard_billing_writers`, `discover.test_purge_accounts`, `discover.test_postgres`, `infra/app/test_proxy_conf.py` and `infra/app/test_app_image.py`, with `pipefail`, tee and the skip guard.
  - In `.github/workflows/security.yml`, add the Trivy matrix entry `proxy` (`infra/app/Proxyfile`, context `infra/app`) and the proxy test step with `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1` and the guard.
  - Keep existing job names and permissions.
- Files: .github/workflows/agent-checks.yml, .github/workflows/security.yml
- Depends: account-guard-core, signup-db-limiter, guard-request-writers, guard-worker-writers, guard-billing-writers, purge-tool, proxy-client-ip
- Criteria: 23
- Tests: none new.
- Done when: the workflow lint passes, existing job names are unchanged, and the PR's CI shows `integration` and `Trivy (proxy)` green with every listed test run and none skipped.

### docs-runbook
- Goal: Document the table, the coordination and layout rule, the release, the live check, the cleanup and the rollback, and update the handoff (plan "Runbook outline").
  - In `docs/specs/DATA_MODEL.md`, add the `0008 | signup_slots` row. Add a paragraph: account-row writes hold the user row after any database write lock, in the database that holds `users`; deployments serving users keep users and data in one database; new account-owned tables must be classified in `discover/account_guard.py`; cleanup refuses unclassified tables and split layouts; login-throttling rows are exempt.
  - In `docs/infra/pilot.md`, add the section "Per-client signup limit (#302)" with the plan's five steps.
  - In `docs/HANDOFF.md`, update the RT-1 and RT-2 row: the production code for #302 is in its PR, and the release, live check and cleanup are pending with the Platform, SRE & Load Lead per the section and ADR 0018.
  - Use role names only and lowercase "earsburning".
- Files: docs/specs/DATA_MODEL.md, docs/infra/pilot.md, docs/HANDOFF.md
- Depends: purge-tool, terraform-off-switch
- Criteria: 20
- Tests: none. Documentation only.
- Done when: the commands, flags, exit codes, migration number and variable name match the merged code, links resolve, and there are no account names or credentials.
