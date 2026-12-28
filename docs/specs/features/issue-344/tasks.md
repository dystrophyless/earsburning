### watch-detect
- Goal: Create `orchestrator/watch_detect.py`, the pure detection and timing rules for the recovery watchdog. Use Python 3.11+ and the standard library, with no `bb`, file or network calls. All times are aware UTC. The module must not contain the word "incident".
  - **Interfaces:**
    - `@dataclass(frozen=True) Failure(kind, provider, key, since, reset_hint)`, where `kind` is `"limit"` or `"error"` and `provider` is `claude-code`, `codex` or `acp-antigravity`.
    - `@dataclass(frozen=True) Decision(action, until)`, where `action` is `"wait"`, `"resume"` or `"switch"`.
    - `quota_warning(text) -> tuple[bool, timedelta | None]`
    - `classify(thread, events) -> Failure | None`
    - `usable_at(pool, provider, now) -> datetime | None`
    - `decide(failure, available, resumed_at, now) -> Decision`, where `available` maps each provider to a datetime or `None`.
  - **Inputs:**
    - `thread` is the `thread` object from `bb thread show --json`: `status`, `providerId`, `updatedAt` in milliseconds and `failedTurn{turnRequestId,retryQueued}` or null.
    - `events` is the list from `bb thread log --json`: `{seq, type, createdAt (ms), data}`.
  - **`quota_warning`:** true only if there is at least one non-blank line and every one starts with `⚠ ` and contains `quota reached` or `usage limit reached`. The duration comes from `Resets in 85h43m31s`, with each unit optional. Without a time, return `(True, None)`.
  - **`classify`, status `error`:**
    - Use the latest `provider/error` or `system/error` event.
    - `provider/error` with `data.errorInfo.category == "rate-limit"` is a limit. Anything else is an error, including a failure before a turn started.
    - `key` is `failedTurn.turnRequestId`, else `seq:<n>`. `since` is the event time, else `updatedAt`.
    - A `system/thread/interrupted` event with `data.reason == "manual-stop"` after the latest error means `None`.
  - **`classify`, status `idle` on `acp-antigravity`:** return a limit only if the last `turn/completed` has `data.status == "completed"` and the last `item/completed` agent message of that turn (`data.item.type == "agentMessage"`, `data.item.text`) is a quota warning. `reset_hint` is the completion time plus the duration.
  - **Otherwise `classify` returns `None`,** including every other idle, active or starting thread.
  - **`usable_at`:**
    - Read `pool["accounts"]` from `bb pool status --json`. Each has `provider` (`claude` maps to `claude-code`, `codex` stays), `enabled`, `error`, `heldUntil` and `limitWindows[{utilization, status, resetAt (ms or null)}]`.
    - Count only enabled accounts.
    - A window is exhausted when `utilization >= 1` or `status == "rejected"`, unless its `resetAt` is already past.
    - An account becomes usable at the latest of `heldUntil` and its exhausted resets.
    - An account with a non-null `error`, an exhausted window without a reset or an unreadable value is unknown.
    - Return the earliest known account time, `now` if usable now, or `None` if unknown or there is no enabled account.
  - **`decide` for `kind="error"`:** `wait` until `since + 15 min`, then `switch`.
  - **`decide` for `kind="limit"`:**
    - If `resumed_at` is set, `wait` until `resumed_at + 15 min`, then `switch`.
    - A Gemini limit with `reset_hint is None` is unknown and gives `switch`, whatever `available` says.
    - Otherwise take `own = available[failure.provider]`. `None`, or 30 minutes or more away, gives `switch`. Exactly 30 minutes is `switch`.
    - A later time under 30 minutes gives `wait` until `own`. A time now or past gives `resume`.
- Files: `orchestrator/watch_detect.py`, `orchestrator/test_watch_detect.py`
- Depends: none
- Criteria: 6, 7, 8, 9, 10, 11, 12, 13, 19, 22
- Tests: With sanitized made-up fixtures: Codex and Claude limit events; a Gemini warning-only reply with and without a time; a reply that quotes a warning among other text; pool reset selection including a disabled account, a free short window with a spent weekly one, a hold and an unknown reset; a manual stop and an ordinary idle chat; a `decide` table for 29 and 30 minutes, unknown, after a resume and the 15-minute error rule.

