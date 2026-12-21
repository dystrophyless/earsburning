UI: none

Baseline: `main` at 5db48da. The next free migration number is `0008` (rebased onto main 9d8af84).

## Approach

1. **Shared counters, one transaction.** Slots live in `signup_slots`. A signup with client keys runs in one write-locked transaction (`BEGIN IMMEDIATE` on SQLite; the transaction-scoped advisory lock `WRITE_LOCK` that `db.PgConnection` takes for `BEGIN IMMEDIATE` on PostgreSQL). The transaction prunes expired slots, refuses if any key is at 5, inserts the user, attribution and one slot per key, and creates the session. All or nothing. The password is hashed first.
2. **The flag travels with the image.** The production `ENTRYPOINT` carries `--trust-proxy-client-ip`. The same release's proxy sets `X-Real-IP`. `trust_proxy_client_ip` (default `true`) is only an off switch: `false` adds `EB_TRUST_PROXY_CLIENT_IP=0`.
3. **Combined keys.** `real = client_key(X-Real-IP)`. If `X-Forwarded-For` is present, `last = client_key(its last entry)`, using `"unknown"` if invalid. Keys are `{real}`, plus `{last}` when `X-Forwarded-For` is present and `last != real`. Every key must be below the limit.
4. **Account-write coordination.** Every transaction that creates rows owned by a user account calls `hold_account`, `hold_email` or `hold_existing` before its first such write.
   - Lock-order rule: if the transaction takes `BEGIN IMMEDIATE`, the hold comes right after it.
   - On SQLite, the hold opens `BEGIN IMMEDIATE` itself when no transaction is open.
   - If the database has a `users` table, the hold selects the user row (`FOR KEY SHARE` on PostgreSQL) and raises `AccountGone` when it is missing.
   - If the database has no `users` table, nothing is checked and only the SQLite write lock is taken. There are no user accounts in that database to delete, and cleanup refuses to run on it.
   - Cleanup takes the advisory lock, locks the listed users in `account` order with `FOR UPDATE`, and checks and deletes in that transaction.
   - Every party takes the advisory lock (if any) before user-row locks, and multi-row lockers lock in `account` order. So there are no cycles.
5. **Session ownership.** Login reads `(salt, hash, account)` together. The final write holds the user by email and compares the held account with the verified one. A mismatch or `AccountGone` returns `None`, which is a `401`.

## Deployment layouts

- **Production:** one PostgreSQL database with all tables, `users` included (migration 0001). Every hold checks and locks the user row, and cleanup runs there.
- **Local server:** `discover/__main__.py` opens Auth, Verifier, Access, FreeChecks and every Store on the same `args.db` file. Behaviour is the same as production, with SQLite locking.
- **Split files (tests and library use only):** for example `test_trial_reminder.py` keeps users in `auth.sqlite` and billing in `store.sqlite`. The billing database has no `users` table, so holds there only take the SQLite write lock and writes behave as before. Cleanup can't run against a split layout: it requires `users` and the data tables in its one database target, and refuses otherwise.
- **`test_postgres.py` verification test:** it drops `users`, so `Verifier._issue` sees no `users` table and issues codes as before.

## Files and why

### Account guard (`account-guard-core`)
- `discover/account_guard.py` (new):
  - `USER_ACCOUNT = re.compile(r"^u[0-9a-f]{16}$")`, `class AccountGone(LookupError)`.
  - `has_users(db) -> bool`. SQLite: `sqlite_master` lookup. PostgreSQL: `SELECT to_regclass('users') IS NOT NULL`. Evaluated on every call, not cached.
  - `hold_account(db, account) -> None`. Non-user accounts return at once. On SQLite, `BEGIN IMMEDIATE` if `not db.in_transaction`. If `has_users(db)`, `SELECT 1 FROM users WHERE account=?` (`FOR KEY SHARE` on PostgreSQL), raising `AccountGone` if missing. Then `_after_hold()`.
  - `hold_email(db, email) -> str | None`. The same, by email. Returns the account, or `None` when there's no `users` table.
  - `hold_existing(db, accounts) -> set[str]`. Same locking for several accounts, in `account` order. Returns the existing user accounts, plus non-user accounts unchanged. Without a `users` table it returns the input set.
  - `_after_hold`: a no-op called after every hold. Tests replace it.
  - `fact_key_account(product)`.
  - Classification: `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT`, `DATA_BY_ACCOUNT` (as before: `feeds`, `setups`, `decisions`, `profiles`, `post_scores`, `fit_matches`, `brand_competitors`, `collected_posts`, `collected_channels`, `collected_status`, `collected_gone`, `billing_access`, `free_checks`, `free_check_drafts`, `trial_reminders`), `product_facts` by key prefix, and `users` as root.
  - `unclassified_tables(db)` and `missing_tables(db) -> list[str]`. The second returns the classified tables absent from this database, used by cleanup.
