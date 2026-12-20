UI: none

## Approach

Production gets the trusted-address pipeline of DEV, with these changes from ADR 0007.

1. **Shared counters, one transaction.** Counters live in the application database. A signup with client keys runs inside one write-locked transaction (`BEGIN IMMEDIATE` on SQLite; the transaction-scoped advisory lock `WRITE_LOCK` that `db.PgConnection` takes for `BEGIN IMMEDIATE` on PostgreSQL). The transaction prunes expired slots, checks every key's count, refuses if any key is at 5, inserts the user, attribution and one slot per key, and creates the session. It commits all of that or nothing. The password is hashed before the transaction.
2. **The flag travels with the image.** The production image's `ENTRYPOINT` carries `--trust-proxy-client-ip`, like DEV. The proxy image of the same release sets `X-Real-IP`. A rollback to any older release brings back an app image without the flag. The Terraform variable `trust_proxy_client_ip` (default `true`) is only an off switch. `true` adds nothing, so the command and environment stay exactly as before and the existing Terraform tests pass unchanged. `false` adds `EB_TRUST_PROXY_CLIENT_IP=0`.
3. **Combined keys for inconsistent headers.** In trusted mode, a request gets one or two client keys.
   - `real = client_key(X-Real-IP)`.
   - If `X-Forwarded-For` is present, `last = client_key(last entry)`, the entry the load balancer appended.
   - Keys = `{real}`, plus `{last}` when `X-Forwarded-For` is present and `last != real`. An invalid `last` adds the shared `"unknown"` key.
   - With the new proxy, `real == last`, so the request has one key. Behind a proxy that forwards a client's `X-Real-IP`, a forged or missing value adds a second key, but the load balancer's address is always counted. So one client address can't get more than 5 in total.
   - The existing test that keeps `X-Real-IP` fixed while rotating the last `X-Forwarded-For` entry still stops at 5, through the fixed key.
4. **Account-write coordination.** Every write that creates rows for a user account first calls `hold_account(db, account)` inside its write transaction. On PostgreSQL that is `SELECT 1 FROM users WHERE account=? FOR KEY SHARE`. On SQLite it is `BEGIN IMMEDIATE` followed by the same `SELECT`. If the user row is gone, the call raises `AccountGone`. The cleanup tool locks the listed users' rows with `FOR UPDATE` (SQLite: `BEGIN IMMEDIATE`) before checking eligibility. A writer that got there first makes cleanup wait, and cleanup then sees its rows and refuses. A writer that comes later waits, finds the row gone and writes nothing.

## Files and why

### Backend storage and admission (`signup-db-limiter`)
- `discover/migrations/0006_signup_slots.sql` (new):
  `CREATE TABLE IF NOT EXISTS signup_slots (id BIGSERIAL PRIMARY KEY, client TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);`
  `CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);`
- `discover/auth.py`:
  - `Auth._create` adds the same table and index (`id INTEGER PRIMARY KEY AUTOINCREMENT`).
  - Module-level `_write(path)` context manager. `Auth._write` stays as a wrapper.
  - `class DatabaseSignupLimiter(limit=5, window=3600)` with `admit(db, keys, now) -> None`. It must be called inside an open `_write` transaction. It runs `DELETE FROM signup_slots WHERE at <= ?` once, counts each key with `at > now − window`, raises `SignupLimited` if any key is at the limit, and otherwise inserts one row per key.
  - `Auth.__init__(path, clock=time.time, signup_limiter=None)`. The default is database admission. An injected limiter with `reserve`/`release` keeps the legacy path (test double; docstring).
  - `signup(email, password, attribution=None, client=None)`. `client` is `None`, a `str`, or a tuple of `str`. A `str` becomes a one-element tuple, and duplicates are removed. Input is validated first, then the salt and hash are computed outside any lock.
    - With `client is None`: today's non-locking insert.
    - With database admission: one `_write` transaction runs `admit`, the `users` insert (`IntegrityError` becomes `KeyError`), attribution and `_session`. Any exception rolls everything back. There is no release step.
    - With an injected legacy limiter: reserve each key in order. If one fails, release the keys already reserved and raise `SignupLimited`. On a creation failure, release all keys.
  - Factor out `_insert_user(db, email, account, salt, digest, attribution)`.

