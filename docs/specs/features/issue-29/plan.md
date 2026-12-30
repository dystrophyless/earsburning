UI: none

# Plan for #29: the watchdog watches helpers

## Approach

Add one helper pass to `watch tick`, after the existing recovery of marked chats. The pass only reads bb and sends `bb thread tell`. The chat that receives the message decides what to do. Recovery of marked chats stays unchanged.

## Files

| File | Change and reason |
| --- | --- |
| `orchestrator/watch_detect.py` | Pure parsers and rules: status block, log digest, feature title, silence and age rules. |
| `orchestrator/watch_helpers.py` (new) | The helper pass: scope, detection, deduplication, delivery, state file. |
| `orchestrator/watchdog.py` | Call the pass from `_tick`. Add `waits` to records, the `watch wait` command and wait registration in `watch outage`. |
| `orchestrator/test_watch_helpers.py` (new) | Behaviour, contract and rule-text tests. Reuses `test_watchdog.Base` and `FakeBB` through a subclass. |
| `orchestrator/test_parallel_rules.py` | Remove only the `"--send-at"` needle from the `Parallel features` assertion. It requires the scheduled self-reminder. |
| `docs/agents/PROCESS.md`, `docs/agents/BB.md`, `.bb/skills/eb-workflow/SKILL.md` | Replace every scheduled self-message with wake-up rules. |
| `docs/agents/WATCHDOG.md` | What is watched, the times, what is not covered, the new command. |

## Interfaces

### Pure rules, `orchestrator/watch_detect.py`

- `HANG = 30 min`, `STALL = 30 min`, `UNHANDLED = 10 min`, `FAILED = 15 min`.
- `feature_slug(title: object) -> str | None`: full match of `(#\d+ )?feature: ([a-z0-9]+(?:-[a-z0-9]+)*)`.
- `parse_status(text: object) -> Report | None`, where `Report(kind: "needs" | "working" | "other", digest: str)`.
  - Read the first line matching `STATUS <slug> issue=<N|none> state=<state>`. Trim trailing spaces.
  - The `Owner:` value runs to `Coordination:` or `Next:`. A missing line, empty value or `none` means nothing is listed.
  - `needs`: state is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or Owner lists something.
  - `working`: state is `working`. A working block that lists something is `needs` and still counts as working for the stall rule. Keep this as a second flag, `working: bool`.
  - `digest`: SHA-256 of state and Owner text. For `waiting:order`, include `Coordination:` too.
  - No matching line or an unknown state returns `None` (no readable status).
- `log_digest(previous: dict, events: list[dict]) -> dict`: `cursor` (highest `seq`), `active_at` (newest event other than `client/turn/requested`), `turn_at` and `turn_seq` (newest `turn/completed`), `done_at` (newest `turn/completed` with `data.status == "completed"`), `stopped` (a `manual-stop` interruption with no later `turn/started`).

`client/turn/requested` is excluded because someone else adds it. It is not the helper's progress.

### Helper pass, `orchestrator/watch_helpers.py`

`run_helpers(run, records) -> None` appends to `run.lines` and `run.errors`. It runs inside the existing store lock. `--work` limits the records. It does not run with `--treat-as-failed`. With `--dry-run` it prints `would wake …`, writes nothing and sends nothing.

**Scope**

1. Take records that are not closed, not stopped and have no pending replacement.
2. Read `thread list --project <p> --include-hidden` once per project, using the existing pagination.
3. Helpers are the rows whose parent is the record's chat, plus the children of those rows that have a feature title.
4. Drop archived or deleted rows, chats named by any record, and superseded chats.

A thread with `stopped` true is never reported and never woken. The gate records from #4 are not read.

**Which threads are read**

| Thread | Calls |
| --- | --- |
| `active` or `starting` | `thread log --after-seq <cursor> --all` (the first read is `--all`) |
| `error`, or idle on `acp-antigravity`, after its stamp changed | `thread show`, full log, existing `classify` |
| Idle feature orchestrator, after its stamp changed | Incremental log, `thread output`, `parse_status` |
| Any other unchanged idle helper | None |

The stamp is `[status, statusChangedAt, updatedAt]`. The log digest, failure and report are cached under it.

**Reasons**

