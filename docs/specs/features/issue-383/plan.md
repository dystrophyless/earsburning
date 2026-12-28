UI: none

# Plan for Issue #383: parallel features without a dispatcher chat

## Approach

Rules only. No change to the role tools, the watchdog, the role policy or bb settings. A new "Parallel features" section in `docs/agents/PROCESS.md` holds the rules, and the other instruction files point to it.

Terms: the **receiving chat** got the owner's request. A **feature orchestrator** is its direct child that runs one feature. **Role threads** are children of whoever runs the feature.

| Gap | Mechanism |
| --- | --- |
| Parent wake-ups | Feature orchestrators are started with `--parent-notifications stuck`. They report with `bb thread tell` only when the receiving chat needs something. Role threads keep the default `auto`. |
| Quota warning, silent stop, hang | Every orchestrator with unfinished threads keeps one check message queued for itself. |
| Supersession and lost messages | Every turn of a feature orchestrator ends with a complete status block. The receiving chat keeps a feature list on disk. A replacement rebuilds from both. |
| Running-thread limit | In bb, no orchestrator blocks on `bb thread wait`. It ends its turn and bb wakes it, so a waiting orchestrator holds no slot. |
| Child notifications | The receiving chat sets each feature orchestrator to `muted`. This also caps its role threads. |
| Child questions | Feature orchestrators never open a question dialog. Questions travel in the status block. |

## Rules to write

### Starting

- A single feature in a free chat is run by that chat, as today.
- For several features, or a new separate change in a chat already running one, each new feature gets a feature orchestrator. A correction to a running feature goes to the planner's `revise` step.
- The receiving chat runs `watch mark` once, writes the feature list, then starts orchestrators.
- At most three feature orchestrators of one chat work at a time. A feature waiting for the owner or for another feature does not count. The rest are `queued` in the feature list and start in order as places free up. A fix for breakage on the live site starts at once.
- Models follow the main session order with explicit provider, model and reasoning level.
- A feature orchestrator runs in the main checkout environment and creates its Issue worktree itself.
- A feature orchestrator's permission mode is the receiving chat's mode or narrower, read from `bb thread show "$BB_THREAD_ID" --json` at `executionOptions.permissionMode`. Antigravity runs a feature orchestrator only when that mode is `full`; otherwise take the next model in the order. Role threads keep the existing policy: `auto`, and `full` on Antigravity. In work a Telegram or phone chat can reach, the existing restrictions apply to every thread.
- Only the receiving chat starts feature orchestrators. A role thread never does, and neither does a feature orchestrator.

### Order and collisions

- Before starting, read open Issues, branches, pull requests and the feature lists.
- Two changes collide when they need the same behavior, screen, contract, data or file. The handoff table alone is not a collision.
- A dependency decides the order first. Otherwise: live-site fixes, then order received. Across chats, order received is the Issue number.
- A dependency known at the start keeps the later feature `queued`.
- No feature orchestrator launches Dev until the receiving chat sends it `ORDER <slug>: continue`. When ready for Dev, on every track, it reports its planned files and contracts with state `waiting:order` and ends its turn. A changed file list needs a new `continue`.
- The receiving chat handles these requests one at a time. It first compares the request with every feature already cleared and not yet merged, and every earlier outstanding feature, using reported files or, before those exist, the request and specification. For another chat's work it reads the specification and plan in that Issue's worktree.
- Without a collision it records `cleared` in the feature list and sends `continue`. Otherwise it sends `wait for <slug|#N>`, and clears the later one only after the earlier one is merged or cancelled. The later one then merges `origin/main` and revises its plan if needed.
- A live-site fix is cleared first, and features that collide with it are told to wait.
- A chat running its own feature makes the same comparison before it launches Dev.
- Right after creating an Issue, its orchestrator lists open Issues again, to catch another chat that started at the same moment.
- Across chats, the waiting side checks the earlier pull request at each check message.
- The owner is asked about order only when two requests contradict each other in meaning.
- A blocking owner question dialog is never opened while another local feature can still need clearance (including after a file-list change), completion handling, a start or recovery, so `ORDER` requests are never held behind an open dialog (see "Talking to the owner").

### Talking to the owner

