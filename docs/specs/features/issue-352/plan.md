UI: none

# Plan: close idle test connections and speed up the discover suite (#352)

## Findings
- **Where the time goes:** two test-side costs dominate.
  - **Password hashing:** 720 full-strength hashes, taking 119–288 s of thread time depending on load.
  - **Server shutdown:** 175 test servers wait up to 0.5 s each to stop, about 60 s in total.
- **Effect of fixing both (tried in memory, no repository edits):**

  | Run | Time |
  | --- | --- |
  | Unchanged suite, loaded machine | 434 s |
  | Both fixes, lighter load | 86 s |
  | Both fixes, 94–100% CPU load | 126–129 s |

- **Hidden race:** faster shutdown alone causes Windows `PermissionError` failures when temporary databases are deleted. Threads are still using them. Waiting for those threads after shutdown removed all such errors in the trial and cost 0.1 s in total.
- **Real hashing test:** `discover/test_auth.py` asserts at least 200,000 iterations, so cheap hashing cannot be applied globally.
- **Timing risk:** other sessions kept this laptop busy, so no timing above is a valid acceptance run. The margin under 90 s may be only a few seconds.

## Approach

### 1. One shared support module
Add `discover/test_support.py`. The `test_` prefix keeps it out of the app image (`infra/app/Dockerfile.dockerignore` excludes `discover/test_*`). It contains no tests, and importing it has no side effects.

```python
FULL_ITERATIONS: int  # discover.auth.ITERATIONS, captured at import

def cheap_hashing() -> None:
    """Call from setUpModule: ITERATIONS is 1_000 until the module's tests finish."""
    # unittest.enterModuleContext(patch("discover.auth.ITERATIONS", 1_000))

def full_hashing(method):
    """Decorator: run one test method with FULL_ITERATIONS."""

def serve(test: unittest.TestCase, server: socketserver.BaseServer) -> int:
    """Serve in a daemon thread with poll_interval=0.01 until test cleanup; return the port."""

def close_idle_connections() -> None:
    """Close every idle connection in database._pool (moved from test_postgres)."""
```

`serve` cleanup runs in this order:
1. `server.shutdown()`
2. Join the threads started since `serve` was called, with one shared 5 s deadline. This covers request handlers and app background jobs.
3. `server.server_close()`

A thread still alive at the deadline is left running and does not fail the test. Cleanups run last-registered first, so temporary directory removal and schema drop happen after this.

### 2. PostgreSQL connections
Each PostgreSQL setup registers `test.addCleanup(close_idle_connections)` **before its first `database.connect`**. It therefore runs last, after server shutdown and schema drop, and also runs when setup or the test fails.

| File | Where |
| --- | --- |
| `test_signup_slots.py` | `postgres_path` (covers auth guard, purge accounts and `PostgresCase`) |
| `test_account_guard.py` | `PostgresGuardTests.setUp` |
| `test_guard_request_writers.py`, `test_guard_worker_writers.py` | `database_path` |
| `test_guard_billing_writers.py` | `PostgresBillingWriterTests.setUp` |
| `test_fit_cache_migration.py` | `FitCacheMigrationTests.setUp` |
| `test_postgres.py` | `PostgresStoreTests.setUp` (also reused by the server and fit refresh cases). Import the moved function, drop the now-redundant calls in `PostgresCase.database_path`, and keep `setUpModule` |
| `test_redteam_regression.py` | `PostgresRT1.prepare` |

`test_fit_refresh.py` and `test_signup_qa_fixes.py` are covered through the classes they reuse and need no edit.

### 3. Fast server shutdown
Replace the hand-written start and cleanup lines with `serve(self, server)` in these files under `discover/`:

- `test_accounts_http.py`, `test_auth_http.py`, `test_decisions_http.py`
- `test_onboarding_draft.py`, `test_paid_access_http.py`, `test_pass_reasons.py`
- `test_password.py`, `test_postgres.py`, `test_product_setup.py`
- `test_profile.py`, `test_profile_http.py`, `test_redteam_regression.py`
- `test_reply.py`, `test_scoring_http.py`, `test_signals.py`
- `test_signals_owner.py`, `test_signup_http.py`, `test_signup_reservation.py`
- `test_signup_slots.py` (`start_server`), `test_telemetry.py`, `test_web.py`
- `test_work_queue.py`

Exceptions:
- `test_fit_http.py` keeps its context manager, which already joins, and only adds `poll_interval=0.01`.
- `test_trust_switch.py` and `test_email_code.py` are already fast and keep their setup.
- `signup_http` changes even though it is already fast, because its handler threads must finish before PostgreSQL connections are closed.

### 4. Cheap hashing, opt-in per module
Add `def setUpModule(): cheap_hashing()` to these modules under `discover/`:

