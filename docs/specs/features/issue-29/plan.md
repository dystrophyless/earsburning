UI: none

# Plan for #29: the watchdog watches helpers

## Approach

Add one helper pass to `watch tick`, after the existing recovery of marked chats. The pass only reads bb and sends `bb thread tell`; it never deletes queue rows (terminal rows stay). The chat that receives the message decides what to do. Recovery of marked chats and handover queue cleanup stay unchanged.

## Files

| File | Change and reason |
| --- | --- |
| `orchestrator/watch_detect.py` | Pure parsers and rules: status block, log digest, queue state, delivery outcome, manual-stop check, failure episode key, tokens, silence and age rules. |
| `orchestrator/watch_helpers.py` (new) | The helper pass, delivery reconciliation, state file and the current-state hang check. |
| `orchestrator/watchdog.py` | Call the pass from `_tick`, add `waits` to records, add `watch wait` (including `--for` and `--clear`) and `watch verify`. |
| `docs/agents/PROCESS.md`, `docs/agents/BB.md`, `.bb/skills/eb-workflow/SKILL.md` | Replace every scheduled self-message with wake-up rules, launch-keyed provider waits and stale-wait clearing. |
| `docs/agents/WATCHDOG.md` | What is watched, the times, what is not covered, the new commands. |
| `orchestrator/test_watch_detect.py` | New tests for the pure rules. |
| `orchestrator/test_watch_helpers.py` (new) | Pass tests and the shared harness, a subclass of `test_watchdog.FakeBB`. |
| `orchestrator/test_watch_waits.py` (new) | Command and `tick` tests. |
| `orchestrator/test_watchdog_rules.py` | New rule-text tests. |
| `orchestrator/test_parallel_rules.py` | Remove only the `"--send-at"` needle, which requires the scheduled self-reminder. |

## Interfaces

### Status block

A feature orchestrator adds one line after `Owner:`:

```text
Items: <numbers separated by commas, or none>
```

An item is anything the receiving chat must act on or pass on: a question, something to show, an order request, a completion, a cancellation or a blocker. It keeps its number however it is worded or ordered. A new thing takes the next number. Numbers are never reused in a feature, also after a replacement.

### Pure rules, `orchestrator/watch_detect.py`

Keep existing functions (`classify`, `usable_at`, `decide`, `quota_warning`) and `Failure.key` unchanged.

- `HANG = 30 min`, `STALL = 30 min`, `UNHANDLED = 10 min`, `FAILED = 15 min`.
- `feature_slug(title) -> str | None`: full match of `(#\d+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)`.
- `parse_status(text) -> Report | None`, where `Report(kind, working, items)`.
  - Read the first line matching `STATUS <slug> issue=<N|none> state=<state>`.
  - `kind` is `needs` when the state is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or `Owner:` lists something.
  - `working` is true when the state is `working`.
  - `items` are the numbers on the `Items:` line.
  - No status line or an unknown state returns `None`.
- `queue_state(row) -> str`: `"terminal"` when `row` is a dict and either `row.get("state") == "failed_exhausted"` or `row.get("waitingOn", {}).get("kind") == "superseded"`. Everything else (including `queued`, `scheduled`, `waiting`, `failed_retrying`, `claimed`, unknown or missing `state`, and non-dict rows) returns `"live"`.
- `tell_outcome(reply) -> str`:
  - `"dispatched"` when `reply` is a dict with `reply.get("delivery") == "sent"` and integer (non-bool) `reply.get("messageSequence")`;
  - `"pending"` when `reply` is a dict with `reply.get("delivery") == "queued"`;
  - `"uncertain"` for anything else (missing/unknown `delivery`, `messageSequence: null`, non-dict).
