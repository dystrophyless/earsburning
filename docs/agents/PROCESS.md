# Engineering process

The chat session is the orchestrator ([ADR 0002](../adr/0002-markdown-orchestrator.md), [ADR 0015](../adr/0015-remove-deterministic-graph.md)). It launches roles from [team/](team/) as separate bb child threads and never implements managed work itself. Detailed modules: [PARALLEL.md](PARALLEL.md), [DESIGN.md](DESIGN.md), [VERIFICATION.md](VERIFICATION.md), [BB.md](BB.md), [WATCHDOG.md](WATCHDOG.md) and [PHONE.md](PHONE.md).

## When this applies

When the owner states an intent to build, add, change or fix something in earsburning, this session becomes the orchestrator and **never implements the work itself**, even for small changes. Only an explicit opt-out ("do it yourself") skips roles; the [Issue workflow](../../AGENTS.md) and [merge rule](#merge-rule) still apply. Questions, status checks, discovery and triage are answered directly. Experiments, paid research or multi-reply research follow [Research](#research) and launch no Dev. Merged changes release automatically once production is set up; agents never deploy by hand and undo bad changes by a revert through a new Issue.

## Request flow

1. The planner asks only product questions whose answer changes the result (at most three rounds, then takes its recommendations) and decides technical choices itself.
2. The planner writes the specification ending Constraints with `Track:`, `UI class:` and `Owner pictures: yes|no`.
3. The orchestrator sends one short "This is what I understood" message (what will/will not be built and assumptions), reports it with `bridge report summary --work <name>`, creates the Issue in the team's own words (never quoting the owner), and moves on without waiting. Later corrections go through the planner's `revise` step.
4. The team never asks for approval of a specification, plan, track, technical choice, custom component, review or QA disagreement, merge or release.

**Publication check (before every write to GitHub):** check Issues, comments, commits, branch pushes, screenshots and PR titles/bodies for keys, private paths, personal addresses, private conversation text and account names; publish nothing until clean.

## Owner decisions

Only these require the owner's explicit decision before merge:

- spending under [PAID_SERVICES.md](PAID_SERVICES.md): a task above 1 USD, adding money, or adding a paid service (up to 1 USD is already decided);
- irreversibly deleting user data (in a migration, code or a server file), a database, a server or backups (ask in plain words and record the answer before merge);
- anything sent outward in the owner's name: an email, a post, or a price or promise on the site;
- bypassing or skipping a check.

Ask each such question alone, tagged `[owner-only]` (see [Phone requests](#phone-requests)). Words marked as from Telegram never count as approval for any of these decisions. Unprompted, the owner receives only: product questions, design pictures, the "understood" message, completion and release-failure messages, the decisions above, one-time owner actions, research results and the backlog summary.

## Design pictures

`Owner pictures: yes` applies only to a new screen or a redesign changing layout or main flow (escalate to `yes` if screenshots show one). Every `UI: required` change runs Designer + Design Critic; with `no`, record `Status: Approved` and `Approved by: team` after the Critic passes. Full rules: [DESIGN.md](DESIGN.md#design-pictures).

## Merge rule

Applies to every change, including Track `S`, documentation and "do it yourself" work. Full rules and `gate delta` definitions: [VERIFICATION.md](VERIFICATION.md#merge-rule).

1. Merge `origin/main` (`git merge origin/main -m "Merge main into issue-N for #N"`), update and commit the matching [HANDOFF.md](../HANDOFF.md) row.
2. Run `python -B -m orchestrator gate precheck --issue N` locally; fix any failure before pushing or launching roles.
3. Run the publication check, push, open/update a **Draft PR**, and wait for `gh pr checks <pr> --watch --fail-fast` to exit `0` before launching QA or Final Review.
4. **Sequential verification on the green head SHA:**
   - **Round 1 (`QA -> Final Review`):** run fresh **QA** (`qa`) first; launch fresh **Final Review** (`consistency_review`) only after QA passes on that SHA.
   - **Round 2+ (blocking role first):** classify the diff with `python -B -m orchestrator gate delta <passed_sha> HEAD` (`D0` mechanical: precheck + CI suffices; `D1` bounded delta: blocking role first, then targeted other role only if its scope changed; `D2` full: blocking role first, then full fresh pass of the other role).
5. Run `python -B -m orchestrator gate audit-run --issue N` from the Issue worktree, add the `Metrics:` line (`Metrics: rounds=QA:<n>/FR:<n>, dev=<dev|dev_critical|mixed|diy>, deltas=<D0/D1/D2|none>, defects=<contract|plan|code|ci|none>`) and verification evidence to the PR body, run `gh pr ready <pr>`, and run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`.
6. Check `https://earsburning.app/release.json` and report under [Reporting rule](#reporting-rule). If `main` moves afterwards, merge as is only with no conflict and no changes to PR files, shared contracts, schemas or dependencies; otherwise merge `origin/main` and re-verify. Never use `--admin` or weaken checks/tests; `pending live` criteria use `Refs #N`.

### Reporting rule

Check `https://earsburning.app/release.json` for up to 30 minutes after merge ("on the site" only when ancestor of `<live>` and not `broken`; "ready, not yet live" before first setup). Full reporting and settings rules: [VERIFICATION.md](VERIFICATION.md#reporting-rule) and [Settings](VERIFICATION.md#settings).

## When the team is stuck

Covers a second plan/design `BLOCK`, a third QA/final-review failure, a stuck red check, or an unbuildable component: make one attempt with a fresh author on the next fallback model, then ask the owner once with options and one recommendation while continuing independent work. Full rules: [VERIFICATION.md](VERIFICATION.md#when-the-team-is-stuck).

## Quiet operation

- Only the receiving chat notifies the owner (`bb push-notifications thread "$BB_THREAD_ID" --level input-only` on `watch mark`, one `bb push-notifications send` plus matching `bridge report` per allowed message). bb cuts the title at 80 characters and the body at 180, so the full text stays in the chat.
- Feature orchestrators are `muted`, send no notifications and never open question dialogs.
- No progress reports, and no messages about retries, model switches or replacements.
- Receiving chats and feature orchestrators always use `--permission-mode auto`, never Antigravity (`acp-antigravity`), and run `watch mark` or `watch check` first (exit `6` stops and states what must change). Role threads keep `--permission-mode auto`, and `full` on Antigravity, also in Telegram work.
- A refused action is not retried or worked around; independent work continues.

## Research

For experiments, paid research or multi-reply research (no Dev): record done criterion, money estimate and time cap first, review existing practice, run one fresh `consistency_review` check on direction, and stop at done criterion or time cap with one recommendation. Full rules: [VERIFICATION.md](VERIFICATION.md#research).

## Tracks

The planner proposes `Track:`, `UI class:` and `Owner pictures: yes|no` in `spec.md`. Every track runs local `gate precheck` and green Draft PR CI before sequential fresh QA → fresh final review on the same commit.

| Track | Applies when | Route |
| --- | --- | --- |
| **S — Fast Track** | 1–3 files, `UI: none` or text-only `UI: minor`; touches no `infra/`, `auth`, `billing`, migrations, `openapi.yaml`, `.bb/roles.json` or visual UI. | `PM` (`spec.md`) → **1 `Dev`** (escalates to `M`/`L` on `BLOCKED`) → sync, handoff, `gate precheck` & Draft PR CI → **Fresh `QA` → Fresh final review** → [merge rule](#merge-rule). |
| **M — Standard** | 4+ files, new logic, migrations, OpenAPI, `infra/`, `auth`, `billing`, `.bb/roles.json` or ADR, with `UI: none` or text-only `UI: minor`. | `PM` (`spec` → `plan` → `tasks`) → `Spec Reviewer` → `Dev` (up to 3 disjoint parallel) → sync, handoff, `gate precheck` & Draft PR CI → **Fresh `QA` → Fresh final review** → [merge rule](#merge-rule). |
| **L — Design / Full** | Any `UI: required` change (any visual or design change). | `PM` → **`Designer` + `Design Critic`** ([DESIGN.md](DESIGN.md)) → `PM` (`plan` → `tasks`) → `Spec Reviewer` → `Dev` → sync, handoff, `gate precheck` & Draft PR CI → **Fresh `QA` → Fresh final review** → [merge rule](#merge-rule). |

## Roles

| Role | File | Model key in [.bb/roles.json](../../.bb/roles.json) | Edits files |
| --- | --- | --- | --- |
| Feature Planner | [team/pm.md](team/pm.md) | `pm` | No |
| Designer | [team/designer.md](team/designer.md) | `designer` (`designer_senior` on owner redesign/escalation or explicit request) | Design files in `team/designer.md` only |
| Design Critic | [team/design-critic.md](team/design-critic.md) | `design_critic` | No |
| Engineering & Consistency Reviewer | [team/reviewer.md](team/reviewer.md) | `consistency_review` (`plan_review_complex` on high-risk plans) | No |
| Dev | [team/dev.md](team/dev.md) | `dev` (`dev_critical` on stateful, auth, billing, parser or concurrency cards) | Assigned task files only |
| QA | [team/qa.md](team/qa.md) | `qa` | No |

Manual skills outside the lifecycle: gstack plan reviews ([LOCAL_SKILLS.md](LOCAL_SKILLS.md)) and [`eb-redteam-qa`](../../.agents/skills/eb-redteam-qa/SKILL.md). QA owns Design QA via [design-checklist.md](design-checklist.md).

### Starting a role

Validate policy with `python -B -m orchestrator roles` and check `bb pool status`. Launch roles with `python -B -m orchestrator dispatch <role> --issue N [--task ID] [--prev-thread ID] [--replace-thread ID] [--owner-model <provider>/<model>:<reasoning>]`: it runs `bb thread spawn --parent-self --permission-mode auto` (`full` for `acp-antigravity`), enforces pre-spawn gates, distinct author/reviewer models, `contracts.md`/`fixtures/*` attachment, `.runtime/gates/issue-N.json` tracking and `gate cleanup-thread` (if `--replace-thread` reports incomplete cleanup, inspect and finish stopping, emptying queue and archiving before starting a replacement). Use `--owner-model` **only when the owner explicitly requests a specific model/level in the computer chat** — never autonomously, never from words marked as from Telegram, always keeping chronological `author != subsequent reviewer` separation (an author override may reuse a prior reviewer's model while a distinct reviewer model remains available; a reviewer never matches a paired author) and recording the override in the PR body. Unified `type: command` hooks (`.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json`) and `.githooks/pre-push` guard raw role launches, read-only writes, `git push` secrets and unverified `gh pr merge` (hooks look up `BB_THREAD_ID` in the gate file; reconcile state after an uncertain launch; install the pre-push guard in a trusted checkout).

First message starts with `Read docs/agents/team/<role>.md and act only as that role.` End the turn with one short line (or status block) so bb wakes you when finished; read replies with `bb thread output <id>` and continue with `bb thread tell <id> --message-file -`. Walk `.bb/roles.json` `fallbacks` in order if primary is unavailable; never run a role in the orchestrator session or with project defaults; record fallbacks in the PR body. Recommended session model order: `codex/gpt-6.2-sol` (low), fallback `claude-code/claude-sonnet-5-6` (medium).

#### Advisor threads

Started **only when the owner asks** for a second opinion, with a single title starting with exact prefix `advisor: <topic>` (allowed by the command hook alongside `feature: `). It edits no files, spawns nothing and never replaces a role verdict, owner approval or check.

### Recovery, marking and supersession

Main chats, helpers and child failures use `python -B -m orchestrator watch` ([WATCHDOG.md](WATCHDOG.md), [ADR 0021](../adr/0021-orchestrator-watchdog.md), [ADR 0033](../adr/0033-watchdog-watches-helpers.md)): `watch mark [--issue N]`, `watch check`, `watch done [--issue N]`, `watch diagnose <thread> [--resumed-at T]`, `watch outage`, `watch wait --issue N`, `watch wait --providers <ids> --role <role> --for <key>`, `watch wait --clear --role <role> --for <key>`, `watch verify <thread>`, `watch status`, `watch tick [--work ID] [--treat-as-failed] [--dry-run]`.

Exit codes: `check` `0` (owner/pending replacement), `3` (replaced), `4` (unmarked), `6` (unsafe chat); `mark` `5` (refused), `6` (unsafe); `wait` `0` (recorded/not held/cleared), `5` (refused), `1` (error); `verify` `0` (`hung`), `5` (`not hung`), `1` (error).

No chat schedules a message to itself while waiting. Scheduled retries of a helper remain allowed. The watchdog wakes the chat that must act.

- **Mark & check:** Only the receiving chat runs `watch mark`, `bb push-notifications thread "$BB_THREAD_ID" --level input-only`, `watch mark --issue N`, `watch done --issue N` (only for `done`/`cancelled`), and plain `watch done` when all features are finished. Run `watch check` before mutating turns: exit `3` makes no change and stays silent if woken automatically (replying with the replacement `@thread:` link only when the owner writes directly); exit `6` stops and states what must change. Feature orchestrators may run `watch wait --providers` and `watch wait --clear` only.
- **Diagnose failed children:** Run `watch diagnose <thread> [--resumed-at T]` for failed children or quota-warning-only Gemini replies.
- **wait:** reset under 30 min → schedule `bb thread retry --send-at <until>` (or `bb thread tell --send-at <until>` for Gemini) unless queued, and end the turn.
- **resume:** retry once and end the turn; if still failing after 15 min (`--resumed-at`), switch.
- **switch** (reset >=30 min or unknown, or non-limit failure unresolved after 15 min — without asking the owner, follow this exact order; archiving a thread also archives its children, and a queued message can wake an old thread, so do not reorder the steps):
  1. Cancel the provider retry (`bb provider-retry cancel <thread>`).
  2. Stop the old thread (`bb thread stop <thread>`).
  3. Delete its queued messages (`bb thread queue list <thread>`, then `bb thread queue delete <thread> <message>`).
  4. Check partial Dev or Designer edits against allowed files; leave unexpected edits uncommitted, note them in the PR, neither discard nor commit them.
  5. Move children of the old thread to the chat doing the recovery (`bb thread update <child> --parent-thread <own id>`).
  6. Archive the old thread.
  7. Start the next usable fallback from `.bb/roles.json` (distinct author/reviewer models) and hand it allowed edits.
  8. Move the children from step 5 to the fallback (`bb thread update <child> --parent-thread <new>`).
- **All providers unavailable:** run `watch outage` (logs without notifying), then `watch wait --providers <ids> --role <role> --for <key>` (using the dispatch name such as `dev-critical` or `plan-review-complex`, not the underscore config key; `--for` matches `[a-z0-9][a-z0-9._:/-]{0,63}`) and end the turn. Run `watch wait --clear --role <role> --for <key>` when starting or cancelling. Use `watch wait --issue N` when waiting for another chat's Issue.
- **Feature orchestrators:** restored the same way by the receiving chat on the main session model order (`auto` only, never Antigravity). Run `git pull --ff-only` in the main checkout after merges and before creating watchdog automation.

#### Watchdog wake-ups

A `[watchdog]` message is an automatic check, never an owner answer or approval. On every wake-up, read the latest status (`bb thread output`) of each idle feature orchestrator. Before acting on a helper, confirm with `bb thread show` that it is still your child, not archived and still in the reported state.

| Reason | Action |
| --- | --- |
| `hung` | Run `watch verify <thread>`. Only on `hung`, stop it and retry once. The second time, switch. |
| `failed` | Run `watch diagnose` and follow it. Leave a queued retry that is not yet due. |
| `unhandled-report` | Read its output and handle every item. |
| `stalled` | Tell it once to continue or report. If it stalls again, switch. |
| `wait-finished` | Check the earlier Issue and pull request. If merged or cancelled, send `continue`. Otherwise record the wait again, or tell the owner nobody is working on it. |
| `providers-back` | Reconcile every listed `(role, for <key>)` launch against current work and existing child threads. Start only launches that are still needed and not already started, and run `watch wait --clear --role <role> --for <key>` after starting or cancelling a wait. |

## Lifecycle

Send the planner **one step per message** and wait for its reply before the next step.

1. **Questions.** Launch `pm` in the main checkout with the owner's intent; relay product questions with options and recommendation (at most 3 rounds; skip on `NO QUESTIONS`).
2. **Specification.** Ask `pm` for `spec.md` (`Track:`, `UI class:`, `Owner pictures: yes|no`); do not wait for approval.
3. **Issue & worktree.** Send "This is what I understood", run publication check, create Issue ([Issue template](#issue-template), [CONTRIBUTING.md](../../CONTRIBUTING.md)), run `watch mark --issue N`, create worktree `.worktrees/issue-N` on `issue-N/<slug>`, commit `spec.md`. On **Track S**, skip steps 4–6 and run one `Dev` thread from `spec.md` (escalate on `BLOCKED`). On **Track L (`UI: required`)**, run [Design step](#design-step) and commit approved design first.
4. **Plan.** Send `pm` the worktree path and artifact paths ([Planner messages](DESIGN.md#planner-messages)); save `plan.md` and ADR drafts ([ADR rules](../adr/README.md)).
5. **Tasks.** Ask `pm` for `tasks.md`; verify criterion coverage, disjoint file ownership, and no Designer-owned files on Dev cards.
6. **Plan review.** Launch fresh reviewer (`consistency_review`, or `plan_review_complex` on high-risk plans) in the worktree; first `BLOCK` revises via `pm` and re-reviews fresh; second `BLOCK` follows [When the team is stuck](#when-the-team-is-stuck). Commit planning docs.
7. **Dev.** Dispatch ready tasks via `orchestrator dispatch dev|dev-critical --issue N --task <id>` (respecting [concurrency caps](PARALLEL.md#quota-concurrency-caps-and-session-hygiene)); run `orchestrator gate verify-wave --issue N --tasks <ids>` (omit `--tasks` on Track `S`) before committing each wave. Use `gate cleanup-thread <id>` when retiring failed threads.
8. **Sync, precheck, Draft PR CI, QA → Final Review.** Follow [Merge rule](#merge-rule): merge `origin/main`, commit handoff row, run `gate precheck --issue N`, push Draft PR and wait for green CI, then run fresh **QA** first (including [design-checklist.md](design-checklist.md) for `UI: required`/`UI: minor`) and fresh **Final Review** only after QA passes; on round 2+ run the blocking role first under `gate delta`. Route design findings via [DESIGN.md](DESIGN.md#design-changes-during-dev-or-qa).
9. **Delivery.** Run `gate audit-run --issue N`, update PR body with evidence and `Metrics:`, mark ready, verify CI, merge with `--match-head-commit`, check `release.json` ([Reporting rule](#reporting-rule)), and run `watch done`.

Keep role replies short in chat (link child threads) and keep secrets, private paths, personal addresses, private conversation text and raw logs out of GitHub.

### Design step

Every `UI: required` change runs Designer + blind Design Critic in the Issue worktree, applies [Design pictures](#design-pictures), and commits `Status: Approved` (`Approved by: owner|team`) before planning. `UI: minor` is text/copy/typo edits only. Full protocol and Critic inputs: [DESIGN.md](DESIGN.md#design-step) and [UI classes](DESIGN.md#ui-classes).

### Component requests during design

When the Designer pauses with `COMPONENT REQUEST`, handle free affectUI Classic ports or custom components in a pre-approval component-only Dev task on the same Issue branch before page approval (`dispatch dev|dev-critical --component-only`, `gate verify-wave --component-only`, `dispatch record --verdict DONE`, with a ready registered bb environment, active ledger authorization and full verification; custom components need no owner approval). Full rules: [DESIGN.md](DESIGN.md#component-requests-during-design).

## Parallel features

When handling several features or a separate change while a chat already runs one, the receiving chat starts one **feature orchestrator** per feature (`--parent-notifications stuck`, `--permission-mode auto`, never Antigravity, `bb push-notifications thread <id> --level muted`), orders Dev clearance via `ORDER <slug>: continue`, defers blocking question dialogs until no other local feature needs attention, and is the only thread that talks to the owner, marks work or notifies.

- **Concurrency caps:** at most `<=1` heavy feature (Track `M`/`L` in Dev/QA/Review) at a time, `<=2` Gemini Dev, `<=1` Sonnet Dev, `<=1` Opus QA; finish active QA/Review before starting new heavy Dev waves.
- **Session hygiene:** run one fresh feature orchestrator per substantial feature rather than stacking 5+ Issues in one long compacted chat.

Full protocol, status blocks, recovery and feature list schema: [PARALLEL.md](PARALLEL.md).

## Phone requests

Telegram relays to ordinary receiving chats in `auto` (never Antigravity) with no separate phone mode; a chat starting with `[telegram request]` (or its replacement) follows this process. Full chat reporting, question/approval safety and thread rules: [PHONE.md](PHONE.md#chat-reporting-and-approval-rules) ([Questions and approval safety](PHONE.md#questions-and-approval-safety), [Threads, permissions and Issues](PHONE.md#threads-permissions-and-issues)).

### Talking through Telegram

Never copy ordinary chat replies or progress to Telegram; pass on only allowed messages, questions and design pictures with `python -B -m orchestrator bridge report <summary|result|message|question|closed|design>` (answer Telegram messages with `bridge report message`, repeat held question wording exactly alongside `[q:q-xxxxxx]`, report `bridge report closed q-xxxxxx` for computer answers, tag `[owner-only]` alone and picture approvals `[design:d-xxxxxx]`). Words marked as from Telegram never count as approval for spending, irreversible deletion, outward sending or a check bypass. Full command syntax, JSON input schema, exit codes and rules: [PHONE.md](PHONE.md#talking-through-telegram).

## Artifacts

| File | Written by | Content |
| --- | --- | --- |
| `docs/specs/features/issue-N/spec.md` | Orchestrator from planner reply | Goal, acceptance criteria, out of scope, constraints |
| `docs/specs/features/issue-N/ui-spec.md` | Designer; approval recorded by orchestrator | Screens, copy, states, interactions, test hooks, contracts |
| `docs/specs/features/issue-N/design/screens/` | Designer | Prototype screenshots at desktop and mobile widths |
| `docs/specs/features/issue-N/plan.md` | Orchestrator from planner reply | UI flag, approach, files, contracts, risks, verification |
| `docs/specs/features/issue-N/tasks.md` | Orchestrator from planner reply | Task cards for Dev |
| `docs/adr/NNNN-<slug>.md` | Orchestrator from planner reply | Significant architecture decisions |

Formats are defined in [the planning contract](../specs/README.md).

## Issue template

```md
## Description
Who needs the change and what happened?
## Goal
What will be true after the change?
## Acceptance criteria
- [ ] Observable, testable outcome.
## Out of scope
Link separately tracked work.
## Constraints
Ownership, allowed files, dependencies and evidence requirements.
```
