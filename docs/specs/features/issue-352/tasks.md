### test-support
- Goal: Create the shared test helper module for #352, use it in `discover/test_signup_slots.py` and prove it with new tests.
  - **Module:** `discover/test_support.py` contains no tests and has no import side effects. Its `test_` prefix keeps it out of the app image. Others import it as `from discover.test_support import ...`.
  - **Hashing helpers:**
    - `FULL_ITERATIONS` is `discover.auth.ITERATIONS`, captured at import.
    - `cheap_hashing()` is called from `setUpModule` and uses `unittest.enterModuleContext(patch("discover.auth.ITERATIONS", 1_000))`.
    - `full_hashing(method)` is a decorator that runs one test method with `FULL_ITERATIONS`.
  - **`serve(test, server) -> int`:** serves in a daemon thread with `poll_interval=0.01` and returns the port. Its cleanup runs, in order, `server.shutdown()`, then a join of the threads started since `serve` was called (one shared 5 s deadline), then `server.server_close()`. A thread still alive at the deadline does not fail the test. Remember that `addCleanup` runs last-registered first.
  - **`close_idle_connections()`:** closes every idle connection in `database._pool`. Move the logic from `discover/test_postgres.py`, but leave that file to the `postgres-cases` task.
  - **In `test_signup_slots.py`:**
    - `postgres_path` keeps its name and skip/fail behaviour. It registers `test.addCleanup(close_idle_connections)` after the skip check and before its first `database.connect`, so it runs after the schema drop.
    - `start_server` uses `serve`.
    - Add `def setUpModule(): cheap_hashing()`.
    - Put `@full_hashing` on `test_ten_simultaneous_signups_across_two_instances`.
  - Change no assertions, test names or production code.
- Files: `discover/test_support.py`, `discover/test_signup_slots.py`, `discover/test_support_checks.py`
- Depends: none
- Criteria: 1, 2, 4, 6, 7
- Tests: In `test_support_checks.py`, without PostgreSQL or psycopg and using fake connection objects:
  - `postgres_path` with a patched `database.connect` leaves no idle connection after an inner test that passes, fails or errors.
  - `serve` cleanup returns only after a handler's background thread has finished.
  - `cheap_hashing` restores the real count after `unittest.doModuleCleanups()`, and `full_hashing` gives the full count inside a cheap module.

### postgres-cases
- Goal: Make every remaining PostgreSQL setup release its connections, using `discover/test_support.py`.
  - **PostgreSQL cleanup:** add `addCleanup(close_idle_connections)` before the first `database.connect` (or `psycopg.connect`) of each setup, after any skip check, in:
    - `PostgresGuardTests.setUp` (`test_account_guard.py`)
    - `database_path` in `test_guard_request_writers.py` and `test_guard_worker_writers.py`
    - `PostgresBillingWriterTests.setUp` (`test_guard_billing_writers.py`)
    - `FitCacheMigrationTests.setUp` (`test_fit_cache_migration.py`)
    - `PostgresStoreTests.setUp` (`test_postgres.py`, also reused by the server and fit refresh cases)
    - `PostgresRT1.prepare` (`test_redteam_regression.py`)
  - **`test_postgres.py`:** import `close_idle_connections` from `test_support` and delete the local copy. Remove both calls in `PostgresCase.database_path`, since `postgres_path` now handles them. Keep `setUpModule`. `PostgresServerTests` uses `serve(self, server)`.
  - **Servers:** `ServerCase.serve` in `test_signup_http.py` and `Base.serve` in `test_redteam_regression.py` use `serve(self, server)`, replacing their thread start and shutdown/close cleanups. This makes handler threads finish before connections are closed. Keep the existing hashing patch in `signup_http`.
  - **Hashing:** add `def setUpModule(): cheap_hashing()` to `test_redteam_regression.py` and `test_guard_billing_writers.py`. Put `@full_hashing` on `test_parallel_signups_from_one_client_create_five_accounts`.
  - Change no assertions, test names or production code. Other tasks edit other files at the same time, so run only your own modules.
- Files: `discover/test_postgres.py`, `discover/test_signup_http.py`, `discover/test_redteam_regression.py`, `discover/test_account_guard.py`, `discover/test_fit_cache_migration.py`, `discover/test_guard_request_writers.py`, `discover/test_guard_worker_writers.py`, `discover/test_guard_billing_writers.py`
- Depends: test-support
- Criteria: 1, 2, 3, 4, 5, 6, 7
- Tests: None new. These modules pass without PostgreSQL. With a disposable PostgreSQL database and `EB_REQUIRE_INTEGRATION=1`, the integration job's modules pass with no skips.

