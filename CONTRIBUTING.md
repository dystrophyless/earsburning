# Contributing

Follow the [mandatory project rules](AGENTS.md) for every change, including
documentation-only updates. Open the [task form](.github/ISSUE_TEMPLATE/task.yml) in the target repository.
Select labels that describe the work. If you cannot apply labels, wait for
a maintainer to label the Issue before starting.

For example, after creating Issue #42, start from an up-to-date base.

```sh
git fetch origin
git switch -c issue-42/input-validation origin/main
# Make and verify only the changes covered by #42.
git add -- <changed-files>
git commit -m "Validate input for #42"
git push -u origin issue-42/input-validation
```

Open one PR against `main`. Include exactly one standalone line in the body.

| Progress | Line in the PR body |
| --- | --- |
| All acceptance criteria met | `Closes #42` |
| Work remains | `Refs #42` |

Keep partial work in the same PR. Describe what remains, then update the
line and verification evidence when ready. Use Merge commit for pull requests. This preserves the original commit IDs, messages and timestamps. GitHub records the actual integration time on a separate merge commit.

## Required check

The **Issue workflow** check reads the branch name, the PR body, the linked
open Issue and its labels, earlier PRs and every commit in the PR. Use the
form headings `Description` and `Acceptance criteria` when creating Issues
via the API. After correcting an Issue or its labels, rerun the check.
Editing the PR body or pushing a correction triggers it automatically.

Reviewers verify that labels fit, the scope matches the Issue, the Issue
preceded the work, and the completion status matches the evidence.
GitHub cannot inspect local edits before they are pushed.

Run the policy tests locally with `node --test .github/scripts/issue-workflow.test.mjs`.

## Project-local AI setup

After cloning a trusted revision, run `python scripts/bootstrap.py` once
before opening the editor. For an offline check use
`python scripts/bootstrap.py --offline`. See [prerequisites and bb roles](docs/agents/BB.md),
[the skills inventory](docs/agents/SKILLS_INVENTORY.md) and [fork settings](docs/agents/DELIVERY.md).

## Project-local gstack for Codex

From the repository root in Git Bash, with Git, Bun 1.4.2+ and Node.js
on PATH, run the installer once per checkout.

```bash
python scripts/setup-skills.py --gstack
python scripts/setup-skills.py --verify-gstack
```

The installer verifies the pinned [gstack release](https://github.com/garrytan/gstack/releases/tag/v1.110.3.0)
by commit before running setup for Codex. The source stays in
`.claude/skills/gstack` so Codex only scans the generated skills and runtime
in `.agents/skills`. Both are local and ignored by Git. On Windows the
installer uses directory junctions for duplicate skill references.
Rerun the installer after moving the checkout.

On Windows, check for the `codex` project row marked `current` and the
section link check. This release can also list the same directory as
`unregistered` under a drive-letter path. Leave the generated runtime
in place when those paths refer to the same installation.

Start a new Codex session in this checkout. Use `$office-hours` to explore
an idea, `$plan-eng-review` to review a plan, `$review` for a diff and `$qa`
to test behavior. The [project rules](AGENTS.md) apply to all skills,
including `$gstack-ship`. Keep the same Issue, branch and PR, include the
Issue number in each commit, and skip unrelated release edits or attribution.
Handle upgrades through a separate Issue and update the pin here and in
the installer together.
