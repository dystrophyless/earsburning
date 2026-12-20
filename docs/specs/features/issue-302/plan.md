UI: none

Baseline: `main` at 5db48da. The next free migration number is `0007`.

## Approach

1. **Shared counters, one transaction.** Slots live in `signup_slots`. A signup with client keys runs in one write-locked transaction (`BEGIN IMMEDIATE` on SQLite; the transaction-scoped advisory lock `WRITE_LOCK` that `db.PgConnection` takes for `BEGIN IMMEDIATE` on PostgreSQL). The transaction prunes expired slots, refuses if any key is at 5, inserts the user, attribution and one slot per key, and creates the session. All or nothing. The password is hashed before the transaction.
2. **The flag travels with the image.** The production `ENTRYPOINT` carries `--trust-proxy-client-ip`. The same release's proxy sets `X-Real-IP`. The Terraform variable `trust_proxy_client_ip` (default `true`) is only an off switch: `true` adds nothing, `false` adds `EB_TRUST_PROXY_CLIENT_IP=0`.
3. **Combined keys.** `real = client_key(X-Real-IP)`. If `X-Forwarded-For` is present, `last = client_key(its last entry)`, using `"unknown"` if that entry is invalid. Keys are `{real}`, plus `{last}` when `X-Forwarded-For` is present and `last != real`. Every key must be below the limit.
4. **Account-write coordination.** Every transaction that creates rows owned by a user account calls `hold_account(db, account)` or `hold_email(db, email)` before its first such write. Lock-order rule: if the transaction takes `BEGIN IMMEDIATE`, the hold comes right after it.
   - On SQLite, the hold opens `BEGIN IMMEDIATE` itself when no transaction is open. Otherwise the caller must already hold the write lock, either through `BEGIN IMMEDIATE` or through a prior write.
   - On PostgreSQL, it runs `SELECT ... FROM users ... FOR KEY SHARE`. A missing row raises `AccountGone`.
   - Cleanup takes the advisory lock, then `FOR UPDATE` on the listed users, and checks and deletes in that transaction. A writer that held the row first makes cleanup wait and then refuse, or its session and code rows are deleted together with the account. A later writer waits and finds the row gone.
   - All lock-taking parties take the advisory lock before any user-row lock, so there is no cycle.

## Files and why

### Account guard (`account-guard-core`)
- `discover/account_guard.py` (new):
  - `USER_ACCOUNT = re.compile(r"^u[0-9a-f]{16}$")`.
  - `class AccountGone(LookupError)`.
  - `hold_account(db, account) -> None`. Non-user accounts (for example `owner`) return at once. Otherwise the SQLite or PostgreSQL behaviour from Approach 4, using `SELECT 1 FROM users WHERE account=?`.
  - `hold_email(db, email) -> str`. Same, keyed by `email`. Returns the account.
  - `_after_hold` is a module-level no-op callable, invoked after every successful hold. Tests replace it to pause a writer.
  - `fact_key_account(product) -> str | None` for `profile:<account>:<n>`.
  - Classification:
    - `AUTH_BY_EMAIL = ("sessions", "email_codes", "login_failures")`
    - `AUTH_BY_ACCOUNT = ("signup_attribution", "referral_codes")`
    - `DATA_BY_ACCOUNT = ("feeds", "setups", "decisions", "profiles", "post_scores", "fit_matches", "brand_competitors", "collected_posts", "collected_channels", "collected_status", "collected_gone", "billing_access", "free_checks", "free_check_drafts", "trial_reminders")`
    - `product_facts` is checked by key prefix. `users` is the root.
  - `unclassified_tables(db) -> list[str]`: tables with an `account` or `email` column outside these lists. SQLite reads `sqlite_master` and `PRAGMA table_info`. PostgreSQL reads `information_schema.columns` for `current_schema()`.
- `discover/guardtest.py` (new, test support only):
  - `paused_writer(fn)` runs `fn` in a thread, pauses it in `_after_hold`, and returns resume and join handles.
  - `deleting(path, account)` opens a cleanup-style transaction (advisory lock or `BEGIN IMMEDIATE`, then `FOR UPDATE`, then delete the user) and holds it until released.

