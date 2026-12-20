# ADR 0011. Phone runs post the independent QA status after the graph's own QA

Status: Proposed. Issue #286.

## Context

The standing DEV gate deploys a PR only under all of these conditions: the PR is open, not a draft and on an issue branch; the head is exact; CI is green; and there is an `earsburning/independent-qa` success status created by the one account the gate compares against. The graph never posted that status, so phone runs always ended "DEV deployment pending". The DEV preview lookup also read only the latest deployment, so another PR's later deployment hid ours. The owner approved letting the graph post the status. `infra/standing` must stay unchanged, and production stays human-approved. Repository text must not name personal accounts.

## Decision

- **Who is authorized.** The authorized AI workflow account is the creator login the standing gate accepts. It is read at runtime from the gate file and never copied into other repository text. A missing or ambiguous value fails closed.
- **Account and transport checks.** Phone runs require the SSH transport and reject the product HTTPS transport. `EB_AGENT_LOGIN`, the `gh` API login and the SSH greeting must all equal the authorized login. Preflight checks this before polling and before each Issue creation, and the attestation checks it again.
- **Refusals vs failures.** A mismatch raises a dedicated `Unauthorized` error, which the attestation reports as `refused`. Operational errors report `failed`.
- **What gets posted.** For phone runs only, after QA passes and `publish` creates the PR, the graph calls the optional delivery method `attest(pr_url, sha)`. It is detected by capability, so fixtures and other deliveries are unaffected. `attest` re-reads the PR and requires all of these:
  - the PR is open and not a draft;
  - its base is `main`;
  - it comes from the same repository and the Issue branch;
  - its head SHA equals the QA-reviewed commit, and the branch ref equals it too.

  It then reads every page of the commit's statuses. It posts one success status with the context `earsburning/independent-qa` and a fixed description only if the authorized account has not already posted one.
- **Outcomes.** A refusal stops the run (`deploy_pending`). A failed post leaves the run waiting for DEV. Resume and preview rechecks never post. The graph never changes a PR's draft state.
- **Preview lookup.** The new optional methods `preview_for(sha)` and `superseded(sha)` find the deployment by SHA and report a later one. They are used only when the existing latest-deployment check finds nothing. The existing check and its contract are unchanged.

## Alternatives

- **A human posts the status for each phone PR.** This keeps the old boundary but defeats the autonomous loop the owner approved.
- **Change the gate to accept graph check runs.** This is outside the file boundary, and `infra/standing` stays unchanged.
- **Trust any configured `EB_AGENT_LOGIN`, or allow the product transport.** The gate would ignore the status, or the attestation would not come from the authorized identity.
- **Add `qa_status` to `publish`.** This breaks existing two-argument delivery fixtures. An optional method keeps them working.
- **Check only the first page of statuses.** An older authorized success on a later page would allow a duplicate post.
- **Change the existing preview query to filter by SHA.** This breaks the pinned call contract of the existing check. A separate method keeps it.
- **Post the status for every graph run.** This widens the boundary to runs started by operators. Only phone runs were approved.

## Consequences

- Phone PRs can reach DEV with no human between QA and DEV. DEV correctness rests on the graph's QA, the independent checks, CI and the gate.
- Phone mode now depends on the gate file's comparison format. If it changes, phone mode fails closed until this code is updated.
- A compromised authorized account could attest a commit. The account and transport checks limit this, and production stays human-gated.
- Two preview lookups exist side by side until the old one is retired by a later decision.
- The status context and description are a contract with the gate. Changing either needs a matching gate change and a new ADR.
