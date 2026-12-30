# Tasks for #29

### detect-rules
- Goal: Add the pure rules for the helper watch to `orchestrator/watch_detect.py`. They do no IO. Keep existing functions (`classify`, `usable_at`, `decide`, `quota_warning`) and `Failure.key` unchanged.
  - Constants: `HANG` and `STALL` 30 minutes, `UNHANDLED` 10 minutes, `FAILED` 15 minutes. A rule fires at exactly its limit.
  - `feature_slug(title) -> str | None`: the whole title must match `(#\d+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)`.
  - `parse_status(text) -> Report | None`, with `Report(kind, working, items)`:
    - Read the first line matching `STATUS <slug> issue=<N|none> state=<state>`, ignoring trailing spaces.
    - `Owner:` runs to `Items:`, `Coordination:` or `Next:`. A missing line, empty value or `none` lists nothing.
    - `kind` is `needs` when the state is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or Owner lists something. Otherwise it is `working` or `other`.
    - `working` is true whenever the state is `working`.
    - `items` are the numbers on the `Items:` line, as strings; `none` or a missing line gives none.
    - A non-string, no status line or an unknown state returns `None`.
  - `queue_state(row) -> str`: `"terminal"` when `row` is a dict and either `row.get("state") == "failed_exhausted"` or `(isinstance(row.get("waitingOn"), dict) and row["waitingOn"].get("kind") == "superseded")`. Otherwise `"live"` (covers `queued`, `scheduled`, `waiting`, `failed_retrying`, `claimed`, unknown or missing `state`, and non-dict rows).
  - `tell_outcome(reply) -> str`: `"dispatched"` when `reply` is a dict with `reply.get("delivery") == "sent"` and `_is_int(reply.get("messageSequence"))`; `"pending"` when `reply` is a dict with `reply.get("delivery") == "queued"`; else `"uncertain"`.
  - `log_digest(previous, events) -> dict`, merging events with `seq` above `previous["cursor"]`. Times are integer milliseconds. The result is JSON-serializable and holds no message text.
    - `cursor`: highest `seq`. `turn_at`, `turn_seq`: newest `turn/completed` (`turn_seq` defaults to `-1`). `done_at`: newest one with `data.status == "completed"`.
    - `turn_start_seq`: highest `seq` of `turn/started` (default `-1`). `error_seq`: highest `seq` of `provider/error` or `system/error` (default `-1`). `stop_seq`: highest `seq` of `_is_manual_stop(event)` (default `-1`).
    - `active_at`, `active_seq`: newest event, ignoring `client/turn/requested` unless `data.target.kind` is `new-turn` or `thread-start`.
    - `report`: parse each `agentMessage` as it arrives, so a turn split across reads works. At `turn/completed`, the last one of that turn becomes the report. A turn without one keeps the earlier report. Text without a status line gives `None`.
    - `spans`: `{item: [turn start, turn end]}` for the first completed turn listing each item. A `needs` report without items gets `t<turn_seq>`.
    - `heard`: `{senderThreadId: [createdAt]}` from `client/turn/requested`, the last 20 per sender.
    - `tokens`: every `wd-[0-9a-f]{12}` in the `data.input[].text` of `client/turn/requested`.
  - `manually_stopped(digest) -> bool`: `digest["stop_seq"] > max(digest["turn_start_seq"], digest["error_seq"])`. Never used to gate `failed` (which uses `classify`).
  - `failed_episode_key(failure, digest) -> str`: `f"{failure.key}|err:{digest['error_seq']}|start:{digest['turn_start_seq']}|done:{digest['turn_seq']}"`.
  - `token(work, subject, reason, key) -> str`: `wd-` plus 12 hex characters of SHA-256 over the four values.
  - `report_at(span, heard_times) -> int`: the earliest heard time inside the span, else the span's end.
  - Rules:
    - `hung_key(row, digest, now)`: status `active` or `starting`, no pending interaction, not `manually_stopped(digest)`, `HANG` since `active_at`. Returns `f"seq:{active_seq}"` or `None`.
    - `failed_key(failure, digest, usable, now)`: `FAILED` since `failure.since` and usable. Returns `failed_episode_key(failure, digest)` or `None`.
    - `unhandled_items(report, times, done_at, now) -> list[str]`: for a `needs` report, the current items whose report time is `UNHANDLED` old and not earlier than `done_at`.
    - `stall_key(report, digest, held, now)`: report `None` or `working`, not held, not `manually_stopped(digest)`, `STALL` since `turn_at` (else `active_at`). Returns `f"turn:{turn_seq}"` if `turn_seq >= 0`, else `f"seq:{active_seq}"`.
