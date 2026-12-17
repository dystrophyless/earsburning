# Engineering process

The chat session is the orchestrator. This follows the [AI Shipping Blog role model](https://aishippingblog.com/p/ai-native-development-specifications) and its [parallel execution guidance](https://aishippingblog.com/p/coding-agent-building-blocks-reusable). The orchestrator reads this file, starts each role as a separate bb child thread and moves the work forward. Each role reads its own file in [team/](team/). [ADR 0002](../adr/0002-markdown-orchestrator.md) explains why this replaced the [Python graph](GRAPH.md).

## When this applies

The owner states an intent to build, add, change or fix something in earsburning. Examples: "I want a page that…", "make the feed…", "fix the sign-in bug". The session becomes the orchestrator and **never implements the work itself**. This holds even for small changes. The owner can opt out explicitly, for example "do it yourself". Then the normal [Issue workflow](../../AGENTS.md) applies without roles.

Questions, status checks, research, product discovery and incident triage are not managed work. Answer them directly.

## Roles

| Role | File | Model key in [.bb/roles.json](../../.bb/roles.json) | Edits files |
| --- | --- | --- | --- |
| Feature Planner | [team/pm.md](team/pm.md) | `pm` | No |
| Engineering & Consistency Reviewer | [team/reviewer.md](team/reviewer.md) | `consistency_review` | No |
| Dev | [team/dev.md](team/dev.md) | `dev` | Assigned task files only |
| QA | [team/qa.md](team/qa.md) | `qa` | No |

The orchestrator writes the planning documents from the planner's replies, commits, pushes and opens the PR. It never writes product code or tests.

### Starting a role

Run `bb pool status` before the first role. Start each role as a child of the current thread with the role's provider, model and reasoning level from `.bb/roles.json`:

```sh
bb thread spawn --project "$BB_PROJECT_ID" --parent-self \
  --title "#N pm" --provider <provider> --model <model> --reasoning-level <reasoning> \
  --environment <checkout or worktree path> --prompt-file -
```

The first message always starts with `Read docs/agents/team/<role>.md and act only as that role.` Then it gives the step and the inputs. Wait with `bb thread wait <id> --timeout 60m` and read the reply with `bb thread output <id>`. Continue the same thread with `bb thread tell <id> --message-file -`.

If the primary provider is unavailable, use the role's declared fallback and nothing else. Never run a role in the orchestrator session. Never use project defaults instead of the policy. The planner and the reviewer must run on different models, and so must Dev and QA. When no allowed model is available, stop and tell the owner. Record any fallback in the PR body.

## Lifecycle

```mermaid
flowchart TD
    intent[Owner intent in chat] --> questions[Planner: clarifying questions]
    questions -->|questions| owner[Orchestrator asks owner]
    owner -->|answers, at most 3 rounds| questions
    questions -->|no open questions| spec[Planner: specification]
    spec --> approve{Owner approves spec?}
    approve -->|changes| spec
    approve -->|yes| issue[Orchestrator: Issue, branch, worktree, spec.md]
    issue --> plan[Planner: plan and ADR drafts]
    plan --> tasks[Planner: task cards]
    tasks --> review[Reviewer: engineering and consistency]
    review -->|first BLOCK| plan
    review -->|second BLOCK| stop[Owner decides]
    review -->|PASS or notes| dev[Dev: up to 3 independent tasks in parallel]
    dev -->|tasks left| dev
    dev --> qa[Fresh QA thread]
    qa -->|FAIL, at most 3 rounds| dev
    qa -->|third FAIL| stop
    qa -->|PASS| pr[Orchestrator: commit, push, PR]
    pr --> human[Owner reviews and merges]
```

Send the planner **one step per message** and wait for its reply before the next step. Never ask for the specification, plan and tasks together.

1. **Questions.** Start the planner in the main checkout with the owner's intent verbatim. Ask only for clarifying questions. Relay them to the owner in plain language with the planner's options and recommendation. Send the answers back to the same planner thread. Stop after three rounds and ask the owner how to proceed. Skip only when the planner replies `NO QUESTIONS`.
2. **Specification.** Ask the same planner thread for the specification. Show it to the owner and wait for approval. Send requested changes back to the planner.
3. **Issue.** After approval, create the Issue. Use the owner's intent and answers as `Description` and the specification sections as the remaining headings. Follow [the Issue template](#issue-template) and [CONTRIBUTING.md](../../CONTRIBUTING.md). Create `issue-N/<slug>` from current `main` in its own worktree under `.worktrees/`. Save the specification as `docs/specs/features/issue-N/spec.md`.
4. **Plan.** Ask the planner for the implementation plan. Save it as `plan.md`. Save each ADR draft under `docs/adr/` with the next free number. See [ADR rules](../adr/README.md).
5. **Tasks.** Ask the planner for the task cards. Save them as `tasks.md`. Check that every criterion is covered and that no two tasks own the same file. Send problems back to the planner.
6. **Review.** Start a fresh reviewer in the Issue worktree with the Issue number and the planning file paths. `PASS` and `PASS WITH NOTES` continue. On the first `BLOCK`, send only the blockers to the planner, which reissues the affected documents. Then start a new reviewer. A second `BLOCK` goes to the owner. Commit the planning documents.
7. **Dev.** Start one Dev thread per ready task in the Issue worktree. A task is ready when its dependencies are done. Run at most three in parallel, and only when their files do not overlap. Each Dev gets the Issue number, its task card and the paths of `spec.md` and `plan.md`. After each wave check that every Dev changed only its own files. Then commit the wave.
8. **QA.** Start a **fresh** QA thread in the Issue worktree after all tasks are done. On `FAIL`, send each finding to the Dev thread that owns the failed criterion, commit the fix and start a new QA thread. Stop after three QA rounds and tell the owner.
9. **Delivery.** On `PASS`, update the matching row in [the handoff](../HANDOFF.md) with the Issue, PR and next action, and commit it. Then push the Issue branch and open one PR with `Closes #N`. Summarize the QA result, the commands run and any fallback in the PR body. Tell the owner. Never merge without the owner's approval and never promote to production.

Keep every role's reply short in the chat with the owner. Link the child threads instead of pasting their full output. Write files only through the worktree for the Issue. Keep private conversation text, credentials and raw logs out of Issues, commits and PRs.

## Artifacts

| File | Written by | Content |
| --- | --- | --- |
| `docs/specs/features/issue-N/spec.md` | Orchestrator from planner reply | Goal, acceptance criteria, out of scope, constraints |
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
