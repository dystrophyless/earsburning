> History: describes the retired AWS setup. Current guide: [docs/infra/server.md](../infra/server.md).

# DEV integration contract

How a QA-passed pull request reaches a DEV preview. The Platform, SRE & Load Lead implements the deployment side. QA and the orchestrator check DEV evidence for the exact PR head as part of [PROCESS.md delivery](PROCESS.md#lifecycle).

## Current gap

No permanent DEV verification is closed yet. The disposable preview of [#62](https://github.com/dystrophyless/earsburning/issues/62) (retired AWS runbook; see [server.md](../infra/server.md)) was verified on AWS at `dev.earsburning.app` and then removed manually; see the [cleanup record](../infra/pilot.md#remaining-project-requirements). Standing DEV infrastructure is tracked in [#164](https://github.com/dystrophyless/earsburning/issues/164). Until live verification is recorded, a human or the Platform owner confirms the deployment for the exact PR SHA.

## Inputs

| Input | Value |
| --- | --- |
| PR head SHA | Full 40-character SHA of the QA-reviewed commit. |
| Environment name | GitHub deployment environment `dev`, exactly. |
| URL pattern | HTTPS origin `https://dev.<domain>` matching `^https://dev\.[a-z0-9.-]+/?$`. The domain is `earsburning.app`, so `https://dev.earsburning.app`. |

## Evidence checked at delivery

The latest GitHub deployment in environment `dev` must have `sha` equal to the PR head, and its newest status must report `state: success` with the expected HTTPS `environment_url`. The PR must be open, target `main` and come from the Issue branch in this repository, with the branch ref still equal to the QA-reviewed SHA. The deployment workflow must verify reachability and the served commit itself before reporting `success`.

A later deployment for another SHA, a status other than `success`, another URL or a different environment name does not count.

## Timeouts

- Deploy and health check: finish within 15 minutes of the PR head update. Report `failure` or `error` instead of leaving `in_progress`.
- Preview lifetime: at most one hour unless the owner extends it. The #62 preview used a 30-minute monitor and a guest shutdown after an hour.

## Isolation and secrets

- A separate network and storage from the production pilot. Synthetic data only; never copy invitations, events or reports.
- Build and run only the reviewed SHA. Candidate code never runs with deployment credentials, and the workflow must not use `pull_request_target` with a checkout of fork or candidate code.
- Use a scoped deployment role (GitHub OIDC), not interactive administrator credentials. Keep credentials, state and plans out of Git, logs, Issues and PR text.
- Keep the DEV workflow and its credentials protected independently of agent roles and out of candidate-editable paths.
- Budget and egress limits are set by the Platform owner. A budget alert is not a cap.

## Teardown

Mark the deployment `inactive` and delete the environment's compute, DNS record and storage when the preview expires, the PR closes or the SHA changes. Confirm deletion (stack state, absent DNS record) and that the production health check still returns HTTP 200. After an interrupted run, reconcile the stack and GitHub deployment before any retry. Never retry an uncertain write.

## Not covered

Production promotion, persistent staging, observability and load tests. These stay with the Platform owner and the pilot infrastructure Issues.
