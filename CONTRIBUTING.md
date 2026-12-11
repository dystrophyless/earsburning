# Contributing

Follow the [mandatory project rules](AGENTS.md) for every change, including
documentation-only updates. Start with the [task form](https://github.com/dystrophyless/earsburning/issues/new?template=task.yml).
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
line and verification evidence when ready. Use rebase and merge to retain
the original commit messages.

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