### watchdog-runtime
- Goal: Create the recovery tool `python -B -m orchestrator watch …` on top of `orchestrator/watch_detect.py` (`Failure`, `Decision`, `quota_warning`, `classify`, `usable_at`, `decide`). Follow `docs/specs/features/issue-344/plan.md` and `evidence.md`.
  - **Calling `bb`:**
    - Add `exe: str | None = None` to `policy.command` and pass `BB_CLI` from the watchdog. In an automation it is `bb.cmd`, and the existing Windows mapping to `node` with the sibling `bb` file must keep working.
    - Pass multi-line text through standard input.
    - Use a 120-second timeout for log reads and thread starts.
    - Check flag names in live `--help` before relying on them.
  - **Module shape:**
    - `ORDER = (("acp-antigravity","gemini-helium","medium"), ("codex","gpt-6.2-sol","low"), ("claude-code","claude-sonnet-5-6","medium"))`
    - `tick(bb, store, now, *, only=None, treat_as_failed=False, dry_run=False) -> list[str]`
    - `main(argv) -> int`
    - `bb` has the signature of `policy.command`, so tests inject a fake.
  - **Commands:**
    - `mark [--issue N]` uses `BB_THREAD_ID` and `BB_PROJECT_ID`. Exit 5 refuses a thread with a parent, or an Issue held by another open record. It clears `stopped`.
    - `check`: exit 0 for the owner, or for a chat whose title holds the pending token; 3 for a replaced chat, printing the new thread's id and `@thread:` link; 4 for unmarked.
    - `done [--issue N]` removes an Issue, or closes the record. Closed records are kept, so old chats still get the pointer.
    - `diagnose <thread> [--resumed-at ISO]` prints JSON: `state` (`ok|stopped|failed`), `kind`, `provider`, `action` (`none|wait|resume|switch|outage`), `until`, `providers` (each `usable`, an ISO time or `unknown`). `outage` means a switch is due and no provider in `ORDER` is usable.
    - `outage`: if all three providers are unavailable, send one notification per outage and print the next try time (nearest reset, else 30 minutes). Clear the flag once any provider is usable.
    - `status`: records, last actions, checkout commit and whether it differs from `origin/main`.
    - `tick [--work ID] [--treat-as-failed] [--dry-run]`: prints nothing when there is nothing to do, and exits 1 on a failed call. `--treat-as-failed` requires `--work` and acts as a non-limit failure 15 minutes old. `--dry-run` writes and calls nothing that changes state.
  - **State:**
    - Folder: `<main checkout>/.runtime/watchdog/`, found through `git rev-parse --git-common-dir`. `EB_WATCHDOG_STATE` overrides it.
    - Writes are atomic. One lock file, stale after 15 minutes, guards every writing command.
    - Record: `{work, project, thread, issues, superseded, handovers, episode:{key,resumed_at}, pending, stopped, closed}`.
    - Shared `providers.json`: `{gemini_until, outage_notified}`. A Gemini warning records `reset_hint`, or `since + 30 min` without one. Gemini is usable when no recorded time is in the future.
  - **Tick:**
    - Look only at threads in open records. Close a record whose chat the owner archived or deleted.
    - Read a log only for `error` threads, and for idle Gemini threads whose `updatedAt` changed or that already have a pending action.
    - A healthy chat clears the episode. A successful turn after a resume starts a new episode.
    - Resume at most once per episode and record it first. Use `bb provider-retry retry` if a retry is queued, else `bb thread retry` if `failedTurn` exists, else `bb thread tell`.
    - A repeated check of the same failed turn does nothing more until it becomes due.
  - **Handover, in this order:**
    1. At 3 handovers in 24 hours, set `stopped` and notify once.
    2. Pick the first usable model in `ORDER`. After a non-limit failure or a failed resume, prefer another provider. With none usable, run the outage path and let later checks decide again.
    3. Write `pending{token, from, at}` before starting.
    4. `bb provider-retry cancel`, `bb thread stop`, then remove queued rows with `bb thread queue list` and `bb thread queue delete <thread> <message>`.
    5. `bb thread spawn` with no parent, the title containing the token, the old chat's environment and permission mode, and `--prompt-file -`.
    6. Record the new owner, then move every unarchived child (`bb thread list --parent-thread`, including hidden) with `bb thread update <child> --parent-thread <new>`.
    7. Rename the old chat `[replaced] …`. Send one `bb push-notifications send --thread <new>`, recording it before sending. Do not archive the old chat.
  - **Uncertain start:** adopt the thread whose title holds the token. Start again only if none exists 10 minutes after `pending.at`.
  - **Sweep:** for 24 hours, cancel retries on superseded chats and move leftover children.
  - **Replacement message:** name the old chats and Issues. Tell the new chat to run `watch check`, read the old logs, reuse finished children and wait for running ones, check the worktree and GitHub before any remote write, never repeat an uncertain write or create a second Issue, branch or PR, continue from the next unfinished step, and count only approvals the owner actually sent. Copy no log text.
  - **Privacy:** records, output, messages and notifications hold only ids, Issue numbers, provider names and times. Never print or store raw `bb` output.
  - **Launcher:** `orchestrator/watchdog_launcher.mjs` only spawns `python -B -m orchestrator watch tick` in its working directory with inherited output and passes on the exit code. Do not use `python3` or bash.
  - **Repository guards:** do not name a module `recovery.py` or use the word "incident". No tracked text may contain `orchestrator` followed by `start`, `resume`, `recover`, `alert`, `retire`, `trace`, `proof` or `phone`. Do not create the live automation.