- Only the receiving chat talks to the owner, with the question dialog on the computer: options plus free text. Plain numbered text is used only when the model has no dialog (it does not block the turn, so it need not wait). Each question names its feature in plain words.
- On the computer, the question dialog blocks the receiving chat's turn until the owner answers, and a cleared `working` feature can still need a new `ORDER` after a file-list change, completion handling (`watch done --issue N` and reporting), or recovery from a failure, quota warning or silent stop. When the receiving chat has any unfinished feature orchestrator, it opens a blocking question dialog only at the end of a turn, after handling every pending status block, `ORDER` request, completion, cancellation, recovery and eligible `queued` start, and only when no unfinished local feature (including any run directly by the receiving chat) is `working`, `waiting:order`, waiting for a provider retry or outage check (kept as `working` here), or `queued` with a free slot and finished dependencies.
- Features in `needs-owner`, unrecoverable `cannot-continue`, a `queued` row halted after `muted` failed twice, or waiting directly or indirectly on one of those or on another chat's open Issue or pull request do not hold the dialog back (preventing deadlocks when two features need the owner or another chat is slow).
- While a blocking dialog is deferred, record each unanswered question in the feature list under `open questions`, do not print it as plain numbered text on the computer, and end the turn with the check message queued. Non-blocking messages ("understood" summaries, completions and unrecoverable blockers) are still sent without opening a dialog. Once no such feature remains, open one question dialog containing all accumulated open questions. Any question arriving while a dialog is open (for example from a feature waiting on another chat) goes in the next dialog.
- A single-feature chat with no feature orchestrators has no other unfinished feature, so its dialog opens immediately.
- It relays the "understood" summaries, questions, design pictures, decisions and completion messages. It sends no progress reports.
- It never answers or approves for the owner. If a child thread raises an approval or question, it asks the owner and passes on that answer.
- A feature orchestrator counts an owner decision only from an `OWNER ANSWER` message sent by its current parent.
- It runs no `watch mark` or `watch done` and sends no `bb push-notifications send`.

### Ownership

- The receiving chat runs `watch mark --issue N` for each Issue a feature orchestrator reports. For work that already has an Issue, it marks before starting the orchestrator.
- Exit `5` because another chat holds the Issue: stop that feature orchestrator, or do not start it, and point the owner to the other chat.
- At each delivery or cancellation: `watch done --issue N`. Plain `watch done` runs only when every listed feature is `done` or `cancelled`.
- A feature orchestrator runs `watch check` before a turn that changes something. Exit `4` is normal and it proceeds. Exit `3` means stop without changes. Any other error: change nothing and report `cannot-continue`.

### Waiting and checking

- After starting or messaging a thread, an orchestrator ends its turn with one short line, or the status block for a feature orchestrator. This replaces the blocking wait in "Starting a role". Phone chats are unchanged while the bridge is paused.
- A chat with feature orchestrators keeps exactly one check message queued while any listed feature is not recorded `done` or `cancelled`. Any other orchestrator does so while a thread it started is unfinished, or it waits for another chat's change. It looks at `bb thread queue list "$BB_THREAD_ID"` first. The first check is 10 minutes after a start, later ones 30 minutes apart.
- At each check, the receiving chat first reads the latest status block (`bb thread output`) of every idle feature orchestrator, whatever the feature list says. It answers every pending request for `ORDER`, records `waiting`, `done` or `cancelled` (with `watch done --issue N`), handles `cannot-continue`, and sends non-blocking items not yet passed on (summaries, completions and unrecoverable blockers). It records unanswered owner questions in `open questions` instead of opening a dialog yet. Next it applies the rules below and starts any eligible `queued` feature. Only at the end of the turn does it open a blocking question dialog, and only when the dialog rule in "Talking to the owner" allows it.
- At each check, for each thread it started:
  - `error`, or idle on Antigravity: run `watch diagnose <thread>` and follow it.
  - An idle feature orchestrator whose own threads have all finished and whose latest status is `working` or missing: tell it once to continue or report.
  - An idle role thread: read its `bb thread output` and continue the process.
  - `active` with no new log event since the previous check: stop it and retry once. The second time, switch.
- An orchestrator other than a chat with feature orchestrators queues no check when it only waits for the owner.

### Recovery

- A failed feature orchestrator follows the existing `switch` steps, in the same order. The receiving chat is the "chat doing the recovery". The fallback follows the main session order.
- The fallback gets the first message below plus the previous thread ID, reads its log, reuses finished role results and waits for running role threads. It is set to `muted` and `stuck` again.
- A replacement receiving chat, before starting anything:
  1. Runs `watch check`.
  2. Reads `.runtime/features/<work>.md`.
  3. Lists children of itself and of every previous chat, with `--include-hidden`.
  4. Reads each feature orchestrator's `bb thread output`.
  5. Relays answers that were given in the previous chats' logs but never passed on, and records every open question that has no owner answer there in `open questions` (opening a blocking dialog only after step 6 and the restart checks below, under the dialog rule in "Talking to the owner").
  6. Queues its own check message.