### Backend trust switch (`backend-trust-switch`)
- `discover/__main__.py`:
  - `trusted_clients(headers) -> tuple[str, ...]` as in Approach 3. `X-Forwarded-For` values are joined. The last entry is stripped.
  - The signup handler passes `trusted_clients(self.headers)` when trusted. A single key is passed as `str`, so injected legacy limiters behave as before.
  - `trust_from(args, environ) -> bool`: `EB_TRUST_PROXY_CLIENT_IP` unset means the flag decides, `"0"` means off, anything else raises `SystemExit`.
  - `main` passes `trust_client_ip=trust_from(args, os.environ)`. The help text is updated.
  - Map `account_guard.AccountGone` from any account-scoped handler to `401 {"error": "Sign in again"}`, the same as a missing session.
  - `client_key` is unchanged.

### Account guard (`account-guard-core`)
- `discover/account_guard.py` (new):
  - `USER_ACCOUNT = re.compile(r"^u[0-9a-f]{16}$")`. Account ids come from `auth.py`.
  - `class AccountGone(LookupError)`.
  - `hold_account(db, account) -> None`. If `account` doesn't match `USER_ACCOUNT` (for example the server's own `owner` product), return without checking. On SQLite, run `BEGIN IMMEDIATE` if `not db.in_transaction`. On PostgreSQL, the open transaction is used and the select gets `FOR KEY SHARE`. Then `SELECT 1 FROM users WHERE account=?`, raising `AccountGone` if no row comes back.
  - `fact_key_account(product) -> str | None`. Returns `<account>` for `profile:<account>:<n>`, else `None`.
  - Shared classification, used by cleanup and tests:
    - `AUTH_BY_EMAIL = ("sessions", "email_codes", "login_failures")`
    - `AUTH_BY_ACCOUNT = ("signup_attribution", "referral_codes")`
    - `DATA_BY_ACCOUNT = ("feeds", "setups", "decisions", "profiles", "post_scores", "fit_matches", "brand_competitors", "collected_posts", "collected_channels", "collected_status", "collected_gone")`
    - `product_facts` is checked by the `profile:<account>:` key prefix.
    - `users` is the root.
  - `unclassified_tables(db) -> list[str]`. Returns tables with an `account` or `email` column that appear in none of the lists. SQLite reads `sqlite_master` and `PRAGMA table_info`. PostgreSQL reads `information_schema.columns` for `current_schema()`.

### Guarded writers (`guard-request-writers`, `guard-worker-writers`)

Each write transaction below calls `hold_account(db, <account>)` as its first statement. Updates and deletes of existing rows don't create rows, so they aren't guarded.
- `discover/feed.py`: `configure` (`feeds`), `setup` (`feeds` and `setups`), `decide` (`decisions`).
- `discover/facts.py`: `FactStore.save`, after its `BEGIN IMMEDIATE`, only when `fact_key_account(product)` returns an account.
- `discover/profile.py`: `confirm`'s profile upsert. Its facts go through the guarded `FactStore.save`.
- `discover/signals.py`: `save` (`brand_competitors`).
- `discover/scoring.py`: the `post_scores` upsert. `AccountGone` is logged and the account's remaining posts are skipped.
- `discover/fit_cache.py`: the `fit_matches` insert. `AccountGone` is caught like the existing `database.Error` and logged.
- `discover/reddit_collect.py`: the `collected_status`, `collected_channels`, `collected_gone` and `collected_posts` inserts. `AccountGone` makes the scheduler skip that product and log it.
- Request-path `AccountGone` propagates to the handler, which returns `401`.

