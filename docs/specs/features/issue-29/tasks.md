# Tasks for #29

### detect-rules
- Goal: Add the pure rules for the helper watch to `orchestrator/watch_detect.py`. They do no IO. Keep existing functions unchanged.
  - Constants: `HANG` and `STALL` 30 minutes, `UNHANDLED` 10 minutes, `FAILED` 15 minutes. A rule fires at exactly its limit.
  - `feature_slug(title) -> str | None`: the whole title must match `(#\d+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)`.
  - `parse_status(text) -> Report | None`, with `Report(kind, working, items)`:
    - Read the first line matching `STATUS <slug> issue=<N|none> state=<state>`, ignoring trailing spaces.
    - `Owner:` runs to `Items:`, `Coordination:` or `Next:`. A missing line, empty value or `none` lists nothing.
    - `kind` is `needs` when the state is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or Owner lists something. Otherwise it is `working` or `other`.
    - `working` is true whenever the state is `working`.
    - `items` are the numbers on the `Items:` line, as strings; `none` or a missing line gives none.
    - A non-string, no status line or an unknown state returns `None`.
  - `log_digest(previous, events) -> dict`, merging events with `seq` above `previous["cursor"]`. Times are integer milliseconds. The result is JSON-serializable and holds no message text.
    - `cursor`: highest `seq`. `turn_at`, `turn_seq`: newest `turn/completed`. `done_at`: newest one with `data.status == "completed"`.
    - `active_at`, `active_seq`: newest event, ignoring `client/turn/requested` unless `data.target.kind` is `new-turn` or `thread-start`.
    - `stopped`: a `manual-stop` interruption with no later `turn/started` (reuse `_is_manual_stop`).
    - `report`: parse each `agentMessage` as it arrives, so a turn split across reads works. At `turn/completed`, the last one of that turn becomes the report. A turn without one keeps the earlier report. Text without a status line gives `None`.
    - `spans`: `{item: [turn start, turn end]}` for the first completed turn listing each item. A `needs` report without items gets `t<turn_seq>`.
    - `heard`: `{senderThreadId: [createdAt]}` from `client/turn/requested`, the last 20 per sender.
    - `tokens`: every `wd-[0-9a-f]{12}` in the `data.input[].text` of `client/turn/requested`.
  - `token(work, subject, reason, key) -> str`: `wd-` plus 12 hex characters of SHA-256 over the four values.
  - `report_at(span, heard_times) -> int`: the earliest heard time inside the span, else the span's end.
  - Rules:
    - `hung_key(row, digest, now)`: status `active` or `starting`, no pending interaction, not stopped, `HANG` since `active_at`. Returns `seq:<active_seq>` or `None`.
    - `failed_key(failure, usable, now)`: `FAILED` since `failure.since` and usable. Returns `failure.key`.
    - `unhandled_items(report, times, done_at, now) -> list[str]`: for a `needs` report, the current items whose report time is `UNHANDLED` old and not earlier than `done_at`.
    - `stall_key(report, digest, held, now)`: report `None` or `working`, not held, not stopped, `STALL` since `turn_at` (else `active_at`). Returns `turn:<turn_seq>`.
- Files: orchestrator/watch_detect.py, orchestrator/test_watch_detect.py
- Depends: none
- Criteria: 8, 9, 10, 11, 12, 14
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-log.json (`$[*].seq`, `$[*].type`, `$[*].createdAt`, `$[*].data.status`, `$[*].data.reason`, `$[*].data.item.type`, `$[*].data.item.text`, `$[*].data.senderThreadId`, `$[*].data.target.kind`, `$[*].data.input[*].text`)
- Verification:
  - Existing evidence to reuse: orchestrator/test_watch_detect.py. Add tests only.
  - Failure or invariant to prove: identity of a held question survives rewording and reordering; a new question with the same wording differs; a message into a silent turn is not progress.
  - Minimal behavioral scenario: a table over each rule just below and at its limit; item spans across several turns and a turn split between two reads; a message sent mid-turn.
  - Real boundary / fixture required: the recorded `thread-log.json`.

