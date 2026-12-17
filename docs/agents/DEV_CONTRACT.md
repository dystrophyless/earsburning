# DEV integration contract

How a QA-passed PR reaches a DEV preview that the managed graph accepts. The runner side is implemented in [`Delivery._preview` and `recheck`](../../orchestrator/delivery.py) and described in [DELIVERY.md](DELIVERY.md#dev-evidence). The Platform, SRE & Load Lead implements the deployment side.

## Current gap

No permanent DEV exists. The disposable preview of [#62](https://github.com/dystrophyless/earsburning/issues/62) ([runbook](../../infra/dev/README.md)) was verified on AWS at `dev.earsburning.app` and then removed manually; see the [cleanup record](../infra/pilot.md#remaining-project-requirements). Until a deployment workflow exists, every run reaches `await_dev` with an empty `dev_url` and a human or the Platform owner must publish the deployment for the exact PR SHA.

## Inputs

| Input | Value |
| --- | --- |
| PR head SHA | Full 40-character SHA of the QA-reviewed commit, as stored in the run (`sha`). |
| Environment name | GitHub deployment environment `dev`, exactly. |
| URL pattern | HTTPS origin `https://dev.<domain>` matching `^https://dev\.[a-z0-9.-]+/?$`. The domain is `earsburning.app`, so `https://dev.earsburning.app`. |
| Runner setting | `EB_DEV_URL` holds the same origin. Without it the result stays pending. |

## What the runner reads

`GET deployments?environment=dev&per_page=1` must return the latest deployment with `sha` equal to the PR head and `environment` equal to `dev`. Its newest status (`deployments/{id}/statuses?per_page=1`) must have `state: success` and `environment_url` equal to `EB_DEV_URL`. The runner also rechecks that the PR is open, targets `main`, comes from the Issue branch in this repository and that the branch ref still equals the SHA. It does not request the URL, so the workflow must verify reachability and the served commit itself before reporting `success`.

A later deployment for another SHA, a status other than `success`, another URL or a different environment name does not count.

## Blocking `await_human`

The graph moves from `deploy_dev` to `await_human` only when `dev_url` is non-empty. Otherwise it stays in `await_dev`. After CI finishes, `Delivery(root, issue).recheck(pr_url, sha)` is repeated until the matching success appears or the owner decides to stop. A force-push, closed PR or changed Issue makes the recheck fail, and the run needs a human decision.

## Timeouts

- Deploy and health check: finish within 15 minutes of the PR head update. Report `failure` or `error` instead of leaving `in_progress`.
- Preview lifetime: at most one hour unless the owner extends it. The #62 preview used a 30-minute monitor and a guest shutdown after an hour.
- The runner has no polling loop. A person or `recheck` call asks again.

## Isolation and secrets

- A separate network and storage from the production pilot. Synthetic data only; never copy invitations, events or reports.
- Build and run only the reviewed SHA. Candidate code never runs with deployment credentials, and the workflow must not use `pull_request_target` with a checkout of fork or candidate code.
- Use a scoped deployment role (GitHub OIDC), not interactive administrator credentials. Keep credentials, state and plans out of Git, logs, Issues and PR text.
- Keep the DEV workflow and its credentials protected independently of the agent runner and out of candidate-editable paths.
- Budget and egress limits are set by the Platform owner. A budget alert is not a cap.

## Teardown

Mark the deployment `inactive` and delete the environment's compute, DNS record and storage when the preview expires, the PR closes or the SHA changes. Confirm deletion (stack state, absent DNS record) and that the production health check still returns HTTP 200. After an interrupted run, reconcile the stack and GitHub deployment before any retry. Never retry an uncertain write.

## Not covered

Production promotion, persistent staging, observability and load tests. These stay with the Platform owner and the pilot infrastructure Issues.