### Proxy and app image (`proxy-client-ip`)
- `infra/app/nginx.conf`: add `real_ip_recursive off;` and server-level `proxy_set_header X-Real-IP $remote_addr;`. No `X-Forwarded-For` override and no other change.
- `infra/app/Dockerfile`: append `"--trust-proxy-client-ip"` to the `ENTRYPOINT`. The worker and migrate containers override `entryPoint` (`infra/pilot/app_data.tf:49,119`).
- New tests: `infra/app/test_proxy_conf.py`, `infra/app/test_app_image.py`, `infra/app/test_proxy_client_ip.py` (Docker; fails instead of skipping under `EB_REQUIRE_INTEGRATION=1`).

### Terraform (`terraform-off-switch`)
- `infra/pilot/app.tf`: `variable "trust_proxy_client_ip"` (bool, default `true`). The `app` environment gets `var.trust_proxy_client_ip ? [] : [{ name = "EB_TRUST_PROXY_CLIENT_IP", value = "0" }]` appended last. The command is untouched.
- `infra/pilot/ingress.tf`: `xff_header_processing_mode = "append"` on `aws_lb.pilot`.
- `infra/pilot/tests/signup_limit.tftest.hcl` (new).

### Cleanup tool (`purge-tool`)
- `discover/purge_accounts.py` (new). `python -m discover.purge_accounts --domain D --run RUN --since EPOCH (--precheck | --email E... [--apply])`.
  - Validation, exit 2 on failure: `RUN` matches `^[0-9a-f]{12}$`. Every `E`, lowercased, equals `rt2-{RUN}-{1..6}@{D}`. `EPOCH` is at most 300 s in the future and at most 24 h old. Exactly one mode is given.
  - The database target is read like `discover/migrate.py`.
  - `--precheck`: exit 3 if any `rt2-{RUN}-%@{D}` user exists.
  - Dry run and `--apply` use one `_write` transaction:
    1. If `unclassified_tables(db)` returns anything, roll back and exit 3.
    2. Lock the listed users in sorted email order: `SELECT email, account, created FROM users WHERE email=?`, with `FOR UPDATE` on PostgreSQL.
    3. An email is eligible only if the user exists, `created >= EPOCH`, every `DATA_BY_ACCOUNT` table that exists has zero rows for the account, `product_facts` has zero rows with `product LIKE 'profile:<account>:%'`, and no other account's `signup_attribution.ref` uses the account's referral code.
    4. If any email is ineligible, roll back, print `email: reason` and exit 3.
    5. A dry run prints counts and rolls back.
    6. `--apply` deletes `AUTH_BY_EMAIL` rows by email, then `AUTH_BY_ACCOUNT` rows by account, then `users`. It commits and exits 0.
  - It never prints secrets or client addresses.
  - Lock order: advisory lock (from `_write`), then the user rows. `FactStore.save` takes the advisory lock before `hold_account` as well, and other writers take only the row lock. So there is no lock cycle.

### CI (`ci-jobs`)
- `.github/workflows/agent-checks.yml`, new job `integration`:
  - `container: python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`;
  - a `postgres:17-alpine` service pinned by digest, with a `pg_isready` health check;
  - `EB_TEST_DATABASE_URL=postgresql://postgres:test@postgres:5432/postgres` and `EB_REQUIRE_INTEGRATION=1`;
  - the pinned checkout, then `pip install --require-hashes -r discover/requirements-postgres.txt`;
  - `unittest -v` over `discover.test_signup_slots`, `discover.test_account_guard`, `discover.test_guard_request_writers`, `discover.test_guard_worker_writers`, `discover.test_purge_accounts`, `discover.test_postgres`, `infra/app/test_proxy_conf.py` and `infra/app/test_app_image.py`, with `pipefail`, tee and a grep guard that fails on `skipped`.
  - Existing job names are unchanged.