- `log_digest(previous, events) -> dict`, built from the events after `previous["cursor"]`:
  - `cursor`, `turn_at`, `turn_seq` (default `-1`), `done_at` (newest `turn/completed` with status `completed`);
  - `turn_start_seq` (highest `seq` of `turn/started`, default `-1`), `error_seq` (highest `seq` of `provider/error` or `system/error`, default `-1`), `stop_seq` (highest `seq` of `_is_manual_stop`, default `-1`);
  - `active_at` and `active_seq`: the newest event, ignoring `client/turn/requested` unless its `target.kind` is `new-turn` or `thread-start`. A message added to a running turn is not progress;
  - `report`: parsed from the last `agentMessage` of the newest completed turn that has one;
  - `spans`: for each item, start and end of the first completed turn that listed it. A `needs` report without items gets the item `t<turn_seq>`;
  - `heard`: recent `client/turn/requested` entries `[at, items, needs]` by `senderThreadId` (from each message's own status block; `[at, [], False]` when absent, last 20 per sender);
  - `tokens`: wake-up tokens found in `client/turn/requested` input text.
- `manually_stopped(digest) -> bool`: `digest["stop_seq"] > max(digest["turn_start_seq"], digest["error_seq"])`. Used for `hung`, `stalled`, `unhandled-report` and `providers-back` targeting a feature orchestrator. **Never** used to gate `failed`, which delegates solely to `classify(thread, events)`.
- `failed_episode_key(failure, digest) -> str`: `f"{failure.key}|err:{digest['error_seq']}|start:{digest['turn_start_seq']}|done:{digest['turn_seq']}"`. Keeps `Failure.key` intact while separating retries that keep the same `turnRequestId`, including failures with unchanged timestamps or without a new `turn/started`.
- `token(work, subject, reason, key) -> "wd-<12 hex>"`, a SHA-256 of the four values.

### Helper pass, `orchestrator/watch_helpers.py`

`run_helpers(run, records, only=None) -> None` appends to `run.lines` and `run.errors`. It runs inside the existing store lock. `only` limits the work processed. `records` are all records, so Issue waits see every holder. It does not run with `--treat-as-failed`. With `--dry-run` it prints `would wake …`, writes nothing and sends nothing.

**Scope**

1. Take records that are not closed, not stopped and have no pending replacement.
2. Read `thread list --project <p> --include-hidden` once per project, using the existing pagination.
3. Helpers are the rows whose parent is the record's chat, plus the children of those that have a feature title.
4. Drop archived or deleted rows, chats named by any record, and superseded chats.

Manually stopped threads are never reported as `hung`, `stalled` or `unhandled-report`, and a manually stopped feature orchestrator is never woken for `providers-back`. For `failed`, `classify(thread, events)` decides whether a manual stop suppresses the failure, so a `provider/error` or `system/error` after a `manual-stop` (even with no `turn/started` in between) still recovers. Gate records are not read.

**Reads**

Cached conclusions are tied to the log cursor, not to timestamps. Every tick reads `thread log <id> --all --after-seq <cursor>` for each watched thread (the first read has no `--after-seq`). The log only grows, so no change can be missed.

| Watched thread | Extra calls when the status or cursor changed |
| --- | --- |
| `active` or `starting` | None |
| `error`, or idle on `acp-antigravity` | `thread show`, full log, existing `classify` |
| Idle feature orchestrator | None; the report is in the log |

Other idle helpers have nothing to detect and are not read. The receiving chat is read only when something is due for it or an orchestrator's report needs handling.

**Reasons**

| Reason | Condition | Token subject and key | Woken chat |
| --- | --- | --- | --- |
| `hung` | `active` or `starting`, no pending interaction, not `manually_stopped`, 30 min since `active_at` | thread, `seq:<active_seq>` | Parent |
| `failed` | `classify` returns a failure 15 min old and a provider is usable | thread, `failed_episode_key(failure, digest)` | Parent |
| `unhandled-report` | Idle orchestrator, not `manually_stopped`, report `needs`, and an item 10 min old that is not taken in | `work/slug`, item number (the thread for a `t` item) | Receiving chat |
| `stalled` | Idle orchestrator, not `manually_stopped`, working or unreadable, 30 min since `turn_at` (else `active_at`), no hold | thread, `turn:<turn_seq>` (else `seq:<active_seq>`) | Receiving chat |
| `wait-finished` | No record that is not closed holds the awaited Issue | wait id | Receiving chat |
| `providers-back` | `not_before` passed and a listed provider is usable | wait id | The chat that recorded it (or receiving chat when empty) |

- **Report time of an item:** the first message the orchestrator sent the receiving chat during the turn that first listed it whose own status block lists that item (or is a `needs` report for a `t<turn_seq>` item), else that turn's end. It is computed once and stored by `work/slug` and number.
- **Taken in:** the receiving chat completed a turn after the item's report time. Later turns that repeat the item do not count, whatever their wording.
- **Provider usable:** `failed` needs `_confirmed_usable`; a failed orchestrator needs a usable `auto_only` provider. A Gemini warning is first noted with `_note_gemini`.
- **Stall holds:** any one of these.
  - A child is `active`, `starting` or waiting on an interaction.
  - The orchestrator or a child has a **live** queued message (`queue_state(row) == "live"`) or a non-array queue reply.
  - The orchestrator has a pending interaction, a non-zero `activity` counter, or a recorded provider wait (`wait["thread"] == orchestrator_id`).
  - An orchestrator's own provider being unavailable **without** a recorded provider wait does **not** hold a stall.

**Delivery, reconciled from bb's log and queue**

A wake-up carries one token per item. Delivery has four outcomes without needing a separate intent or queue ledger:

- **dispatched:** token observed in the target's log (`client/turn/requested`), or `thread tell --json` returned `delivery == "sent"` with an integer `messageSequence`. Saved to `sent`; matching waits are removed from `record["waits"]`; `wake` action is logged.
- **pending:** token observed in a `live` queue row, or `thread tell --json` returned `delivery == "queued"`. Not saved to `sent`, waits are preserved, and the token is not resent while live.
- **terminally failed:** token appears only in `terminal` queue rows (`failed_exhausted` or `waitingOn.kind == "superseded"`). Not saved to `sent`, waits are preserved, and the token is eligible to resend.
- **uncertain:** any other `tell` response (including `messageSequence: null` or unexpected shape), non-zero exit, timeout or crash. Not saved to `sent`, waits are preserved, and the next tick reconciles from the target's log and queue.

Handover interaction: `watchdog.py`'s handover still deletes queued messages on the superseded `old` chat and preserves `record["waits"]`. Because waits are removed only when dispatch is established, a wake-up whose queued copy on `old` was deleted before dispatch stays absent from `sent` and `old` is replaced by `record["thread"]`, so the next tick delivers it to the replacement chat.

Steps per tick:

1. Group due items by target. For any item whose token is already in stored `sent`, remove its matching wait from `record["waits"]` (if any) and drop it.
2. Send only if the target's row is `idle`, not archived, not `manually_stopped` (when it is a feature orchestrator), and has no pending interaction.
3. Read the target's new log events and `thread queue list`. If either read fails, send nothing.
   - Any token found in the target's log is **dispatched**: save it to `sent`, remove its matching waits and save the record, log `wake`, and drop it.
   - Any token found in a `live` queue row is **pending**: keep its wait, do not save to `sent`, and silently drop it from this tick's send.
   - `terminal` queue rows are kept (not deleted); the token is simply eligible to send again.
4. If no items remain, stop for this target. Otherwise verify `thread show` still says `idle`, and every `thread interactions list` row is `resolved` or `interrupted`.
5. Call `thread tell <target> --message-file -` and classify with `tell_outcome(reply)`.
   - `dispatched`: save tokens to `sent`, then remove matching waits and save the record, then `store.log_action(now, "wake", work, target)`, and append `<work>: woke <target> (<reasons>)`.
   - `pending`: write nothing, keep waits, and append `<work>: queued <target> (<reasons>)`.
   - `uncertain` (or exception): write nothing, keep waits, and record an error in `run.errors` if it raised or returned an unexpected shape. Step 3 settles it on the next tick.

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

**Hang check before recovery**

`verify_hung(bb, caller, project, thread, now) -> str | None` returns why the thread is not hung now, or `None`. It reads the row, the full log and the interactions, and uses the same rule. Reasons: `not yours`, `archived`, `not in a turn`, `waiting for the owner`, `stopped`, `recent progress`.

**State and errors**

- State is `.runtime/watchdog/helpers.json`, written with `_write_json`: per-thread digest and failure (storing the `failed_episode_key`), item report times, and dispatched tokens (`sent`).
- Prune only without `only` and when every project listing succeeded. Sent tokens and item times are dropped only when their work closes.
- A missing or unreadable file is empty. The target's log still prevents repeating a dispatched wake-up.
- Each project, helper and target is guarded with `CALL_ERRORS`. Unexpected shapes raise `RuntimeError`. Errors join the existing `TickError`.

### Commands, `orchestrator/watchdog.py`

Records gain `"waits": []`. Old records load through `_new_record`. Handover keeps `record["waits"]` and continues to delete queued messages on the old superseded chat.

- `watch wait --issue N`, marked receiving chat only:
  - another record holds `N`: store once, print `waiting for #N`, exit `0`;
  - nobody holds `N`: store nothing, print `#N is not held; check it now`, exit `0`;
  - not the owner, or its own record holds `N`: exit `5`.
- `watch wait --providers <ids> --role <role> --for <key>`, for the receiving chat or one of its feature orchestrators, when no allowed provider can start a helper. No child thread is needed.
  - `--role` matches `[a-z][a-z-]*`; `--for` matches `[a-z0-9][a-z0-9._:/-]{0,63}` (no free text or secrets; identifies the feature or task card).
  - The entry holds `id`, `kind: "providers"`, `thread` (empty for the receiving chat, so it follows a replacement), `role`, `key`, `providers` and `not_before`.
  - One entry per `(thread, role, key)`, so two blocked same-role cards coexist.
  - `not_before` is 30 minutes ahead if a listed provider already looks usable, which stops a wake-up loop after a rejected start. Otherwise it is now.
  - Prints `waiting for providers: <ids> (role <role>, for <key>)`, exit `0`. Any other caller exits `5`. A wait of an archived or deleted orchestrator is dropped.
- `watch wait --clear --role <role> --for <key>`, same caller check as `--providers`:
  - Removes any matching `providers` wait for `(thread, role, key)` (idempotent). Prints `cleared wait for <role> (<key>)` or `no matching wait`, exit `0`. Any other caller exits `5`.
- `watch verify <thread>`: print `hung <thread>` and exit `0`, or `not hung: <reason>` and exit `5`. It writes nothing.
- `watch outage` is unchanged.

### Process rules

- State that no chat schedules a message to itself while waiting. Delete the `Check message` subsection, the 10 and 30 minute checks, and the queued check in the replacement steps and the deferred-dialog rule.
- Add the `Items:` line and its numbering rule to the status block.
- Add `Watchdog wake-ups`. On every wake-up, read the latest status of each idle feature orchestrator. Before acting on a helper, confirm with `bb thread show` that it is still your child, not archived and still in the reported state.

| Reason | Action |
| --- | --- |
| `hung` | Run `watch verify <thread>`. Only on `hung`, stop it and retry once. The second time, switch. |
| `failed` | Run `watch diagnose` and follow it. Leave a queued retry that is not yet due. |
| `unhandled-report` | Read its output and handle every item. |
| `stalled` | Tell it once to continue or report. If it stalls again, switch. |
| `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner that nobody is working on it. |
| `providers-back` | Reconcile every listed `(role, for <key>)` launch against current work and existing child threads. Start only launches that are still needed and not already started, and run `watch wait --clear --role <role> --for <key>` after starting or cancelling a wait. |

- `wait`: keep the scheduled helper retry and drop the self-message. `resume`: retry once and end the turn.
- When no allowed provider can start a helper, run `watch wait --providers <ids> --role <role> --for <key>` and end the turn. When all are unavailable, run `watch outage` first. When a previously blocked launch is started through another wake-up or cancelled, run `watch wait --clear --role <role> --for <key>`.
- When recording a wait for another chat's change, run `watch wait --issue N`.
- A replacement feature orchestrator keeps the `feature: <slug>` title and continues the item numbers.
- A replacement receiving chat reads every feature orchestrator's status and every active helper's last log event once.
- A `[watchdog]` message is never an owner answer or approval.

## Invariants

- **Identity:** a wake-up is identified by its token, built from ids, numbers, failure episode sequence numbers and fixed reason words, never from mutable text. Pending launches are keyed by `(thread, role, key)`.
- **Recovery:** a token is marked dispatched and its wait removed only once dispatch is established (observed in the target's log or confirmed via `delivery == "sent"` with integer `messageSequence`). Live queue rows prevent duplicates; terminal queue rows (`failed_exhausted`, `superseded`) and handover deletions allow resend without losing the wake-up.
- **Manual stops:** `failed` delegates exclusively to `classify`, so a `provider/error` after a `manual-stop` recovers even without a new `turn/started`.
- **Safety:** nothing is stopped on the watchdog's word alone.
- **Trust boundaries:** messages, output, state and action logs hold only ids, Issue numbers, work, feature, role and launch-key names, reasons, tokens, item numbers and times. Log, title and status text is never copied.
- **Call budget:** `floor(rows/200) + 1` list calls per project, so 1,000 rows cost six and exactly 200 cost two. A warm tick adds one incremental read per watched thread; a cold one reads full logs. Idle Codex and Claude roles cost nothing. Queue reads happen only for an otherwise due stall and before a send.

## Risks and limits

- A silent command longer than 30 minutes is reported as hung, as the specification defines.
- Finished Gemini helpers that stay unarchived cost one incremental read each tick.
- An orchestrator that omits item numbers can be reported again after a new turn. This errs toward waking.
- Losing `helpers.json` and replacing the receiving chat together can repeat a wake-up.
- If a queued `[watchdog]` message dispatches to an old receiving chat right before handover stops it (before the next tick sees it in the old chat's log), the replacement chat may receive it again once; it reconciles against current state and previous logs.
- A helper can resume in the instant between `watch verify` and the stop.
- A wake-up whose turn then fails counts as dispatched. Existing recovery or the `failed` rule handles that chat.
- A chat that starts a previously blocked launch without running `watch wait --clear` still receives a harmless `providers-back` wake-up, and the reconciliation rule stops it from starting the launch twice.

| Unknown | Owner (task-id) | Verify before | Fallback if unproven |
| --- | --- | --- | --- |
| A send from the script automation starts a turn and appears in the target's log or queue (observed for agent sends) | rules-docs | pending live: temporary threads after merge | Only `delivery == "sent"` with integer `messageSequence` or log presence counts as dispatched; pause the automation if a failed one repeats |
| `thread tell --json` response shape (`delivery`, `messageSequence`, `queuedMessage`) is documented in `bb guide thread-messaging` but not sampled live | helper-pass | delivery code is finished | Any reply other than `delivery == "sent"` with integer `messageSequence` is treated as `pending` or `uncertain` and settled next tick from the recorded log and queue shapes |
| `thread queue list` `failed_exhausted` and `superseded` values are documented in `bb guide thread-messaging` but not sampled live | helper-pass | delivery code is finished | Unknown or missing `state` is treated as `live` (never duplicates on an unexpected shape) |
| `hasPendingInteraction` is true while a dialog is open (only `false` sampled) | helper-pass | delivery code is finished | The send also holds on any unresolved interaction row |
| A `manual-stop` event keeps its current shape (none in the samples) | detect-rules | parser is finished | Reuse the tested `_is_manual_stop` |

## Verification

Run `ruff check --isolated orchestrator .agents/skills/eb-redteam-qa`, `python -B -m unittest discover -s orchestrator -t .` and `python -B -m orchestrator gate precheck --fast`. Existing watchdog and classifier tests must pass unchanged.

| Criteria | Proof |
| --- | --- |
| 1, 18, 19 | Rule-text tests: no self-message wording or `$BB_THREAD_ID" --send-at`; every reason has an action; `providers-back` requires reconciling launches and clearing waits; helper retries remain. |
| 2, 8 | 29 and 30 minutes; a new event starts a new episode; a message added to a running turn does not. |
| 3, 10, 11 | 9 and 10 minutes; taken in; repeated across ticks; reworded and reordered items stay quiet; identical wording with a new number wakes; a message sent mid-turn and handled before the turn ends. |
| 4, 9 | Active helper, pending interaction, each stall hold (including live vs terminal queue row), unavailable own provider with usable fallback and no recorded wait still reports `stalled`, and `watch verify` after progress and after replacement. |
| 5 | Healthy tree: no `tell`, no lines; list pages at exactly 200 rows; cleared provider wait stays silent. |
| 6 | Existing tests unchanged; `manual-stop` before and after `provider/error` tested through the helper pass. |
| 7 | Grandchild through an orchestrator; unmarked, closed, stopped, pending, archived and manually stopped cases (both orders for errors). |
| 12 | 14 and 15 minutes, no usable provider and then one; a new failure with unchanged timestamps; retry start followed by another failure of the same `turnRequestId`. |
| 13 | Held then released Issue; refusals; replaced record keeps the wait; handover deleting a queued wake-up still delivers to the replacement; two blocked same-role Dev cards stay distinct; intervening start cleared via `watch wait --clear`. |
| 14, 15, 16 | Repeated ticks; busy or asking target; `delivery: "queued"` stays pending without resend; `failed_exhausted` and `superseded` resend; `uncertain` (`messageSequence: null` or unexpected shape) reconciles next tick; rejected `tell`; accepted `tell` that raises; crash before each state write and between reads and writes; unreadable helper beside a due one. |
| 17 | Planted secrets are absent from messages, state and output; `--for` rejects free text. |
| 20 | Guide-text test for reasons, times, limits and new commands. |

## Atomicity justification

There are 20 criteria, above the budget of 16. They describe one detector with one state file and one delivery path. Removing the reminders is safe only when every detector ships, so splitting by reason would leave waits with no wake-up. The change stays within the other budgets: 7 production and rule files, about 550 added production lines and 4 Dev cards.