| Reason | Condition | Episode key | Woken chat |
| --- | --- | --- | --- |
| `hung` | Status `active` or `starting`, no pending interaction, and 30 min since the later of `active_at` and `statusChangedAt` | `cursor` of the last own event | Parent |
| `failed` | `classify` returns a failure, 15 min since `failure.since`, and a provider is usable | `failure.key` | Parent |
| `unhandled-report` | Idle feature orchestrator, report `needs`, receiving chat has no `done_at` after the report's `turn_at`, 10 min passed, and the digest was not already taken in | `turn_seq` | Receiving chat |
| `stalled` | Idle feature orchestrator, working or unreadable, 30 min since `turn_at` (else `statusChangedAt`), and no hold below | `turn_seq` | Receiving chat |
| `wait-finished` | A recorded Issue wait, and no record that is not closed holds that Issue | The wait entry | Receiving chat |
| `providers-back` | A recorded provider wait, and a provider is usable | The wait entry | Receiving chat |

- **Provider usable:** for `failed`, `_confirmed_usable`, so an expired Gemini guess does not count. A failed feature orchestrator needs a usable provider among `auto_only`. A Gemini quota warning is first noted with the existing `_note_gemini`, as `watch diagnose` does.
- **Stall holds:** any one of these prevents the report.
  - A child is `active`, `starting` or waiting on an interaction.
  - The feature orchestrator or a child has a queued message, including a scheduled or waiting retry.
  - The feature orchestrator has a pending interaction or a non-zero `activity` counter.
  - Its `providerId` is not usable now.
- **Taken in:** when the receiving chat completes a turn after a report, store that report's digest. A later turn that repeats the same digest is not reported, so a held question does not wake the chat again. A different report replaces it.

**Delivery**

1. Group due items by target, so there is one message per chat per tick.
2. Send only if the target's row is `idle`, not archived, not stopped and has no pending interaction.
3. Immediately before sending, `thread show` must still say `idle`. `thread interactions list` must have no row whose status is other than `resolved` or `interrupted`.
4. Send with `bb thread tell <target> --message-file -`.
5. On success, save the sent keys at once and append a `wake` action with `store.log_action`.
6. On failure, save nothing for those items and add an error. The next tick retries.

An errored receiving chat is left to the existing recovery. The message is:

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

**State and errors**

- State is `.runtime/watchdog/helpers.json`, written with `_write_json`. It holds, by thread id, the stamp, cursor, times, report kind and digest, taken-in digest, failure kind, key and time, and sent keys.
- Entries for threads out of scope are pruned only when every project listing succeeded.
- A missing or unreadable file is treated as empty.
- Each helper, target and project is guarded separately with `CALL_ERRORS`. Unexpected shapes raise `RuntimeError`, so nothing is reported from them.
- Errors join the existing `TickError`, which exits `1`.

### Waits, `orchestrator/watchdog.py`

- Records gain `"waits": []`, holding `{"kind": "issue", "issue": N}` or `{"kind": "providers"}`. Old records load through `_new_record`. Waits follow the work to a replacement chat.
- New `watch wait --issue N`, for the marked receiving chat only:
  - another record holds `N`: store once, print `waiting for #N`, exit `0`;
  - nobody holds `N`: store nothing, print `#N is not held; check it now`, exit `0`;
  - the caller owns no open record, or its own record holds `N`: exit `5`.
- `watch outage`: when no provider is usable and the caller owns an open record, also store one provider wait. Output and exit code stay the same.
- A wait is removed only after its wake-up is sent.

### Process rules

- State that no chat schedules a message to itself while waiting. Delete the `Check message` subsection, the 10 and 30 minute checks, and the queued check in the replacement steps and the deferred-dialog rule.
- Add `Watchdog wake-ups`. On every wake-up, read the latest status of each idle feature orchestrator, then act on each reason:

