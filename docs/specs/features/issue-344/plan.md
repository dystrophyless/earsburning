UI: none

# Plan for #344: recovery of stalled orchestration

## Approach

One small Python tool, `python -B -m orchestrator watch`, holds the detection and timing rules. The watchdog runs it for main chats, and orchestrators run the same code for their role threads. A 5-minute script automation launches it, so no model tokens are used.

- **Failure** means a thread in `error`, or a Gemini thread whose last turn completed with a reply made only of quota warning lines. An idle thread is otherwise never a failure. This covers finished work, a chat waiting for the owner and a stopped turn, including the untested app stop button. A `manual-stop` after the latest error also counts as deliberate.
- **Mark** is a local record the main orchestrator creates. The watchdog looks only at recorded chats. The record also says which chat may act.
- **Recovery** is one of four decisions:
  - Wait, if the failed provider is usable in under 30 minutes, or a non-limit failure is under 15 minutes old.
  - Resume the same chat once, after the reset.
  - Switch to a replacement. A limit switches when the reset is 30 minutes or more away or unknown. A non-limit failure switches at 15 minutes. A resumed chat that is not healthy 15 minutes later switches too.
  - Outage, when no listed provider is usable. The next check decides again.

## Files

| File | Change and reason |
| --- | --- |
| `orchestrator/watch_detect.py` | New. Pure functions: classification, Gemini warning, pool reset times, the decision. |
| `orchestrator/watchdog.py` | New. Records, lock, commands, handover, notifications, replacement message. |
| `orchestrator/watchdog_launcher.mjs` | New. Node stub that runs `python -B -m orchestrator watch tick`. |
| `orchestrator/__main__.py` | Add the `watch` command. |
| `orchestrator/policy.py` | `command()` gains `exe: str \| None = None`, so the watchdog can prefer `BB_CLI`. |
| `orchestrator/test_watch_detect.py`, `orchestrator/test_watchdog.py` | New tests with a fake `bb` and a temporary state folder. |
| `docs/agents/PROCESS.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md` | Orchestrator rules. |
| `docs/agents/BB.md` | Replace "stop when all providers are exhausted" and add the third orchestrator model. |
| `docs/agents/WATCHDOG.md` | New owner instructions: create, status, pause, resume, rehearse, remove. |
| `docs/adr/0021-orchestrator-watchdog.md` | The decision below. |

`.bb/roles.json` does not change.

## Shared interfaces

### `orchestrator/watch_detect.py`

All times are timezone-aware UTC `datetime` values. No function calls `bb`.

```python
@dataclass(frozen=True)
class Failure:
    kind: str                     # "limit" | "error"
    provider: str                 # "claude-code" | "codex" | "acp-antigravity"
    key: str                      # failed turn request id, else "seq:<n>"
    since: datetime
    reset_hint: datetime | None   # Gemini warning only

@dataclass(frozen=True)
class Decision:
    action: str                   # "wait" | "resume" | "switch"
    until: datetime | None

def quota_warning(text: str) -> tuple[bool, timedelta | None]
def classify(thread: dict, events: list[dict]) -> Failure | None
def usable_at(pool: dict, provider: str, now: datetime) -> datetime | None
def decide(failure, available: dict[str, datetime | None],
           resumed_at: datetime | None, now: datetime) -> Decision
```

- **`quota_warning`** is true only if every non-blank line starts with `⚠ ` and contains `quota reached` or `usage limit reached`. The time comes from `Resets in 85h43m31s`, with each unit optional. A warning without a time gives `(True, None)`.
- **`classify`**
  - Codex and Claude limits are `provider/error` with `errorInfo.category == "rate-limit"`.
  - A Gemini limit uses the last agent message of the last completed turn, on `acp-antigravity` only.
  - Any other `error` status is `kind="error"`, including failures before a turn starts.
- **`usable_at`** reads `accounts[]` from `bb pool status --json`, mapping `claude` to `claude-code`.
  - Only enabled accounts count.
  - A window is exhausted if `utilization >= 1` or `status == "rejected"`, and `resetAt` (milliseconds) is in the future.
  - An account becomes usable at the latest of `heldUntil` and its exhausted resets. The provider takes the earliest account.
  - A time at or before `now` means usable now. `None` means unknown, including an account `error` or an unreadable value.
