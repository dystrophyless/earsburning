# Watchdog guide

This guide explains how to operate the recovery watchdog for earsburning's
marked main chats and their helpers. For the rules that chats follow, see
[recovery, marking and supersession](PROCESS.md#recovery-marking-and-supersession)
and [watchdog wake-ups](PROCESS.md#watchdog-wake-ups). For the design
decisions, see [ADR 0021](../adr/0021-orchestrator-watchdog.md) and
[ADR 0033](../adr/0033-watchdog-watches-helpers.md).

## What is covered

### Marked main chats

- Marked main chats that enter `error`. (Role threads still use `watch diagnose`
  for Gemini `acp-antigravity` quota warnings, and `watch outage` still checks
  all three providers.)
- Waiting and resuming once when the provider resets in under 30 minutes.
- Switching without asking the owner when a reset is 30 minutes or more away,
  when the reset is unknown, or when a non-limit failure stays unresolved for
  15 minutes (or 15 minutes after a failed resume).
- Using only the receiving-chat model order (providers offering `auto`, never
  Antigravity): `codex/gpt-6.2-sol` (low), `claude-code/claude-sonnet-5-6`
  (medium).
- Moving unarchived child threads to the replacement and keeping the old chat
  open (renamed `[replaced] …`) so the pointer stays visible.
- At most 3 handovers per piece of work in 24 hours. Only reaching the handover
  cap sends a notification; handovers, rejected starts and full provider
  outages are silent and show in `watch status`.

During a full outage the watchdog retries the existing chat (at the nearest
known reset, else every 30 minutes) without counting a handover. The outage
flag clears once a turn succeeds. When another usable provider exists, the
outage flag is not set.

Every marked receiving chat and every replacement runs in `auto` on a provider
that offers `auto` (never Antigravity). `watch mark` refuses an unsafe chat
with exit `6`; `watch check` exits `6` when it would otherwise return `0` or
`4`. If a replacement start fails, the next check after 10 minutes tries the
next usable provider, without notifying the owner.

### Helpers and waits

For open marked work (not closed, not stopped and without a pending
replacement), the script reads threads started by the marked chat and by its
feature orchestrators (whether dispatched or started directly; gate records are
not read). It uses fixed times and no model, and when nothing is wrong it sends
nothing. Its only new action is sending a `[watchdog]` wake-up message to the chat that
must act. It deletes no queue rows and never stops, retries or replaces a helper
itself.

| Reason | Limit | What triggers it | Who is woken |
| --- | --- | --- | --- |
| `hung` | 30 minutes | Helper in a turn (`active` or `starting`), no pending interaction, not manually stopped, with no new log event (a message added to a running turn is not progress) | Parent |
| `stalled` | 30 minutes | Idle feature orchestrator, not manually stopped, latest status `working` or unreadable, and no hold (child in a turn or waiting on an interaction, live queued message on the orchestrator or a child, pending interaction, non-zero activity counter or recorded provider wait for that orchestrator) | Receiving chat |
| `unhandled-report` | 10 minutes | Idle feature orchestrator, not manually stopped, latest status `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue` (or `Owner:` lists something), with an item the receiving chat has completed no turn since | Receiving chat |
| `failed` | 15 minutes | Helper in `error`, or idle `acp-antigravity` (Gemini) ending with only a quota warning, still failing once a model provider is usable (manual-stop suppression delegates to `classify`) | Parent |
| `wait-finished` | When released | Recorded `watch wait --issue N` once no open record holds Issue `N` | Receiving chat |
| `providers-back` | `not_before` passed | Recorded `watch wait --providers` once a listed provider is usable | The chat that recorded it (or replacement receiving chat) |

Each wake-up carries a `wd-<12 hex>` token and holds only ids, Issue numbers,
work/feature/role/launch-key names, reasons, tokens, item numbers and
timestamps — never log, title or status text. No wake-up is sent to a chat that
is in a turn or has an open question for the owner; a later tick sends it if the
problem remains. Dispatched tokens are recorded once observed in the target's
log or confirmed via `delivery == "sent"` with an integer `messageSequence`;
live queued copies (`queued`, `scheduled`, `waiting`, `failed_retrying`,
`claimed`) suppress duplicates, while terminally failed copies
(`failed_exhausted` or `superseded`) stay in the queue and the wake-up is sent
again (handover deletions also allow resending). A helper retry that ends
terminally with no new log event wakes the parent once more.
Uncertain send outcomes reconcile on the next tick. One hang, unhandled report,
stuck failure or finished wait causes one wake-up across repeated checks; new
progress starts a new episode. A failed wake-up is retried at the next check,
and a failure to read one helper does not stop checking other helpers or chats.

## What is not covered

- Unmarked chats, ordinary chats, closed or stopped work, replaced chats, and
  archived or deliberately stopped helpers (`manual-stop`, except `failed` still
  follows `classify`). (A replacement receiving chat rebuilds from the feature
  list at `<main checkout>/.runtime/features/<work>.md`, the previous chats'
  children, each feature orchestrator's status and each active helper's last log
  event once; see [Parallel features](PROCESS.md#parallel-features).)
- A receiving chat that is in a turn and hung.
- A helper that keeps producing log entries without getting closer to its goal.
- Checking GitHub or pull request state.
- Reminders queued before this change.
- Switching accounts within the same provider (the Account Pooler handles that).
- Enabling disabled accounts, changing quotas, merging pull requests or
  promoting to production.
- Recovery while bb or the laptop is off; checks continue once both run again.

A silent command that runs longer than 30 minutes is reported as `hung`. The
woken chat runs `watch verify <thread>` and checks current state before stopping
anything.

## Commands and exit codes

All commands live under `python -B -m orchestrator watch`:

| Command | Purpose | Exit code |
| --- | --- | --- |
| `mark [--issue N]` | Mark the current main chat or attach an Issue | `0`, `5` if refused, `6` if unsafe chat, `1` on error |
| `check` | Verify whether this chat may act and print the replacement link if not (no link while the replacement is still starting) | `0` owner, `3` replaced, `4` unmarked, `6` if unsafe chat (when otherwise `0` or `4`), `1` on error |
| `done [--issue N]` | Remove an Issue or close the record (kept for pointers) | `0`, `3` if this chat is being replaced, `1` on error (including when the record was saved but retry cleanup did not finish; `tick` finishes the cleanup) |
| `diagnose <thread> [--resumed-at T]` | Print JSON decision for a child thread | `0`, or `1` on error |
| `outage` | Flag when all three providers are unavailable and print next try time | `0`, or `1` on error |
| `wait --issue N` | Record a wait for an Issue held by another open record | `0` recorded or `#N is not held; check it now`, `5` if refused, `1` on error |
| `wait --providers <ids> --role <role> --for <key>` | Record a provider wait when no allowed provider can start a helper (`--role` is the dispatch name such as `dev-critical` or `plan-review-complex`, not the underscore config key; `--for` matches `[a-z0-9][a-z0-9._:/-]{0,63}`) | `0` recorded, `5` if refused, `1` on error |
| `wait --clear --role <role> --for <key>` | Remove a matching provider wait (idempotent; `--role` is the dispatch name) | `0`, `5` if refused, `1` on error |
| `verify <thread>` | Check whether a child thread is hung right now (writes nothing) | `0` hung, `5` not hung (`<reason>`), `1` on error |
| `status` | Show records, last actions, checkout commit and drift from `origin/main` | `0` |
| `tick [--work ID] [--treat-as-failed] [--dry-run]` | Run one watchdog check (silent when idle) | `0`, or `1` on failed call |

State lives in `<main checkout>/.runtime/watchdog/` (ignored by Git) so
worktrees share it. Set `EB_WATCHDOG_STATE` to override it for tests or
rehearsal. Helper digests, failure state, item report times and dispatched
tokens live in `helpers.json` in that directory, and records store `waits`.
Records, output, wake-up messages, handover messages and notifications hold only
ids, Issue numbers, work, feature, role and launch-key names, reasons, tokens,
item numbers, provider names and timestamps — never credentials, account emails,
account names, log text, titles or status text.

## Create the automation

After merging the pull request, update the main checkout first:

```sh
git pull --ff-only
```

Then create the 5-minute script automation (it runs only the Node launcher
stub, so idle checks spend zero model tokens):

```sh
bb automation create --project <id> --name eb-watchdog --cron "*/5 * * * *" --timezone Asia/Qyzylorda --script-file orchestrator/watchdog_launcher.mjs --interpreter node --working-directory project --timeout 10m
```

## Status, pause, resume, delete and updates

Check local records, last actions and whether the main checkout differs from
`origin/main`:

```sh
python -B -m orchestrator watch status
```

Inspect the automation and its runs:

```sh
bb automation list --project <id>
bb automation show <automationId> --project <id>
bb automation runs <automationId> --project <id>
```

Pause or resume checks:

```sh
bb automation pause <automationId> --project <id>
bb automation resume <automationId> --project <id>
```

Delete the automation permanently:

```sh
bb automation delete <automationId> --project <id> --yes
```

Keep the main checkout current by running `git pull --ff-only` after each merge;
the watchdog never modifies Git. If `orchestrator/watchdog_launcher.mjs` itself
changes, update the installed stub:

```sh
bb automation update <automationId> --project <id> --script-file orchestrator/watchdog_launcher.mjs
```

## Post-merge rehearsal

Use temporary threads only. Leave active work untouched.

1. Create the automation and confirm runs finish silently when nothing needs
   recovery.
2. Start a temporary main chat with one temporary child, and mark the temporary
   chat with `python -B -m orchestrator watch mark`.
3. Run `python -B -m orchestrator watch tick --work <id> --treat-as-failed`
   twice. Expect one replacement, the child moved to the new thread and no
   notification.
4. Send a message to the old chat and expect it to reply with the replacement
   pointer and make no changes.
5. Repeat up to the 3-handover cap so the fourth handover stops and notifies
   once. Before each repeat, wait for the replacement to become idle:
   `--treat-as-failed` does nothing while the chat is active or starting.
6. Run `python -B -m orchestrator watch done` to close the record and archive
   the temporary threads.

## Windows limits and unproven behavior

From live checks on this Windows machine:

- `--interpreter python3` fails with exit code 9009 because `python3` is the
  Windows Store alias. Use `--interpreter node` with the launcher stub.
- `--interpreter bash` fails because `bash` resolves to WSL with no
  distribution shell.
- Inside an automation, `BB_CLI` is `bb.cmd`. Python `subprocess` runs it
  directly; `node $BB_CLI` cannot. Multi-line text is passed through standard
  input.
- Re-parenting sends the old parent a "no longer a child" message and runs a
  turn, so a superseded chat wakes, runs `watch check`, makes no change and
  ends without a message to the owner (it replies with the pointer only when
  the owner writes to it directly).
- Stopping a turn through the bb app's own stop button was not tested
  separately; idle threads are never treated as failures regardless.
- Pending live: confirming that a `bb thread tell` sent from the script
  automation starts a turn and appears in the target's log or queue (observed
  for agent sends only).

Notifications reach `web` and `desktop` only until a mobile device is
registered in bb.

Real limits for each provider (including per-model weekly limits), real
Dev/Designer switches with partial edits, full three-provider outages and
end-to-end behavior of replacement model sessions cannot be safely forced
during setup. They stay unproven until they first occur live.