| Reason | Action |
| --- | --- |
| `hung` | Stop it and retry once. The second time, switch. |
| `failed` | Run `watch diagnose` and follow it. Leave a queued retry that is not yet due. |
| `unhandled-report` | Read its output and handle it. |
| `stalled` | Tell it once to continue or report. If it stalls again, switch. |
| `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner that nobody is working on it. |
| `providers-back` | Start the role that could not start. |

- `wait`: keep the scheduled helper retry and drop the self-message. `resume`: retry once and end the turn.
- All providers unavailable: run `watch outage` and end the turn.
- When recording a wait for another chat's change, run `watch wait --issue N`. This replaces checking the pull request at each check message.
- A replacement feature orchestrator keeps the `feature: <slug>` title, which is how the watchdog recognizes it.
- A replacement receiving chat reads every feature orchestrator's status and every active helper's last log event once.
- A `[watchdog]` message is never an owner answer or approval.

## Invariants

- **Identity and state:** a report is keyed by thread id, reason and episode key, never by title or text. The title only classifies a thread as a feature orchestrator.
- **Ordering and recovery:** state is saved only after a successful send. A crash between the two can repeat one wake-up. Losing `helpers.json` can repeat each current one once. Both are preferred to losing a wake-up.
- **Trust boundaries:** messages, output lines, state and action logs contain only ids, Issue numbers, work ids, strictly matched feature slugs, fixed reason words, digests and times. Log text, titles and status text are never copied.
- **Call budget:** one paged list per project. Unchanged idle helpers cost no calls, so 1,000 of them cost five list pages. Active helpers cost one incremental log read each. Pool and provider data are read only when an item needs them.

## Risks and limits

- A silent command longer than 30 minutes is reported as hung. The specification defines it that way.
- A helper whose scheduled retry never fires, with an unchanged failure, is woken only once.
- A wake-up whose turn then fails is counted as sent. The existing recovery or the `failed` rule handles that failed chat.

| Unknown | Owner (task-id) | Verify before | Fallback if unproven |
| --- | --- | --- | --- |
| `thread tell` from the script automation starts a turn in an idle chat | rules-docs | pending live: temporary threads after merge | A failed send is retried and shows in the automation runs; `watch status` shows each `wake` |
| `hasPendingInteraction` is true while a dialog is open (only `false` sampled) | helper-pass | dependent delivery code is finished | The send also checks `thread interactions list` and holds on any unresolved row |
| `statusChangedAt` moves on every turn | helper-pass | caching is relied on | `updatedAt` is also in the stamp; a missing field means read every tick |
| A `manual-stop` event keeps its current shape (none in today's samples) | detect-rules | parser is finished | Reuse the tested `watch_detect._is_manual_stop` |

## Verification

Run `ruff check --isolated orchestrator .agents/skills/eb-redteam-qa`, `python -B -m unittest discover -s orchestrator -t .` and `python -B -m orchestrator gate precheck --fast`. Existing watchdog tests must pass unchanged.

| Criteria | Proof |
| --- | --- |
| 1, 18, 19 | Rule-text tests over the three rule files: no self-message wording or `$BB_THREAD_ID" --send-at`; every reason has an action; helper retries remain. |
| 2, 8 | Silence of 29 and 30 minutes; a new event starts a new episode; an incoming message does not count. |
| 3, 10, 11 | Each needing state and a listed Owner, at 9 and 10 minutes; a completed receiving turn; the same digest repeated; a changed one. |
| 4, 9 | Active helper, pending interaction, waiting state, and each stall hold; working and unreadable both report without a hold. |
| 5 | Healthy tree: no `tell`, no lines; a second tick makes only list calls for idle helpers. |
| 6 | Existing tests unchanged. |
| 7 | Grandchild through a feature orchestrator; unmarked, closed, stopped, pending, archived and manually stopped cases. |
| 12 | Error and quota warning at 14 and 15 minutes, with no usable provider and then one. |
| 13 | Held, then released Issue; `watch wait` refusals; a replaced record keeps the wait. |
| 14, 15, 16 | Repeated ticks; busy or asking target; failed `tell`; one unreadable helper beside a due one. |
| 17 | Planted secrets in titles, logs and status blocks are absent from messages, state and output. |
| 20 | Guide-text test for reasons, times and limits. |

Contract tests feed the recorded fixtures to the parsers.

## Atomicity justification

There are 20 criteria, above the budget of 16. They describe one detector with one state file and one delivery path. Removing the reminders is safe only when every detector ships, so splitting by reason would leave waits with no wake-up. The change stays within the other budgets: 7 production and rule files, about 450 added production lines and at most 4 Dev cards.