### Signup storage, admission and auth writers (`signup-db-limiter`)
- `discover/migrations/0007_signup_slots.sql` (new):
  `CREATE TABLE IF NOT EXISTS signup_slots (id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);`
  `CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);`
- `discover/auth.py`:
  - `Auth._create` adds the table and index (`id INTEGER PRIMARY KEY AUTOINCREMENT`).
  - Module-level `_write(path)`. `Auth._write` stays as a wrapper.
  - `DatabaseSignupLimiter(limit=5, window=3600).admit(db, keys, now)`: prune once, refuse if any key is at the limit, insert one row per key.
  - `signup(email, password, attribution=None, client=None | str | tuple[str, ...])`:
    - `None`: today's path.
    - Default: one `_write` transaction with `admit`, the `users` insert (`IntegrityError` becomes `KeyError`), attribution and `_session`.
    - Injected legacy limiter: reserve each key; on refusal or failure, release the reserved ones.
    - The password is hashed outside the lock. Factor out `_insert_user`.
  - `login`: the final `_write` transaction calls `hold_email(db, email)` right after `BEGIN IMMEDIATE`. On `AccountGone` it returns `None`, which is a `401`.
  - `referral_code(account)`: runs in `_write`, `hold_account` first. `AccountGone` propagates.
  - Other auth writes (`change_password` updates and deletes, `_reserve_failure`) are unchanged.

### Request-path writers (`guard-request-writers`)
- `discover/feed.py`:
  - `configure`: `hold_account` first.
  - `setup`: for `reset=False`, keep `db.execute("BEGIN IMMEDIATE")` as the first statement, then `hold_account`. For `reset=True`, `hold_account` first, which opens `BEGIN IMMEDIATE` on SQLite. That covers `_save_without_reset` and the `setups` upsert.
  - `decide`: `hold_account` first in its transaction.
- `discover/facts.py`: `FactStore.save` calls `hold_account` right after its `BEGIN IMMEDIATE`, only when `fact_key_account(product)` returns an account.
- `discover/profile.py`: `ProfileStore.confirm`'s profile upsert, `hold_account` first. The facts go through the guarded `FactStore.save`.
- `discover/signals.py`: `Competitors.save` (:222), `hold_account` first.
- `discover/verify.py`: `_issue`, `hold_email` first. On `AccountGone`, no row is written and no mail is sent. The exception propagates.

### Background writers (`guard-worker-writers`)
- `discover/scoring.py`: the `post_scores` upsert. On `AccountGone`, log and skip the account's remaining posts.
- `discover/fit_cache.py`: `_save`. `AccountGone` is caught like `database.Error` and logged.
- `discover/reddit_collect.py`: the `collected_status`, `collected_channels`, `collected_gone` and `collected_posts` inserts. On `AccountGone`, the scheduler skips that product and logs.

### Billing and free-check writers (`guard-billing-writers`)
- `discover/access.py`: `_ensure` calls `hold_account` before its insert. All callers use `_connection(write=True)`, so the hold comes after `BEGIN IMMEDIATE`. A caller found outside a write transaction is moved into one. `AccountGone` in `state` and `sync` means no access, logged. In request paths it propagates.
- `discover/free_check.py`:
  - `start`: `hold_account` right after its `BEGIN IMMEDIATE` (:186), before the reads.
  - `save_draft`: `hold_account` first.
  - Updates are unchanged.
- `discover/trial_reminder.py`: `_due` joins `users` (`JOIN users u ON u.account = billing_access.account`) in the `INSERT ... SELECT`. The safety comes transitively: a reminder needs a `billing_access` row, `billing_access` creation is guarded, and cleanup refuses an account that has one. The join stops reminders for rows whose user is gone.

### Backend trust switch (`backend-trust-switch`)
- `discover/__main__.py`:
  - `trusted_clients(headers)` as in Approach 3. A single key is passed as `str`.
  - `trust_from(args, environ)`: unset, `"0"`, or `SystemExit`.
  - `main` uses it. Update the help text.
  - Map `AccountGone` from any request handler (setup, profile, competitors, decisions, free check, drafts, referral, verify/resend, billing) to `401 {"error": "Sign in again"}`.
  - `client_key` is unchanged.