### helper-pass
- Goal: Create `orchestrator/watch_helpers.py`. Use the `detect-rules` functions. It only reads bb and sends `thread tell`; it never stops, retries or replaces a thread.
  - `run_helpers(run, records, only=None) -> None`: `run` is `watchdog._Run`, `records` are all records, `only` limits the work processed. The caller holds the store lock. Append to `run.lines` and `run.errors`.
  - **Scope:** records not closed, not stopped, without a pending replacement. One paged `thread list --project <p> --include-hidden` per project (`_list_threads`). Helpers are rows whose parent is the record's chat, plus children of those with a `feature_slug`. Drop archived or deleted rows, ids any record names as its chat, and superseded ids. Do not read gate records.
  - **Reads:** for `active`, `starting`, `error`, idle orchestrators and idle `acp-antigravity` helpers, every tick run `thread log <id> --all`, adding `--after-seq <cursor>` after the first read. Never decide from timestamps whether to read. For `error` and idle Gemini, when status or cursor changed: `thread show`, the full log, `classify`, and `_note_gemini` with `save_providers`. Other idle helpers: no read. The receiving chat: only when something is due for it or a report needs handling. Do not advance a cursor after a failed read.
  - **Reasons, token subject and key, target:**
    - `hung`: thread, `hung_key`, parent.
    - `failed`: thread, `failed_key`, parent. Usable means `_confirmed_usable`; for an orchestrator, a non-empty `_usable(run.auto_only(run.available()), now)`.
    - `unhandled-report`: `work/slug` and item (the thread for a `t<seq>` item), receiving chat. Compute `report_at` once from the receiving chat's `heard` and store it by `work/slug` and item, so a replacement orchestrator keeps it.
    - `stalled`: thread, `stall_key`, receiving chat. Held when a child is `active`, `starting` or has a pending interaction; the orchestrator or a child has any `thread queue list` row or a non-array reply; the orchestrator has a pending interaction, a non-zero `activity` counter or a provider wait; or its `providerId` is not usable.
    - `record.get("waits", [])`: `{"id", "kind": "issue", "issue"}` is due as `wait-finished` when no record that is not closed holds the Issue, and goes to the receiving chat. `{"id", "kind": "providers", "thread", "role", "providers", "not_before"}` is due as `providers-back` when `not_before` passed and a listed provider is usable (a guessed Gemini reset does not count). It goes to `thread`, or the receiving chat when empty. Drop it if that thread is archived or gone. The wait id is the key.
    - A stopped thread is never reported or woken.
  - **Delivery, in this order:**
    1. Group by target; drop tokens already in the stored `sent`.
    2. Target row `idle`, not archived, not stopped, no pending interaction.
    3. Read the target's new log and `thread queue list` (`content[].text`). Mark any token found as sent and drop it, removing its wait. If a read fails, send nothing.
    4. `thread show` still `idle`; every `thread interactions list` row `resolved` or `interrupted`.
    5. `thread tell <target> --message-file -`.
    6. On success save `sent`, then remove sent waits and save the record, then `store.log_action(now, "wake", work, target)`.
    Any exception from step 5 saves nothing and adds an error; step 3 settles it next tick. A wait whose token is already sent is just removed.
  - **Message:** exactly these lines, with only the matching item lines:

    ```text
    [watchdog] Work <work>. Automatic check, not a message from the owner.
    Run `python -B -m orchestrator watch check`, then follow "Watchdog wake-ups" in docs/agents/PROCESS.md.
    - hung: <thread> [<token>]
    - failed: <thread> [<token>]
    - unhandled-report: <thread> (feature <slug>) [<token>] [<token>]
    - stalled: <thread> (feature <slug>) [<token>]
    - wait-finished: #<issue> [<token>]
    - providers-back: <thread> (role <role>) [<token>]
    ```

  - `verify_hung(bb, caller, project, thread, now) -> str | None`: read the row (`thread list --project <project> --thread <thread> --include-hidden --include-archived`), the full log and the interactions. Return `None` when hung by `hung_key`, else `not yours` (no row or another parent), `archived`, `not in a turn`, `waiting for the owner`, `stopped` or `recent progress`.
  - **State:** `run.store.root / "helpers.json"` via `_write_json`; missing or unreadable is empty. Store digests, failure kind, key and time, item report times and sent tokens. Prune threads only when `only` is `None` and every listing succeeded; drop `sent` and item times only for closed work.
  - **Errors and output:** guard each project, helper and target with `CALL_ERRORS`; unexpected shapes raise `RuntimeError`. Lines are `<work>: woke <thread> (<reasons>)`, or `would wake` with `run.dry_run`, which writes and sends nothing.
