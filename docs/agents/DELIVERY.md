# Issue delivery

This adapter handles **new agent engineering Issues only**. The parent runner must use a trusted checkout, supply one positive Issue number and allow only one writer per Issue. Never point it at another team's backlog. It refuses an existing Issue branch or previous PR. Continue those manually on their original branch and PR, including bootstrap #37.

## Choosing the repository

No credentials or remote selection are needed for the offline proof. For live use on a fork, set `EB_REPOSITORY` to its exact GitHub `owner/repository` slug in the runner environment. Configure the fork's own authorized identity, enable Issues and create the relevant labels. Ensure the fork has the required workflows, a `main` branch and its own DEV configuration. Use a fresh checkout per repository so that Issue ledgers and Telegram receipts never cross projects.

Without that setting the runner expects the original repository. Both fetch and push URLs for `origin` must equal `git@github.com:OWNER/REPOSITORY.git` for the selected slug. An HTTPS clone can run offline checks but live delivery requires an SSH origin. Unrecognized origins, multiple URLs and an empty setting stop publication. This selection controls the Issue API, PR links, deployment lookup and Telegram messages. Review the target before starting.

## Product delivery

For application requests on `dystrophyless/earsburning` only, start the trusted
listener with `EB_GIT_TRANSPORT=product-https`, `EB_AGENT_LOGIN=Ramung55` and
`EB_AGENT_IDENT=Ramung55 <147878476+Ramung55@users.noreply.github.com>`.
Supply that account's `GH_TOKEN` privately to the process. Keep the SSH origin.
The runner verifies the API login, push permission, main ref and commit identity
before polling and before opening an Issue. Git network operations use the same
token in a repository-specific HTTPS header. Local commits use process-scoped
author and committer settings. URL rewrites are unsupported. No account is
selected from message text. Stop the listener before changing task ownership.

## Before enabling publication

1. Supply `EB_AGENT_LOGIN` and `EB_AGENT_IDENT` from trusted operator configuration for the assigned role. The latter uses Git's `name <email>` format and a verified or GitHub noreply address. Omit the timestamp. Missing settings block live delivery.
2. Check `git remote get-url --all origin` and `git remote get-url --push --all origin` against the selected repository SSH URL. Keep the GitHub host key in the trusted SSH configuration. For default SSH delivery, verify the SSH greeting and `gh api user --jq .login` independently against the configured login. Use process-scoped credentials and preserve shared defaults.
3. Check `git var GIT_AUTHOR_IDENT` and `git var GIT_COMMITTER_IDENT` against the configured value. Install Gitleaks with the `stdin` command. Missing tools stop publication.
4. Use a labeled open Issue created by the assigned owner with `ai-agent` or `skills` and complete Description and Acceptance criteria headings. Keep private information out of Issues and agent summaries.
5. Use a disposable, trusted worker with bounded permissions. A worktree isolates changes but shares Git metadata. Run untrusted code and tests in an additional sandbox without credentials. Restrict automation to the reviewed repository and protect the DEV workflow and its credentials independently.

## Review and delivery

`prepare()` creates `.worktrees/issue-N` on `issue-N/agent-delivery` at freshly fetched main. The companion marker in `.runs/delivery-N.json` binds the base commit and Issue fingerprint. Leave changes unstaged and uncommitted. The adapter verifies its branch and base on resume. An unexpected commit, changed Issue or dirty index needs human inspection.

The coordinator writes the approved spec, plan and original task cards into the candidate before QA. The runner takes `snapshot()` before QA and passes that digest to `publish(summary, expected_digest)`. Only small UTF-8 text edits are supported. Automated tasks must add regression tests in new files. Changes to existing runner tests, project skills, scripts, bb and MCP configuration, CI and policy files require separate human review. The adapter refuses them before running candidate tests. The adapter checks paths, scans the proposed contents and summary with Gitleaks, and stages the reviewed files with the clean and end-of-line conversion `git add` applies to each path (`core.autocrlf`, `.gitattributes`). The commit must contain exactly the reviewed file set. It pushes an explicit Issue ref and opens a partial PR with `Refs #N`. The operator must still check the PR diff, secret scan of history, linked evidence, and mandatory GitHub checks. If delivery stops after a commit, push or PR creation, reconcile local and remote state before continuing. Never start a second branch or PR to recover.

## DEV evidence

The managed runner requires fresh independent QA evidence for the exact reviewed
candidate before opening a PR. Manually opened PRs use the separate required
GitHub checks. See [QA evidence and recovery](QA_FEEDBACK.md).

See the [DEV integration contract](DEV_CONTRACT.md) for the deployment side.

A trusted external deployment workflow must react to PRs, deploy the **exact head SHA** to GitHub environment `dev` and publish the deployment status and environment URL. Set `EB_DEV_URL` to the exact HTTPS preview origin, such as `https://dev.earsburning.app`. The adapter does not provision or dispatch a cloud workflow. It checks GitHub's deployment record, not endpoint reachability.

An absent URL or missing matching success leaves the result pending with an empty `dev_url`. After CI finishes, use `Delivery(root, issue).recheck(pr_url, sha)` with the stored PR URL and reviewed SHA. It verifies the latest DEV deployment, open PR, repository, branch and current GitHub ref. A later deployment for another SHA cannot attest to this run. Production promotion is outside this adapter.

## CI evidence

After the PR opens, `Delivery.ci(sha)` reads the check runs of the exact published head SHA through read-only GitHub API calls. It never pushes, re-runs or edits anything. It polls every 15 seconds for at most `EB_CI_SECONDS` (default 120, maximum 1800) until the required checks, `verify` and `Issue workflow`, have finished. The run state and the trace event record each check's name, status and conclusion in `ci`.

A failed required check moves the run to `escalate` with the failing check names. Missing or unfinished required checks stay `pending`: the run waits at `await_dev` and every `resume` reads them again. It reaches `await_human` only when the required checks pass and the DEV deployment matches. The phone report adds fixed `CI pass|fail|pending` and `CI name: status/conclusion` lines only, with no logs.

## Offline verification

Run `python -B -m unittest orchestrator.test_delivery -v`. These tests use temporary Git repositories and mock GitHub, SSH authentication, the scanner, deployment records and push. They provide no evidence of a live deployment.