### Proxy and app image (`proxy-client-ip`)
- `infra/app/nginx.conf`: `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. Nothing else.
- `infra/app/Dockerfile`: `"--trust-proxy-client-ip"` appended to the `ENTRYPOINT`.
- Tests: `infra/app/test_proxy_conf.py`, `infra/app/test_app_image.py`, `infra/app/test_proxy_client_ip.py`.

### Terraform (`terraform-off-switch`)
- `infra/pilot/app.tf`: `variable "trust_proxy_client_ip"` (default `true`). The `app` environment gets `EB_TRUST_PROXY_CLIENT_IP=0` appended last, only when `false`.
- `infra/pilot/ingress.tf`: `xff_header_processing_mode = "append"`.
- `infra/pilot/tests/signup_limit.tftest.hcl`.

### Cleanup tool (`purge-tool`)
- `discover/purge_accounts.py`. `--domain D --run RUN --since EPOCH (--precheck | --email E... [--apply])`.
  - Validation, exit 2 on failure: `RUN` matches `^[0-9a-f]{12}$`. Every `E` equals `rt2-{RUN}-{1..6}@{D}`. `EPOCH` is at most 300 s in the future and at most 24 h old.
  - The database target is read like `discover/migrate.py`.
  - `--precheck`: exit 3 if a run email exists.
  - One `_write` transaction:
    1. Refuse on `unclassified_tables`.
    2. Lock users in sorted email order (`FOR UPDATE` on PostgreSQL).
    3. Eligibility: the user exists, `created >= EPOCH`, zero rows in every existing `DATA_BY_ACCOUNT` table, zero `profile:<account>:` facts, and the referral code unused by others.
    4. Any ineligible email: roll back and exit 3.
    5. A dry run prints counts.
    6. `--apply` deletes `AUTH_BY_EMAIL` rows by email, `AUTH_BY_ACCOUNT` rows by account, then `users`, and exits 0.

### CI (`ci-jobs`)
- `.github/workflows/agent-checks.yml`, new job `integration`:
  - `container: python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`;
  - a pinned `postgres:17-alpine` service with `pg_isready`;
  - `EB_TEST_DATABASE_URL=postgresql://postgres:test@postgres:5432/postgres` and `EB_REQUIRE_INTEGRATION=1`;
  - `pip install --require-hashes -r discover/requirements-postgres.txt`;
  - `unittest -v` over `discover.test_account_guard`, `discover.test_signup_slots`, `discover.test_auth_guard`, `discover.test_guard_request_writers`, `discover.test_guard_worker_writers`, `discover.test_guard_billing_writers`, `discover.test_purge_accounts`, `discover.test_postgres`, `infra/app/test_proxy_conf.py` and `infra/app/test_app_image.py`, with `pipefail`, tee and a grep guard on `skipped`.
- `.github/workflows/security.yml`: add the Trivy matrix entry `proxy` (`infra/app/Proxyfile`, context `infra/app`) and the proxy test step with `EB_REQUIRE_INTEGRATION=1` and the same guard.

### Documentation (`docs-runbook`, plus the orchestrator for ADRs)
- `docs/specs/DATA_MODEL.md`: a `0007 | signup_slots` row and an account-write coordination paragraph.
- `docs/infra/pilot.md`: the section "Per-client signup limit (#302)".
- `docs/HANDOFF.md`: the RT-1 and RT-2 row.
- The orchestrator saves ADR 0015 and the status line of ADR 0007 ("Superseded by 0015").

## Shared interfaces