- Files: orchestrator/watch_helpers.py, orchestrator/test_watch_helpers.py
- Depends: detect-rules
- Criteria: 2, 3, 4, 7, 15, 16
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-list.json (`$[*].id`, `$[*].projectId`, `$[*].providerId`, `$[*].title`, `$[*].status`, `$[*].parentThreadId`, `$[*].archivedAt`, `$[*].deletedAt`, `$[*].hasPendingInteraction`, `$[*].activity.*`); docs/specs/features/issue-29/fixtures/thread-show.json (`$.thread.status`, `$.thread.providerId`, `$.thread.failedTurn.turnRequestId`); docs/specs/features/issue-29/fixtures/thread-log.json (`$[*]`); docs/specs/features/issue-29/fixtures/queue-list.json (`$[*].content[*].text`)
- Verification:
  - Existing evidence to reuse: `Base` and `FakeBB` in orchestrator/test_watchdog.py, extended in one subclass with `--after-seq`, queue, interactions, the extra row fields and a `tell` that lands in the target's log. Later cards import it.
  - Failure or invariant to prove: one token is accepted at most once and not lost, whatever fails.
  - Minimal behavioral scenario: a receiving chat, an orchestrator and two roles over repeated passes: each reason and stall hold, a busy target, a rejected `tell`, an accepted `tell` that raises, a crash before each state write, lost `helpers.json`, a new event with unchanged timestamps, one unreadable helper, excluded threads, and `verify_hung` after progress and replacement.
  - Real boundary / fixture required: recorded fixtures and a real temporary state folder.

### wire-and-waits
- Goal: Connect the pass and add commands in `orchestrator/watchdog.py`. Recovery of marked chats is unchanged.
  - In `_tick`, after the recovery loop and unless `treat_as_failed`, call `watch_helpers.run_helpers(run, store.load_records(), only=only)`, imported inside the function. A failure joins `run.errors`.
  - `_new_record` gains `"waits": []`. Waits survive a handover.
  - `watch wait --issue N`, under `store.lock`, marked receiving chat only (`_own_record`): another record that is not closed holds N: store once `{"id", "kind": "issue", "issue": N}`, print `waiting for #N`, exit `0`. Nobody holds N: store nothing, print `#N is not held; check it now`, exit `0`. Not the owner, being replaced, or its own record holds N: exit `5`.
  - `watch wait --providers <ids> --role <role>`: ids are a comma list from `ORDER`; role matches `[a-z][a-z-]*`. The caller is the receiving chat (`thread` empty) or a child of an open record's chat with a `feature_slug` (`thread` is the caller). Store `{"id", "kind": "providers", "thread", "role", "providers", "not_before"}`, replacing an entry for the same thread and role. `not_before` is `now + RETRY_UNKNOWN` if a listed provider already looks usable, else now. Print `waiting for providers: <ids>`. Other callers exit `5`.
  - `watch verify <thread>`: call `verify_hung` with `BB_THREAD_ID` and `BB_PROJECT_ID`. Print `hung <thread>` and exit `0`, or `not hung: <reason>` and exit `5`. Write nothing.
  - `watch outage` is unchanged.
