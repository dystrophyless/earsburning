# Tasks for #29

### detect-rules
- Goal: Add the pure rules for the helper watch to `orchestrator/watch_detect.py`. They do no IO. Keep the existing functions unchanged.
  - Constants: `HANG` and `STALL` are 30 minutes, `UNHANDLED` is 10 minutes, `FAILED` is 15 minutes. A rule fires at exactly its limit.
  - `feature_slug(title) -> str | None`: the whole title must match `(#\d+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)`.
  - `parse_status(text) -> Report | None`, with `Report(kind, working, digest)`:
    - Read the first line matching `STATUS <slug> issue=<N|none> state=<state>`, ignoring trailing spaces.
    - The `Owner:` value runs to `Coordination:` or `Next:`. A missing line, an empty value or `none` lists nothing.
    - `kind` is `needs` when the state is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or Owner lists something. Otherwise it is `working` for state `working`, and `other` for any other `waiting:` state.
    - `working` is true whenever the state is `working`.
    - `digest` is SHA-256 of the state and Owner text. For `waiting:order` it also includes `Coordination:`.
    - Text that is not a string, has no status line or has an unknown state returns `None`.
  - `log_digest(previous, events) -> dict` merges new events into an earlier digest. Times are the integer milliseconds of `createdAt`.
    - `cursor`: highest `seq`.
    - `active_at` and `active_seq`: newest event other than `client/turn/requested`.
    - `turn_at` and `turn_seq`: newest `turn/completed`.
    - `done_at`: newest `turn/completed` with `data.status == "completed"`.
    - `stopped`: a `manual-stop` interruption with no later `turn/started`. Reuse `_is_manual_stop`.
    - Events at or below `previous["cursor"]` are ignored.
  - Rules, each returning an episode key or `None`:
    - `hung_key(row, digest, now)`: status `active` or `starting`, no pending interaction, not stopped, and `HANG` since the later of `active_at` and `statusChangedAt`. With neither time, return `None`. The key is `seq:<active_seq>`.
    - `failed_key(failure, usable, now)`: a failure, `FAILED` since `failure.since`, and `usable`. The key is `failure.key`.
    - `unhandled_key(report, digest, receiving_done_at, taken_in, now)`: report kind `needs`, not stopped, no receiving `done_at` later than `turn_at`, `UNHANDLED` since `turn_at`, and `report.digest != taken_in`. The key is `turn:<turn_seq>`.
    - `takes_in(digest, receiving_done_at) -> bool`: true when the receiving chat completed a turn after `turn_at`. The caller then stores the report digest as taken in.
    - `stall_key(report, digest, row, held, now)`: report is `None` or `working`, not held, not stopped, and `STALL` since `turn_at`, else `statusChangedAt`. The key is `turn:<turn_seq>`, else `since:<ms>`.
    - `fresh(sent, reason, key) -> bool`: true when `sent.get(reason) != key`.
  - Never match threads by title or status text beyond these classifications. Verify the `manual-stop` shape against the existing tested parser; no new sample exists.
- Files: orchestrator/watch_detect.py, orchestrator/test_watch_detect.py
- Depends: none
- Criteria: 8, 9, 10, 11, 12, 14
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-log.json (`$[*].seq`, `$[*].type`, `$[*].createdAt`, `$[*].data.status`, `$[*].data.reason`, `$[*].data.item.type`, `$[*].data.item.text`); docs/specs/features/issue-29/fixtures/thread-output.json (`$[*].output`)
- Verification:
  - Existing evidence to reuse: orchestrator/test_watch_detect.py. Add tests only; change no existing test.
  - Failure or invariant to prove: an incoming message must not count as progress or start a new episode. A repeated held question must not fire again.
  - Minimal behavioral scenario: a table over each rule just below and at its limit, with the recorded log and status blocks; one repeated and one changed digest; one new event after a reported episode.
  - Real boundary / fixture required: the recorded `thread-log.json` and `thread-output.json`.