- Files: orchestrator/watch_detect.py, orchestrator/test_watch_detect.py
- Depends: none
- Criteria: 8, 9, 10, 11, 12, 14
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-log.json (`$[*].seq`, `$[*].type`, `$[*].createdAt`, `$[*].data.status`, `$[*].data.reason`, `$[*].data.item.type`, `$[*].data.item.text`, `$[*].data.senderThreadId`, `$[*].data.target.kind`, `$[*].data.input[*].text`); docs/specs/features/issue-29/fixtures/queue-list.json (`$[*].state`, `$[*].waitingOn.kind`)
- Verification:
  - Existing evidence to reuse: orchestrator/test_watch_detect.py. Add tests only; keep all existing assertions unchanged.
  - Failure or invariant to prove: identity of a held question survives rewording and reordering; a new question with the same wording differs; a message into a silent turn is not progress; a `provider/error` after a `manual-stop` without `turn/started` is not suppressed; distinct failure attempts with the same `turnRequestId` get distinct `failed_key` values while unrelated events keep the same key; unknown queue state is `live` and non-integer `messageSequence` is `uncertain`.
  - Minimal behavioral scenario: a table over each rule just below and at its limit; item spans across several turns and a turn split between two reads; a message sent mid-turn; both `manual-stop` / `provider/error` orders; two failures sharing `req-1` (with and without `turn/started`, and with unchanged timestamps); `queue_state` and `tell_outcome` tables including unknown shapes.
  - Real boundary / fixture required: the recorded `thread-log.json` and `queue-list.json`.

