# Start here

Read [project context](docs/PROJECT.md) and [handoff](docs/HANDOFF.md).
When your work changes the project state, update the matching handoff row
in the same PR.
Refresh GitHub state before assuming work is available. Follow the
[planning contract](docs/specs/README.md) for managed feature changes.

# Mandatory GitHub workflow

**1 Issue → 1 Branch → N Commits → 1 Pull Request**

Apply this to every change, including source, documentation, review results,
specifications, skills, configuration, tests and infrastructure.

1. Before starting a new task, create a GitHub Issue with a description,
   testable acceptance criteria and appropriate labels. For work already
   tracked, verify the existing Issue and continue there. If no matching
   Issue exists or GitHub is unavailable, stop before editing.
2. Work on exactly one dedicated branch per Issue, named
   `issue-<number>/<short-description>` and based on current `main`.
   Keep unrelated changes out. Never push directly to `main`.
3. Include the exact Issue number in every commit message, for example
   `Add validation for #42`. Leave closing keywords for the PR body.
   Never list the assistant as a contributor, author or co-author.
4. Verify the acceptance criteria, push only the Issue branch, and open
   one PR into `main`. Put `Closes #42` on its own line for finished work
   or `Refs #42` for partial work. Describe verification and remaining work.
5. Continue partial work and review fixes on the same branch and PR.
   Switch to `Closes` when complete. Reopen the original PR if necessary.
   Keep the Issue number when merging. Never bypass the required check.

See [CONTRIBUTING.md](CONTRIBUTING.md) for examples and troubleshooting.

## Tool selection

Start with local files, scoped literal search and installed help. Read only the
needed lines. Routine tasks require no MCP startup or external lookup.
Enable a [project tool](docs/agents/MCP.md) only for a specific gap.

- Semble for unknown implementation locations. Start with up to three hits.
  Reuse excerpts and switch to local search after a miss.
- Serena for symbol references or cross-file refactoring in a configured
  language. Reuse the active session and request bodies only when needed.
- Context7 for an explicit docs request or an unresolved version/API question.
  Send only public dependency names, versions and a minimal generic question.
  Keep user prompts, code, logs, internal identifiers and secrets local.

## Feature requests: you are the orchestrator

When the owner asks in chat to build, add, change or fix something, you are
the orchestrator. Do not implement it yourself, even when it looks small.
Read [the engineering process](docs/agents/PROCESS.md) and follow its
[tracks](docs/agents/PROCESS.md#tracks) (`S` Fast Track, `M` Standard, `L` Design/Full).
Start each role as a bb child thread with its model from
[.bb/roles.json](.bb/roles.json). Each role reads its file in
[docs/agents/team/](docs/agents/team/). Send the Feature Planner one step per
message: clarifying questions, specification (which sets the track and UI class),
and on Tracks `M`/`L` the plan with ADR drafts, then task cards. On Track `S`
(1–3 files, `UI: none` or text-only `UI: minor`, no restricted areas), skip
`plan.md`, `tasks.md` and `Spec Reviewer` and run a single Dev thread followed by
fresh QA. Relay planner questions to the owner, and get the owner's approval of
the specification before creating the Issue. The orchestrator never writes
specifications, plans or code itself.

Skip the process only when the owner explicitly says to do the work
yourself. Answer questions, status checks and research directly. If a
message from the orchestrator says you are a role, read that role file
and do only that role.

Only Dev and the Designer edit files as child roles in the Issue worktree.
Dev edits only its task card's files. The Designer edits only the design files
listed in its [role](docs/agents/team/designer.md) during the
[design step](docs/agents/PROCESS.md#design-step). QA checks every
criterion and returns failures to Dev. Never bypass a failed check, retry
uncertain remote writes, merge without the owner or promote to production.
Use the [checkout setup](docs/agents/BB.md) before the first session.

Follow [recovery, marking and supersession](docs/agents/PROCESS.md#recovery-marking-and-supersession):
run `python -B -m orchestrator watch mark` when taking on managed work,
`watch mark --issue N` after creating the Issue, `watch done` at delivery or
cancellation, and `watch check` before any turn that changes something (exit
`3` means replaced: make no change and reply with the link). Use
`watch diagnose <thread> [--resumed-at T]` on failed children or
quota-warning-only Gemini replies, and `watch outage` when all three providers
are unavailable. Run `git pull --ff-only` in the main checkout after merges
and before creating the watchdog automation ([WATCHDOG.md](docs/agents/WATCHDOG.md)).

For changes to the role tools in `orchestrator/`, use Python 3.11+, Node 22 and Ruff 0.14.14.
Run from the repository root.

```sh
ruff check --isolated orchestrator .agents/skills/eb-redteam-qa
python -B -m unittest discover -s orchestrator -t .
python -B -m orchestrator roles
node --test .github/scripts/issue-workflow.test.mjs
```

Keep runtime ledgers, credentials, private conversations and raw tool logs
out of commits. See [the skills inventory](docs/agents/SKILLS_INVENTORY.md)
for role-specific checks and [delivery](docs/agents/PROCESS.md#lifecycle) for publishing.

## Paid services

Agents make paid calls only through `python -B -m orchestrator paid-keys run --task ID [--estimate USD --cap USD] -- <command>` and never assign the key variable in their own shell. The 0.50 USD daily OpenRouter limit is a fuse, not an exact ceiling; the prepaid development balance bounds loss, and task caps are enforced by the command. Save paid results as they arrive. Wait for the 00:00 UTC reset when work does not fit (ask the owner once only if urgent, with the amounts). Stop at a task cap or `openrouter_key_limit` / `openrouter_credits` refusal, retry `openrouter_in_flight_budget` as told, never use another key or signed-in browser to change limits or buy anything, and do not enable uncapped native web search. See [PAID_SERVICES.md](docs/agents/PAID_SERVICES.md) for guarantees, rules, the owner list and pending checks.