- Before starting any listed feature that is unfinished and has no live thread, including a `queued` one, it applies "Starting" and "Order and collisions" again. It starts it only if a place among the three is free (a live-site fix starts at once) and everything it depends on or must wait behind is merged or cancelled. Otherwise the feature stays `queued`. A feature not recorded `cleared` still needs `continue` before Dev. It never takes over a feature that has a live thread.

### Cancellation

Stop the feature orchestrator, then each of its role threads, delete their queued messages, and archive the feature orchestrator. Archiving takes its role threads with it. Leave uncommitted work in the worktree, note the cancellation on the Issue, run `watch done --issue N` and mark the row `cancelled`.

### What is in progress

Any chat answers directly from open Issues, pull requests, issue branches, `watch status`, the feature lists and bb threads. It uses plain states: working, waiting for your answer, waiting for another change, queued, stopped with nobody working on it, ready but not yet live. Open Issues nobody has started are summed up in one line.

## Shared interfaces

### Start commands

The main checkout is the parent folder of `git rev-parse --git-common-dir`.

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self --parent-notifications stuck \
  --permission-mode <mode> --title "feature: <slug>" \
  --provider <provider> --model <model> --reasoning-level <level> \
  --environment <main checkout> --prompt-file -
bb push-notifications thread <new id> --level muted
```

- `<slug>`: lowercase words joined by hyphens, unique in the feature list. After the Issue exists, the title becomes `#N feature: <slug>`.
- A rejected start: try the next model in the order. All unavailable: `watch outage`.
- If `muted` cannot be set: stop the new thread, then retry once. If it still fails, leave the feature `queued` and tell the owner it needs attention.

### First message

```text
You are a feature orchestrator, not a role. Follow "Parallel features" in docs/agents/PROCESS.md.
Feature: <slug>
Request: <the owner's words for this feature>
Order: <position in the list, and what it waits for or none>
Open work it may collide with: <Issues and pull requests, or none>
```

### Status block

This is the final reply of every turn of a feature orchestrator. It is also sent with `bb thread tell <parent>` when there is a new question, summary, Issue number, planned file list, design picture, completion or blocker.

```text
STATUS <slug> issue=<N|none> state=<working|needs-owner|waiting:<order|slug|#N>|done|cancelled|cannot-continue>
Owner: <everything still to be shown or asked, numbered questions with options and a recommendation, picture paths; or none>
Coordination: <planned files and contracts, branch, pull request; or none>
Next: <next step>
```

- `<parent>` is read at send time from `bb thread show "$BB_THREAD_ID" --json` at `thread.parentThreadId`. It is never remembered.
- If `tell` fails, do not loop. The final reply holds the same text, and the receiving chat reads it at its next check.
- A repeated block is normal. The receiving chat does not ask a question twice.

### Messages from the receiving chat

```text
OWNER ANSWER <slug>
Question: <the question as asked>
Answer: <the owner's words>
```

```text
ORDER <slug>: <wait for <slug|#N> | continue>
```

### Check message

```sh
bb thread tell "$BB_THREAD_ID" --send-at 30m --message-file -
```

```text
[self check] Check every thread you started and every change you are waiting for, as in "Parallel features".
```

### Feature list

Path: `<main checkout>/.runtime/features/<work>.md`, where `<work>` is the ID printed by `watch mark`. It is ignored by Git and never committed. Only the receiving chat writes it.

```text
| order | slug | thread | issue | state | waiting for | cleared | open questions |
```

States are those of the status block plus `queued`. A `queued` row also holds the owner's words for that feature below the table, so it survives a replacement. If the file is missing or unreadable, rebuild it from child threads, their status blocks and the previous chats' logs before starting anything.

## Files

| File | Change and reason |
| --- | --- |
| `docs/agents/PROCESS.md` | Add `## Parallel features`, including the feature orchestrator permission rule. Change "Starting a role" (no blocking wait; role permission modes stay), "Quiet operation" (only the receiving chat notifies) and "Recovery, marking and supersession" (only the receiving chat marks; "background orchestrators" become feature orchestrators). |
| `AGENTS.md` | In the feature request section, name the three thread kinds and link the new section. |
| `.bb/AGENTS.md` | Say that only a first message from the receiving chat makes a child a feature orchestrator. |
| `.bb/skills/eb-workflow/SKILL.md` | Add the several-features step. Remove the blocking wait. Role permission modes stay. |
| `docs/agents/BB.md` | Align the fallback bullets and name feature orchestrators. |
| `docs/agents/WATCHDOG.md` | State that the watchdog does not watch feature orchestrators, the receiving chat does, and a replacement rebuilds from the feature list. |
| `orchestrator/test_parallel_rules.py` | New tests. |
| `docs/HANDOFF.md` | Row for #383 at the sync step. |
| `docs/adr/0031-parallel-feature-orchestrators.md` | The ADR below. Mark it `Accepted` before QA. |

