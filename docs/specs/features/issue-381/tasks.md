### paid-keys-run
- Goal: Add a standard-library-only command (Python 3.11+): `python -B -m orchestrator paid-keys run --task ID [--estimate USD --cap USD] [--max-usd 0.5] -- <command> [args...]`. In `orchestrator/paid_keys.py` expose `run(argv, *, environ=None, state=None, fetch=None, spawn=None, sleep=None) -> int`; `orchestrator/__main__.py` sends `paid-keys` and the remaining arguments to it, as for `watch`, loading the module only then. `fetch(key) -> (status, data)` calls `GET https://openrouter.ai/api/v1/key` with a timeout. `spawn(argv, env)` starts the command (resolve it with `shutil.which`) and returns an object with `poll()` and `stop()`; `stop()` ends the whole process tree (`taskkill /T /F` on Windows, a process group elsewhere). `state` defaults to `.runtime/paid/` under `watchdog.main_checkout()`. Never print a key, part of a key, a raw response or an exception message, only the exception type.
  - **Ledger:** one JSON file in `state` with `last_usage`, `last_task` and per task `estimate`, `cap`, `spent`, written atomically. Missing means new; present but unreadable or invalid exits `2`.
  - **Reconcile:** read the key's `usage`, add its growth since `last_usage` to `last_task`'s `spent`, save the new `last_usage`. A lower `usage` means the key was replaced: take it as the baseline and add nothing. If usage cannot be read, leave the ledger unchanged.
  - **Order:**
    1. Take an exclusive operating-system lock (reuse the watchdog's `_exclusive`; busy exits `1`), held until the command ends.
    2. Read `EB_DEV_OPENROUTER_API_KEY`. Accept it only if `is_management_key` is false, `limit` is a number no higher than `--max-usd`, `limit_reset` is `daily` and `byok_usage` is 0.
    3. Reconcile.
    4. A task id is lowercase letters, digits and hyphens. A new task needs `0 < estimate <= cap`. For a recorded task, omitted or equal values are fine and different ones are refused.
    5. Refuse if `spent >= cap` or `max(estimate - spent, 0) > limit_remaining`. Print the estimate, the remainder, the 00:00 UTC reset and the daily limit needed (`limit - limit_remaining + unspent estimate`). Record no new task.
    6. Save the task and `last_task`, then spawn with `OPENROUTER_API_KEY` set only in the child's environment.
    7. Every 5 seconds reconcile. When `spent >= cap`, stop the tree and exit `3`. If usage cannot be read, stop the tree and exit `2`.
    8. After the child ends, sleep 5 seconds, reconcile and print spent, cap, estimate, limit and remainder.
  - **Exit:** the child's code; `1` refused (nothing started); `2` not verifiable; `3` stopped at the cap.
- Files: `orchestrator/paid_keys.py`, `orchestrator/test_paid_keys.py`, `orchestrator/__main__.py`
- Depends: none
- Criteria: 1, 2, 5, 6, 7
- Tests: In `orchestrator/test_paid_keys.py`, offline, with faked `fetch`, `spawn` and `sleep` and a temporary `state`:
  - a capped daily key starts the command with the key only in the child; no limit, too high a limit, non-daily reset, management key and own-provider spend are refused;
  - estimate and cap are recorded before the start and cannot be changed; work that does not fit starts nothing and prints the amounts;
  - the command is stopped at the cap and later runs are refused;
  - **interruption and resume:** usage becomes unreadable after a paid call, the run exits `2`; while still unreadable nothing starts; once readable, the outstanding spend is added to the task before the next command and counts toward its cap, also when the next run is for another task;
  - a damaged ledger exits `2`, and no key appears in any output.

### paid-results-saved
- Goal: Keep paid results when `score()` in `docs/product/decider/pilot.py` is interrupted by a refused call or a stopped process. Write each row to `scores.partial.csv` next to `scores.csv` and flush it before the next call. On start, skip the product and thread pairs already in that file. Only when every pair is done, replace `scores.csv` with it. Keep the output columns and other commands unchanged, and update the module docstring.
- Files: `docs/product/decider/pilot.py`, `orchestrator/test_paid_results.py`
- Depends: none
- Criteria: 8
- Tests: In `orchestrator/test_paid_results.py`, load the script by path, offline, with faked requests and temporary input and output paths: after a refusal the earlier rows are on disk and `scores.csv` is unchanged; the next run requests only the missing pairs and completes `scores.csv`.

### paid-keys-guide
- Goal: Create `docs/agents/PAID_SERVICES.md` with the sections "What is guaranteed", "Services", "Saving results", "Agent rules", "Owner's one-time list" and "One-time acceptance checks", taking their content from the sections of the same names in `docs/specs/features/issue-381/plan.md`, with the documentation links. Say that these checks are still pending. Write the owner list in short plain words and keep its order: old keys revoked, organization funded, temporary key tested and revoked, only then the 0.50 USD development key. State that 0.50 USD is a fuse and not an exact ceiling, that the development balance is the bound and that task caps are enforced by the team's command.
  - The command is `python -B -m orchestrator paid-keys run --task ID [--estimate USD --cap USD] -- <command>`; agents use it for every paid call and never assign the key variable in their own shell.
  - Add a short "Paid services" section to `AGENTS.md` with the agent rules and a link.
  - In `docs/infra/server.md`: live keys are new keys typed straight into the server at first setup and not kept on the laptop or in the browser; no unattended SSH or AWS sign-in stays on the laptop; add the refused-SSH check to the live checklist.
  - Add a `docs/HANDOFF.md` row for #381 with pending owner actions and checks.
  - Public files hold no key values, personal paths, addresses or account names.
- Files: `docs/agents/PAID_SERVICES.md`, `AGENTS.md`, `docs/infra/server.md`, `docs/HANDOFF.md`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8
- Tests: none; review the text against the criteria
