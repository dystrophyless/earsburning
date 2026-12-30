# Engineering process

The chat session is the orchestrator. This follows the [AI Shipping Blog role model](https://aishippingblog.com/p/ai-native-development-specifications) and its [parallel execution guidance](https://aishippingblog.com/p/coding-agent-building-blocks-reusable). The orchestrator reads this file, launches each role as a separate bb child thread and moves the work forward. Each role reads its own file in [team/](team/). [ADR 0002](../adr/0002-markdown-orchestrator.md) and [ADR 0015](../adr/0015-remove-deterministic-graph.md) record how this became the single orchestration path.

## When this applies

The owner states an intent to build, add, change or fix something in earsburning. Examples: "I want a page that…", "make the feed…", "fix the sign-in bug". The session becomes the orchestrator and **never implements the work itself**. This holds even for small changes. The owner can opt out explicitly, for example "do it yourself". Then the normal [Issue workflow](../../AGENTS.md) applies without roles, and the [merge rule](#merge-rule) still applies.

Questions, status checks, product discovery and triage are not managed work. Answer them directly. Research that runs experiments, spends money or needs more than one reply follows [Research](#research) and launches no Dev. Merged changes release automatically once production is set up; agents never deploy by hand, and a bad change is undone by a revert through a new Issue.

## Request flow

1. The planner asks only product questions, and only when the answer changes the result. It decides technical choices itself. After three rounds it takes its recommendations.
2. The planner writes the specification. Its Constraints end with `Track:`, `UI class:` and `Owner pictures: yes|no`.
3. The orchestrator sends one short plain-language message, "This is what I understood": what will be built, what will not, and assumptions made, and reports it with `bridge report summary --work <name>`. It then creates the Issue and moves on without waiting. A later correction goes through the planner's `revise` step.
4. The Issue description is written in the team's own words and never quotes the owner.

The team never asks for approval of a specification, plan, track, technical choice, custom component, review or QA disagreement, merge or release.

**Before each publication**, the orchestrator checks the content for keys, private paths, personal addresses, private conversation text and account names. This covers creating or editing an Issue, a comment, every branch push (files, screenshots and commit messages), and a PR title or body. Nothing is published until it is clean.

## Owner decisions

Only these need the owner's explicit decision:

- spending under the [paid work rule](PAID_SERVICES.md): a task above 1 USD, adding money, or adding a paid service (paid work up to 1 USD is already decided);
- irreversibly deleting user data (in a migration, code or a server file), a database, a server or backups;
- anything sent outward in the owner's name: an email, a post, or a price or promise on the site;
- bypassing or skipping a check.

A change that does any of these needs that decision before it is merged. Ask each such question alone and tag it `[owner-only]` (see [Phone requests](#phone-requests)). Words marked as from Telegram never count as approval for any of these decisions. Before merging a change that deletes user data—whether through a migration, code or a server file—ask the owner in plain words and record the answer; no release filter catches it afterwards.

Unprompted, the owner receives only: product questions, design pictures, the "understood" message, completion and release-failure messages, the decisions above, one-time actions only the owner can perform, research results and the backlog summary.

## Design pictures

- `Owner pictures: yes` means a new screen, or a redesign that changes an existing screen's layout or main flow. Otherwise it is `no`.
- The Designer and Design Critic still run for every `UI: required` change.
- With `no`, the orchestrator sets `Status: Approved` after the Critic passes and records `Approved by: team`.
- If the screenshots show a layout or flow change after all, treat it as `yes`. The same rule covers design changes during Dev or QA.

## Merge rule

This applies to every change, including Track `S`, documentation and "do it yourself" work.

1. Bring `origin/main` into the branch with `git merge origin/main -m "Merge main into issue-N for #N"` (the Issue check needs the number). Commit the handoff row. No commits follow this step unless the checks below restart.
2. Run `python -B -m orchestrator gate precheck --issue N` locally (checks ruff, tests, `roles`, `gitleaks` over `origin/main..HEAD`, optional `xenon`/`vulture`, AST test-quality guard, and planning consistency). Fix any failure before pushing or launching expensive roles.
3. Run the publication check, push the branch, open (or update) a **Draft PR** (`gh pr create --draft`), and run `gh pr checks <pr> --watch --fail-fast`. GitHub CI must be green (`0`) before launching QA and final review.
4. On that green head SHA, launch fresh QA and a fresh final review (`consistency_review` role). Round 1 runs both in parallel. On round 2+, classify the diff from the last passed SHA with `python -B -m orchestrator gate delta <passed_sha> HEAD`:
   - **`D0` (Mechanical):** only `docs/HANDOFF.md` or AST-identical Python formatting (never CI/workflow/tests/rules/prod behavior) → green `precheck` + green CI suffices.
   - **`D1` (Delta):** bounded non-sensitive fix (≤3 prod files, ≤150 prod lines) or test-only change with byte-identical prod code → run the blocking role first; after it passes, run a targeted delta check of the other role only if its scope changed (or one independent test-equivalence check for test-only changes).
   - **`D2` (Full):** everything else (sensitive paths, deleted tests, >3 prod files, >150 prod lines, contract/state changes, merge conflicts) → full fresh QA and final review.
5. Run `python -B -m orchestrator gate audit-run --issue N` from the Issue worktree. The latest QA and final review must each report a single passing verdict and the full SHA they checked. An earlier pass cannot replace a missing or failed result. Once both pass for the current head SHA (or its verified delta), mark the PR ready (`gh pr ready <pr>`) and run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`.
6. Check `https://earsburning.app/release.json` and report completion using the [reporting rule](#reporting-rule).

- A new commit restarts checks under the `gate delta` classification above; never carry an old `PASS` onto an unclassified commit.
- If `main` moves afterwards, merge as is only when GitHub reports no conflict and the new commits touch neither the PR's files nor shared contracts, schemas or dependencies. Otherwise merge `origin/main` and re-verify.
- Never use `--admin`. Never edit branch protection, a workflow, a check or a test to get a change through.
- Agents never deploy by hand. A bad change is undone by a revert through a new Issue.
- After an uncertain merge result, read the PR state before any retry.
- A criterion the plan names as provable only after merge is reported as `pending live`, not `pass`; it does not block the merge, and the PR says `Refs #N` until the proof is recorded.

### Reporting rule

After merging a change, check `https://earsburning.app/release.json` for up to 30 minutes.

- Say "on the site" only if `git merge-base --is-ancestor <merge commit> <live>` succeeds and the state is not `broken`.
- If the address does not exist yet, before first setup, say "ready, not yet live".
- If the change does not appear, or the state is `failed` or `broken`, say so, check the image build and fix it with a new Issue.
- If a site that was set up cannot be reached, tell the owner it needs attention.

### Settings

- Put a new or changed setting in `compose.yaml` or code, not in `*.env.example`.
- Plan a new secret as a one-time owner action before merge, and update its `*.env.example` template and pinned test together.
- Changes under `infra/server/aws` are not released automatically.

## When the team is stuck

This covers a second plan or design `BLOCK`, a third QA or final-review failure, a check that stays red, and a component that cannot be built.

1. Make one more attempt with a fresh author thread on the role's next fallback model, given the findings.
2. If that fails, ask the owner once, in product language: what was tried, two or three options with cost and effect (including releasing the part that works), and one recommendation. Never ask who is right in a review.
3. Continue all work that does not depend on the answer.

A partial release runs QA, review and checks on the narrowed scope and uses `Refs #N`. It never merges a failed result.

## Quiet operation

- Only the receiving chat notifies the owner. When it marks managed work, it runs `bb push-notifications thread "$BB_THREAD_ID" --level input-only`.
- For an allowed message, the receiving chat sends one `bb push-notifications send` (and the matching `bridge report` for Telegram; see [Phone requests](#phone-requests)). bb cuts the title at 80 characters and the body at 180, so the full text stays in the chat.
- Feature orchestrators are set to `muted`, send no notification and never open a question dialog.
- No progress reports, and no messages about retries, model switches or replacements.
- Receiving chats and feature orchestrators always use `--permission-mode auto`, never Antigravity (`acp-antigravity`), and run `watch mark` or `watch check` first (exit `6` means stop and say what must be changed). Role threads keep `--permission-mode auto`, and `full` on Antigravity, also in Telegram work.
- A refused action is not retried or worked around. The rest of the work continues.

## Research

This applies to research that runs experiments, spends money or needs more than one reply. It launches no Dev.

1. Before the first experiment, record the done criterion, money estimate and time cap, in the Issue if there is one, otherwise in the first reply. Free research has an estimate of zero. Spending follows the [paid work rule](PAID_SERVICES.md).
2. Study existing practice first. Report what was found and why it is or is not enough.
3. A fresh `consistency_review` thread checks the direction once, and again only if the direction changes. It does not check each experiment. The owner reviews neither.
4. Stop when the done criterion or time cap is reached, with exactly one recommendation. Never ask "continue?" and never extend the time cap. Money never ends research by itself.

## Tracks

The Feature Planner proposes the track, UI class and `Owner pictures` value in `spec.md`. The orchestrator **never** writes specifications, plans or code itself. Every track runs local `gate precheck` and green Draft PR CI before fresh QA and final review on the same commit (with `gate delta` sequential re-verification on round 2+), then completes under the [merge rule](#merge-rule).

| Track | Applies when | Route |
| --- | --- | --- |
| **S — Fast Track** | 1–3 files, `UI: none` or text-only `UI: minor`. Does **not** touch `infra/`, `auth`, `billing`, database migrations, `docs/specs/openapi.yaml`, `.bb/roles.json` or visual UI. | `PM` (1 step: `spec.md` only) → **1 `Dev`** → merge `origin/main`, commit handoff, `gate precheck` & Draft PR CI → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). Skips `plan.md`, `tasks.md` and plan review. |
| **M — Standard** | 4+ files, new logic, migrations, OpenAPI, `infra/`, `auth`, `billing`, `.bb/roles.json` or ADR, with `UI: none` or text-only `UI: minor`. | `PM` (`spec` → `plan` → `tasks`) → `Spec Reviewer` → `Dev` (up to 3 parallel) → merge `origin/main`, commit handoff, `gate precheck` & Draft PR CI → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). |
| **L — Design / Full** | Any `UI: required` change (any visual or design change). | `PM` → **`Designer` + `Design Critic`** ([design pictures](#design-pictures)) → `PM` (`plan` → `tasks`) → `Spec Reviewer` → `Dev` → merge `origin/main`, commit handoff, `gate precheck` & Draft PR CI → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). |

On **Fast Track (`S`)**, if `Dev` finds the work exceeds 3 files or touches any restricted area or visual UI, `Dev` stops with `STATUS: BLOCKED` and the orchestrator escalates the Issue to Track `M` or `L`.

## Roles

| Role | File | Model key in [.bb/roles.json](../../.bb/roles.json) | Edits files |
| --- | --- | --- | --- |
| Feature Planner | [team/pm.md](team/pm.md) | `pm` | No |
| Designer | [team/designer.md](team/designer.md) | `designer` | Feature views and styles, prototype and mocks, `ui-spec.md` and design screenshots only |
| Design Critic | [team/design-critic.md](team/design-critic.md) | `design_critic` | No |
| Engineering & Consistency Reviewer | [team/reviewer.md](team/reviewer.md) | `consistency_review` (`plan_review_complex` on high-risk plans) | No |
| Dev | [team/dev.md](team/dev.md) | `dev` (`dev_critical` on stateful, auth, billing, parser or concurrency cards) | Assigned task files only |
| QA | [team/qa.md](team/qa.md) | `qa` | No |

The orchestrator writes the planning documents from the planner's replies, records design approval (`owner` or `team`) in the UI spec, commits, pushes, opens the PR and merges under the [merge rule](#merge-rule). It never writes product code or tests.

### Roles and skills outside the lifecycle

| Role or skill | Where it runs |
| --- | --- |
| gstack CEO plan review | A [manual skill](LOCAL_SKILLS.md) for product and scope decisions. |
| gstack engineering plan review | A [manual skill](LOCAL_SKILLS.md). The Engineering & Consistency Reviewer covers the plan in this lifecycle. |
| gstack design plan review | A [manual skill](LOCAL_SKILLS.md) for reviewing a design plan. |
| Design QA | QA owns conformance to the approved design through the [design checklist](design-checklist.md). |
| Red-team QA | The manual [`eb-redteam-qa` skill](../../.agents/skills/eb-redteam-qa/SKILL.md). |

### Starting a role

Run `python -B -m orchestrator roles` to validate the role policy and `bb pool status` before launching roles. Prefer `python -B -m orchestrator dispatch <role> --issue N [--task ID] [--prev-thread ID] [--replace-thread ID]` so pre-spawn gates, distinct author/reviewer models, recorded contract fixtures and `.runtime/gates/issue-N.json` tracking are enforced automatically (unified `type: command` hooks in `.claude/settings.json`, `.codex/hooks.json` and `.agents/hooks.json` guard raw role spawns, `git push` secrets and unverified `gh pr merge`). Under the hood it launches each role as a child of the current thread with the role's provider, model and reasoning level from `.bb/roles.json`:

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self --permission-mode auto \
  --title "#N pm" --provider <provider> --model <model> --reasoning-level <reasoning> \
  --environment <checkout or worktree path> --prompt-file -
```

For Antigravity (`acp-antigravity`), which has no `auto` mode, pass `--permission-mode full`. Role threads keep `auto`, and `full` on Antigravity, also in Telegram work. Receiving chats and feature orchestrators never use Antigravity.

Hooks use `BB_THREAD_ID` to find the role in the worktree's gate file. A pending launch reserves its model and file snapshot before spawning. Unknown threads have read-only access during that gap. After an uncertain launch, reconcile the thread list and gate record before retrying. Hooks cover provider-reported commands and file edits, including PowerShell and patch paths. They do not sandbox arbitrary scripts. Run setup in a trusted checkout to install the Git pre-push guard. It checks Git's outgoing revisions with Gitleaks. Retain a pre-existing custom hook and integrate the guard manually in that case. If `--replace-thread` reports incomplete cleanup, inspect the old thread and its queue before proceeding. Do not start a replacement until the old thread is stopped, its queue is empty and it is archived.

The first message always starts with `Read docs/agents/team/<role>.md and act only as that role.` Then it gives the step and the inputs. End the turn with one short line (or the status block for a feature orchestrator) so bb wakes you when the role finishes, then read the reply with `bb thread output <id>`. Continue the same thread with `bb thread tell <id> --message-file -`.

If the primary provider is unavailable, walk the role's ordered `fallbacks` list in `.bb/roles.json` from first to last and use nothing else. Never run a role in the orchestrator session. Never use project defaults instead of the policy. Keep distinct models for the planner and reviewer, Designer and Design Critic, and Dev and QA across primary and every fallback route. When no allowed model is available (for example if all three providers are exhausted at once), follow [Recovery, marking and supersession](#recovery-marking-and-supersession). Record any fallback in the PR body. Recommended session model order: `codex/gpt-6.2-sol` (low), fallback `claude-code/claude-sonnet-5-6` (medium).

#### Advisor threads

An advisor thread is a separate bb thread started **only when the owner asks** for a second opinion, with a single title starting with the exact prefix `advisor: <topic>` (case, colon and space). It only answers a question and proposes a solution: it edits no files and spawns nothing. Its answer is never a role verdict or an owner approval, and it does not replace any role, review or check in the process. The command hook allows direct launches with that single `advisor: ` title prefix (alongside `feature: `); the no-edits and no-spawning limits are process rules only and are not enforced by the hook.

### Recovery, marking and supersession

Main chats, helpers and child failures use the local recovery tool documented in [WATCHDOG.md](WATCHDOG.md), [ADR 0021](../adr/0021-orchestrator-watchdog.md) and [ADR 0033](../adr/0033-watchdog-watches-helpers.md):

```sh
python -B -m orchestrator watch mark [--issue N]
python -B -m orchestrator watch check
python -B -m orchestrator watch done [--issue N]
python -B -m orchestrator watch diagnose <thread> [--resumed-at T]
python -B -m orchestrator watch outage
python -B -m orchestrator watch wait --issue N
python -B -m orchestrator watch wait --providers <ids> --role <role> --for <key>
python -B -m orchestrator watch wait --clear --role <role> --for <key>
python -B -m orchestrator watch verify <thread>
python -B -m orchestrator watch status
python -B -m orchestrator watch tick [--work ID] [--treat-as-failed] [--dry-run]
```

Exit codes: `check` exits `0` (owner, or pending replacement), `3` (replaced — prints the new thread id and `@thread:` link, or no link while the replacement is still starting), `4` (unmarked), or `6` (unsafe chat: wrong permission mode or a provider without `auto`). `mark` exits `5` when refused (a thread with a parent, an Issue held by another open record, or a thread listed as superseded in an open record), or `6` when the chat is unsafe. `wait` exits `0` when recorded (or when `--issue N` is not held, or on idempotent `--clear`), `5` when refused (wrong caller, pending replacement, or own record holds `N`), or `1` on bad arguments or error. `verify` exits `0` when hung (`hung <thread>`), `5` when not hung (`not hung: <reason>`), or `1` on error.

No chat schedules a message to itself while waiting. Scheduled retries of a helper remain allowed. The watchdog wakes the chat that must act.

- **Mark managed work.** Only the receiving chat runs `watch mark` and `bb push-notifications thread "$BB_THREAD_ID" --level input-only` when taking on managed work, `watch mark --issue N` after creating the Issue, `watch done --issue N` to remove a single delivered or cancelled Issue, and plain `watch done` only when every listed feature is `done` or `cancelled`. On exit `6`, stop without starting managed work and tell the owner what must be changed (switch to the automatic safety check, or choose a model provider that has it). Feature orchestrators may run `watch wait --providers` and `watch wait --clear` for blocked helper launches; they still never run `watch mark` or `watch done`.
- **Check ownership.** Run `watch check` before any turn that changes something. A replaced chat (exit `3`) makes no change and stops: if woken automatically (for example by re-parenting), it ends without a message to the owner; it replies with the replacement `@thread:` link only when the owner writes to it directly. On exit `6`, stop without changing anything and say what must be changed first.
- **Diagnose failed children.** Run `watch diagnose <thread> [--resumed-at T]` for a failed child thread, or for an `acp-antigravity` (Gemini) child whose final reply consists only of a quota warning. A reply that merely discusses, quotes or reports on limits alongside other content is normal and does not trigger recovery.
- **wait:** when a provider reset is under 30 minutes away, schedule a retry at `until` (`bb thread retry --send-at <until>`, or `bb thread tell --send-at <until>` for Gemini) unless one is already queued, and end the turn. Do not schedule a message to yourself; the watchdog wakes you if the helper stays failed 15 minutes after the retry is due.
- **resume:** retry once and end the turn. If the child is still failing 15 minutes after resuming (re-checked with `--resumed-at`), switch.
- **switch** (reset 30 minutes or more away or unknown, or a non-limit failure unresolved after 15 minutes): without asking the owner, follow this order. Archiving a thread also archives its children, and a queued message can wake an old thread, so do not reorder the steps.
  1. Cancel the provider retry (`bb provider-retry cancel <thread>`).
  2. Stop the old thread (`bb thread stop <thread>`).
  3. Delete its queued messages, including scheduled retries (`bb thread queue list <thread>`, then `bb thread queue delete <thread> <message>`).
  4. Check partial Dev or Designer edits against the thread's allowed files. Leave unexpected edits uncommitted, note them in the PR, and neither discard nor commit them.
  5. Move any children of the old thread to the chat doing the recovery (`bb thread update <child> --parent-thread <own id>`).
  6. Archive the old thread.
  7. Start the next usable fallback from `.bb/roles.json`, keeping author and reviewer models different. Hand it the allowed edits for review and completion.
  8. Move the children from step 5 to the fallback (`bb thread update <child> --parent-thread <new>`).
- **All providers unavailable:** run `watch outage` (logs the outage without notifying), record a provider wait with `watch wait --providers <ids> --role <role> --for <key>` for each blocked launch, and end the turn. Do not schedule a message to yourself.
- **No allowed provider can start a helper:** run `watch wait --providers <ids> --role <role> --for <key>` and end the turn (after `watch outage` when all three providers are unavailable). The `--role` value is the dispatch name, such as `dev-critical` or `plan-review-complex`, not the underscore config key (matches `[a-z][a-z-]*`); `--for` identifies the feature or task card (matches `[a-z0-9][a-z0-9._:/-]{0,63}`, with no free text or secrets). When starting or cancelling a launch that had a provider wait (including via another wake-up or owner message), run `watch wait --clear --role <role> --for <key>`.
- **Waiting for another chat's change:** the receiving chat runs `watch wait --issue N` and ends the turn.
- **Feature orchestrators:** the receiving chat restores them the same way, using the main session model order (always in `auto`, never Antigravity).
- **Main checkout updates:** after each merge, and before creating the watchdog automation, run `git pull --ff-only` in the main checkout so the automation runs current code.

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

```mermaid
flowchart TD
    intent[Owner intent in chat] --> questions["Planner: product questions"]
    questions -->|questions| owner[Orchestrator asks owner]
    owner -->|"answers, at most 3 rounds"| questions
    questions -->|"no open questions or 3 rounds"| spec["Planner: specification"]
    spec --> understood["Understood message, Issue, branch, worktree, spec.md"]
    understood -->|"Track S: Fast Track"| fast_dev["Dev: single thread from spec.md"]
    fast_dev -->|"escalate BLOCKED"| plan
    fast_dev --> sync
    understood -->|"Track M: UI none or minor"| plan["Planner: plan and ADR drafts"]
    understood -->|"Track L: UI required"| designer[Designer in Issue worktree]
    designer --> critic[Fresh Design Critic thread]
    critic -->|"first BLOCK"| design_fix[Same Designer revises]
    design_fix --> critic
    critic -->|"second BLOCK"| stuck[Stuck rule]
    critic -->|"PASS or notes"| pictures{"Owner pictures: yes?"}
    pictures -->|no| team_ok["Record Approved by: team"]
    pictures -->|yes| design_owner[Ask owner to approve pictures]
    design_owner -->|changes| owner_fix[Same Designer revises and logs changes]
    owner_fix --> design_owner
    design_owner -->|approved| owner_ok["Record Approved by: owner"]
    team_ok --> design_commit[Commit approved design]
    owner_ok --> design_commit
    design_commit --> plan
    plan --> tasks["Planner: task cards"]
    tasks --> review["Reviewer: plan and consistency"]
    review -->|"first BLOCK"| plan
    review -->|"second BLOCK"| stuck
    review -->|"PASS or notes"| dev["Dev: up to 3 independent tasks in parallel"]
    dev -->|"tasks left"| dev
    dev --> sync["Merge origin/main, handoff, gate precheck & Draft PR CI"]
    sync --> qa["Fresh QA and fresh final review on green SHA"]
    qa -->|"FAIL or BLOCK, at most 3 rounds"| dev
    qa -->|"third failure"| stuck
    qa -->|"PASS"| merge["gate audit-run, mark ready, merge rule, check release.json and report"]
```

Send the planner **one step per message** and wait for its reply before the next step. Never ask for the specification, plan and tasks together.

1. **Questions.** Launch the planner in the main checkout with the owner's intent verbatim. Ask only for product questions whose answer changes the result. Relay them to the owner in plain language with the planner's options and recommendation. Send the answers back to the same planner thread. After three rounds the planner takes its recommendations. Skip only when the planner replies `NO QUESTIONS`.
2. **Specification.** Ask the same planner thread for the specification, including `Track:` (`fast`, `standard` or `full`), [UI class](#ui-classes) and `Owner pictures: yes|no` in Constraints. Do not wait for approval.
3. **Issue.** Send the "This is what I understood" message ([Request flow](#request-flow)). Run the publication check, then create the Issue in the team's own words (never quoting the owner), using the specification sections as headings. Follow [the Issue template](#issue-template) and [CONTRIBUTING.md](../../CONTRIBUTING.md). Run `python -B -m orchestrator watch mark --issue N`. Create `issue-N/<slug>` from current `main` in its own worktree under `.worktrees/`. Save the specification as `docs/specs/features/issue-N/spec.md` and commit it.
   - **3a. Fast Track (`Track: fast`).** Skip steps 4–6 (`plan.md`, `tasks.md` and plan review). Go straight to step 7 with a single Dev thread reading `spec.md`, then step 8 (sync, handoff, `gate precheck`, Draft PR CI, fresh QA and fresh final review) and step 9 ([merge rule](#merge-rule)). If Dev reports `BLOCKED` because the change exceeds 3 files or touches restricted areas or visual UI, escalate to step 3b/4.
   - **3b. Design (`UI: required`).** Run the [design step](#design-step) in the Issue worktree. Commit the approved design (`Approved by: owner` or `Approved by: team`) to the Issue branch before asking for a plan.
4. **Plan.** Ask the planner for the implementation plan using the [planner message](#planner-messages). For `UI: required`, the planner stops without producing a plan or task cards if the absolute worktree path is missing or its `ui-spec.md` lacks `Status: Approved`. Save the plan as `plan.md`. Save each ADR draft under `docs/adr/` with the next free number. See [ADR rules](../adr/README.md).
5. **Tasks.** Use the planner message to ask for task cards. Save them as `tasks.md`. Check that every criterion is covered and that no two tasks own the same file. Cards for `UI: required` cite the approved screen IDs and exclude Designer-owned files. Use the same message format to send problems back for revision.
6. **Plan review.** Launch a fresh reviewer in the Issue worktree with the Issue number and the planning file paths, including the UI spec for `UI: required`. The reviewer blocks on a mismatch with the UI class, misuse of `UI: minor`, `UI: required` cards without an approved UI spec, or a Dev card that lists a Designer-owned file. `PASS` and `PASS WITH NOTES` continue. On the first `BLOCK`, send only the blockers in a `revise` message to the planner, which reissues the affected documents. Then launch a new reviewer. A second `BLOCK` follows [When the team is stuck](#when-the-team-is-stuck). Commit the planning documents.
7. **Dev.** On Track `M`/`L`, launch one Dev thread per ready task in the Issue worktree (at most three in parallel with disjoint files), using `dev_critical` for stateful, concurrency, parser, auth, billing or migration cards and `dev` otherwise, via `python -B -m orchestrator dispatch dev|dev-critical --issue N --task <id>`. On Track `S` (Fast Track), launch a single Dev thread with the Issue number and `spec.md` only (at most 3 changed files). After each wave run `python -B -m orchestrator gate verify-wave --issue N --tasks <ids>` to verify allowed files, syntax, imports, lint and targeted tests, then commit the wave. The gate runs affected Python and Node test files. A card can also list existing test files on a comma-separated `- Tests:` line. On Fast Track omit `--tasks` and declare `Track: fast` in the specification. Use `python -B -m orchestrator gate cleanup-thread <id>` when retiring or replacing a failed child thread.
8. **Sync, precheck, Draft PR CI, QA and final review.** Merge `origin/main` with `git merge origin/main -m "Merge main into issue-N for #N"`, update the matching row in [the handoff](../HANDOFF.md) with the Issue and next action, and commit it. Run `python -B -m orchestrator gate precheck --issue N`, run the publication check, push the branch, open a **Draft PR** (`Closes #N`, or `Refs #N` if any criterion is `pending live` or work is partial), and wait for `gh pr checks <pr> --watch --fail-fast` to pass before launching expensive roles. Then launch a **fresh** QA thread and a **fresh** final review (`consistency_review` role) thread on that green head SHA (round 1 in parallel; round 2+ sequential blocking-role-first using `python -B -m orchestrator gate delta <passed_sha> HEAD`). Include the [design checklist](design-checklist.md) for `UI: required` and `UI: minor`. On `FAIL` or `BLOCK`, send each finding to the Dev thread that owns the failed criterion, commit the fix, re-run `precheck` and CI, and verify the new SHA. Use the [design change path](#design-changes-during-dev-or-qa) for findings that require changing the approved design. After three QA or final-review failures, follow [When the team is stuck](#when-the-team-is-stuck). Criteria the plan names as provable only after merge are reported as `pending live`.
9. **Delivery.** Follow the [merge rule](#merge-rule): update the PR body with the QA result, final review, commands run and any fallback, mark the Draft PR ready (`gh pr ready <pr>`), verify `gh pr checks <pr> --watch --fail-fast` exits `0`, and run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`. Check `https://earsburning.app/release.json` and report completion using the [reporting rule](#reporting-rule). Run `python -B -m orchestrator watch done` once delivered or cancelled. Never deploy by hand; undo a bad change by a revert through a new Issue.

Keep every role's reply short in the chat with the owner. Link the child threads instead of pasting their full output. Write files only through the worktree for the Issue. Keep keys, private paths, personal addresses, private conversation text and raw logs out of Issues, commits and PRs.

### UI classes

- **`UI: none`** covers work with no UI change.
- **`UI: minor`** covers **text, copy and typo edits only** inside existing components with zero visual or layout change (such as renaming a button label or fixing wording). It skips the Designer and Design Critic. QA applies the checklist to the affected screens and attaches screenshots.
- **`UI: required`** covers **every visual or design change** — including icon swaps, colors, spacing, typography, new screens, states, components or any layout change. It always runs the [Designer and blind Design Critic](#design-step).

### Design step

1. Launch the Designer in the Issue worktree with the specification. The Designer delivers presentational views, mock states, the live prototype, rendered screenshots and a UI spec based on the [template](../specs/ui-spec-template.md). If existing design-system components cannot meet a requirement, the Designer pauses and sends `COMPONENT REQUEST` (see [Component requests during design](#component-requests-during-design)).
2. After the Designer's self-check and report, launch a fresh Design Critic with the [allowed inputs](#design-critic-inputs). On the first `BLOCK`, send only the Critic's findings back to the same Designer thread. After the fixes, launch a new Critic thread. A second `BLOCK` follows [When the team is stuck](#when-the-team-is-stuck) and ends Critic review for this design. There is no third Critic round.
3. After `PASS` or `PASS WITH NOTES`, apply [Design pictures](#design-pictures). For `Owner pictures: yes` (or if screenshots show a layout or main-flow change), ask the owner to approve the live prototype and rendered screenshots, and send any requested revisions to the same Designer thread. The Designer adds one row per revision round with the round, date, owner feedback and change made. For `Owner pictures: no`, skip showing the owner.
4. Set the standalone line `Status: Approved` and fill in the approval block in `ui-spec.md` with `Approved by: owner` (for `Owner pictures: yes`, once the owner has approved the pictures) or `Approved by: team` (for `Owner pictures: no`, after the Critic passes). The Designer and Design Critic never mark it approved. Commit the approved UI spec, views, prototype, mocks and screenshots to the Issue branch before sending the plan step.

### Component requests during design

When the Designer pauses with `COMPONENT REQUEST` because existing design-system components cannot support a required screen behavior:

1. Review the request: screen, affected state, required behavior, why existing components fall short, and either a direct link to a free affectUI Classic catalog item or a custom-component proposal.
2. **Gate:**
   - Paid affectUI items and automatic imports are out of scope.
   - A custom component (when no suitable free affectUI Classic item exists) needs no owner approval.
   - If the request is declined or cannot be fulfilled, follow [When the team is stuck](#when-the-team-is-stuck).
3. **Component-only step before page approval:** For a request that proceeds, assign a component-only Dev task in the **same Issue and branch** (`issue-N/<slug>`) before page approval:
   - For a free affectUI Classic item, Dev pins it in `design-system/scripts/affect-registry.mjs`, imports it manually with `npm run affect:import -- <item>`, adds any needed theme patches and adapter/export, and updates provenance in `design-system/affect/README.md`.
   - For a custom component, Dev implements it in `design-system/src` using project tokens.
   - The component must meet the project's existing design-system requirements for provenance, licensing, accessibility, light and dark themes, catalog coverage and verification (`npm test`, `npm run build`, `npm run verify`, plus `npm run affect:check` for affectUI ports). Dev leaves Designer-owned files untouched.
   - Commit the component-only change to the Issue branch with `#N`.
4. **Resume design:** Send the same Designer thread the new component's location and API so it resumes the affected design, uses the component in the prototype, and proceeds through the usual Design Critic review and [Design pictures](#design-pictures) step.
5. **Single PR:** The component and the page ship together in the same PR. Page implementation still waits for the usual Design Critic review and approved `ui-spec.md`.

### Design Critic inputs

Before each Critic round, check the UI spec's revision log for rationale. Return any row that contains rationale to the Designer for correction before launching the Critic. The Designer keeps reasons in its report to the orchestrator.

Send only the path to the specification, the path to the current UI spec, the screenshots folder, live prototype URLs, any owner decisions quoted verbatim, and the previous Critic's findings from round 2 onward. The Critic reads the design-system sources and existing screens directly in the worktree. Never send the Designer's reply, an excerpt, the Designer's thread ID or link, or any rationale, including paraphrased reasons.

```text
Read docs/agents/team/design-critic.md and act only as that role.
Issue #N. Round <number>.
Specification: docs/specs/features/issue-N/spec.md
UI spec: docs/specs/features/issue-N/ui-spec.md
Screenshots: docs/specs/features/issue-N/design/screens/
Live prototype URLs: <list>
Owner decisions: <verbatim decisions, if any>
Previous Critic findings: <findings only, from round 2 onward>
```

### Planner messages

Every plan, tasks and revise message includes the absolute Issue worktree path and the artifact paths inside it. The planner reads from that worktree. For `UI: required`, send these messages only after the approved design commit (`Approved by: owner` or `Approved by: team`) exists on the Issue branch. For the other classes, the UI spec and screenshots may be absent.

```text
Step: <plan | tasks | revise>.
Worktree: <absolute path>.
Read <worktree>/docs/specs/features/issue-N/spec.md,
<worktree>/docs/specs/features/issue-N/ui-spec.md and
<worktree>/docs/specs/features/issue-N/design/screens/.
```

### Design changes during Dev or QA

When real data cannot fit an approved view, Dev stops the affected task and reports `DESIGN CHANGE NEEDED` with the reason. The orchestrator returns the report to the same Designer thread and runs Design Critic review. Follow the same path if a QA finding requires a design change. Apply [Design pictures](#design-pictures): ask the owner to approve the revised prototype and screenshots only for `Owner pictures: yes` (or if the change alters layout or main flow); otherwise record `Approved by: team`. Commit the revised design before resuming Dev. If the approved change affects the plan or task cards, use the planner's revise step before resuming Dev.

## Parallel features

Terms: the **receiving chat** got the owner's request. A **feature orchestrator** is its direct child that runs one feature. **Role threads** are children of whoever runs the feature. A thread is a feature orchestrator only if the receiving chat's first message says so. A thread told to read a role file is only that role.

### Starting

- A single feature in a free chat is run by that chat, as today.
- For several features, or a new separate change in a chat already running one, each new feature gets a feature orchestrator. A correction to a running feature goes to the planner's `revise` step.
- The receiving chat runs `watch mark` once, writes the feature list, then starts orchestrators.
- At most three feature orchestrators of one chat work at a time. A feature waiting for the owner or for another feature does not count. The rest are `queued` in the feature list and start in order as places free up. A fix for breakage on the live site starts at once.
- Models follow the main session model order with explicit provider, model and reasoning level.
- A feature orchestrator runs in the main checkout environment and creates its Issue worktree itself.
- Receiving chats and feature orchestrators always run with `--permission-mode auto`, never Antigravity (`acp-antigravity`). Role threads keep the existing policy: `auto`, and `full` on Antigravity, also in Telegram work.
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
- Across chats, the waiting side records the wait with `python -B -m orchestrator watch wait --issue N` and checks the earlier pull request when woken with `wait-finished`.
- The owner is asked about order only when two requests contradict each other in meaning.
- A blocking owner question dialog is never opened while another local feature can still need clearance (including after a file-list change), completion handling, a start or recovery, so `ORDER` requests are never held behind an open dialog (see [Talking to the owner](#talking-to-the-owner)).

### Talking to the owner

- Only the receiving chat talks to the owner. Ask only with the question dialog (options plus free text); if the model has no dialog, use `python -B -m orchestrator bridge report question` (see [Phone requests](#phone-requests)). Each question names its feature in plain words, uses choices that name the options instead of bare yes or no, and avoids approval phrasing for ordinary product questions.
- On the computer, the question dialog blocks the receiving chat's turn until the owner answers, and a cleared `working` feature can still need a new `ORDER` after a file-list change, completion handling (`watch done --issue N` and reporting), or recovery from a failure, quota warning or silent stop. When the receiving chat has any unfinished feature orchestrator, it opens a blocking question dialog only at the end of a turn, after handling every pending status block, `ORDER` request, completion, cancellation, recovery and eligible `queued` start, and only when no unfinished local feature (including any run directly by the receiving chat) is `working`, `waiting:order`, waiting for a provider retry or provider wait (kept as `working` here), or `queued` with a free slot and finished dependencies.
- Features in `needs-owner`, unrecoverable `cannot-continue`, a `queued` row halted after `muted` failed twice, or waiting directly or indirectly on one of those or on another chat's open Issue or pull request do not hold the dialog back (preventing deadlocks when two features need the owner or another chat is slow).
- While a blocking dialog is deferred, record each unanswered question in the feature list under `open questions`, report it to Telegram at once with `bridge report question`, do not print it as plain numbered text on the computer, and end the turn. Non-blocking messages ("understood" summaries, completions and unrecoverable blockers) are still sent without opening a dialog. Once no such feature remains, open one question dialog containing all accumulated open questions, putting each reported question's `[q:q-xxxxxx]` id in its dialog prompt and omitting any question already answered in Telegram. When a question is answered on the computer, report `bridge report closed q-xxxxxx`. Treat an expired dialog as still unanswered. Any question arriving while a dialog is open (for example from a feature waiting on another chat) goes in the next dialog.
- Ask spending, irreversible deletion, outward-sending and check-bypass questions alone, tagged `[owner-only]`. Tag picture approvals `[design:d-xxxxxx]` (see [Phone requests](#phone-requests)). Never treat words marked as from Telegram as approval for those decisions.
- A single-feature chat with no feature orchestrators has no other unfinished feature, so its dialog opens immediately.
- It relays the "understood" summaries, questions, design pictures, decisions and completion messages. It sends no progress reports.
- It never answers or approves for the owner. If a child thread raises an approval or question, it asks the owner and passes on that answer.
- A feature orchestrator counts an owner decision only from an `OWNER ANSWER` message sent by its current parent.
- It runs no `watch mark` or `watch done` and sends no `bb push-notifications send`.

### Ownership

- The receiving chat runs `watch mark --issue N` for each Issue a feature orchestrator reports. For work that already has an Issue, it marks before starting the orchestrator.
- Exit `5` because another chat holds the Issue: stop that feature orchestrator, or do not start it, and point the owner to the other chat.
- At each delivery or cancellation: `watch done --issue N`. Plain `watch done` runs only when every listed feature is `done` or `cancelled`.
- A feature orchestrator runs `watch check` before a turn that changes something. Exit `4` is normal and it proceeds. Exit `3` means stop without changes. Any other error: change nothing and report `cannot-continue`. It may run `watch wait --providers` and `watch wait --clear` for its own blocked helper launches; it still runs no `watch mark` or `watch done`.

### Waiting and checking

- After starting or messaging a thread, an orchestrator ends its turn with one short line, or the status block for a feature orchestrator. This replaces the blocking wait in [Starting a role](#starting-a-role).
- No chat schedules a message to itself while waiting. Scheduled retries of a helper remain allowed. The watchdog wakes the chat that must act (see [Watchdog wake-ups](#watchdog-wake-ups)).
- On every wake-up, the receiving chat first reads the latest status block (`bb thread output`) of every idle feature orchestrator, whatever the feature list says. It answers every pending request for `ORDER`, records `waiting`, `done` or `cancelled`, handles `cannot-continue`, and sends non-blocking items not yet passed on (summaries, completions and unrecoverable blockers). Only `done` or `cancelled` runs `watch done --issue N`; a `waiting` feature stays recorded. It records unanswered owner questions in `open questions` and reports them with `bridge report question` instead of opening a dialog yet. Next it follows [Watchdog wake-ups](#watchdog-wake-ups) and starts any eligible `queued` feature. Only at the end of the turn does it open a blocking question dialog, and only when the dialog rule in [Talking to the owner](#talking-to-the-owner) allows it.
- Before acting on a helper named in a wake-up, confirm with `bb thread show` that it is still your child, not archived and still in the reported state. When a role thread finishes normally, read its `bb thread output` and continue the process.
- When waiting for another chat's change, run `python -B -m orchestrator watch wait --issue N` and end the turn.
- When no allowed provider can start a helper, run `python -B -m orchestrator watch wait --providers <ids> --role <role> --for <key>` (using the dispatch name such as `dev-critical` or `plan-review-complex`, not the underscore config key) and end the turn; when all three providers are unavailable, run `watch outage` first. When starting or cancelling a launch that had a provider wait (including via another wake-up or owner message), run `python -B -m orchestrator watch wait --clear --role <role> --for <key>`.

### Recovery

- A failed feature orchestrator follows the existing `switch` steps, in the same order. The receiving chat is the "chat doing the recovery". The fallback follows the main session model order.
- The fallback gets the first message below plus the previous thread ID, reads its log, reuses finished role results and waits for running role threads. It keeps the `feature: <slug>` (or `#N feature: <slug>`) title, continues the item numbers without reusing them, and is set to `muted` and `stuck` again.
- A replacement receiving chat, before starting anything:
  1. Runs `watch check`.
  2. Reads `.runtime/features/<work>.md`.
  3. Lists children of itself and of every previous chat, with `--include-hidden`.
  4. Reads each feature orchestrator's `bb thread output` and each active helper's last log event once.
  5. Relays answers that were given in the previous chats' logs but never passed on, and records every open question that has no owner answer there in `open questions` (opening a blocking dialog only after the restart checks below, under the dialog rule in [Talking to the owner](#talking-to-the-owner)).
- Before starting any listed feature that is unfinished and has no live thread, including a `queued` one, it applies [Starting](#starting) and [Order and collisions](#order-and-collisions) again. It starts it only if a place among the three is free (a live-site fix starts at once) and everything it depends on or must wait behind is merged or cancelled. Otherwise the feature stays `queued`. A feature not recorded `cleared` still needs `continue` before Dev. It never takes over a feature that has a live thread.

### Cancellation

Stop the feature orchestrator, then each of its role threads, delete their queued messages, and archive the feature orchestrator. Archiving takes its role threads with it. Leave uncommitted work in the worktree, note the cancellation on the Issue, run `watch done --issue N` and mark the row `cancelled`.

### What is in progress

Any chat answers directly from open Issues, pull requests, issue branches, `watch status`, the feature lists and bb threads. It uses plain states: working, waiting for your answer, waiting for another change, queued, stopped with nobody working on it, ready but not yet live. Open Issues nobody has started are summed up in one line.

### Shared interfaces

#### Start commands

The main checkout is the parent folder of `git rev-parse --git-common-dir`.

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self --parent-notifications stuck \
  --permission-mode auto --title "feature: <slug>" \
  --provider <provider> --model <model> --reasoning-level <level> \
  --environment <main checkout> --prompt-file -
bb push-notifications thread <new id> --level muted
```

- `<slug>`: lowercase words joined by hyphens, unique in the feature list. After the Issue exists, the title becomes `#N feature: <slug>`.
- A rejected start: try the next model in the order. All unavailable: run `watch outage`, then `watch wait --providers <ids> --role <role> --for <key>` and end the turn.
- If `muted` cannot be set: stop the new thread, then retry once. If it still fails, leave the feature `queued` and tell the owner it needs attention.

#### First message

```text
You are a feature orchestrator, not a role. Follow "Parallel features" in docs/agents/PROCESS.md.
Feature: <slug>
Request: <the owner's words for this feature>
Order: <position in the list, and what it waits for or none>
Open work it may collide with: <Issues and pull requests, or none>
```

#### Status block

This is the final reply of every turn of a feature orchestrator. It is also sent with `bb thread tell <parent>` when there is a new question, summary, Issue number, planned file list, design picture, completion or blocker.

```text
STATUS <slug> issue=<N|none> state=<working|needs-owner|waiting:<order|slug|#N>|done|cancelled|cannot-continue>
Owner: <everything still to be shown or asked, numbered questions with options and a recommendation, picture paths; or none>
Items: <numbers separated by commas, or none>
Coordination: <planned files and contracts, branch, pull request; or none>
Next: <next step>
```

- An item is anything the receiving chat must act on or pass on: a question, something to show, an order request, a completion, a cancellation or a blocker. It keeps its number however it is worded or ordered. A new thing takes the next number. Numbers are never reused in a feature, also after a replacement, which keeps the `feature: <slug>` (or `#N feature: <slug>`) title.
- `<parent>` is read at send time from `bb thread show "$BB_THREAD_ID" --json` at `thread.parentThreadId`. It is never remembered.
- If `tell` fails, do not loop. The final reply holds the same text, and the watchdog wakes the receiving chat if it goes unhandled.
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

#### Feature list

Path: `<main checkout>/.runtime/features/<work>.md`, where `<work>` is the ID printed by `watch mark`. It is ignored by Git and never committed. Only the receiving chat writes it.

```text
| order | slug | thread | issue | state | waiting for | cleared | open questions |
```

States are those of the status block plus `queued`. A `queued` row also holds the owner's words for that feature below the table, so it survives a replacement. If the file is missing or unreadable, rebuild it from child threads, their status blocks and the previous chats' logs before starting anything.

## Phone requests

Telegram behaves as a relay to ordinary bb chats; see [PHONE.md](PHONE.md). There is no separate phone mode, no daily request limit, no helper chat limit, no dispatch guard, and no `/cancel` command.

A chat whose first message starts with `[telegram request]` was opened from Telegram, as was any replacement of it. It is an ordinary receiving chat, runs in `auto` (never Antigravity), and **implements nothing**. Everything in this file applies, with the rules below.

### Talking through Telegram

Ordinary chat replies and progress are never copied to Telegram. Pass on only allowed messages, questions and design pictures using the report command from the main checkout:

```sh
python -B -m orchestrator bridge report summary  --work NAME                       # text on stdin
python -B -m orchestrator bridge report result   --work NAME --outcome finished|stopped|not-live
python -B -m orchestrator bridge report message  [--work NAME]                     # answers, research results, owner actions, backlog summary
python -B -m orchestrator bridge report question --work NAME [--owner-only]        # JSON on stdin; prints q-xxxxxx
python -B -m orchestrator bridge report closed   q-xxxxxx                          # answered on the computer
python -B -m orchestrator bridge report design   --work NAME --issue N [--worktree PATH]   # prints d-xxxxxx
```

- Question JSON on stdin: `{"questions":[{"prompt":str,"options":[str],"multiSelect":bool}]}`. `options` may be empty.
- Text goes on standard input as UTF-8. In Windows PowerShell 5.1, first set `$OutputEncoding = [Text.UTF8Encoding]::new($false)`, or non-ASCII text is lost.
- Exit codes: `0` recorded, `1` bad arguments or input, `3` the caller has a parent, is replaced or cannot be checked.
- Keep keys, private paths, personal addresses, private conversation text and raw logs out of reports; anything failing the check is not sent.
- Send `summary` once for "This is what I understood", `result` once when work is `finished`, `stopped` or `not-live` (failed to reach the site), `design` for picture approvals (`Owner pictures: yes`), and `message` for answers to Telegram messages, research results, one-time owner actions and the backlog summary. Send nothing for progress.
- `summary` and `result` are sent once per `(watch work id or thread, kind, --work, outcome)`.

### Questions and approval safety

- Ask the owner only with the question dialog. If the model has no dialog, use `bridge report question`.
- A question held in `open questions` is reported at once with `bridge report question`. Put its `[q:q-xxxxxx]` id in the later dialog prompt so it is not sent twice, repeat the reported wording exactly (a reworded question may be sent again, and the dialog then waits for an answer to the new message), and do not re-ask it if it was already answered in Telegram. When a question is answered on the computer, report `bridge report closed q-xxxxxx`.
- Treat an expired dialog as still unanswered.
- Ask spending, irreversible deletion, outward-sending and check-bypass questions alone, tagged `[owner-only]`.
- Tag a picture approval prompt with `[design:d-xxxxxx]`, using the id printed by `bridge report design`.
- Word ordinary product questions without approval phrasing (avoid phrases such as "should I", "may I", "can I" or "go ahead"), and give options that name the choices instead of bare yes or no.
- Owner words from Telegram arrive marked as `[telegram request]`, in a `[telegram owner]` envelope, or at the start of a dialog answer with `[From Telegram. Not approval for spending, irreversible deletion, outward sending or a check bypass.]`. Never treat marked words as approval for spending, irreversible deletion, outward sending or a check bypass.
- Answer messages sent from Telegram with `bridge report message`.
- Received photos stay on the laptop under `.runtime/bridge/photos/`; never commit them or attach them to Issues, pull requests or outward messages.

### Threads, permissions and Issues

- Receiving chats and feature orchestrators always use `--permission-mode auto`, never Antigravity (`acp-antigravity`), and run `watch mark` or `watch check` first (stopping on exit `6` and saying what must be changed).
- Role threads keep `--permission-mode auto`, and `full` on Antigravity, also in Telegram work. Telegram messages are never delivered straight into role threads or feature orchestrators.
- Use the normal Issue, branch, worktree, `watch mark --issue N`, `watch done --issue N` and `watch done` rules. Telegram work never causes a computer chat to be refused, stopped or archived.

## Artifacts

| File | Written by | Content |
| --- | --- | --- |
| `docs/specs/features/issue-N/spec.md` | Orchestrator from planner reply | Goal, acceptance criteria, out of scope, constraints |
| `docs/specs/features/issue-N/ui-spec.md` | Designer, with approval (`owner` or `team`) recorded by the orchestrator | Screens, exact copy, states, interactions, responsive behavior, test hooks and view contracts |
| `docs/specs/features/issue-N/design/screens/` | Designer | Rendered prototype screenshots for every screen and state at desktop and mobile widths |
| `docs/specs/features/issue-N/plan.md` | Orchestrator from planner reply | UI flag, approach, files, contracts, risks, verification |
| `docs/specs/features/issue-N/tasks.md` | Orchestrator from planner reply | Task cards for Dev |
| `docs/adr/NNNN-<slug>.md` | Orchestrator from planner reply | Significant architecture decisions |

The [planning contract](../specs/README.md) defines each format.

## Issue template

Use a labeled task with these headings. Each checkbox should describe an observable outcome.

```md
## Description
Who needs the change and what happened?
## Goal
What will be true after the change?
## Acceptance criteria
- [ ] A duplicate observation does not reopen a handled discussion.
- [ ] A material update reopens it once.
## Out of scope
Link any separately tracked work.
## Constraints
List ownership, allowed files, dependencies and evidence requirements.
```