- **Gemini availability** comes from the recorded warning. With no active warning it is usable. A warning without a time records `now + 30 min`.

### `orchestrator/watchdog.py`

```python
ORDER = (("acp-antigravity", "gemini-helium", "medium"),
         ("codex", "gpt-6.2-sol", "low"),
         ("claude-code", "claude-sonnet-5-6", "medium"))

def tick(bb, store, now, *, only=None, treat_as_failed=False, dry_run=False) -> list[str]
def main(argv: list[str]) -> int
```

`bb` has the signature of `policy.command`. Calls that read a log or start a thread use a 120-second timeout.

| `watch` command | Behavior | Exit code |
| --- | --- | --- |
| `mark [--issue N]` | Marks `BB_THREAD_ID`, or adds an Issue. Refuses a thread with a parent, or an Issue another open record holds. | 0, or 5 if refused |
| `check` | Says whether this chat may act, and links the replacement if not. | 0 owner, 3 replaced, 4 unmarked |
| `done [--issue N]` | Closes the work. The closed record stays, so old chats still get the pointer. | 0 |
| `diagnose <thread> [--resumed-at T]` | JSON: `state`, `kind`, `provider`, `action`, `until`, `providers`. Used for child threads. | 0 |
| `outage` | If all three providers are unavailable, notifies once per outage and prints when to try again (nearest reset, else 30 minutes). | 0 |
| `status` | Records, last actions, checkout commit and whether it differs from `origin/main`. | 0 |
| `tick [--work ID] [--treat-as-failed] [--dry-run]` | One check. Prints nothing when there is nothing to do. The rehearsal flag requires `--work`. | 0, or 1 on a failed call |

**State** lives in `<main checkout>/.runtime/watchdog/`, which Git ignores. The main checkout is found through `git rev-parse --git-common-dir`, so worktrees share it. `EB_WATCHDOG_STATE` overrides it for tests and rehearsal. Writes are atomic. One lock file, considered stale after 15 minutes, guards every command that writes.

```json
{"work": "w-1a2b3c4d", "project": "proj_x", "thread": "thr_x", "issues": [344],
 "superseded": [], "handovers": [], "episode": {"key": null, "resumed_at": null},
 "pending": null, "stopped": false, "closed": false}
```

A shared `providers.json` holds `gemini_until` and `outage_notified`. Records hold only ids, Issue numbers, provider names and times.

### Handover order

1. Check the cap: 3 handovers in 24 hours. At the cap, set `stopped` and notify once. Marking again clears it.
2. Pick the first usable model in `ORDER`. After a non-limit failure, or a failed resume, prefer a different provider. If none is usable, it is an outage.
3. Write `pending` with a token **before** starting anything.
4. Cancel the old chat's provider retry, stop it and remove its queued messages. Confirm the queue subcommand in live help.
5. Run `bb thread spawn` with no parent: the title contains the token, the environment and permission mode are the old chat's, and the message goes through standard input.
6. Make the new chat the owner, then move every unarchived child with `bb thread update <child> --parent-thread <new>`.
7. Rename the old chat `[replaced] …`. Send one `bb push-notifications send --thread <new>`, recording it before sending.

- **Uncertain start:** on the next check, look for a thread whose title holds the token and adopt it. Start again only if none exists 10 minutes after `pending` was written.
- **Sweep:** for 24 hours, each check cancels retries on superseded chats and moves any children left behind.
- **Early arrival:** `check` also accepts a chat whose title holds the pending token.
- **Old chat wakes:** re-parenting gives it a turn (see the evidence). It runs `check`, gets exit 3, replies with the link and stops.

The old chat is not archived, so the owner can still read it and gets the pointer there.

**Replacement message.** It names the old chats and Issues and tells the new one to:

- run `watch check`;
- read the old logs;
- read children's results and wait for running ones instead of starting them again;
- check the worktree and GitHub before any remote write;
- continue from the next unfinished step;
- count only approvals in messages the owner actually sent.

It contains no log text.

### Orchestrator rules (documents)

