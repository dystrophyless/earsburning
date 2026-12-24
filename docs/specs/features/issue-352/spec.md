## Goal
Contributors and agents working on earsburning need a test suite that is fast and doesn't fail for reasons unrelated to their change. Today some PostgreSQL tests leave idle connections open, which can exhaust the server ("too many clients"). The discover suite also takes long enough to approach the 120 s limit that the CI `verify` job puts on each command in its isolated verifier. After this change, PostgreSQL tests release their connections when they finish, the discover suite runs in under 90 s locally, and CI passes with clear headroom.

## Acceptance criteria
- [ ] `postgres_path` and any other PostgreSQL test helper close their pooled connections when a test finishes; a full integration run keeps the connection count below the server limit.
- [ ] The discover unit suite runs in under 90 s locally on the reference machine, with the same test count and no skipped tests added.
- [ ] CI `verify` and `integration` jobs pass on the branch with margin below their timeouts.
- [ ] After a PostgreSQL test's cleanup, no idle pooled connection that it opened remains, including connections opened while creating or removing its schema. This holds when the test passes, fails or raises an error.
- [ ] During a run of the CI `integration` job's test modules against a server limited to 100 connections, the highest observed connection count is 50 or lower, with no "too many clients" error and no skipped test.
- [ ] Three consecutive local runs of `python -B -m unittest discover -s discover -p "test_*.py"`, without a PostgreSQL URL, all pass, and each reports under 90 s.
- [ ] Every test on the branch's base commit still exists under the same name and still checks the same behaviour. The number of skipped tests is no higher than on the base commit.
- [ ] On the branch, the direct discover step in CI `verify` reports 90 s or less, every command in the isolated verifier finishes within its 120 s limit, and the `verify` and `integration` jobs each finish within 7 minutes of their 10-minute timeout.

## Out of scope
- Changing production code behaviour.
- Raising or removing any CI job or command timeout.
- Removing, merging, renaming or skipping tests, or weakening their assertions, to save time.
- Speeding up the orchestrator, landing, infrastructure, contract or app tests.
- Work belonging to the parallel Issues #341 and #348–#354.

## Constraints
- **Base:** current `main` at `b181231`.
- **Current state:**
  - Commit `7e19aae` already releases idle connections for the PostgreSQL test module and for cases that borrow its server test case.
  - `postgres_path` itself still doesn't, so its other callers leave connections open.
  - Several modules set up PostgreSQL on their own and need checking.
- **Timing baseline:** one local run at `b181231` took 217 s for 815 tests, with 97 skipped and all others passing. The Issue reported about 140 s, and its estimate of about 84 s reachable may be optimistic. Other work may have been running on the machine during this run.
- **Reference machine:** the owner's Windows 11 laptop with Python 3.13. Take timings while no other test run or heavy task is active.
- **Editing existing tests:** changes to setup, cleanup and shared helpers in existing test files are allowed. Changes to what the tests assert are not.
- **New tests:** any new test goes in a new file and must run without PostgreSQL, so that it adds no skip. New tests don't count toward replacing baseline tests.
- **Production safety:** password hashing strength, rate limits and other security settings stay unchanged in production. A faster test-only setting must not leak outside the test process, and tests that verify the real settings must still do so.
- **Compatibility:** keep the existing test commands and add no dependencies. Tests must keep working on Windows and Linux, with and without PostgreSQL.
- **Parallel work:** other Issues may add tests or edit the same files. Compare test counts and timings against the branch's final base commit, and keep edits narrow.
- **If 90 s is unreachable** within these rules, report the best measured time and ask the owner. Don't remove or skip tests.
- **Files likely in scope** (the plan sets the final list), all under `discover/`:
  - Shared helper and its callers: `test_signup_slots.py`, `test_auth_guard.py`, `test_purge_accounts.py`, `test_postgres.py`.
  - Other PostgreSQL setup: `test_account_guard.py`, `test_guard_request_writers.py`, `test_guard_worker_writers.py`, `test_guard_billing_writers.py`, `test_fit_cache_migration.py`, `test_fit_refresh.py`, `test_redteam_regression.py`, `test_signup_qa_fixes.py`.
  - Some of the slowest tests: `test_fit_http.py`, `test_trust_switch.py`, `test_profile.py`, `test_password.py`.
  - Possibly one new shared test-support module.

Track: standard
UI class: none
