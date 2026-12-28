# Watchdog guide

This guide explains how to operate the recovery watchdog for earsburning's
marked main chats. For the rules that chats follow, see
[recovery, marking and supersession](PROCESS.md#recovery-marking-and-supersession).
For the design decision, see [ADR 0021](../adr/0021-orchestrator-watchdog.md).

## What is covered

- Marked main chats that enter `error` or complete a Gemini
  (`acp-antigravity`) turn whose final reply consists only of a quota warning.
- Waiting and resuming once when the provider resets in under 30 minutes.
- Switching without asking the owner when a reset is 30 minutes or more away,
  when the reset is unknown, or when a non-limit failure stays unresolved for
  15 minutes (or 15 minutes after a failed resume).
- Using only the main session model order:
  `acp-antigravity/gemini-helium` (medium), `codex/gpt-6.2-sol` (low),
  `claude-code/claude-sonnet-5-6` (medium).
- Moving unarchived child threads to the replacement and keeping the old chat
  open (renamed `[replaced] …`) so the pointer stays visible.
- At most 3 handovers per piece of work in 24 hours. Only reaching the handover
  cap sends a notification; handovers, rejected starts, waiting phone records
  and full three-provider outages are silent and show in `watch status`.

During a full outage the watchdog retries the existing chat (at the nearest
known reset, else every 30 minutes) without counting a handover. The outage
flag clears once a turn succeeds.

A replacement gets the first chat's permission mode, or the widest mode its
provider supports below it, never a wider one. If you narrow the current chat's
mode by hand, later replacements keep the narrower mode. Unattended recovery
needs a main chat running in `full`: in narrower modes a replacement can stop
and wait for command approval, and Gemini does not support `auto`. If a start fails, the next check
after 10 minutes tries the next usable provider, without notifying the owner.

## Phone records

The [phone bridge](PHONE.md) marks its session chat as a phone record. It is
recovered like other marked chats, with these differences. Only providers that
offer the `auto` permission mode replace it, always in `auto`; if none is
usable, it waits as in an outage. The replacement message points to the
[phone requests rules](PROCESS.md#phone-requests). `watch done` without
`--issue` leaves the record open, because only the bridge closes it, and a
closed record is never resumed or replaced.

## What is not covered

- Unmarked chats, ordinary chats, role threads and feature orchestrators.
  (The watchdog does not watch feature orchestrators; the receiving chat
  watches them and role threads using `watch diagnose` and queued check
  messages. A replacement receiving chat rebuilds from the feature list at
  `<main checkout>/.runtime/features/<work>.md` and the previous chats'
  children before starting anything; see
  [Parallel features](PROCESS.md#parallel-features).)
- Deliberate owner stops (`manual-stop`) or idle chats waiting for an answer
  or approval.
- A thread that still reports working while making no progress.
- Switching accounts within the same provider (the Account Pooler handles that).
- Enabling disabled accounts, changing quotas, merging pull requests or
  promoting to production.
- Recovery while bb or the laptop is off; checks continue once both run again.

## Commands and exit codes

All commands live under `python -B -m orchestrator watch`:

| Command | Purpose | Exit code |
| --- | --- | --- |
| `mark [--issue N]` | Mark the current main chat or attach an Issue | `0`, `5` if refused, `1` on error |
| `check` | Verify whether this chat may act and print the replacement link if not (no link while the replacement is still starting) | `0` owner, `3` replaced, `4` unmarked, `1` on error |
| `done [--issue N]` | Remove an Issue or close the record (kept for pointers) | `0`, `3` if this chat is being replaced, `1` on error |
| `diagnose <thread> [--resumed-at T]` | Print JSON decision for a child thread | `0`, or `1` on error |
| `outage` | Flag when all three providers are unavailable and print next try time | `0`, or `1` on error |
| `status` | Show records, last actions, checkout commit and drift from `origin/main` | `0` |
| `tick [--work ID] [--treat-as-failed] [--dry-run]` | Run one watchdog check (silent when idle) | `0`, or `1` on failed call |

State lives in `<main checkout>/.runtime/watchdog/` (ignored by Git) so
worktrees share it. Set `EB_WATCHDOG_STATE` to override it for tests or
rehearsal. Records, output, handover messages and notifications hold only ids,
Issue numbers, provider names and timestamps — never credentials, account
emails or account names.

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

Notifications reach `web` and `desktop` only until a mobile device is
registered in bb.

Real limits for each provider (including per-model weekly limits), real
Dev/Designer switches with partial edits, full three-provider outages and
end-to-end behavior of replacement model sessions cannot be safely forced
during setup. They stay unproven until they first occur live.