- Files: orchestrator/watchdog.py, orchestrator/test_watch_waits.py
- Depends: helper-pass
- Criteria: 4, 5, 6, 13, 17
- Contracts: none
- Verification:
  - Existing evidence to reuse: existing watchdog, Telegram watchdog and parallel tests, unchanged; the harness from orchestrator/test_watch_helpers.py.
  - Failure or invariant to prove: recovery is unchanged, a healthy tree is silent, a provider wait wakes without any child thread and does not loop, and a resumed helper is not confirmed hung.
  - Minimal behavioral scenario: through `watch.main`, a healthy tick at exactly 200 rows; Issue wait while held, released and after a handover; provider wait by each kind of orchestrator before and after recovery; `verify` after progress; planted secrets searched in messages, output and state.
  - Real boundary / fixture required: real temporary state folder.

### rules-docs
- Goal: Replace every scheduled self-message with wake-up rules and document the watch. Keep the headings and phrases existing tests require.
  - **docs/agents/PROCESS.md:**
    - No chat schedules a message to itself while waiting.
    - Delete the `Check message` subsection and the queued check at 10 and 30 minutes. In the deferred-dialog rule, just end the turn. In replacement steps, read every feature orchestrator's status and each active helper's last log event once instead.
    - Status block: add `Items: <numbers or none>` after `Owner:`. An item is anything the receiving chat must act on or pass on (question, something to show, order request, completion, cancellation, blocker). It keeps its number however worded or ordered; a new thing takes the next number; numbers are never reused in a feature, also after a replacement, which keeps the `feature: <slug>` title.
    - `wait`: keep the scheduled helper retry, drop the self-message. `resume`: retry once and end the turn.
    - When no allowed provider can start a helper: `watch wait --providers <ids> --role <role>` and end the turn, after `watch outage` when all are unavailable. Feature orchestrators may run `watch wait --providers`; they still never run `watch mark` or `watch done`.
    - Another chat's change: `watch wait --issue N`.
    - A `[watchdog]` message is never an owner answer or approval.
    - List `watch wait` and `watch verify` with their exit codes.
    - Add `Watchdog wake-ups`: on every wake-up read the latest status of each idle feature orchestrator; before acting on a helper confirm with `bb thread show` that it is still your child, not archived and in the reported state. Then:

      | Reason | Action |
      | --- | --- |
      | `hung` | Run `watch verify <thread>`. Only on `hung`, stop it and retry once. The second time, switch. |
      | `failed` | Run `watch diagnose` and follow it. Leave a queued retry that is not yet due. |
      | `unhandled-report` | Read its output and handle every item. |
      | `stalled` | Tell it once to continue or report. If it stalls again, switch. |
      | `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner nobody is working on it. |
      | `providers-back` | Start the role that could not start. |

  - **docs/agents/BB.md** and **.bb/skills/eb-workflow/SKILL.md:** remove self-message and check-message wording and point to the same rules.
  - **docs/agents/WATCHDOG.md:** what is watched (hung helpers, stalled and unhandled orchestrators, stuck failures, finished waits, returned providers); the times 30, 30, 10 and 15 minutes; the script only sends a message. Not covered: a receiving chat hung in a turn, log entries without progress, GitHub or pull request state, reminders queued before this change, recovery while bb or the laptop is off. A silent command over 30 minutes is reported. Document `wait`, `verify` and `helpers.json`. Remove the statements that role threads, orchestrators and unproductive threads are not covered.
  - **orchestrator/test_parallel_rules.py:** remove only the `"--send-at"` needle.
  - **Pending live:** that a send from the automation starts a turn and shows in the target's log or queue.
- Files: docs/agents/PROCESS.md, docs/agents/BB.md, .bb/skills/eb-workflow/SKILL.md, docs/agents/WATCHDOG.md, orchestrator/test_parallel_rules.py, orchestrator/test_watchdog_rules.py
- Depends: none
- Criteria: 1, 18, 19, 20
- Contracts: none
- Verification:
  - Existing evidence to reuse: orchestrator/test_parallel_rules.py, test_watchdog_rules.py and test_owner_rules.py.
  - Failure or invariant to prove: no rule file still asks a chat to message itself; scheduled helper retries stay.
  - Minimal behavioral scenario: extend test_watchdog_rules.py to reject `tell "$BB_THREAD_ID" --send-at` and self-check wording, and to require each reason's action, `Items:`, the commands and the guide's times and limits.
  - Real boundary / fixture required: none