### helper-pass
- Goal: Create `orchestrator/watch_helpers.py`. Use the `detect-rules` functions. It only reads bb, sends `thread tell`, and performs best-effort `thread queue delete` of terminal `[watchdog]` rows; it never stops, retries or replaces a thread.
  - `run_helpers(run, records, only=None) -> None`: `run` is `watchdog._Run`, `records` are all records, `only` limits the work processed. The caller holds the store lock. Append to `run.lines` and `run.errors`.
  - **Scope:** records not closed, not stopped, without a pending replacement. One paged `thread list --project <p> --include-hidden` per project (`_list_threads`). Helpers are rows whose parent is the record's chat, plus children of those with a `feature_slug`. Drop archived or deleted rows, ids any record names as its chat, and superseded ids. Do not read gate records.
  - **Reads:** for `active`, `starting`, `error`, idle orchestrators and idle `acp-antigravity` helpers, every tick run `thread log <id> --all`, adding `--after-seq <cursor>` after the first read. Never decide from timestamps whether to read. For `error` and idle Gemini, when status or cursor changed: `thread show`, the full log, `classify`, and `_note_gemini` with `save_providers`. Other idle helpers: no read. The receiving chat: only when something is due for it or a report needs handling. Do not advance a cursor after a failed read.
  - **Reasons, token subject and key, target:**
    - `hung`: thread, `hung_key`, parent.
    - `failed`: thread, `failed_key(failure, digest, usable, now)`, parent. Do **not** filter `failed` by `manually_stopped(digest)` — `classify(thread, events)` owns manual-stop suppression for `failed`. Usable means `_confirmed_usable`; for an orchestrator, a non-empty `_usable(run.auto_only(run.available()), now)`.
    - `unhandled-report`: `work/slug` and item (the thread for a `t<seq>` item), receiving chat. Skip if `manually_stopped(digest)`. Compute `report_at` once from the receiving chat's `heard` and store it by `work/slug` and item, so a replacement orchestrator keeps it.
    - `stalled`: thread, `stall_key`, receiving chat. Held when a child is `active`, `starting` or has a pending interaction; the orchestrator or a child has a non-array `thread queue list` reply or any row with `queue_state(row) == "live"`; or the orchestrator has a pending interaction, a non-zero `activity` counter, or a recorded provider wait (`wait["thread"] == orchestrator_id`). Do **not** hold a stall just because the orchestrator's own provider is unavailable when no provider wait is recorded.
    - `record.get("waits", [])`: `{"id", "kind": "issue", "issue"}` is due as `wait-finished` when no record that is not closed holds the Issue, and goes to the receiving chat. `{"id", "kind": "providers", "thread", "role", "key", "providers", "not_before"}` is due as `providers-back` when `not_before` passed and a listed provider is usable (a guessed Gemini reset does not count). It goes to `thread`, or the receiving chat when empty. Drop it if `thread` is archived or gone; skip sending if `thread` is a feature orchestrator and `manually_stopped(digest)`. The wait id is the token key.
  - **Delivery, in this order:**
    1. Group by target. For tokens already in stored `sent`, remove any matching waits from `record["waits"]` (saving the record) and drop the token.
    2. Target row `idle`, not archived, not `manually_stopped` (for a feature orchestrator), no pending interaction.
    3. Read the target's new log and `thread queue list` (`id`, `state`, `waitingOn.kind`, `content[].text`). If either read fails, send nothing.
       - Token found in the target's log: **dispatched** — save to `sent`, remove matching waits and save the record, `store.log_action(now, "wake", work, target)`, and drop it.
       - Token found in any `live` queue row (`queue_state(row) == "live"`): **pending** — do not save to `sent`, preserve waits, silently drop it from this send.
       - Any `terminal` queue row whose text starts with `[watchdog]` and contains a token in this batch: best-effort `thread queue delete <target> <row["id"]>` (record failure in `run.errors`, do not block resend).
    4. If nothing remains to send, stop for this target. Otherwise verify `thread show` still says `idle`; every `thread interactions list` row `resolved` or `interrupted`.
    5. Call `thread tell <target> --message-file -` and classify with `tell_outcome(reply)`.
       - `dispatched` (`delivery == "sent"` and integer `messageSequence`): save tokens to `sent`, then remove matching waits and save the record, then `store.log_action(now, "wake", work, target)`, append `<work>: woke <target> (<reasons>)`.
       - `pending` (`delivery == "queued"`): write nothing, preserve waits, append `<work>: queued <target> (<reasons>)`.
       - `uncertain` (anything else, or exception): write nothing, preserve waits, add an error to `run.errors` if it raised or returned an unexpected shape. Step 3 reconciles it next tick.
  - **Message:** exactly these lines, with only the matching item lines (omit `, for <key>` only if an old-shape wait has empty `key`):

    ```text
    [watchdog] Work <work>. Automatic check, not a message from the owner.
    Run `python -B -m orchestrator watch check`, then follow "Watchdog wake-ups" in docs/agents/PROCESS.md.
    - hung: <thread> [<token>]
    - failed: <thread> [<token>]
    - unhandled-report: <thread> (feature <slug>) [<token>] [<token>]
    - stalled: <thread> (feature <slug>) [<token>]
    - wait-finished: #<issue> [<token>]
    - providers-back: <target> (role <role>, for <key>) [<token>]
    ```

  - `verify_hung(bb, caller, project, thread, now) -> str | None`: read the row (`thread list --project <project> --thread <thread> --include-hidden --include-archived`), the full log and the interactions. Return `None` when hung by `hung_key`, else `not yours` (no row or another parent), `archived`, `not in a turn`, `waiting for the owner`, `stopped` or `recent progress`.
  - **State:** `run.store.root / "helpers.json"` via `_write_json`; missing or unreadable is empty. Store digests, failure kind, `failed_episode_key` and time, item report times and dispatched tokens (`sent`). Prune threads only when `only` is `None` and every listing succeeded; drop `sent` and item times only for closed work.
  - **Errors and output:** guard each project, helper and target with `CALL_ERRORS`; unexpected shapes raise `RuntimeError`. With `run.dry_run`, print `would wake` and write and send nothing.
- Files: orchestrator/watch_helpers.py, orchestrator/test_watch_helpers.py
- Depends: detect-rules
- Criteria: 2, 3, 4, 6, 7, 9, 12, 14, 15, 16
- Contracts: docs/specs/features/issue-29/contracts.md; docs/specs/features/issue-29/fixtures/thread-list.json (`$[*].id`, `$[*].projectId`, `$[*].providerId`, `$[*].title`, `$[*].status`, `$[*].parentThreadId`, `$[*].archivedAt`, `$[*].deletedAt`, `$[*].hasPendingInteraction`, `$[*].activity.*`); docs/specs/features/issue-29/fixtures/thread-show.json (`$.thread.status`, `$.thread.providerId`, `$.thread.failedTurn.turnRequestId`); docs/specs/features/issue-29/fixtures/thread-log.json (`$[*]`); docs/specs/features/issue-29/fixtures/queue-list.json (`$[*].id`, `$[*].state`, `$[*].waitingOn.kind`, `$[*].content[*].text`)
- Verification:
  - Existing evidence to reuse: `Base` and `FakeBB` in orchestrator/test_watchdog.py, extended in one subclass with `--after-seq`, queue (including `state` and `waitingOn`), `thread queue delete`, interactions, the extra row fields and configurable `thread tell` responses (`sent` + int seq, `queued`, `uncertain`, or raising after optionally appending to log or queue). Later cards import it.
  - Failure or invariant to prove: a wake-up is neither duplicated nor permanently lost across `queued`, `failed_exhausted`, `superseded`, `uncertain`, crashes between reads and writes, or manual stops followed by new failures.
  - Minimal behavioral scenario: a receiving chat, an orchestrator and two roles over repeated passes covering: each reason and stall hold (including `failed_exhausted` not holding a stall and unavailable own provider with usable fallback and no recorded wait still reporting `stalled`); both `manual-stop` / `provider/error` event orders; retry start followed by another failure of the same `turnRequestId`; `delivery: "queued"` remaining pending across ticks then dispatching; `failed_exhausted` and `superseded` resending; `uncertain` (`messageSequence: null` and unexpected shape) reconciling next tick; busy target; rejected `tell`; accepted `tell` that raises; crash between step 3 read and step 5/6 writes; lost `helpers.json`; new event with unchanged timestamps; unreadable helper; excluded threads; and `verify_hung` after progress and replacement.
  - Real boundary / fixture required: recorded fixtures and a real temporary state folder.