- `.github/workflows/security.yml`: add the Trivy matrix entry `image: proxy`, `file: infra/app/Proxyfile`, `context: infra/app`. Add a step with `if: matrix.image == 'proxy'` that runs `infra/app/test_proxy_client_ip.py` with `EB_PROXY_IMAGE=eb-proxy:ci EB_REQUIRE_INTEGRATION=1` and the same skip guard.

### Documentation (`docs-runbook`, plus the orchestrator for ADRs)
- `docs/specs/DATA_MODEL.md`: a `0006 | signup_slots` row, and one paragraph saying account-row creation holds the user row and that cleanup relies on it.
- `docs/infra/pilot.md`: the section "Per-client signup limit (#302)".
- `docs/HANDOFF.md`: the RT-1 and RT-2 row.
- The orchestrator saves ADR 0015 and the status line of ADR 0007 ("Superseded by 0015").

## Shared interfaces

| Interface | Location | Contract |
| --- | --- | --- |
| `DatabaseSignupLimiter.admit(db, keys, now)` | `discover/auth.py` | Only inside an open `_write` transaction. All keys must be below the limit. Inserts one slot per key. Raises `SignupLimited`. |
| `Auth.signup(..., client=None \| str \| tuple[str, ...])` | `discover/auth.py` | Atomic admission and creation by default. |
| `signup_slots(id, client, at)` | migration 0006 and `Auth._create` | Index on `(client, at)`. |
| `trusted_clients(headers) -> tuple[str, ...]` | `discover/__main__.py` | One key when consistent. Otherwise the key plus the load balancer's address key. |
| `trust_from(args, environ) -> bool` | `discover/__main__.py` | `EB_TRUST_PROXY_CLIENT_IP`: unset, `0`, or a startup error. |
| `hold_account(db, account)`, `AccountGone` | `discover/account_guard.py` | First statement of every account-row-creating transaction. Non-user accounts pass. |
| `AUTH_BY_EMAIL`, `AUTH_BY_ACCOUNT`, `DATA_BY_ACCOUNT`, `fact_key_account`, `unclassified_tables` | `discover/account_guard.py` | The single classification of account-owned tables. |
| `--trust-proxy-client-ip` in the production `ENTRYPOINT` | `infra/app/Dockerfile` | Present. |
| `var.trust_proxy_client_ip` (default `true`) | `infra/pilot/app.tf` | Adds `EB_TRUST_PROXY_CLIENT_IP=0` only when `false`. |
| `aws_lb.pilot.xff_header_processing_mode = "append"` | `infra/pilot/ingress.tf` | Pinned. |
| `python -m discover.purge_accounts` | `discover/purge_accounts.py` | Exit 0 ok, 2 bad input, 3 refused (nothing deleted). |
| `EB_REQUIRE_INTEGRATION=1` | new test modules | Skips become failures. |

## Rollback safety

- The automatic rollback re-applies the previous release's images with current inputs. A release before #302 has no flag in its `ENTRYPOINT` and ignores the off-switch variable, so it runs without per-client counting, which is today's production behaviour.
- Between releases that both include #302, the combined-key rule fails closed even if a proxy ever drops the override.
- Terraform can only add the off value.
- The table and the guards need no rollback. Older code ignores the table, and older writers simply don't take the row lock. Cleanup runs only together with this release.

## Edge cases