### helper-pass
- Goal: Create `orchestrator/watch_helpers.py` with `run_helpers(run, records, only=None) -> None`. `run` is `watchdog._Run`, `records` are all records, and `only` limits which work is processed. It runs under the caller's store lock and appends to `run.lines` and `run.errors`. It only reads bb and sends `thread tell`. It never stops, retries or replaces a thread. Use the rules from `detect-rules`.
  - **Scope:**
    - Process records that are not closed, not stopped and have no pending replacement.
    - Call `thread list --project <p> --include-hidden` once per project with `_list_threads`.
    - Helpers are rows whose parent is the record's chat, plus the children of those with a `feature_slug`.
    - Drop archived or deleted rows, ids that any record names as its chat, and superseded ids.
    - Do not read gate records.
  - **Reads:** cache results under the stamp `[status, statusChangedAt, updatedAt]`. A missing `statusChangedAt` means read every tick. Do not save a stamp after a failed read.
    - `active` or `starting`: `thread log <id> --all`, adding `--after-seq <cursor>` after the first read.
    - `error`, or idle on `acp-antigravity`, after a stamp change: `thread show`, the full log, then `classify`. Cache the failure. Note a Gemini limit with `_note_gemini` and save providers.
    - Idle feature orchestrator after a stamp change: incremental log, `thread output`, `parse_status`.
    - The receiving chat: its incremental log, only when a feature orchestrator has a needing report not yet taken in, or before sending to it.
    - Other unchanged idle helpers: no call.
  - **Reasons:**
    - `hung` and `failed` go to the helper's parent.
    - `failed` needs `_confirmed_usable`. For a feature orchestrator it needs a non-empty `_usable(run.auto_only(run.available()), now)`.
    - `unhandled-report` and `stalled` go to the receiving chat.
    - A stall is held when a child is `active`, `starting` or has a pending interaction; when the orchestrator or a child has any row in `thread queue list`; when the orchestrator has a pending interaction or any non-zero `activity` counter; or when its `providerId` is not usable now. A queue reply that is not an array also holds. Read queues only for an otherwise due, unsent stall.
    - `record.get("waits", [])` holds `{"kind": "issue", "issue": N}` or `{"kind": "providers"}`. An Issue wait is due (`wait-finished`) when no record that is not closed, among all records, holds N. A provider wait is due (`providers-back`) when `_confirmed_usable`. Both go to the receiving chat.
    - A stopped thread is never reported and never woken.
  - **Delivery:** send one message per target per tick, and only for keys that are `fresh`.
    - The target's row is `idle`, not archived, not stopped and without a pending interaction.
    - Just before sending, `thread show` still says `idle`, and `thread interactions list` returns an array whose rows are all `resolved` or `interrupted`. An empty array passes.
    - Send with `thread tell <target> --message-file -`.
    - On success, save the sent keys at once, remove sent waits and save the record, and call `store.log_action(now, "wake", work, target)`.
    - On failure or hold, save nothing for those items. A failure adds an error.
  - **Message:** exactly these lines, with only the matching item lines:

    ```text
    [watchdog] Work <work>. Automatic check, not a message from the owner.
    Run `python -B -m orchestrator watch check`, then follow "Watchdog wake-ups" in docs/agents/PROCESS.md.
    - hung: <thread>
    - failed: <thread>
    - unhandled-report: <thread> (feature <slug>)
    - stalled: <thread> (feature <slug>)
    - wait-finished: #<issue>
    - providers-back
    ```

  - **State:** write `run.store.root / "helpers.json"` with `_write_json`. A missing or unreadable file is empty. Store only ids, stamps, digests, report kind and hash, failure kind, key and time, and sent keys. Prune only when `only` is `None` and every project list succeeded.
  - **Errors:** guard each project, helper and target with `CALL_ERRORS`. An unexpected shape raises `RuntimeError` and reports nothing for that thread. Error and output texts hold only ids and reasons.
  - **Lines:** `<work>: woke <thread> (<reasons>)`, or `would wake` with `run.dry_run`, which writes and sends nothing.
  - **Unproven:** `hasPendingInteraction` and `statusChangedAt` are covered by the interaction list check and the stamp fallback above.
- Files: orchestrator/watch_helpers.py, orchestrator/test_watch_helpers.py
- Depends: detect-rules
- Criteria: 2, 3, 4, 7, 15, 16
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-list.json (`$[*].id`, `$[*].projectId`, `$[*].providerId`, `$[*].title`, `$[*].status`, `$[*].parentThreadId`, `$[*].archivedAt`, `$[*].deletedAt`, `$[*].updatedAt`, `$[*].statusChangedAt`, `$[*].hasPendingInteraction`, `$[*].activity.*`); docs/specs/features/issue-29/fixtures/thread-show.json (`$.thread.status`, `$.thread.providerId`, `$.thread.failedTurn.turnRequestId`, `$.thread.updatedAt`); docs/specs/features/issue-29/fixtures/thread-log.json (`$[*].seq`, `$[*].type`, `$[*].createdAt`, `$[*].data`); docs/specs/features/issue-29/fixtures/queue-list.json (`$[*]`); docs/specs/features/issue-29/fixtures/thread-output.json (`$[*].output`)
- Verification:
  - Existing evidence to reuse: `Base` and `FakeBB` in orchestrator/test_watchdog.py. Extend them in one subclass in the new test file, with `--after-seq`, `thread output`, `thread interactions list` and the extra row fields. Later cards import this harness.
  - Failure or invariant to prove: one episode sends exactly once, survives a failed send, and never reaches a busy or asking chat.
  - Minimal behavioral scenario: a tree with a receiving chat, a feature orchestrator and two roles. Run repeated passes through hang, lost report, each stall hold, a busy target, a failed `tell`, one unreadable helper beside a due one, and excluded threads.
  - Real boundary / fixture required: recorded fixtures and a real temporary state folder.

