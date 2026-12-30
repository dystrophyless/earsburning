# Parallel features

This module holds the full multi-feature orchestration protocol referenced from
[PROCESS.md](PROCESS.md#parallel-features).

Terms: the **receiving chat** got the owner's request. A **feature orchestrator**
is its direct child that runs one feature. **Role threads** are children of
whoever runs the feature. A thread is a feature orchestrator only if the
receiving chat's first message says so. A thread told to read a role file is
only that role.

## Starting

- A single feature in a free chat is run by that chat, as today.
- For several features, or a new separate change in a chat already running one,
  each new feature gets a feature orchestrator. A correction to a running
  feature goes to the planner's `revise` step.
- The receiving chat runs `watch mark` once, writes the feature list, then
  starts orchestrators.
- At most three feature orchestrators of one chat work at a time (subject to
  the [quota concurrency caps](#quota-concurrency-caps-and-session-hygiene)
  below). A feature waiting for the owner or for another feature does not
  count. The rest are `queued` in the feature list and start in order as places
  free up. A fix for breakage on the live site starts at once.
- Models follow the main session model order with explicit provider, model and
  reasoning level.
- A feature orchestrator runs in the main checkout environment and creates its
  Issue worktree itself.
- Receiving chats and feature orchestrators always run with
  `--permission-mode auto`, never Antigravity (`acp-antigravity`). Role threads
  keep the existing policy: `auto`, and `full` on Antigravity, also in Telegram
  work.
- Only the receiving chat starts feature orchestrators. A role thread never
  does, and neither does a feature orchestrator.

## Quota concurrency caps and session hygiene

To keep provider usage predictable across the workspace (sized for 2 Claude Pro,
2 ChatGPT Plus and 1 Google AI Pro accounts) and prevent context decay:

- **Project-wide concurrency caps:**
  - At most **1 heavy feature** (Track `M` or `L` actively in Dev, QA or Final
    Review) running at a time across the project; lighter Track `S` or planning
    work may fill remaining slots up to the 3-orchestrator ceiling when pools
    are healthy.
  - At most **2 Gemini Dev** threads concurrently across the project.
  - At most **1 Sonnet Dev** thread (`dev_critical` or fallback) concurrently.
  - At most **1 Opus QA** thread concurrently.
  - **Finish active QA and Final Review before starting new heavy Dev waves**
    so review findings close cleanly instead of competing for the same quota
    windows.
- **Fresh feature-orchestrator session hygiene:**
  - Run **one fresh feature orchestrator per substantial feature** rather than
    stacking 5+ Issues sequentially inside one long, compacted chat.
  - A fresh feature orchestrator keeps its prompt window lean, reads only the
    current Issue's artifacts and exits cleanly once its PR is merged or
    cancelled.

## Order and collisions

- Before starting, read open Issues, branches, pull requests and the feature
  lists.
- Two changes collide when they need the same behavior, screen, contract, data
  or file. The handoff table alone is not a collision.
- A dependency decides the order first. Otherwise: live-site fixes, then order
  received. Across chats, order received is the Issue number.
- A dependency known at the start keeps the later feature `queued`.
- No feature orchestrator launches Dev until the receiving chat sends it
  `ORDER <slug>: continue`. When ready for Dev, on every track, it reports its
  planned files and contracts with state `waiting:order` and ends its turn. A
  changed file list needs a new `continue`.
- The receiving chat handles these requests one at a time. It first compares
  the request with every feature already cleared and not yet merged, and every
  earlier outstanding feature, using reported files or, before those exist, the
  request and specification. For another chat's work it reads the specification
  and plan in that Issue's worktree.
- Without a collision it records `cleared` in the feature list and sends
  `continue`. Otherwise it sends `wait for <slug|#N>`, and clears the later one
  only after the earlier one is merged or cancelled. The later one then merges
  `origin/main` and revises its plan if needed.
- A live-site fix is cleared first, and features that collide with it are told
  to wait.
- A chat running its own feature makes the same comparison before it launches
  Dev.
- Right after creating an Issue, its orchestrator lists open Issues again, to
  catch another chat that started at the same moment.
- Across chats, the waiting side records the wait with
  `python -B -m orchestrator watch wait --issue N` and checks the earlier pull
  request when woken with `wait-finished`.
- The owner is asked about order only when two requests contradict each other
  in meaning.
- A blocking owner question dialog is never opened while another local feature
  can still need clearance (including after a file-list change), completion
  handling, a start or recovery, so `ORDER` requests are never held behind an
  open dialog (see [Talking to the owner](#talking-to-the-owner)).

## Talking to the owner

- Only the receiving chat talks to the owner. Ask only with the question dialog
  (options plus free text); if the model has no dialog, use
  `python -B -m orchestrator bridge report question` (see
  [Phone requests](PROCESS.md#phone-requests)). Each question names its feature
  in plain words, uses choices that name the options instead of bare yes or no,
  and avoids approval phrasing for ordinary product questions.
- On the computer, the question dialog blocks the receiving chat's turn until
  the owner answers, and a cleared `working` feature can still need a new
  `ORDER` after a file-list change, completion handling (`watch done --issue N`
  and reporting), or recovery from a failure, quota warning or silent stop.
  When the receiving chat has any unfinished feature orchestrator, it opens a
  blocking question dialog only at the end of a turn, after handling every
  pending status block, `ORDER` request, completion, cancellation, recovery and
  eligible `queued` start, and only when no unfinished local feature (including
  any run directly by the receiving chat) is `working`, `waiting:order`,
  waiting for a provider retry or provider wait (kept as `working` here), or
  `queued` with a free slot and finished dependencies.
- Features in `needs-owner`, unrecoverable `cannot-continue`, a `queued` row
  halted after `muted` failed twice, or waiting directly or indirectly on one
  of those or on another chat's open Issue or pull request do not hold the
  dialog back (preventing deadlocks when two features need the owner or another
  chat is slow).
- While a blocking dialog is deferred, record each unanswered question in the
  feature list under `open questions`, report it to Telegram at once with
  `bridge report question`, do not print it as plain numbered text on the
  computer, and end the turn. Non-blocking messages ("understood" summaries,
  completions and unrecoverable blockers) are still sent without opening a
  dialog. Once no such feature remains, open one question dialog containing all
  accumulated open questions, putting each reported question's `[q:q-xxxxxx]`
  id in its dialog prompt and omitting any question already answered in
  Telegram. When a question is answered on the computer, report
  `bridge report closed q-xxxxxx`. Treat an expired dialog as still unanswered.
  Any question arriving while a dialog is open (for example from a feature
  waiting on another chat) goes in the next dialog.
- Ask spending, irreversible deletion, outward-sending and check-bypass
  questions alone, tagged `[owner-only]`. Tag picture approvals
  `[design:d-xxxxxx]` (see [Phone requests](PROCESS.md#phone-requests)). Never
  treat words marked as from Telegram as approval for those decisions.
- A single-feature chat with no feature orchestrators has no other unfinished
  feature, so its dialog opens immediately.
- It relays the "understood" summaries, questions, design pictures, decisions
  and completion messages. It sends no progress reports.
- It never answers or approves for the owner. If a child thread raises an
  approval or question, it asks the owner and passes on that answer.
- A feature orchestrator counts an owner decision only from an `OWNER ANSWER`
  message sent by its current parent.
- It runs no `watch mark` or `watch done` and sends no
  `bb push-notifications send`.

## Ownership

- The receiving chat runs `watch mark --issue N` for each Issue a feature
  orchestrator reports. For work that already has an Issue, it marks before
  starting the orchestrator.
- Exit `5` because another chat holds the Issue: stop that feature
  orchestrator, or do not start it, and point the owner to the other chat.
- At each delivery or cancellation: `watch done --issue N`. Plain `watch done`
  runs only when every listed feature is `done` or `cancelled`.
- A feature orchestrator runs `watch check` before a turn that changes
  something. Exit `4` is normal and it proceeds. Exit `3` means stop without
  changes. Any other error: change nothing and report `cannot-continue`. It may
  run `watch wait --providers` and `watch wait --clear` for its own blocked
  helper launches; it still runs no `watch mark` or `watch done`.

## Waiting and checking

- After starting or messaging a thread, an orchestrator ends its turn with one
  short line, or the status block for a feature orchestrator. This replaces the
  blocking wait in [Starting a role](PROCESS.md#starting-a-role).
- No chat schedules a message to itself while waiting. Scheduled retries of a
  helper remain allowed. The watchdog wakes the chat that must act (see
  [Watchdog wake-ups](PROCESS.md#watchdog-wake-ups)).
- On every wake-up, the receiving chat first reads the latest status block
  (`bb thread output`) of every idle feature orchestrator, whatever the feature
  list says. It answers every pending request for `ORDER`, records `waiting`,
  `done` or `cancelled`, handles `cannot-continue`, and sends non-blocking
  items not yet passed on (summaries, completions and unrecoverable blockers).
  Only `done` or `cancelled` runs `watch done --issue N`; a `waiting` feature
  stays recorded. It records unanswered owner questions in `open questions` and
  reports them with `bridge report question` instead of opening a dialog yet.
  Next it follows [Watchdog wake-ups](PROCESS.md#watchdog-wake-ups) and starts
  any eligible `queued` feature. Only at the end of the turn does it open a
  blocking question dialog, and only when the dialog rule in
  [Talking to the owner](#talking-to-the-owner) allows it.
- Before acting on a helper named in a wake-up, confirm with `bb thread show`
  that it is still your child, not archived and still in the reported state.
  When a role thread finishes normally, read its `bb thread output` and
  continue the process.
- When waiting for another chat's change, run
  `python -B -m orchestrator watch wait --issue N` and end the turn.
- When no allowed provider can start a helper, run
  `python -B -m orchestrator watch wait --providers <ids> --role <role> --for <key>`
  (using the dispatch name such as `dev-critical` or `plan-review-complex`, not
  the underscore config key) and end the turn; when all three providers are
  unavailable, run `watch outage` first. When starting or cancelling a launch
  that had a provider wait (including via another wake-up or owner message),
  run `python -B -m orchestrator watch wait --clear --role <role> --for <key>`.

## Recovery

- A failed feature orchestrator follows the existing `switch` steps in
  [Recovery, marking and supersession](PROCESS.md#recovery-marking-and-supersession),
  in the same order. The receiving chat is the "chat doing the recovery". The
  fallback follows the main session model order.
- The fallback gets the first message below plus the previous thread ID, reads
  its log, reuses finished role results and waits for running role threads. It
  keeps the `feature: <slug>` (or `#N feature: <slug>`) title, continues the
  item numbers without reusing them, and is set to `muted` and `stuck` again.
- A replacement receiving chat, before starting anything:
  1. Runs `watch check`.
  2. Reads `.runtime/features/<work>.md`.
  3. Lists children of itself and of every previous chat, with
     `--include-hidden`.
  4. Reads each feature orchestrator's `bb thread output` and each active
     helper's last log event once.
  5. Relays answers that were given in the previous chats' logs but never
     passed on, and records every open question that has no owner answer there
     in `open questions` (opening a blocking dialog only after the restart
     checks below, under the dialog rule in
     [Talking to the owner](#talking-to-the-owner)).
- Before starting any listed feature that is unfinished and has no live thread,
  including a `queued` one, it applies [Starting](#starting) and
  [Order and collisions](#order-and-collisions) again. It starts it only if a
  place among the three is free (a live-site fix starts at once) and everything
  it depends on or must wait behind is merged or cancelled. Otherwise the
  feature stays `queued`. A feature not recorded `cleared` still needs
  `continue` before Dev. It never takes over a feature that has a live thread.

## Cancellation

Stop the feature orchestrator, then each of its role threads, delete their
queued messages, and archive the feature orchestrator. Archiving takes its role
threads with it. Leave uncommitted work in the worktree, note the cancellation
on the Issue, run `watch done --issue N` and mark the row `cancelled`.

## What is in progress

Any chat answers directly from open Issues, pull requests, issue branches,
`watch status`, the feature lists and bb threads. It uses plain states:
working, waiting for your answer, waiting for another change, queued, stopped
with nobody working on it, ready but not yet live. Open Issues nobody has
started are summed up in one line.

## Shared interfaces

### Start commands

The main checkout is the parent folder of `git rev-parse --git-common-dir`.

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self --parent-notifications stuck \
  --permission-mode auto --title "feature: <slug>" \
  --provider <provider> --model <model> --reasoning-level <level> \
  --environment <main checkout> --prompt-file -
bb push-notifications thread <new id> --level muted
```

- `<slug>`: lowercase words joined by hyphens, unique in the feature list.
  After the Issue exists, the title becomes `#N feature: <slug>`.
- A rejected start: try the next model in the order. All unavailable: run
  `watch outage`, then
  `watch wait --providers <ids> --role <role> --for <key>` and end the turn.
- If `muted` cannot be set: stop the new thread, then retry once. If it still
  fails, leave the feature `queued` and tell the owner it needs attention.

### First message

```text
You are a feature orchestrator, not a role. Follow "Parallel features" in docs/agents/PROCESS.md and docs/agents/PARALLEL.md.
Feature: <slug>
Request: <the owner's words for this feature>
Order: <position in the list, and what it waits for or none>
Open work it may collide with: <Issues and pull requests, or none>
```

#### Status block

This is the final reply of every turn of a feature orchestrator. It is also
sent with `bb thread tell <parent>` when there is a new question, summary,
Issue number, planned file list, design picture, completion or blocker.

```text
STATUS <slug> issue=<N|none> state=<working|needs-owner|waiting:<order|slug|#N>|done|cancelled|cannot-continue>
Owner: <everything still to be shown or asked, numbered questions with options and a recommendation, picture paths; or none>
Items: <numbers separated by commas, or none>
Coordination: <planned files and contracts, branch, pull request; or none>
Next: <next step>
```

- An item is anything the receiving chat must act on or pass on: a question,
  something to show, an order request, a completion, a cancellation or a
  blocker. It keeps its number however it is worded or ordered. A new thing
  takes the next number. Numbers are never reused in a feature, also after a
  replacement, which keeps the `feature: <slug>` (or `#N feature: <slug>`)
  title.
- `<parent>` is read at send time from `bb thread show "$BB_THREAD_ID" --json`
  at `thread.parentThreadId`. It is never remembered.
- If `tell` fails, do not loop. The final reply holds the same text, and the
  watchdog wakes the receiving chat if it goes unhandled.
- A repeated block is normal. The receiving chat does not ask a question twice.

#### Messages from the receiving chat

```text
OWNER ANSWER <slug>
Question: <the question as asked>
Answer: <the owner's words>
```

```text
ORDER <slug>: <wait for <slug|#N> | continue>
```

### Feature list

Path: `<main checkout>/.runtime/features/<work>.md`, where `<work>` is the ID
printed by `watch mark`. It is ignored by Git and never committed. Only the
receiving chat writes it.

```text
| order | slug | thread | issue | state | waiting for | cleared | open questions |
```

States are those of the status block plus `queued`. A `queued` row also holds
the owner's words for that feature below the table, so it survives a
replacement. If the file is missing or unreadable, rebuild it from child
threads, their status blocks and the previous chats' logs before starting
anything.