- `discover/guardtest.py` (new, test support):
  - `paused_writer(fn)`.
  - `deleting(path, account)`: a cleanup-style transaction that takes the advisory or IMMEDIATE lock, then `FOR UPDATE`, then deletes the user, held until released.
  - `replacing(path, email)`: deletes the user and signs up a new one with the same email in one transaction.

### Signup storage, admission and auth writers (`signup-db-limiter`)
- `discover/migrations/0008_signup_slots.sql` (new): `signup_slots(id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL)` plus the index on `(client, at)`.
- `discover/auth.py`:
  - The same table in `Auth._create`.
  - Module-level `_write(path)`.
  - `DatabaseSignupLimiter.admit(db, keys, now)`.
  - `signup(..., client=None | str | tuple)`. Default: one transaction for admission, user, attribution and session. Legacy injected limiter: reserve and release per key. The password is hashed outside the lock. Factor out `_insert_user`.
  - `login`: `SELECT salt, hash, account FROM users WHERE email=?`, then password verification, then the module-level no-op test hook `_after_verify()`. In the final `_write`, right after `BEGIN IMMEDIATE`: `held = hold_email(db, email)`. `AccountGone`, or `held` differing from the verified account, returns `None` and creates no session.
  - `referral_code`: inside `_write`, `hold_account` first. `AccountGone` propagates.

### Request-path writers (`guard-request-writers`)
- `discover/feed.py`:
  - `configure`: hold first.
  - `setup`: for `reset=False`, the existing `BEGIN IMMEDIATE` stays first and the hold comes right after; for `reset=True`, the hold comes first.
  - `decide`: the hold comes right after its `BEGIN IMMEDIATE` (:269), before the feed read. A failure takes the existing `ROLLBACK` path.
- `discover/facts.py`: `FactStore.save` holds right after its `BEGIN IMMEDIATE`, only for profile keys.
- `discover/profile.py`: the `confirm` profile upsert holds first.
- `discover/signals.py`: `Competitors.save` holds first.
- `discover/verify.py`: `_issue` calls `hold_email` first. With a `users` table and no such user it raises `AccountGone`, with no row and no mail. Without a `users` table it behaves as today.

### Background writers (`guard-worker-writers`)
- `discover/scoring.py`: the `post_scores` upsert. `AccountGone` is logged and the account is skipped.
- `discover/fit_cache.py`: `_save` catches `AccountGone` like `database.Error`.
- `discover/reddit_collect.py`: the four collected inserts. The scheduler skips the product.

### Billing and free-check writers (`guard-billing-writers`)
- `discover/access.py`: `_ensure` calls `hold_account` inside the `write=True` connection, after `BEGIN IMMEDIATE`. In split layouts the billing database has no `users` table, so the call is a no-op. Callers outside a write transaction are moved into one. `AccountGone` in `state` and `sync` means no access, logged.
- `discover/free_check.py`: `start` holds right after its `BEGIN IMMEDIATE`. `save_draft` holds first.
- `discover/trial_reminder.py`, `_due` rewritten as one transaction:
  1. On SQLite, `BEGIN IMMEDIATE` first.
  2. `SELECT DISTINCT account` from `billing_access` with the existing filter.
  3. `alive = hold_existing(conn, accounts)`.
  4. The existing `INSERT ... SELECT ... ON CONFLICT DO NOTHING`, restricted with `AND account IN (alive)`. Skip it when `alive` is empty.
  - Without a `users` table, `hold_existing` returns all accounts, so the result is the same as today.
  - `send_due` and the mail path are unchanged.

### Backend trust switch (`backend-trust-switch`)
- `discover/__main__.py`:
  - `trusted_clients(headers)`. A single key is passed as `str`.
  - `trust_from(args, environ)`.
  - `main` uses it. Update the help text.
  - Map `AccountGone` from request handlers to `401 {"error": "Sign in again"}`.
  - `client_key` is unchanged.

