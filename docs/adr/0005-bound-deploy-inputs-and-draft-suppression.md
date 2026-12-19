# ADR 0005. Bind production deploy inputs to a reviewed digest and suppress web drafts without revoking the grant

Status: Accepted. Issue #281.

## Context

Production deploys read their Terraform inputs from the write-only `PROD_TF_VARS` secret. GitHub requires approval before the job runs Terraform, so the approver cannot see which inputs the job will use.

The release guard allows only a new app revision and a service update. Both the service and migration plans depend on the execution-role policy, so taking the model ARN out of the inputs creates a policy diff that the guard rejects. The automatic rollback reuses the current inputs.

Turning on AI drafts therefore had no reviewed input binding and no guard-compatible way back.

## Decision

The deploy workflow accepts an optional `tf_vars_sha256`. When it is set, the job requires exactly one JSON object whose canonical bytes (`jq -cS .` with a final LF) match the digest. It checks this before any AWS call and fails with a fixed message that prints no values.

Pilot Terraform gains `suppress_model_drafts`, default `false`. It removes the web app's model settings while the existing ARN grant stays. It requires a non-empty ARN and model ID, and the fit check off.

Production model enablement and recovery runs must supply the digest.

## Alternatives

- **A required digest for every deploy.** This would break unrelated deploys and documented defaults.
- **Removing `model_secret_arn` to recover.** The guard rejects the resulting policy diff.
- **Administrator applies or bypassing the guard.** This moves a reviewed trust boundary.
- **A separate deploy tool.** This adds tooling and a second path.

## Consequences

- Approvers can bind a run to privately reviewed inputs.
- Recovery uses the normal protected same-image path.
- Operators must keep canonical input files privately and record digests.
- A suppressed deployment keeps a dormant grant until a separately approved cleanup.
- The digest is visible in run metadata, so inputs must never carry secret values.
- The workflow check and the switch have focused offline tests.