### auth-suites
- Goal: Speed up the sign-in and account test modules using helpers from `discover/test_support.py`.
  - **`serve`:** `serve(test, server) -> port` starts the server with fast shutdown and registers all cleanup. Use it in place of the hand-written thread start and shutdown/close cleanups in `test_auth_http.py` (both servers), `test_password.py`, `test_signup_reservation.py` and `test_accounts_http.py`.
  - **Cheap hashing:** add `def setUpModule(): cheap_hashing()` to `test_auth_http.py`, `test_password.py`, `test_signup_reservation.py`, `test_auth_guard.py`, `test_purge_accounts.py`, `test_trust_switch.py` and `test_email_code.py`.
  - `test_trust_switch.py` and `test_email_code.py` keep their server setup. Do not touch `test_auth.py`.
  - Change no assertions, test names or production code. Run only your own modules.
- Files: `discover/test_auth_http.py`, `discover/test_password.py`, `discover/test_signup_reservation.py`, `discover/test_auth_guard.py`, `discover/test_purge_accounts.py`, `discover/test_trust_switch.py`, `discover/test_email_code.py`, `discover/test_accounts_http.py`
- Depends: test-support
- Criteria: 2, 3, 6, 7, 8
- Tests: None new. The eight modules pass unchanged in what they assert.

### billing-web-suites
- Goal: Speed up the billing, free-check, reminder and web test modules using helpers from `discover/test_support.py`.
  - **`serve`:** `serve(test, server) -> port` starts the server with fast shutdown and registers all cleanup. Use it in place of the hand-written thread start and shutdown/close cleanups in `test_paid_access_http.py` (`PaidCase`, keep `self.server`), `test_web.py` and `test_work_queue.py`.
  - **Cheap hashing:** add `def setUpModule(): cheap_hashing()` to `test_paid_access_http.py`, `test_billing_gate_http.py`, `test_checkout_recovery_http.py`, `test_free_check_http.py`, `test_trial_reminder.py` and `test_trial_reminder_recovery.py`. Modules that subclass `PaidCase` need their own `setUpModule`.
  - Change no assertions, test names or production code. If a Windows `PermissionError` appears on temporary directory removal, fix the server setup to use `serve`. Do not ignore cleanup errors. Run only your own modules.
- Files: `discover/test_paid_access_http.py`, `discover/test_billing_gate_http.py`, `discover/test_checkout_recovery_http.py`, `discover/test_free_check_http.py`, `discover/test_trial_reminder.py`, `discover/test_trial_reminder_recovery.py`, `discover/test_web.py`, `discover/test_work_queue.py`
- Depends: test-support
- Criteria: 2, 3, 6, 7, 8
- Tests: None new. The eight modules pass unchanged in what they assert.

### profile-suites
- Goal: Speed up the onboarding, profile, signals, fit and decision test modules using helpers from `discover/test_support.py`.
  - **`serve`:** `serve(test, server) -> port` starts the server with fast shutdown and registers all cleanup. Use it in place of the hand-written thread start and shutdown/close cleanups in `test_onboarding_draft.py`, `test_product_setup.py`, `test_profile.py`, `test_profile_http.py`, `test_signals.py`, `test_signals_owner.py` and `test_decisions_http.py`.
  - **Fit server:** `test_fit_http.py` keeps its context manager and only passes `kwargs={"poll_interval": 0.01}` to the server thread.
  - **Cheap hashing:** add `def setUpModule(): cheap_hashing()` to `test_onboarding_draft.py`, `test_product_setup.py`, `test_profile_http.py`, `test_signals.py` and `test_fit_http.py`.
  - Change no assertions, test names or production code. If a Windows `PermissionError` appears on temporary directory removal, fix the server setup to use `serve`. Do not ignore cleanup errors. Run only your own modules.
- Files: `discover/test_onboarding_draft.py`, `discover/test_product_setup.py`, `discover/test_profile.py`, `discover/test_profile_http.py`, `discover/test_signals.py`, `discover/test_signals_owner.py`, `discover/test_fit_http.py`, `discover/test_decisions_http.py`
- Depends: test-support, auth-suites
- Criteria: 2, 3, 6, 7, 8
- Tests: None new. The eight modules pass unchanged in what they assert.

### remaining-servers
- Goal: Speed up the last four test modules that need changes. In `test_pass_reasons.py` (keep `self.server`), `test_scoring_http.py` (keep `self.server`), `test_telemetry.py` and `test_reply.py`, replace the hand-written thread start and shutdown/close cleanups with `serve(self, server)` from `discover.test_support`. It returns the port, stops the server quickly, waits for threads started during the test and closes the server. Also add `def setUpModule(): cheap_hashing()` to `test_telemetry.py`. Change no assertions, test names or production code. Run only your own modules.
- Files: `discover/test_pass_reasons.py`, `discover/test_scoring_http.py`, `discover/test_telemetry.py`, `discover/test_reply.py`
- Depends: test-support, billing-web-suites
- Criteria: 2, 3, 6, 7, 8
- Tests: None new. The four modules pass unchanged in what they assert.