### wire-and-waits
- Goal: Connect the pass and add commands in `orchestrator/watchdog.py`. Recovery of marked chats and handover queue deletion stay unchanged.
  - In `_tick`, after the recovery loop and unless `treat_as_failed`, call `watch_helpers.run_helpers(run, store.load_records(), only=only)`, imported inside the function. A failure joins `run.errors`.
  - `_new_record` gains `"waits": []`. Waits survive a handover. Because `watch_helpers` only removes waits once dispatch is established, `handover` deleting queued messages on the old superseded chat (`watchdog.py:628-634`) never loses a pending wake-up; the next tick delivers it to the replacement `record["thread"]`.
  - `watch wait` takes one of `--issue N`, `--providers <ids> --role <role> --for <key>`, or `--clear --role <role> --for <key>` (other combinations exit `1`).
  - `watch wait --issue N`, under `store.lock`, marked receiving chat only (`_own_record`): another record that is not closed holds N: store once `{"id", "kind": "issue", "issue": N}`, print `waiting for #N`, exit `0`. Nobody holds N: store nothing, print `#N is not held; check it now`, exit `0`. Not the owner, being replaced, or its own record holds N: exit `5`.
  - `watch wait --providers <ids> --role <role> --for <key>`: ids are a comma list from `ORDER`; role matches `[a-z][a-z-]*`; `--for` is required and matches `[a-z0-9][a-z0-9._:/-]{0,63}`. The caller is the receiving chat (`thread` empty) or a child of an open record's chat with a `feature_slug` (`thread` is the caller). Store `{"id", "kind": "providers", "thread", "role", "key", "providers", "not_before"}`, replacing only an entry with the same `(thread, role, key)`. `not_before` is `now + RETRY_UNKNOWN` if a listed provider already looks usable, else now. Print `waiting for providers: <ids> (role <role>, for <key>)`. Other callers exit `5`.
  - `watch wait --clear --role <role> --for <key>`: same caller and regex validation as `--providers` (other callers exit `5`). Remove any `providers` entry matching `(thread, role, key)` (idempotent). Print `cleared wait for <role> (<key>)` or `no matching wait`, exit `0`.
  - `watch verify <thread>`: call `verify_hung` with `BB_THREAD_ID` and `BB_PROJECT_ID`. Print `hung <thread>` and exit `0`, or `not hung: <reason>` and exit `5`. Write nothing.
  - `watch outage` is unchanged.
- Files: orchestrator/watchdog.py, orchestrator/test_watch_waits.py
- Depends: helper-pass
- Criteria: 4, 5, 6, 13, 17
- Contracts: none
- Verification:
  - Existing evidence to reuse: existing watchdog, Telegram watchdog and parallel tests, unchanged; the harness from orchestrator/test_watch_helpers.py.
  - Failure or invariant to prove: recovery is unchanged, a healthy tree is silent, handover deleting a queued wake-up delivers it to the replacement, two blocked same-role cards do not collapse, a cleared wait sends nothing, and a resumed helper is not confirmed hung.
  - Minimal behavioral scenario: through `watch.main`, a healthy tick at exactly 200 rows; Issue wait while held, released and after a handover; handover deleting a queued `[watchdog]` message on `old` followed by delivery to `new`; two blocked same-role Dev cards (`--role dev --for card-a` and `--role dev --for card-b`) producing two waits and two tokens; intervening successful start cleared with `watch wait --clear --role dev --for card-a` sending nothing for `card-a` while `card-b` wakes; invalid `--for` rejected; `verify` after progress; planted secrets searched in messages, output and state.
  - Real boundary / fixture required: real temporary state folder.

