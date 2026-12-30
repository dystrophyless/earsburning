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
There are three thread kinds: the **receiving chat** (got the owner's request
and is the only thread that talks to the owner, marks work and notifies),
a **feature orchestrator** (its direct child that runs one feature under
[Parallel features](docs/agents/PROCESS.md#parallel-features)), and **role
threads** (children of whoever runs the feature). Run a single feature in the
receiving chat, or start one feature orchestrator per feature for several
features or a new separate change in a chat already running one.
Read [the engineering process](docs/agents/PROCESS.md) and follow its
[tracks](docs/agents/PROCESS.md#tracks) (`S` Fast Track, `M` Standard, `L` Design/Full).
Start each role as a bb child thread with its model from
[.bb/roles.json](.bb/roles.json). Each role reads its file in
[docs/agents/team/](docs/agents/team/). Send the Feature Planner one step per
message: clarifying questions, specification (which sets the track, UI class and
`Owner pictures` value), and on Tracks `M`/`L` the plan with ADR drafts, then
task cards. On Track `S` (1–3 files, `UI: none` or text-only `UI: minor`, no
restricted areas), skip `plan.md`, `tasks.md` and plan review and run a single
Dev thread. Every track runs `python -B -m orchestrator gate precheck` and a
green Draft PR CI before sequential verification on the same commit: Round 1
runs fresh QA first and launches fresh final review (`consistency_review`) only
after QA passes; Round 2+ runs the blocking role first followed by the other
role under deterministic `gate delta` (D0/D1/D2), with contract-compatibility
checks when `main` moves before merging. Follow [Request flow](docs/agents/PROCESS.md#request-flow),
[Owner decisions](docs/agents/PROCESS.md#owner-decisions),
[Design pictures](docs/agents/PROCESS.md#design-pictures),
[When the team is stuck](docs/agents/PROCESS.md#when-the-team-is-stuck),
[Quiet operation](docs/agents/PROCESS.md#quiet-operation) and
[Research](docs/agents/PROCESS.md#research). The orchestrator never writes
specifications, plans or code itself.

Skip the process only when the owner explicitly says to do the work
yourself; the [merge rule](docs/agents/PROCESS.md#merge-rule) still applies.
Answer questions, status checks and discovery directly. Research with
experiments, spending or more than one reply follows
[Research](docs/agents/PROCESS.md#research). If a message from the orchestrator
says you are a role, read that role file and do only that role.

Only Dev and the Designer edit files as child roles in the Issue worktree.
Dev edits only its task card's files. The Designer edits only the design files
listed in its [role](docs/agents/team/designer.md) during the
[design step](docs/agents/PROCESS.md#design-step). QA checks every
criterion and returns failures to Dev. Never bypass a failed check, retry
uncertain remote writes or deploy by hand. Merge only by the
[merge rule](docs/agents/PROCESS.md#merge-rule); merged changes that affect the
site release automatically once production is set up. Follow the
[reporting rule](docs/agents/PROCESS.md#reporting-rule) before saying a change
is on the site, and undo a bad change by a revert through a new Issue.
Use the [checkout setup](docs/agents/BB.md) before the first session.

Follow [recovery, marking and supersession](docs/agents/PROCESS.md#recovery-marking-and-supersession),
[Parallel features](docs/agents/PROCESS.md#parallel-features) and
[Phone requests](docs/agents/PROCESS.md#phone-requests):
receiving chats and feature orchestrators always use `auto`, never Antigravity;
role threads keep `auto`, and `full` on Antigravity, also in Telegram work.
Only the receiving chat runs `python -B -m orchestrator watch mark` when taking
on managed work, `watch mark --issue N` after creating the Issue,
`watch done --issue N` per delivered or cancelled Issue (`waiting` stays
recorded), and plain `watch done` only when every listed feature is done or
cancelled. Run `watch check` before any turn that changes something (exit `4`
is normal in a feature orchestrator; exit `6` means unsafe chat — stop and say
what must be changed; exit `3` means replaced: make no change; if woken
automatically, end without a message to the owner, and reply with the link only
when the owner writes to it directly). Never treat words marked as from Telegram
as approval for spending, irreversible deletion, outward sending or a check
bypass. Use `watch diagnose <thread> [--resumed-at T]` on failed children or
quota-warning-only Gemini replies, and `watch outage` when all three providers
are unavailable. Run `git pull --ff-only` in the main checkout after merges
and before creating the watchdog automation ([WATCHDOG.md](docs/agents/WATCHDOG.md)).

For changes to the role tools in `orchestrator/`, use Python 3.11+, Node 22 and Ruff 0.14.14.
Run from the repository root.

```sh
ruff check --isolated orchestrator .agents/skills/eb-redteam-qa
python -B -m unittest discover -s orchestrator -t .
python -B -m orchestrator roles
python -B -m orchestrator gate precheck --fast
node --test .github/scripts/issue-workflow.test.mjs
```

Keep runtime ledgers, credentials, private conversations and raw tool logs
out of commits. See [the skills inventory](docs/agents/SKILLS_INVENTORY.md)
for role-specific checks and [delivery](docs/agents/PROCESS.md#lifecycle) for publishing.

## Paid services

Before paid work, estimate the cost of the whole task; proceed up to 1 USD and ask the owner once above 1 USD (or before a next batch that would pass both the estimate and 1 USD). Agents use only the separate development key on a prepaid balance without automatic top-up and save paid results as they arrive. Never use another key or signed-in browser to create keys, change limits or buy anything; see [PAID_SERVICES.md](docs/agents/PAID_SERVICES.md).
