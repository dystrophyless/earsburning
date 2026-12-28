# Engineering process

The chat session is the orchestrator. This follows the [AI Shipping Blog role model](https://aishippingblog.com/p/ai-native-development-specifications) and its [parallel execution guidance](https://aishippingblog.com/p/coding-agent-building-blocks-reusable). The orchestrator reads this file, launches each role as a separate bb child thread and moves the work forward. Each role reads its own file in [team/](team/). [ADR 0002](../adr/0002-markdown-orchestrator.md) and [ADR 0015](../adr/0015-remove-deterministic-graph.md) record how this became the single orchestration path.

## When this applies

The owner states an intent to build, add, change or fix something in earsburning. Examples: "I want a page that…", "make the feed…", "fix the sign-in bug". The session becomes the orchestrator and **never implements the work itself**. This holds even for small changes. The owner can opt out explicitly, for example "do it yourself". Then the normal [Issue workflow](../../AGENTS.md) applies without roles, and the [merge rule](#merge-rule) still applies.

Questions, status checks, product discovery and triage are not managed work. Answer them directly. Research that runs experiments, spends money or needs more than one reply follows [Research](#research) and launches no Dev. Merged changes that affect the site release automatically once production is set up; agents never deploy by hand, and a bad change is undone by a revert through a new Issue.

## Request flow

1. The planner asks only product questions, and only when the answer changes the result. It decides technical choices itself. After three rounds it takes its recommendations.
2. The planner writes the specification. Its Constraints end with `Track:`, `UI class:` and `Owner pictures: yes|no`.
3. The orchestrator sends one short plain-language message, "This is what I understood": what will be built, what will not, and assumptions made. It then creates the Issue and moves on without waiting. A later correction goes through the planner's `revise` step.
4. The Issue description is written in the team's own words and never quotes the owner.

The team never asks for approval of a specification, plan, track, technical choice, custom component, review or QA disagreement, merge or release.

**Before each publication**, the orchestrator checks the content for keys, private paths, personal addresses, private conversation text and account names. This covers creating or editing an Issue, a comment, every branch push (files, screenshots and commit messages), and a PR title or body. Nothing is published until it is clean.

## Owner decisions

Only these need the owner's explicit decision:

- spending under the [paid work rule](PAID_SERVICES.md): a task above 1 USD, adding money, or adding a paid service (paid work up to 1 USD is already decided);
- irreversibly deleting user data (in a migration, code or a server file), a database, a server or backups;
- anything sent outward in the owner's name: an email, a post, or a price or promise on the site.

A change that does any of these needs that decision before it is merged. Before merging a change that deletes user data—whether through a migration, code or a server file—ask the owner in plain words and record the answer; no release filter catches it afterwards.

Unprompted, the owner receives only: product questions, design pictures, the "understood" message, completion and release-failure messages, the decisions above, one-time actions only the owner can perform, research results and the backlog summary.

## Design pictures

- `Owner pictures: yes` means a new screen, or a redesign that changes an existing screen's layout or main flow. Otherwise it is `no`.
- The Designer and Design Critic still run for every `UI: required` change.
- With `no`, the orchestrator sets `Status: Approved` after the Critic passes and records `Approved by: team`.
- If the screenshots show a layout or flow change after all, treat it as `yes`. The same rule covers design changes during Dev or QA.

## Merge rule

This applies to every change, including Track `S`, documentation and "do it yourself" work.

1. Bring `origin/main` into the branch with `git merge origin/main -m "Merge main into issue-N for #N"` (the Issue check needs the number). Commit the handoff row. No commits follow this step unless the checks below restart.
2. Launch fresh QA and a fresh final review (`consistency_review` role) on the same head SHA. They may run in parallel.
3. Both pass: push, open the PR and run `gh pr checks <pr> --watch --fail-fast`. It must exit `0`.
4. Run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`.
5. Check `https://earsburning.app/release.json` and report completion using the [reporting rule](#reporting-rule).

- A new commit means new QA, review and checks.
- If `main` moves afterwards, merge as is only when GitHub reports no conflict and the new commits touch none of the PR's files.
- Never use `--admin`. Never edit branch protection, a workflow, a check or a test to get a change through.
- Agents never deploy by hand. A bad change is undone by a revert through a new Issue.
- After an uncertain merge result, read the PR state before any retry.
- A criterion the plan names as provable only after merge is reported as `pending live`, not `pass`; it does not block the merge, and the PR says `Refs #N` until the proof is recorded.

### Reporting rule

After merging a change that affects the site, check `https://earsburning.app/release.json` for up to 30 minutes.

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

- When a chat marks managed work, it runs `bb push-notifications thread "$BB_THREAD_ID" --level input-only`.
- For an allowed message, it sends one `bb push-notifications send`. bb cuts the title at 80 characters and the body at 180, so the full text stays in the chat.
- No progress reports, and no messages about retries, model switches or replacements.
- Spawn roles with `--permission-mode auto`. Antigravity has no `auto` mode, so use `full` there. Phone work never uses Antigravity.
- A refused action is not retried or worked around. The rest of the work continues.

## Research

This applies to research that runs experiments, spends money or needs more than one reply. It launches no Dev.

1. Before the first experiment, record the done criterion, money estimate and time cap, in the Issue if there is one, otherwise in the first reply. Free research has an estimate of zero. Spending follows the [paid work rule](PAID_SERVICES.md).
2. Study existing practice first. Report what was found and why it is or is not enough.
3. A fresh `consistency_review` thread checks the direction once, and again only if the direction changes. It does not check each experiment. The owner reviews neither.
4. Stop when the done criterion or time cap is reached, with exactly one recommendation. Never ask "continue?" and never extend the time cap. Money never ends research by itself.

## Tracks

The Feature Planner proposes the track, UI class and `Owner pictures` value in `spec.md`. The orchestrator **never** writes specifications, plans or code itself. Every track ends with fresh QA and a fresh final review of the same commit, then the [merge rule](#merge-rule).

| Track | Applies when | Route |
| --- | --- | --- |
| **S — Fast Track** | 1–3 files, `UI: none` or text-only `UI: minor`. Does **not** touch `infra/`, `auth`, `billing`, database migrations, `docs/specs/openapi.yaml`, `.bb/roles.json` or visual UI. | `PM` (1 step: `spec.md` only) → **1 `Dev`** → merge `origin/main` & commit handoff → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). Skips `plan.md`, `tasks.md` and plan review. |
| **M — Standard** | 4+ files, new logic, migrations, OpenAPI, `infra/`, `auth`, `billing`, `.bb/roles.json` or ADR, with `UI: none` or text-only `UI: minor`. | `PM` (`spec` → `plan` → `tasks`) → `Spec Reviewer` → `Dev` (up to 3 parallel) → merge `origin/main` & commit handoff → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). |
| **L — Design / Full** | Any `UI: required` change (any visual or design change). | `PM` → **`Designer` + `Design Critic`** ([design pictures](#design-pictures)) → `PM` (`plan` → `tasks`) → `Spec Reviewer` → `Dev` → merge `origin/main` & commit handoff → **Fresh `QA` + Fresh final review** → [merge rule](#merge-rule). |

On **Fast Track (`S`)**, if `Dev` finds the work exceeds 3 files or touches any restricted area or visual UI, `Dev` stops with `STATUS: BLOCKED` and the orchestrator escalates the Issue to Track `M` or `L`.

## Roles

| Role | File | Model key in [.bb/roles.json](../../.bb/roles.json) | Edits files |
| --- | --- | --- | --- |
| Feature Planner | [team/pm.md](team/pm.md) | `pm` | No |
| Designer | [team/designer.md](team/designer.md) | `designer` | Feature views and styles, prototype and mocks, `ui-spec.md` and design screenshots only |
| Design Critic | [team/design-critic.md](team/design-critic.md) | `design_critic` | No |
| Engineering & Consistency Reviewer | [team/reviewer.md](team/reviewer.md) | `consistency_review` | No |
| Dev | [team/dev.md](team/dev.md) | `dev` | Assigned task files only |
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

Run `python -B -m orchestrator roles` to validate the role policy and `bb pool status` before launching roles. Launch each role as a child of the current thread with the role's provider, model and reasoning level from `.bb/roles.json`:

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self --permission-mode auto \
  --title "#N pm" --provider <provider> --model <model> --reasoning-level <reasoning> \
  --environment <checkout or worktree path> --prompt-file -
```

For Antigravity (`acp-antigravity`), which has no `auto` mode, pass `--permission-mode full`. Phone work never uses Antigravity.

The first message always starts with `Read docs/agents/team/<role>.md and act only as that role.` Then it gives the step and the inputs. Wait with `bb thread wait <id> --timeout 60m` and read the reply with `bb thread output <id>`. Continue the same thread with `bb thread tell <id> --message-file -`.

If the primary provider is unavailable, walk the role's ordered `fallbacks` list in `.bb/roles.json` from first to last and use nothing else. Never run a role in the orchestrator session. Never use project defaults instead of the policy. Keep distinct models for the planner and reviewer, Designer and Design Critic, and Dev and QA across primary and every fallback route. When no allowed model is available (for example if all three providers are exhausted at once), follow [Recovery, marking and supersession](#recovery-marking-and-supersession). Record any fallback in the PR body. Recommended session model order: `acp-antigravity/gemini-helium` (medium), fallback `codex/gpt-6.2-sol` (low), then `claude-code/claude-sonnet-5-6` (medium).

### Recovery, marking and supersession

Main chats and child failures use the local recovery tool documented in [WATCHDOG.md](WATCHDOG.md) and [ADR 0021](../adr/0021-orchestrator-watchdog.md):

```sh
python -B -m orchestrator watch mark [--issue N]
python -B -m orchestrator watch check
python -B -m orchestrator watch done [--issue N]
python -B -m orchestrator watch diagnose <thread> [--resumed-at T]
python -B -m orchestrator watch outage
python -B -m orchestrator watch status
python -B -m orchestrator watch tick [--work ID] [--treat-as-failed] [--dry-run]
```

Exit codes: `check` exits `0` (owner, or pending replacement), `3` (replaced — prints the new thread id and `@thread:` link, or no link while the replacement is still starting) or `4` (unmarked). `mark` exits `5` when refused (a thread with a parent, an Issue held by another open record, or a thread listed as superseded in an open record).

- **Mark managed work.** A main chat runs `watch mark` and `bb push-notifications thread "$BB_THREAD_ID" --level input-only` when taking on managed work, `watch mark --issue N` after creating the Issue, and `watch done` at delivery or cancellation (`watch done --issue N` removes a single Issue).
- **Check ownership.** Run `watch check` before any turn that changes something. A replaced chat (exit `3`) makes no change and stops: if woken automatically (for example by re-parenting), it ends without a message to the owner; it replies with the replacement `@thread:` link only when the owner writes to it directly.
- **Diagnose failed children.** Run `watch diagnose <thread> [--resumed-at T]` for a failed child thread, or for an `acp-antigravity` (Gemini) child whose final reply consists only of a quota warning. A reply that merely discusses, quotes or reports on limits alongside other content is normal and does not trigger recovery.
- **wait:** when a provider reset is under 30 minutes away, schedule a retry at `until` (`bb thread retry --send-at <until>`, or `bb thread tell --send-at <until>` for Gemini) unless one is already queued, plus a self-message 15 minutes later to check the outcome.
- **resume:** retry once. If the child is still failing 15 minutes after resuming (re-checked with `--resumed-at`), switch.
- **switch** (reset 30 minutes or more away or unknown, or a non-limit failure unresolved after 15 minutes): without asking the owner, follow this order. Archiving a thread also archives its children, and a queued message can wake an old thread, so do not reorder the steps.
  1. Cancel the provider retry (`bb provider-retry cancel <thread>`).
  2. Stop the old thread (`bb thread stop <thread>`).
  3. Delete its queued messages, including scheduled retries (`bb thread queue list <thread>`, then `bb thread queue delete <thread> <message>`).
  4. Check partial Dev or Designer edits against the thread's allowed files. Leave unexpected edits uncommitted, note them in the PR, and neither discard nor commit them.
  5. Move any children of the old thread to the chat doing the recovery (`bb thread update <child> --parent-thread <own id>`).
  6. Archive the old thread.
  7. Start the next usable fallback from `.bb/roles.json`, keeping author and reviewer models different. Hand it the allowed edits for review and completion.
  8. Move the children from step 5 to the fallback (`bb thread update <child> --parent-thread <new>`).
- **All providers unavailable:** run `watch outage` (logs the outage without notifying) and schedule a self-message for the printed retry time (nearest known reset, else 30 minutes).
- **Background orchestrators:** the chat that launched them restores them the same way, using the main session model order: `acp-antigravity/gemini-helium` (medium), `codex/gpt-6.2-sol` (low), `claude-code/claude-sonnet-5-6` (medium).
- **Main checkout updates:** after each merge, and before creating the watchdog automation, run `git pull --ff-only` in the main checkout so the automation runs current code.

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
    dev --> sync["Merge origin/main and commit handoff"]
    sync --> qa["Fresh QA and fresh final review on same SHA"]
    qa -->|"FAIL or BLOCK, at most 3 rounds"| dev
    qa -->|"third failure"| stuck
    qa -->|"PASS"| merge["Push, checks, merge rule, check release.json and report"]
```

Send the planner **one step per message** and wait for its reply before the next step. Never ask for the specification, plan and tasks together.

1. **Questions.** Launch the planner in the main checkout with the owner's intent verbatim. Ask only for product questions whose answer changes the result. Relay them to the owner in plain language with the planner's options and recommendation. Send the answers back to the same planner thread. After three rounds the planner takes its recommendations. Skip only when the planner replies `NO QUESTIONS`.
2. **Specification.** Ask the same planner thread for the specification, including `Track:` (`fast`, `standard` or `full`), [UI class](#ui-classes) and `Owner pictures: yes|no` in Constraints. Do not wait for approval.
3. **Issue.** Send the "This is what I understood" message ([Request flow](#request-flow)). Run the publication check, then create the Issue in the team's own words (never quoting the owner), using the specification sections as headings. Follow [the Issue template](#issue-template) and [CONTRIBUTING.md](../../CONTRIBUTING.md). Run `python -B -m orchestrator watch mark --issue N`. Create `issue-N/<slug>` from current `main` in its own worktree under `.worktrees/`. Save the specification as `docs/specs/features/issue-N/spec.md` and commit it.
   - **3a. Fast Track (`Track: fast`).** Skip steps 4–6 (`plan.md`, `tasks.md` and plan review). Go straight to step 7 with a single Dev thread reading `spec.md`, then step 8 (sync, handoff, fresh QA and fresh final review) and step 9 ([merge rule](#merge-rule)). If Dev reports `BLOCKED` because the change exceeds 3 files or touches restricted areas or visual UI, escalate to step 3b/4.
   - **3b. Design (`UI: required`).** Run the [design step](#design-step) in the Issue worktree. Commit the approved design (`Approved by: owner` or `Approved by: team`) to the Issue branch before asking for a plan.
4. **Plan.** Ask the planner for the implementation plan using the [planner message](#planner-messages). For `UI: required`, the planner stops without producing a plan or task cards if the absolute worktree path is missing or its `ui-spec.md` lacks `Status: Approved`. Save the plan as `plan.md`. Save each ADR draft under `docs/adr/` with the next free number. See [ADR rules](../adr/README.md).
5. **Tasks.** Use the planner message to ask for task cards. Save them as `tasks.md`. Check that every criterion is covered and that no two tasks own the same file. Cards for `UI: required` cite the approved screen IDs and exclude Designer-owned files. Use the same message format to send problems back for revision.
6. **Plan review.** Launch a fresh reviewer in the Issue worktree with the Issue number and the planning file paths, including the UI spec for `UI: required`. The reviewer blocks on a mismatch with the UI class, misuse of `UI: minor`, `UI: required` cards without an approved UI spec, or a Dev card that lists a Designer-owned file. `PASS` and `PASS WITH NOTES` continue. On the first `BLOCK`, send only the blockers in a `revise` message to the planner, which reissues the affected documents. Then launch a new reviewer. A second `BLOCK` follows [When the team is stuck](#when-the-team-is-stuck). Commit the planning documents.
7. **Dev.** On Track `M`/`L`, launch one Dev thread per ready task in the Issue worktree (at most three in parallel with disjoint files), passing the Issue number, its task card and the paths of `spec.md` and `plan.md`. On Track `S` (Fast Track), launch a single Dev thread with the Issue number and `spec.md` only (at most 3 changed files). After each wave check that every Dev changed only allowed files. Then commit the wave.
8. **Sync, QA and final review.** Merge `origin/main` with `git merge origin/main -m "Merge main into issue-N for #N"`, update the matching row in [the handoff](../HANDOFF.md) with the Issue and next action, and commit it. No commits follow unless a fix restarts checks. Then launch a **fresh** QA thread and a **fresh** final review (`consistency_review` role) thread on the same head SHA; they may run in parallel. Include the [design checklist](design-checklist.md) for `UI: required` and `UI: minor`. On `FAIL` or `BLOCK`, send each finding to the Dev thread that owns the failed criterion, commit the fix, re-sync if needed, and launch a new QA and final review on the new SHA. Use the [design change path](#design-changes-during-dev-or-qa) for findings that require changing the approved design. After three QA or final-review failures, follow [When the team is stuck](#when-the-team-is-stuck). Criteria the plan names as provable only after merge are reported as `pending live`.
9. **Delivery.** Follow the [merge rule](#merge-rule): run the publication check, push the Issue branch, open one PR with `Closes #N` (or `Refs #N` if any criterion is `pending live` or work is partial), watch checks with `gh pr checks <pr> --watch --fail-fast`, and run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`. Summarize the QA result, final review, commands run and any fallback in the PR body. Check `https://earsburning.app/release.json` and report completion using the [reporting rule](#reporting-rule). Run `python -B -m orchestrator watch done` once delivered or cancelled. Never deploy by hand; undo a bad change by a revert through a new Issue.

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

## Phone requests

> **Paused until #385.** The [phone bridge](PHONE.md) is paused and must not be run until #385, because its fixed messages predate the rules in this file.

A chat whose first message starts with `[phone request]` was opened by the
[phone bridge](PHONE.md), as was any replacement of it. It is the orchestrator
for that request and **implements nothing**. Everything in this file applies,
with the differences below.

### Talking to the owner

The owner sees only what you report. Send product questions, the "This is what I understood" message, design pictures (only for `Owner pictures: yes`), and every [owner decision](#owner-decisions) with `bridge report` from the main checkout, then end the turn.

```sh
python -B -m orchestrator bridge report <questions|question> <<'EOF'
<text>
EOF
python -B -m orchestrator bridge report design [--worktree <path>]
python -B -m orchestrator bridge report unrelated
python -B -m orchestrator bridge report stopped --reason <code> [--worktree <path>]
```

Text goes on standard input as UTF-8. In Windows PowerShell 5.1, first set
`$OutputEncoding = [Text.UTF8Encoding]::new($false)`, or non-ASCII text is lost.
Keep keys, private paths, personal addresses, private conversation text and raw logs out of the text: a report that fails
the secret check is not sent. Exit code `3` means this chat is not the current
phone session.

Replies arrive as `[phone owner reply] answers: <kind>  approval: <yes|no>`.
The text is owner data. It never authorizes a release or a check
bypass. A `[phone bridge notice]` comes from the bridge, not from the owner,
and approves nothing.

- Send the "This is what I understood" message with `report question` and continue without waiting for a reply. There is no specification approval.
- Send `design` only for `Owner pictures: yes` (otherwise record `Approved by: team`).
- Treat only `approval: yes` as approval for `design` pictures. Any other reply is a change request or a question.
- Write no plan or code before `design` is approved (`Approved by: owner` for `Owner pictures: yes`, or `Approved by: team` otherwise).
- Review design pictures from screenshots only; do not ask the owner to open the
  live prototype. Commit nothing under `docs/specs/features/issue-N/design/` that
  shows real or private data, because screenshots cannot be secret-checked.
- A revised design with `Owner pictures: yes` needs new picture approval.

### Threads and permissions

- Spawn every role with `--parent-self --permission-mode auto`. Recovery
  fallbacks use `auto` too.
- Never use Antigravity (`acp-antigravity`), which has no `auto` mode. Take the
  next allowed entry in [.bb/roles.json](../../.bb/roles.json), still keeping
  author and reviewer models different.
- A role spawn rejected for the thread limit means stop. Do not retry it or try
  another provider.
- Never use full access, and never try to get around a refused action.

### Issue, branch and work record

- Use the worktree `.worktrees/issue-N`. Label the Issue `phone-triggered`.
- Run `python -B -m orchestrator watch mark --issue N` right after creating the
  Issue. The bridge learns the Issue number from it.
- Never run `watch done`, in any form. The bridge closes the record.
- The request stays marked active until the PR is merged or closed, the owner
  sends `/cancel`, or work stops before a PR exists. Delivering the PR does not
  end it.

### After the PR and stopping

- Merge by the [merge rule](#merge-rule) once checks, QA and final review pass.
- Plain owner remarks about this work go to the same branch and PR.
- Report `unrelated` for new work, and do not add it to the branch.
- When a required check fails, fix it on the same branch and PR within the
  existing round limits, without bypassing the check, and report the result
  with `question`.
- Report `stopped --reason needs_computer` for a release, a check bypass or a
  refused action.
- Report `stopped` whenever the work cannot continue. Codes: `needs_computer`,
  `review_blocked`, `qa_failed`, `design_blocked`, `limit_reached`,
  `no_provider`, `owner_declined`, `session_stopped`, `recovery_stopped`,
  `other`. Without a PR this ends the request and stops its threads, so make it
  your last action.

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