| Interface | Location | Contract |
| --- | --- | --- |
| `hold_account(db, account)`, `hold_email(db, email) -> str`, `AccountGone` | `discover/account_guard.py` | Before the first account-row write, right after any `BEGIN IMMEDIATE`. Non-user accounts pass. |
| `_after_hold` | `discover/account_guard.py` | No-op, replaced only by tests. |
| `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT`, `DATA_BY_ACCOUNT`, `fact_key_account`, `unclassified_tables` | `discover/account_guard.py` | The single classification. |
| `paused_writer`, `deleting` | `discover/guardtest.py` | Test support for both orders. |
| `DatabaseSignupLimiter.admit(db, keys, now)` | `discover/auth.py` | Inside `_write`. Every key below the limit. One slot per key. |
| `Auth.signup(..., client=None \| str \| tuple)` | `discover/auth.py` | Atomic by default. |
| `signup_slots(id, client, at)` | migration `0007` and `Auth._create` | Index on `(client, at)`. |
| `trusted_clients(headers)`, `trust_from(args, environ)` | `discover/__main__.py` | As above. |
| `--trust-proxy-client-ip` in the production `ENTRYPOINT` | `infra/app/Dockerfile` | Present. |
| `var.trust_proxy_client_ip` | `infra/pilot/app.tf` | Off switch only. |
| `xff_header_processing_mode = "append"` | `infra/pilot/ingress.tf` | Pinned. |
| `python -m discover.purge_accounts` | `discover/purge_accounts.py` | Exit 0, 2 or 3. |
| `EB_REQUIRE_INTEGRATION=1` | new test modules | Skips become failures. |

## Rollback safety

- The automatic rollback re-applies older images with current inputs. A release before #302 has no flag and ignores the variable, so it runs today's behaviour and never trusts client headers.
- Between releases that both include #302, the combined keys fail closed if a proxy drops the override.
- Terraform can only switch off.
- Migration `0007` and the guards need no rollback. Cleanup runs only after this release has stabilised.

## Edge cases