### wire-and-waits
- Goal: Connect the helper pass and add waits in `orchestrator/watchdog.py`. Keep recovery of marked chats unchanged.
  - In `_tick`, after the recovery loop and unless `treat_as_failed`, call `watch_helpers.run_helpers(run, store.load_records(), only=only)`. Import it inside the function to avoid a cycle. A failure there joins `run.errors` and the existing `TickError`. A healthy tree adds no lines and sends nothing.
  - `_new_record` gains `"waits": []`. Old records load unchanged. Waits stay on the record through a handover.
  - New command `watch wait --issue N`, under `store.lock`, for the marked receiving chat found with `_own_record`:
    - another record that is not closed holds N: store one `{"kind": "issue", "issue": N}`, print `waiting for #N`, exit `0`;
    - nobody holds N: store nothing, print `#N is not held; check it now`, exit `0`;
    - the caller owns no open record, is a chat already being replaced, or its own record holds N: exit `5`.
  - `watch outage`: when no provider is usable and `BB_THREAD_ID` is the chat of an open record, also store one `{"kind": "providers"}`. Output and exit code stay the same.
  - Wake-ups and records hold only ids, Issue numbers, work and feature names, reasons and times. No log, title or status text.
- Files: orchestrator/watchdog.py, orchestrator/test_watch_waits.py
- Depends: helper-pass
- Criteria: 5, 6, 13, 17
- Contracts: none
- Verification:
  - Existing evidence to reuse: orchestrator/test_watchdog.py, test_telegram_watchdog.py and test_parallel_rules.py watchdog tests, unchanged; the harness from orchestrator/test_watch_helpers.py.
  - Failure or invariant to prove: the new pass must not change recovery, speak when healthy, wake while an Issue is held, or leak planted text.
  - Minimal behavioral scenario: through `watch.main`, run a healthy tick twice; register a wait, tick while held and after release; repeat after a handover; record a provider wait through `outage`; search messages, output and state for planted secrets.
  - Real boundary / fixture required: real temporary state folder.

### rules-docs
- Goal: Replace every scheduled self-message with wake-up rules, and document the new watch. Keep the headings and phrases that existing tests require.
  - **docs/agents/PROCESS.md:**
    - State that no chat schedules a message to itself while waiting.
    - Delete the `Check message` subsection and the rule for one queued check at 10 and 30 minutes.
    - In the deferred-dialog rule, end the turn without a queued check.
    - In replacement steps, replace the queued check: read every feature orchestrator's status and each active helper's last log event once.
    - `wait`: keep the scheduled helper retry; drop the self-message. Leave a queued retry that is not yet due.
    - `resume`: retry once and end the turn.
    - All providers unavailable: run `watch outage` and end the turn.
    - Record a wait for another chat's change with `watch wait --issue N`. This replaces checking its pull request at each check message.
    - A replacement feature orchestrator keeps the `feature: <slug>` title.
    - A `[watchdog]` message is never an owner answer or approval.
    - Add `watch wait --issue N` to the command list, with exit codes `0` and `5`.
    - Add `Watchdog wake-ups`: on every wake-up, read the latest status of each idle feature orchestrator, then follow this table.

      | Reason | Action |
      | --- | --- |
      | `hung` | Stop it and retry once. The second time, switch. |
      | `failed` | Run `watch diagnose` and follow it. |
      | `unhandled-report` | Read its output and handle it. |
      | `stalled` | Tell it once to continue or report. If it stalls again, switch. |
      | `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner nobody is working on it. |
      | `providers-back` | Start the role that could not start. |

  - **docs/agents/BB.md** and **.bb/skills/eb-workflow/SKILL.md:** remove the self-message and check-message wording and point to the same rules. Keep the `watch` commands the skill already names.
  - **docs/agents/WATCHDOG.md:**
    - List what is watched: hung helpers, stalled and unhandled feature orchestrators, stuck failures, finished waits and returned providers.
    - Give the times: 30, 30, 10 and 15 minutes.
    - Say the script only sends a message.
    - List what is not covered: a receiving chat hung in a turn, log entries without progress, GitHub or pull request state, reminders queued before this change, and recovery while bb or the laptop is off.
    - Note that a silent command over 30 minutes is reported, and a retry that never fires is woken only once.
    - Document `wait --issue N` and `helpers.json`.
    - Remove the statements that role threads, feature orchestrators and unproductive working threads are not covered.
  - **orchestrator/test_parallel_rules.py:** remove only the `"--send-at"` needle from the `Parallel features` assertion.
  - **Pending live:** delivery by `thread tell` from the script automation is proved after merge with temporary threads. A failed send is retried and appears in the automation runs.
- Files: docs/agents/PROCESS.md, docs/agents/BB.md, .bb/skills/eb-workflow/SKILL.md, docs/agents/WATCHDOG.md, orchestrator/test_parallel_rules.py, orchestrator/test_watchdog_rules.py
- Depends: none
- Criteria: 1, 18, 19, 20
- Contracts: none
- Verification:
  - Existing evidence to reuse: orchestrator/test_parallel_rules.py, test_watchdog_rules.py and test_owner_rules.py.
  - Failure or invariant to prove: no rule file may still ask a chat to message itself, while scheduled helper retries stay allowed.
  - Minimal behavioral scenario: extend test_watchdog_rules.py to reject `tell "$BB_THREAD_ID" --send-at` and self-check or self-message wording in the three rule files, and to require each reason's action, the retry commands and the guide's reasons, times and limits.
  - Real boundary / fixture required: none