- Run `watch mark` when taking on managed work, `mark --issue N` after creating the Issue, and `watch done` at delivery or cancellation.
- Run `watch check` at the start of every turn that could change something.
- On a failed or quota-warning child, run `watch diagnose`, then:
  - **wait:** schedule the retry at `until` (`bb thread retry --send-at`, or `bb thread tell --send-at` for Gemini) unless one is queued. Also schedule a self-message 15 minutes later.
  - **resume:** retry once. If it fails again, switch.
  - **switch:** cancel the retry, then stop the thread. Check partial Dev or Designer edits against allowed files. Give allowed edits to the fallback. Report unexpected ones, and neither discard nor commit them. Archive the old thread after moving any children it has, then start the next usable fallback.
  - **none usable:** run `watch outage` and schedule a self-message.
- A background orchestrator is restored the same way, using `ORDER`.

### Staying in step with merged code

The installed automation is only the Node stub. Every check imports the code from the main checkout, so merged changes apply as soon as that checkout is updated.

- Before creating the automation, and after each merge, the orchestrator runs `git pull --ff-only` in the main checkout.
- The watchdog never changes Git itself.
- `watch status` shows a stale checkout, as far as the last fetch knows.
- If the stub itself changes, run `bb automation update <id> --script-file orchestrator/watchdog_launcher.mjs`.

```sh
bb automation create --project <id> --name eb-watchdog --cron "*/5 * * * *" \
  --timezone Asia/Qyzylorda --script-file orchestrator/watchdog_launcher.mjs \
  --interpreter node --working-directory project --timeout 10m
```

## Risks and edge cases

- **Instructions, not code, stop a superseded chat.** The record names one owner, but a model could skip `check`.
- **A forgotten `mark`** leaves the chat uncovered.
- **Gemini wording** may change, so a limit is missed.
- **Per-model weekly limits** are not in the reset calculation. The single resume then leads to a switch.
- **A replacement may ask for command approval** under the inherited permission mode. The watchdog leaves it waiting, and permissions are never widened.
- **Laptop restarts** can make a failure already older than 15 minutes, so replacement is immediate.
- **Notifications** reach web and desktop only until a mobile device is registered.
- **Private data:** pool output contains emails. Keep only provider and times, and never print or store raw `bb` output.
- **Existing guard test:** tracked text must not match `orchestrator (start|resume|recover|alert|…)`, so avoid phrases such as "orchestrator resumes". Module names must not be `recovery.py`, and modules must not contain "incident".

## Verification

| Criteria | Before merge | After merge |
| --- | --- | --- |
| 1–5 | `evidence.md`. All capabilities work, so nothing is blocked. | None |
| 6–10, 13 | Unit tests with sanitized events and pool data, including a free 5-hour window with a spent weekly one. | First real limit of each provider |
| 11, 12, 14 | Tests of `decide` and `diagnose`; review of the rules. | First real child failure |
| 15, 16 | Review of the rules. | First real Dev or Designer switch |
| 17–24 | Tests for mark rules, stopped and idle chats, timing and model order. `tick --dry-run` on live data. | Rehearsal |
| 25–28 | Test of the replacement message; review of the rules. | Rehearsal, then first real handover |
| 29–33 | Tests: exit codes, a second check, a crash between steps, one owner per Issue, the fourth handover, one notification. | Rehearsal |
| 34, 35 | Tests with all providers unavailable. | Only a real outage |
| 36, 37 | Document review. | Follow `WATCHDOG.md` |
| 38 | Test that planted emails and names never reach records, output or messages. | Inspect records after rehearsal |

Only live runs can prove how a model replacement behaves (25–28, 35) and how real limit events look later.

**Rehearsal after merge**, using temporary threads only:

1. Create the automation and confirm silent runs.
2. Start a temporary chat with one temporary child, and mark it.
3. Run `tick --work <id> --treat-as-failed` twice, expecting one replacement, a moved child and one notification.
4. Message the old chat and expect a pointer.
5. Repeat up to the cap.
6. Close the record and archive the test threads.

Real limits, real role switches and a full outage cannot be forced safely. They are confirmed when they first happen, and that is reported as still unproven until then.

Lint with Ruff and run `python -B -m unittest discover -s orchestrator -t .`. Tests must not need `bb` or Windows, because CI runs on Linux.