- Window: a slot counts while `at > now − window`. Pruning deletes `at <= now − window`.
- A two-key request writes two slots.
- SQLite: Python's sqlite3 doesn't begin a transaction before a `SELECT`, so the hold opens `BEGIN IMMEDIATE` when no transaction is open. Transactions that already run `BEGIN IMMEDIATE` (`Store.setup` with `reset=False`, `FactStore.save`, `Access._connection(write=True)`, `FreeChecks.start`, `Auth._write`) call the hold after it, so there is no nested transaction.
- PostgreSQL: `FOR KEY SHARE` doesn't conflict with other writers or with updates of non-key user columns, such as password changes. Only cleanup's `FOR UPDATE` or delete waits.
- Login and verification for a deleted account fail like a wrong password or a missing code. No session, code or mail is produced.
- Facts without a profile (a crash inside `confirm`, which predates #302) make cleanup refuse.
- The rolling deploy: old tasks don't hold rows. The runbook requires a stable service before cleanup.
- Other stands running the production image behind a proxy without the override count signups under combined keys. The load-test stand seeds users without a client key (`loadtest/fixtures.py:46`).

## Verification per criterion

1. `test_proxy_conf.py`: the real-ip lines and server-level `X-Real-IP`, with no `proxy_set_header` in any location and no `X-Forwarded-For` override.
2. `test_app_image.py` plus 1.
3. `test_trust_switch.py` (consistent last entry) plus `test_proxy_client_ip.py`.
4. Live check after release per the runbook, `Refs #302` until then.
5. The existing suites pass unmodified, including `test_redteam_regression`, `test_signup_reservation`, the billing, free-check and trial tests, `fit_check` and `model_drafts`.
6. `test_signup_slots.py`: migration `0007` applies after `0006_paid_access`, and `migrate` stays strictly ordered. SQLite creates the table.
7. Two HTTP instances on one database: 5 × `201`, then `429`. Both databases.
8. Ten barrier-released signups across two instances give exactly 5 successes. Both databases.
9. A taken email keeps the quota. `_session` raising after the insert leaves no user and no slot. Invalid input writes no slot. Both databases.
10. A second client is independent.
11. Controlled clock: allowed after 3601 s, and expired rows are pruned.
12. `test_trust_switch.py`: a missing or invalid `X-Real-IP` without `X-Forwarded-For` shares `"unknown"`.
13. `test_trust_switch.py`: without the flag or with `=0`, no limit and no slots. `=1` stops startup.
14. `signup_limit.tftest.hcl`: default literals, `false` adds only the off value, the flag is never added.
15. Same as 1.
16. `test_proxy_client_ip.py`.
17. `signup_limit.tftest.hcl`: the pinned mode.
18. `test_proxy_conf.py`: the unchanged limits and headers.
19. The reviewer checks ADR 0015 and the status line of ADR 0007.
20. The reviewer checks the runbook against the tool.
21. `test_trust_switch.py`: matched and forged mixes in both interleavings give 5, then `429`. A missing `X-Real-IP` counts against `A`. A fixed `X-Real-IP` with a rotating last entry stops at 5.
22. `signup_limit.tftest.hcl` (paired images, no enabling) plus `test_app_image.py`.
23. The CI `integration` job and the proxy step, both with the skip guard.
24. `test_purge_accounts.py`, both databases: precheck, preserving a pre-existing account, an unlisted `409` account, one refusal test per `DATA_BY_ACCOUNT` table (including `billing_access`, `free_checks`, `free_check_drafts` and `trial_reminders`), orphaned profile facts, a shared referral code, an unclassified table, bad input, dry run and `--apply`.
25. Both orders through `guardtest` on both databases:
    - (a) the writer is paused in `_after_hold`, so cleanup blocks and then refuses, or deletes that writer's session or code rows with the account;
    - (b) cleanup holds the lock, so the writer blocks and then gets `AccountGone` and writes nothing.
    - Coverage: `test_auth_guard.py` (login session, referral code), `test_guard_request_writers.py` (`setup` with both `reset` values, `configure`, `decide`, profile facts, `confirm`, `Competitors.save`, `verify._issue`), `test_guard_worker_writers.py` (scoring, fit cache, collector), `test_guard_billing_writers.py` (`access._ensure`, `FreeChecks.start`, `save_draft`, `trial_reminder._due`), plus a `purge_accounts`-level test with `Store.setup` and with `login`.
26. The same modules: with the user deleted, each writer refuses or skips and writes nothing; with an existing user it behaves as before; `owner` is unaffected. `test_trust_switch.py`: a handler `AccountGone` returns `401`.

## Runbook outline (docs/infra/pilot.md, "Per-client signup limit (#302)")

1. **Preflight.** Pin merged `main`. Apply the pending administrator apply of `aws_lb_listener.https[0]` first. Only `0007` is pending at the migration gate. The plan changes only image tags, with the command and environment unchanged and a no-op load balancer.
2. **Release** after separate owner approval. Wait until the service is stable with no old tasks.
3. **Verify.**
   - No `EB_TRUST_PROXY_CLIENT_IP` in the task definition.
   - `RUN=$(openssl rand -hex 6)` and `SINCE=$(( $(date +%s) - 300 ))`.
   - `--precheck` through a one-off migration-definition task must report 0.
   - Send six signups to `rt2-$RUN-<n>@<test domain or owner mailbox domain>` with rotating `X-Forwarded-For`. Record the `201` emails. Expect 5 × `201`, then `429`.
   - Attach only the status lines to #302.
4. **Cleanup.** A dry run, then `--apply` with only the `201` emails. On exit 3, stop and investigate.
5. **Rollback.** Set `trust_proxy_client_ip = false` and redeploy, or roll back the image. No schema rollback.

## Order

1. Wave 1: `account-guard-core`, `proxy-client-ip`, `terraform-off-switch`.
2. Wave 2: `signup-db-limiter`, `guard-request-writers`, `guard-worker-writers`, `guard-billing-writers` (all after `account-guard-core`).
3. Wave 3: `backend-trust-switch` and `purge-tool`.
4. Wave 4: `ci-jobs` and `docs-runbook`.
5. The orchestrator saves ADR 0015 and the status line of ADR 0007. Offline QA, the owner merges with `Refs #302`, then the approved release, live check and cleanup, then `Closes #302`.

## Risks

- The guard touches 12 modules. Mitigation: one helper, one call per row-creating transaction, the lock-order rule, both-order tests per writer group, and the full existing suite unchanged.
- SQLite writers take the write lock at the start of their transaction. They hold it for the same writes, slightly earlier.
- A future account-owned table must be classified. Cleanup refuses until it is, and the `unclassified_tables` test on the full schema fails in CI.
- New CI job and matrix entry: existing job names are unchanged.
- The Docker proxy test relies on Linux bridge addressing.