- Files: `orchestrator/watchdog.py`, `orchestrator/watchdog_launcher.mjs`, `orchestrator/__main__.py`, `orchestrator/policy.py`, `orchestrator/test_watchdog.py`
- Depends: watch-detect
- Criteria: 11, 12, 13, 14, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 38
- Tests: With a fake `bb` and a temporary state folder, without real `bb` or Windows: mark rules and `check` exit codes; unmarked, stopped, idle and self-recovered chats left alone; a short reset resumes once and then switches; a handover with model choice, call order, moved children, one notification and the message contents; a second check and a crash after `pending` give one replacement; the fourth handover stops; a full outage with and without a known reset notifies once; planted emails and account names appear nowhere.

### watchdog-rules-docs
- Goal: Document the behavior so orchestrators follow it and the owner can operate it. Read `plan.md`, `evidence.md` and ADR 0021. The commands are `python -B -m orchestrator watch mark [--issue N] | check | done [--issue N] | diagnose <thread> [--resumed-at T] | outage | status | tick [--work ID] [--treat-as-failed] [--dry-run]`. `check` exits 0 (owner), 3 (replaced) or 4 (unmarked), and `mark` exits 5 when refused.
  - **Rules for `PROCESS.md`, the `eb-workflow` skill and `AGENTS.md`** (keep the last two short and link to `PROCESS.md`):
    - A main chat runs `watch mark` when taking on managed work, `mark --issue N` after creating the Issue and `watch done` at delivery or cancellation.
    - Run `watch check` before any turn that changes something. A replaced chat changes nothing and replies with the link.
    - A failed child, or a Gemini child whose reply is only a quota warning, gets `watch diagnose`. A reply that merely discusses limits is normal.
    - **wait:** schedule a retry at `until` (`bb thread retry --send-at`, or `bb thread tell --send-at` for Gemini) unless one is queued, plus a self-message 15 minutes later. A reset under 30 minutes means waiting.
    - **resume:** retry once, then switch if it fails again.
    - **switch** (reset 30 minutes or more away or unknown, or a non-limit failure after 15 minutes): without asking the owner, cancel the provider retry and stop the thread. Check partial Dev or Designer edits against allowed files. Hand allowed edits to the fallback for review and completion. Report unexpected edits, and neither discard nor commit them. Move any children, archive the old thread, then start the next usable fallback from the role policy, keeping author and reviewer models different.
    - **All providers unavailable:** run `watch outage` and schedule a self-message for the printed time. This replaces "stop and tell the owner".
    - Background orchestrators are restored the same way by the chat that started them, using the orchestrator model order.
    - That order is `acp-antigravity/gemini-helium` (medium), `codex/gpt-6.2-sol` (low), `claude-code/claude-sonnet-5-6` (medium). Update both places that name it.
    - After a merge, and before creating the automation, run `git pull --ff-only` in the main checkout.
  - **`docs/agents/BB.md`:** update the fallback section and the recommended orchestrator models to match.
  - **`docs/agents/WATCHDOG.md`:** plain owner instructions:
    - What is and is not covered.
    - Creation: `bb automation create --project <id> --name eb-watchdog --cron "*/5 * * * *" --timezone Asia/Qyzylorda --script-file orchestrator/watchdog_launcher.mjs --interpreter node --working-directory project --timeout 10m`.
    - Status (`watch status`, `bb automation list/show/runs`), pause, resume and delete, and how to update the stub.
    - The post-merge rehearsal from the plan, using temporary threads only.
    - The Windows limits from `evidence.md` (`python3` and bash fail), web and desktop notifications only until a phone is registered, and what stays unproven until a real limit or outage.
  - **Constraints:** repository documents use role names only, with no account names or emails. No tracked text may contain `orchestrator` followed directly by `start`, `resume`, `recover`, `alert`, `retire`, `trace`, `proof` or `phone`, including forms such as "orchestrator starts". An existing test rejects it. Criteria 1–5 are already evidenced in `evidence.md`, so only record their limits in the guide and do not edit anything under `docs/specs/features/`.
- Files: `docs/agents/PROCESS.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md`, `docs/agents/BB.md`, `docs/agents/WATCHDOG.md`, `orchestrator/test_watchdog_rules.py`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 11, 12, 14, 15, 16, 17, 20, 25, 26, 27, 28, 29, 36, 37
- Tests: One test that the process document and `BB.md` list the three orchestrator models in order; one that the process document, skill and `AGENTS.md` mention the watch commands; one that `WATCHDOG.md` covers create, status, pause, resume and delete.

## Reviewer notes (binding for the named tasks)

1. **watchdog-runtime:** `diagnose` records `gemini_until` (`reset_hint`, or `since + 30 min` without one) in `providers.json` under the lock whenever `classify` returns a Gemini limit, and computes `available["acp-antigravity"]` from the updated value.
2. **watch-detect, watchdog-runtime:** for an idle Gemini quota warning, `Failure.key` is `seq:<n>` of the `turn/completed` event and `since` is its completion time. Clear `episode` only when `classify` returns `None`, not when `failure.key` changes while the chat is still failing.
3. **watchdog-runtime:** `mark` exits 5 when `BB_THREAD_ID` is listed in `superseded` of any open record.
4. **watchdog-rules-docs:** three files name the model order: `docs/agents/PROCESS.md`, `docs/agents/BB.md` and `.bb/skills/eb-workflow/SKILL.md`. Update all three.