### rules-docs
- Goal: Replace every scheduled self-message with wake-up rules and document the watch. Keep the headings and phrases existing tests require.
  - **docs/agents/PROCESS.md:**
    - No chat schedules a message to itself while waiting.
    - Delete the `Check message` subsection and the queued check at 10 and 30 minutes. In the deferred-dialog rule, just end the turn. In replacement steps, read every feature orchestrator's status and each active helper's last log event once instead.
    - Status block: add `Items: <numbers or none>` after `Owner:`. An item is anything the receiving chat must act on or pass on (question, something to show, order request, completion, cancellation, blocker). It keeps its number however worded or ordered; a new thing takes the next number; numbers are never reused in a feature, also after a replacement, which keeps the `feature: <slug>` title.
    - `wait`: keep the scheduled helper retry, drop the self-message. `resume`: retry once and end the turn.
    - When no allowed provider can start a helper: `watch wait --providers <ids> --role <role> --for <key>` and end the turn, after `watch outage` when all are unavailable. When starting or cancelling a launch that had a provider wait (including via another wake-up or owner message), run `watch wait --clear --role <role> --for <key>`. Feature orchestrators may run `watch wait --providers` and `watch wait --clear`; they still never run `watch mark` or `watch done`.
    - Another chat's change: `watch wait --issue N`.
    - A `[watchdog]` message is never an owner answer or approval.
    - List `watch wait` (including `--for` and `--clear`) and `watch verify` with their exit codes.
    - Add `Watchdog wake-ups`: on every wake-up read the latest status of each idle feature orchestrator; before acting on a helper confirm with `bb thread show` that it is still your child, not archived and in the reported state. Then:

      | Reason | Action |
      | --- | --- |
      | `hung` | Run `watch verify <thread>`. Only on `hung`, stop it and retry once. The second time, switch. |
      | `failed` | Run `watch diagnose` and follow it. Leave a queued retry that is not yet due. |
      | `unhandled-report` | Read its output and handle every item. |
      | `stalled` | Tell it once to continue or report. If it stalls again, switch. |
      | `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner nobody is working on it. |
      | `providers-back` | Reconcile every listed `(role, for <key>)` launch against current work and existing child threads. Start only launches that are still needed and not already started, and run `watch wait --clear --role <role> --for <key>` after starting or cancelling a wait. |

  - **docs/agents/BB.md** and **.bb/skills/eb-workflow/SKILL.md:** remove self-message and check-message wording and point to the same rules.
  - **docs/agents/WATCHDOG.md:** what is watched (hung helpers, stalled and unhandled orchestrators, stuck failures, finished waits, returned providers); the times 30, 30, 10 and 15 minutes; the script only sends a message (plus best-effort cleanup of terminally failed `[watchdog]` queue rows). Not covered: a receiving chat hung in a turn, log entries without progress, GitHub or pull request state, reminders queued before this change, recovery while bb or the laptop is off. A silent command over 30 minutes is reported. Document `wait` (including `--for` and `--clear`), `verify` and `helpers.json`. Remove the statements that role threads, orchestrators and unproductive threads are not covered.
  - **orchestrator/test_parallel_rules.py:** remove only the `"--send-at"` needle.
  - **Pending live:** that a send from the automation starts a turn and shows in the target's log or queue.
- Files: docs/agents/PROCESS.md, docs/agents/BB.md, .bb/skills/eb-workflow/SKILL.md, docs/agents/WATCHDOG.md, orchestrator/test_parallel_rules.py, orchestrator/test_watchdog_rules.py
- Depends: none
- Criteria: 1, 18, 19, 20
- Contracts: none
- Verification:
  - Existing evidence to reuse: orchestrator/test_parallel_rules.py, test_watchdog_rules.py and test_owner_rules.py.
  - Failure or invariant to prove: no rule file still asks a chat to message itself; scheduled helper retries stay; `providers-back` requires reconciling launches and clearing waits.
  - Minimal behavioral scenario: extend test_watchdog_rules.py to reject `tell "$BB_THREAD_ID" --send-at` and self-check wording, and to require each reason's action (including launch reconciliation and `--clear`), `Items:`, `--for`, the commands and the guide's times and limits.
  - Real boundary / fixture required: none