Existing tests stay unchanged. Keep the model order strings, the `watch` command names and the order of the `switch` steps, which tests check. Avoid the phrases banned by `orchestrator/test_owner_rules.py`, for example "waits on the owner".

## Risks and edge cases

- **Rules can be skipped.** Nothing in code enforces them. The rehearsal below tests the bb behavior they rely on, not every model's obedience.
- **Detection delay.** A quota-warning reply or a silent stop is noticed within 30 minutes, not at once.
- **Token cost.** Check messages and wake-ups use subscription capacity. A chat with feature orchestrators keeps checking until every feature is done or cancelled, even while all wait for the owner.
- **Permissions.** Antigravity role threads keep running in `full` under an `auto` chat, as today. Feature orchestrators in such a chat skip Antigravity, which uses more Codex or Claude capacity.
- **Two chats at the same moment** may both take similar work. The second look after Issue creation and the merge rule catch it. Duplicate Issues with different numbers still need a person or chat to notice the overlap.
- **Replacement race.** A replacement may look before children have been moved. It therefore lists the previous chats' children too.
- **A message sent to a replaced chat** is lost there. The status block on the sender keeps it.
- **Blocking question dialog.** On the computer the dialog blocks the receiving chat's turn until the owner answers, so the receiving chat defers opening it until no unfinished local feature is `working`, `waiting:order`, waiting for a provider retry or outage check, or `queued` with a free slot and finished dependencies. Held questions stay in `open questions` instead of stopping active local features for clearance (including after file-list changes), completion handling, queued starts or recovery. Two limits remain: (a) a held question is not asked until active local work finishes or pauses (meanwhile "what is in progress" shows it as waiting for the owner's answer); and (b) if a dialog opens while a feature waits on another chat's open Issue or pull request and that external change finishes first, its next clearance waits until the owner answers (and a new request typed in that chat waits for the dialog to close).
- **A single-feature chat** now ends turns while waiting, which shows a short line in the chat and sends no notification.
- **Live recovery** of a real quota limit or head replacement cannot be forced.

## Verification

New tests, the fewest that add proof:

1. A rules test: the section exists; it contains `--parent-notifications stuck`, `--level muted`, `--send-at`, the status block, `waiting:<order|slug|#N>`, `ORDER <slug>`, `OWNER ANSWER`, `.runtime/features/` and the blocking-dialog deferral rule (`open questions`, no dialog while another local feature is `working`, `waiting:order` or eligible `queued`); `.bb/AGENTS.md` and the skill refer to it; "Starting a role" no longer tells orchestrators to block on `bb thread wait`.
2. A watchdog test with the existing fake bb: a child thread gets exit `4` from `check`, and one record holding two Issues stays open after `done --issue`.

Refusal of `mark` for a child and moving children at handover are already tested.

Rehearsal by the orchestrator before QA, with temporary threads and no file changes: start a `stuck`, `muted` child that starts one trivial grandchild. Record that:

- the grandchild's finish wakes the child;
- the child's finished turn does not wake the parent, and `tell` does;
- the grandchild's resolved notification level is `muted`;
- `watch mark` exits `5` and `watch check` exits `4` in the child;
- `bb thread output` returns the status block;
- a check message queued with `--send-at` arrives.

Then archive the temporary threads. QA checks this record. If any item fails, return to this plan.

| Criteria | How verified |
| --- | --- |
| 1, 2, 11, 12 | Rules review and rules test; rehearsal for nesting |
| 3, 6, 7, 8 | Rules review of order and collisions |
| 4, 10, 14, 15 | Rules review; rehearsal for `muted` and reporting |
| 5, 13, 21 | Rehearsal for wake-ups and check message; rules test for no blocking wait |
| 9 | QA follows the "What is in progress" rule once, read only |
| 16, 17 | Watchdog tests, existing and new; rehearsal |
| 18, 19 | Existing handover tests; rules review of recovery |
| 20 | Rules review against bb's archive and stop behavior |

`python -B -m unittest discover -s orchestrator -t .`, `ruff check --isolated orchestrator`, `python -B -m orchestrator roles` and the Issue workflow test must pass.
