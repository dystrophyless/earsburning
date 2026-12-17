# Start here

Read [project context](docs/PROJECT.md) and [handoff](docs/HANDOFF.md).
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

## Managed agent work

In bb, use [eb-workflow](.bb/skills/eb-workflow/SKILL.md) and the
[project role dispatcher](docs/agents/BB.md) for managed Issues.
Use the [checkout setup](docs/agents/BB.md) before the first session.
Use project skill paths and load only the relevant workflow.

Use [the engineering process](docs/agents/PROCESS.md) and its Issue template.
The coordinator dispatches distinct Intake, Feature Planner, Engineering & Consistency Reviewer, Dev and QA sessions.
Dev edits only the assigned worktree. QA checks every original criterion and
returns failures to Dev within the run budget. Never bypass a failed check,
retry uncertain remote writes or promote to production autonomously.

For changes to the runner, use Python 3.11+, Node 22 and Ruff 0.14.14.
Run from the repository root.

```sh
ruff check --isolated orchestrator .agents/skills/eb-groom-issue .agents/skills/eb-qa-evidence
python -B -m unittest discover -s orchestrator -t .
python -B -m orchestrator proof
node --test .github/scripts/issue-workflow.test.mjs
```

Keep runtime ledgers, credentials, private conversations and raw tool logs
out of commits. See [the skills inventory](docs/agents/SKILLS_INVENTORY.md)
for role-specific checks and [delivery](docs/agents/DELIVERY.md) for publishing.