### Proxy and app image (`proxy-client-ip`), Terraform (`terraform-off-switch`)
- `infra/app/nginx.conf`: `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`.
- `infra/app/Dockerfile`: the flag in the `ENTRYPOINT`.
- `infra/pilot/app.tf`: the off-switch variable.
- `infra/pilot/ingress.tf`: the `append` pin.
- The tests named in the cards.

### Cleanup tool (`purge-tool`)
- `discover/purge_accounts.py`. CLI and validation as before (exit 2). `--precheck` exits 3 if a run email exists.
- One `_write` transaction:
  1. Refuse with exit 3 if `not has_users(db)`, if `missing_tables(db)` is non-empty, or if `unclassified_tables(db)` is non-empty.
  2. Read `(email, account, created)` for the listed emails.
  3. Lock with `SELECT ... FROM users WHERE account IN (...) ORDER BY account FOR UPDATE` on PostgreSQL.
  4. Re-read under the lock.
  5. Check eligibility: the user exists, `created >= EPOCH`, no `DATA_BY_ACCOUNT` rows, no `profile:<account>:` facts, and the referral code unused by others.
  6. All or nothing (exit 3). A dry run prints counts. `--apply` deletes `AUTH_BY_EMAIL`, then `AUTH_BY_ACCOUNT`, then `users`.

### CI (`ci-jobs`), documentation (`docs-runbook`)
- CI: as before, with `discover.test_guard_billing_writers` covering reminders.
- `docs/specs/DATA_MODEL.md`: a `0008` row and the coordination paragraph, including the layout rule.
- `docs/infra/pilot.md`: the section "Per-client signup limit (#302)".
- `docs/HANDOFF.md`: the RT-1 and RT-2 row.
- The orchestrator saves ADR 0018 and the status line of ADR 0007.

## Shared interfaces

| Interface | Location | Contract |
| --- | --- | --- |
| `has_users(db)` | `discover/account_guard.py` | Per call, not cached. |
| `hold_account`, `hold_email -> str \| None`, `hold_existing -> set`, `AccountGone` | `discover/account_guard.py` | Right after any `BEGIN IMMEDIATE`, before the first account-row write. Checked only when `users` exists. |
| `_after_hold` | `discover/account_guard.py` | Test hook. |
| `_after_verify` | `discover/auth.py` | Test hook between password check and session write. |
| Classification, `unclassified_tables`, `missing_tables` | `discover/account_guard.py` | Single source. |
| `paused_writer`, `deleting`, `replacing` | `discover/guardtest.py` | Test support. |
| `DatabaseSignupLimiter.admit(db, keys, now)` | `discover/auth.py` | Inside `_write`. |
| `signup_slots` | migration `0008` and `Auth._create` | Index on `(client, at)`. |
| `trusted_clients`, `trust_from` | `discover/__main__.py` | As above. |
| `ENTRYPOINT` flag, `var.trust_proxy_client_ip`, `append` pin | infra | As above. |
| `python -m discover.purge_accounts` | `discover/purge_accounts.py` | Exit 0, 2 or 3. Single database only. |

## Rollback safety

- Older images have no flag and ignore the variable, so they run today's behaviour.
- The combined keys fail closed behind a proxy without the override.
- Terraform can only switch off.
- Migration `0008` and the guards need no rollback. Cleanup runs only after the release has stabilised.

## Edge cases

- Window: a slot counts while `at > now − window`. Pruning deletes `at <= now − window`.
- Python's sqlite3 doesn't begin a transaction before a `SELECT`, so the hold opens `BEGIN IMMEDIATE`. Transactions with their own `BEGIN IMMEDIATE` (`decide`, `setup` with `reset=False`, `FactStore.save`, `Access._connection(write=True)`, `FreeChecks.start`, `Auth._write`, `_due`) hold after it, so there is no nesting.
- `FOR KEY SHARE` doesn't conflict with other writers or with password updates. Only cleanup waits.
- A replaced account (same email, new id) never receives a session verified against the old password.
- Profile facts without a profile make cleanup refuse.
- The rolling deploy: old tasks don't hold rows. Cleanup waits for a stable service.

## Verification per criterion