- `test_redteam_regression.py`, `test_signup_slots.py`, `test_trust_switch.py`
- `test_password.py`, `test_purge_accounts.py`, `test_auth_http.py`
- `test_signup_reservation.py`, `test_auth_guard.py`, `test_paid_access_http.py`
- `test_billing_gate_http.py`, `test_guard_billing_writers.py`, `test_email_code.py`
- `test_product_setup.py`, `test_profile_http.py`, `test_trial_reminder_recovery.py`
- `test_trial_reminder.py`, `test_onboarding_draft.py`, `test_free_check_http.py`
- `test_checkout_recovery_http.py`, `test_signals.py`, `test_fit_http.py`
- `test_telemetry.py`

Rules:
- A module that subclasses another module's test case needs its own `setUpModule`.
- `test_auth.py` stays at full strength.
- The existing per-class patches in `test_signup_http.py` and `test_signup_store.py` stay.
- Put `@full_hashing` on the parallel-signup tests whose overlap depends on hashing time: `test_ten_simultaneous_signups_across_two_instances` and `test_parallel_signups_from_one_client_create_five_accounts`. Cheap hashing could otherwise weaken their race detection. The login race tests already add their own delay.

### 5. New tests
Add `discover/test_support_checks.py`. It needs no PostgreSQL and uses fake connection objects:
- `postgres_path`, run against a patched `database.connect`, leaves no idle connection after an inner test that passes, fails or errors.
- `serve` returns only after a handler's background thread has finished.
- `cheap_hashing` restores the real iteration count after the module's cleanups, and `full_hashing` applies it inside a cheap module.

## Risks and edge cases
- **90 s not reached:** measure again on a quiet laptop after the changes. Next, add cheap hashing to the remaining modules that hash, then profile SQLite writes. Turning off SQLite disk sync in tests gave inconclusive results under load, so it is not part of this plan. If the target is still missed, report the best time and ask the owner.
- **Invalid timings:** a sleeping or busy laptop distorts them (one run here included sleep). Check that no other test run is active.
- **Leftover Windows file locks:** a test outside `serve` could still hit `PermissionError`. Fix it by moving that setup to `serve`, not by ignoring cleanup errors.
- **Hung handler:** `serve` waits at most 5 s and then continues.
- **Parallel Issues:** they may add servers or PostgreSQL setups. After rebasing, search again for `serve_forever` and `EB_TEST_DATABASE_URL`.
- **Scope:** no production file, dependency, workflow, timeout or assertion changes.

## Verification by criterion
Criteria are numbered in specification order.

| # | How |
| --- | --- |
| 1 | Review every PostgreSQL setup against section 2, then run check 5 and the PostgreSQL cleanup check below. |
| 2 | Quiet laptop, no PostgreSQL URL: `python -B -m unittest discover -s discover -p "test_*.py"`. Under 90 s, baseline 815 tests plus the new ones, 97 skipped. |
| 3 | `gh pr checks`, plus job durations from `gh run view`. |
| 4 | `test_support_checks.py`, which covers `postgres_path`, and the PostgreSQL cleanup check below, which covers the other setups. |
| 5 | Disposable `postgres:17-alpine` in Docker with `max_connections=100`, `log_connections=on` and `log_disconnections=on`. Run the integration job's module list with `EB_REQUIRE_INTEGRATION=1`. Compute the exact peak from the log: at most 50, no "too many clients", no skips. |
| 6 | Three consecutive runs of the check 2 command, each passing and under 90 s. |
| 7 | List test IDs on the base commit and the branch: no baseline ID missing, new IDs only from the new file, skips not higher. Review the diff to confirm no assertion changed. |
| 8 | In the CI log: direct discover step at most 90 s; isolated verifier exits 0 (a command over 120 s exits 124); both jobs finish within 3 minutes of starting, which meets the 7-minute margin. |

**PostgreSQL cleanup check:** the CI integration module list omits `test_fit_cache_migration`, `test_fit_refresh`, `test_redteam_regression` and `test_signup_qa_fixes`.
- Run those four modules against the disposable PostgreSQL too, with `EB_REQUIRE_INTEGRATION=1`.
- Use a throwaway runner, kept outside the worktree and not committed, for these four and the integration job's `discover` modules.
- Its result class checks in `stopTest`, which runs after the test's cleanups, that no list in `database._pool.idle` holds a connection. It reports the ID of any test that leaves one.
- Commit no new skipped tests.

For check 8, "within 7 minutes of their 10-minute timeout" is read as at least 7 minutes of headroom, so each job takes 3 minutes or less.

Also run `ruff check --isolated discover`.

No ADR needed: these are test-only setup and cleanup changes with no effect on product architecture.