- Window: a slot counts while `at > now − window`. Pruning deletes `at <= now − window`.
- A two-key request writes two slots. Either key at the limit refuses it.
- IPv6 values are compared by their `/64` key, and IPv4-mapped IPv6 by the IPv4 key.
- On SQLite, `hold_account` opens `BEGIN IMMEDIATE` because Python's sqlite3 doesn't begin a transaction before a `SELECT`. Without it, the existence check would run outside the write transaction. It only applies to writes that already take the write lock.
- `FOR KEY SHARE` doesn't conflict with other writers or with updates of non-key user columns. Only deletion of the user row waits.
- Profile confirmation saves facts and the profile in two guarded transactions. A crash between them can leave facts without a profile (this predates #302). Cleanup detects such facts by key prefix and refuses.
- The server's own product (`owner`) and other non-user accounts aren't guarded.
- Rolling deploy: old tasks without the flag serve briefly, and old writers don't hold the row. Cleanup runs only after the release has stabilised, as the runbook requires.
- Other stands running the production image behind a proxy without the override count HTTP signups under combined keys. The load-test stand seeds users without a client key (`loadtest/fixtures.py:46`). Other stands can use the off switch.

## Verification per criterion

1. `test_proxy_conf.py`: the real-ip lines and server-level `X-Real-IP`, with no `proxy_set_header` in any location and no `X-Forwarded-For` override.
2. `test_app_image.py`: the production `ENTRYPOINT` contains the flag. Plus 1.
3. `test_trust_switch.py`: rotating forged first entries with a consistent last entry give one key. Plus the Docker test (16).
4. Live check after release per the runbook. The PR says `Refs #302` until then.
5. The existing suites pass unmodified, including `test_redteam_regression`, `test_signup_reservation`, `fit_check` and `model_drafts`. The static tests pin the unchanged proxy lines.
6. `test_signup_slots.py`: migration `0006` exists and applies on PostgreSQL, and admission works. On SQLite, `Auth` creates the table.
7. Two `ThreadingHTTPServer` instances on one database: 5 × `201`, then `429` from either. SQLite and PostgreSQL.
8. Ten barrier-released signups across two instances give exactly 5 successes. SQLite and PostgreSQL.
9. A taken email keeps the quota. `_session` raising after the user insert leaves no user and no slot, and 5 later signups succeed. Invalid input writes no slot. SQLite and PostgreSQL.
10. A second client is independent.
11. Controlled clock: allowed again after 3601 s, expired rows pruned.
12. `test_trust_switch.py`: a missing or invalid `X-Real-IP` without `X-Forwarded-For` shares `"unknown"`, and the sixth returns `429`.
13. `test_trust_switch.py`: without the flag, or with `EB_TRUST_PROXY_CLIENT_IP=0`, 6 or more signups return `201` and no slots are written. `=1` stops startup.
14. `signup_limit.tftest.hcl`: with the default, the command and environment equal the literals asserted in `fit_check.tftest.hcl`. With `false`, only `EB_TRUST_PROXY_CLIENT_IP = "0"` is added. No run adds the flag.
15. Same as 1.
16. `test_proxy_client_ip.py`: `X-Forwarded-For: 6.6.6.6, 203.0.113.7` plus `X-Real-IP: 1.2.3.4` arrives as `X-Real-IP: 203.0.113.7`.
17. `signup_limit.tftest.hcl`: `xff_header_processing_mode == "append"`.
18. `test_proxy_conf.py`: the exact unchanged rate-limit lines and security headers.
19. The reviewer checks ADR 0015 and the status line of ADR 0007.
20. The reviewer checks the runbook against the tool.
21. `test_trust_switch.py`, with the load balancer's address `A` fixed:
    - three matched requests (`X-Real-IP: A`) plus three with rotating forged `X-Real-IP` give five `201`, then `429`, in both interleavings;
    - missing `X-Real-IP` with `X-Forwarded-For: A` counts against `A`;
    - a fixed `X-Real-IP` with a rotating last entry still stops at 5.
22. `signup_limit.tftest.hcl`: the `app` and `proxy` images both come from `var.app_release`, and the variable can't add the flag. Plus `test_app_image.py`.
23. The CI `integration` job and the proxy step run under `EB_REQUIRE_INTEGRATION=1` with the skip guard.
24. `test_purge_accounts.py`, SQLite and PostgreSQL:
    - precheck exits 3 when a run email exists;
    - a pre-existing matching account created before `--since` is preserved, with exit 3 and nothing deleted;
    - an unlisted `409` account is untouched;
    - one test per `DATA_BY_ACCOUNT` table with a single row for the account refuses;
    - an orphaned `product_facts` row under `profile:<account>:1` without a profile refuses;
    - a referral code used by another account refuses;
    - an extra table with an `account` column refuses as unclassified;
    - bad input exits 2, a dry run changes nothing, and `--apply` deletes exactly the listed rows.
25. `test_purge_accounts.py` concurrency, SQLite and PostgreSQL, with two orders:
    - (a) `Store.setup` pauses after `hold_account` through a hook. Cleanup starts, blocks, and after the setup commits it exits 3, leaving the user, `feeds` and `setups` intact.
    - (b) Cleanup pauses after locking the users, before commit. `Store.setup` blocks, and after the cleanup commits it raises `AccountGone`, leaving no `feeds` or `setups` rows for the account.
26. `test_account_guard.py`: `hold_account` raises for a missing user account, passes for `owner`, and passes for an existing user. `test_guard_request_writers.py`: with the user deleted, `configure`, `setup`, `decide`, `FactStore.save` with a profile key, `confirm` and `signals.save` each raise `AccountGone` and write nothing; with an existing user they behave as before; the HTTP setup request returns `401`. `test_guard_worker_writers.py`: the scoring, fit-cache and reddit-collect writes skip the deleted account, log it, write nothing, and still process an existing account.

## Runbook outline (docs/infra/pilot.md, "Per-client signup limit (#302)")

1. **Preflight.** Pin merged `main`. Apply the pending administrator apply of `aws_lb_listener.https[0]` first. Only `0006` is pending at the migration gate. The `infra/pilot` plan changes only the image tags of the task definition, with the command and environment unchanged and a no-op load balancer.
2. **Release** after separate owner approval through Deploy production. Wait until the service is stable and no old tasks remain.
3. **Verify.**
   - `describe-task-definition` shows no `EB_TRUST_PROXY_CLIENT_IP`.
   - `RUN=$(openssl rand -hex 6)` and `SINCE=$(( $(date +%s) - 300 ))`.
   - Run `purge_accounts --precheck` as a one-off migration-definition task. It must report 0.
   - From one machine outside the team office, send six signups to `rt2-$RUN-<n>@<test domain or owner mailbox domain>` with rotating `X-Forwarded-For`. Record which returned `201`. Expect 5 × `201`, then `429`.
   - Attach only the status lines to #302.
4. **Cleanup.** Run `purge_accounts --run $RUN --since $SINCE --email <only the 201 emails>`: a dry run, then `--apply`. On exit 3, stop and investigate. Never widen the list.
5. **Rollback.** Set `trust_proxy_client_ip = false` and redeploy, or roll back the image. No schema rollback is needed.

## Order

1. Wave 1: `signup-db-limiter`, `account-guard-core`, `proxy-client-ip`, `terraform-off-switch`. They are independent, at most three at a time.
2. Wave 2: `backend-trust-switch` (needs the tuple interface and `AccountGone`), `guard-request-writers`, `guard-worker-writers`.
3. Wave 3: `purge-tool` (needs `_write`, the guard and the guarded `Store.setup` for the concurrency test).
4. Wave 4: `ci-jobs` and `docs-runbook`.
5. The orchestrator saves ADR 0015 and the status line of ADR 0007. Offline QA of every criterion except 4. The owner merges with `Refs #302`. Then the approved release, live check and cleanup, then `Closes #302`.

## Risks

- The guard touches seven product modules. Mitigation: one helper, one call per row-creating transaction, tests for every writer with an existing and a deleted account, and the full existing suite unchanged.
- SQLite writers now take the write lock at the start of their transaction instead of at the first insert. The lock is held for the same writes, slightly earlier. The default busy timeout absorbs it.
- A future account-owned table must be added to the classification. `unclassified_tables` makes cleanup refuse until it is.
- New CI job and matrix entry: existing job names are unchanged. The deploy workflow already scans the same proxy image.
- The Docker proxy test relies on Linux bridge addressing, so it runs in CI or on Linux.