1–5 and 14–18, 22: unchanged from the previous plan (proxy and image static and Docker tests, the Terraform test with default literals, off value only, paired images and the `append` pin, and the unmodified existing suites, including `test_postgres`, `test_trial_reminder`, `test_email_code`, billing and free-check).

6. `0008` applies after `0007_checkout_lost_at`. SQLite creates the table.
7–11. `test_signup_slots.py` on both databases: two instances, 10 concurrent signups, rollback after an injected failure, independent clients, window and pruning.
12, 13, 21. `test_trust_switch.py`.
19, 20. The reviewer checks ADR 0018, the status line of ADR 0007 and the runbook.
23. The CI `integration` job and the proxy step with the skip guard.
24. `test_purge_accounts.py`, both databases: precheck, a pre-existing account preserved, an unlisted `409` account, one refusal per `DATA_BY_ACCOUNT` table, orphaned facts, a shared referral code, an unclassified table, a database without `users` or with missing classified tables refused, bad input, dry run and `--apply`.
25. Both orders through `guardtest` on both databases:
    - `test_auth_guard.py`: login session, referral code;
    - `test_guard_request_writers.py`: `setup` with both `reset` values, `configure`, `decide`, profile facts, `confirm`, `Competitors.save`, `verify._issue`;
    - `test_guard_worker_writers.py`: scoring, fit cache, collector;
    - `test_guard_billing_writers.py`: `_ensure` via `sync`, `start`, `save_draft`, `_due`;
    - purge-level tests with `Store.setup` and login.
    - For `_due`: (a) paused after `hold_existing`, so `deleting` waits and the reminder exists only while the user exists; (b) `deleting` holds, so `_due` waits and then creates no reminder for the deleted account.
    - Billing tests use a single database holding `users`.
26. The same modules: a deleted user means refusal or skip with no rows, an existing user behaves as before, and `owner` is unaffected. A split-layout test (billing database without `users`, like `test_trial_reminder.py`) shows unchanged behaviour. `verify._issue` refuses an email without a user when `users` exists, and issues as before without a `users` table. `test_trust_switch.py`: a handler `AccountGone` gives `401`.
27. `test_auth_guard.py`, both databases: login paused at `_after_verify`, then `replacing(path, email)` commits, then login resumes and returns `None`. No session row exists for the email, and the new account can still sign in with its own password.

## Runbook outline (docs/infra/pilot.md, "Per-client signup limit (#302)")

1. **Preflight.** Pin merged `main`. Apply the pending administrator apply of `aws_lb_listener.https[0]` first. Only `0007` is pending at the migration gate. The plan changes only image tags, with the command and environment unchanged and a no-op load balancer.
2. **Release** after separate owner approval. Wait until the service is stable with no old tasks.
3. **Verify.** No `EB_TRUST_PROXY_CLIENT_IP`. Set `RUN` and `SINCE`. `--precheck` through a one-off migration-definition task reports 0. Six signups to `rt2-$RUN-<n>@<domain>` with rotating `X-Forwarded-For`: record the `201` emails and expect 5 × `201`, then `429`. Attach only the status lines.
4. **Cleanup** against the production database: a dry run, then `--apply` with only the `201` emails. On exit 3, stop.
5. **Rollback.** Set `trust_proxy_client_ip = false` and redeploy, or roll back the image.

## Order

1. Wave 1: `account-guard-core`, `proxy-client-ip`, `terraform-off-switch`.
2. Wave 2: `signup-db-limiter`, `guard-request-writers`, `guard-worker-writers`, `guard-billing-writers`.
3. Wave 3: `backend-trust-switch`, `purge-tool`.
4. Wave 4: `ci-jobs`, `docs-runbook`.
5. ADR by the orchestrator, offline QA, merge with `Refs #302`, approved release, live check and cleanup, then `Closes #302`.

## Risks

- 12 modules change. Mitigation: one helper, the lock-order rule, both-order tests per group, and the existing suite unchanged.
- `has_users` adds one catalogue lookup per guarded write. It's cheap on both databases and is skipped for non-user accounts.
- A store pointed at a database without `users` while the real users live elsewhere would be unguarded. The server never does this. The data-model docs state the single-database rule, and cleanup refuses such layouts.
- SQLite writers take the write lock earlier in their transaction.
- New CI job and matrix entry: existing job names are unchanged.
