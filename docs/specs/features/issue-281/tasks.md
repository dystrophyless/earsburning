### terraform-draft-suppression
- Goal: Add a default-off recovery switch to pilot Terraform, as ADR 0005 describes.
  - In `infra/pilot/app.tf`, add the variable `suppress_model_drafts` of type `bool`, default `false`. Add the validation `!var.suppress_model_drafts || (var.model_secret_arn != "" && var.model_id != "" && !var.fit_check)` with a fixed error message that contains no values.
  - Add `local.model_web = local.model && !var.suppress_model_drafts`. Only the `app` container's `EB_MODEL_ID` environment entry and `OPENROUTER_API_KEY` secret switch to it.
  - `local.app_secret` and `local.fit` stay on `local.model`, so the existing ARN grant is kept while drafts are suppressed. The worker, the migration definition and `app_data.tf` stay unchanged.
  - With the default, every existing plan stays identical.
  - Reuse the mock setup from `fit_check.tftest.hcl` without editing that file.
- Files: infra/pilot/app.tf, infra/pilot/tests/model_drafts.tftest.hcl
- Depends: none
- Criteria: 3, 4, 5
- Tests (all in `model_drafts.tftest.hcl`):
  - Three sequential `command = apply` runs go enabled, suppressed, then enabled again, so drafts are re-enabled after suppression.
  - The decoded `aws_iam_role_policy.app_exec` policy includes the ARN in every run, so the grant survives suppression.
  - `app` has the key reference and `EB_MODEL_ID` only when enabled.
  - The worker never has `OPENROUTER_API_KEY` or `--fit-check`.
  - `output.app_migration_task_arn` equals `run.enabled.app_migration_task_arn` in every run.
  - `output.app_service_task_arn` differs from the previous run at each transition.
  - `expect_failures` plans reject suppression without an ARN, with an empty `model_id` and with `fit_check = true`.
  - A default-variable run shows no `app` model settings without an ARN.
  - Run `terraform -chdir=infra/pilot fmt -check`, `validate` and `terraform test`, including the unchanged `fit_check.tftest.hcl`.

### deploy-input-digest
- Goal: Bind production deploy inputs to a reviewed digest, as ADR 0005 describes.
  - In `.github/workflows/deploy-production.yml`, add an optional `workflow_dispatch` input `tf_vars_sha256`. Bind it only through `env: TF_VARS_SHA256: ${{ inputs.tf_vars_sha256 }}` and use it only as the quoted `"$TF_VARS_SHA256"`, never as `${{ }}` inside the script.
  - In "Prepare credentials and Terraform", place a block delimited by `# BEGIN tf-vars-digest` and `# END tf-vars-digest` right after the existing object check. It must come before the `del(.db_password_version)` filter, `bundle.py`, `source "$RUNNER_TEMP/prod.sh"` and any AWS call.
  - When the input is non-empty, the block requires all of the following.
    - The input matches `^[0-9a-f]{64}$`.
    - `jq -s 'length == 1 and (.[0] | type == "object")'` holds on the vars file.
    - `jq -cS . "$RUNNER_TEMP/prod.tfvars.json" | sha256sum` equals the input.
  - Any failure prints only `::error::PROD_TF_VARS digest check failed` and exits 1, without echoing values or `set -x`.
  - When the input is empty, behavior stays exactly as today. All existing protections stay.
  - Add one step to `.github/workflows/agent-checks.yml` that runs `node --test .github/scripts/deploy-tf-vars.test.mjs`.
- Files: .github/workflows/deploy-production.yml, .github/workflows/agent-checks.yml, .github/scripts/deploy-tf-vars.test.mjs
- Depends: none
- Criteria: 4
- Tests (all in `deploy-tf-vars.test.mjs`, using `node:test`):
  - The test extracts the delimited block from the real workflow and runs it with `bash` and `jq` in a temporary directory.
  - A matching canonical digest passes, and re-ordered or re-spaced keys with the same content also pass.
  - A digest mismatch fails.
  - Malformed digests fail, namely uppercase hex, the wrong length, and shell metacharacters such as `$(id)` or `;`. They must not execute.
  - Two concatenated objects fail, and a non-object fails (array, string or `null`).
  - An empty input leaves the file unchanged and passes.
  - No case's stdout or stderr contains a planted sentinel such as `SENTINEL_VALUE_DO_NOT_LOG` or any JSON key.
  - The test asserts that the workflow references the input only through `env`, and that the block sits before the first `source "$RUNNER_TEMP/prod.sh"`.
  - Run `node --test .github/scripts/deploy-tf-vars.test.mjs .github/scripts/issue-workflow.test.mjs`.

### operator-runbook-and-checks
- Goal: Add an "AI profile drafts" subsection to `docs/infra/pilot.md`. Use role names only, no values, private details or raw logs, and avoid colons in prose. It documents the following.
  - **Shared enablement.** One web key turns on profile and reply drafts. The fit check stays off and the worker gets no key.
  - **The `suppress_model_drafts` switch.** It needs the ARN and the model ID, and keeps the grant.
  - **The canonical digest rule.** Run `jq -cS . <candidate> > <canonical>`, then `sha256sum <canonical>`. The digest is required for #281 forward and recovery runs.
  - **A, pins (forward and recovery).** The infrastructure SHA is the merged `main` dispatch revision. `terraform output -raw app_release` must match `^[0-9a-f]{12}$`. `git fetch origin main && git rev-list origin/main | grep -E '^<release>'` must print exactly one line matching `^[0-9a-f]{40}$`, `git merge-base --is-ancestor` must succeed, and its first 12 characters must equal the release ID exactly. Otherwise stop. The three `<kind>-<release>` ECR tags must match the running digests.
  - **B, scoped read-only queries.**
    - `describe-services` and `describe-task-definition` for `app` (with the exact `EB_MODEL_ID` or absent), all containers including the worker, and `migrate` from `app_migration_task_arn`.
    - `describe-secret` with `{deleted:DeletedDate,stages:VersionIdsToStages}`, requiring `AWSCURRENT`, and never `get-secret-value`.
    - The exact grant, read as yes or no from both state and IAM for `aws_iam_role_policy.app_exec`. If they disagree, stop.
    - If anything is missing, stop and never create, rotate or copy a key.
  - **C, inputs and the write gate.**
    - Use an authoritative full record of the prior inputs, or confirmed absence in every scope with the `{}` fallback, otherwise stop.
    - Candidate E is the prior inputs plus `model_secret_arn`.
    - Candidate R is the prior inputs plus `model_secret_arn` and `"suppress_model_drafts": true`.
    - Record each applicable scope as absent or with an exact `updated_at`.
    - Immediately before every E or R write, recheck all scopes against the last reconciled state (including our own writes), confirm an exclusive single-writer window, write the full canonical file, then confirm that only the production entry changed and record its new `updated_at`.
    - Recheck before approval and after completion. Stop on any drift.
  - **D, baseline by grant.**
    - An existing grant is "Pre-existing" and is never revoked. The baseline is R (the same ARN with suppression) with all plans no-op, even if the prior inputs lacked the ARN.
    - When the grant is absent, use the prior authoritative inputs with no-op service and migrate plans.
    - Stop on conflicts.
  - **E, grant.** It runs only when the grant is absent. A targeted plan only adds the ARN and is applied after owner approval. Record "Added by #281" only after both state and IAM show the grant. Reconcile uncertain applies without retrying. Ownership is permanent.
  - **F, branch on the actual state.**
    - Not active (before activation or R active) means R is no-op and E only adds the two `app` entries and updates the service.
    - E active means E is no-op and R only removes the two `app` settings with a new revision and an update of the service pointer.
    - In both branches the migrate and IAM plans are no-op and the pins are unchanged.
    - Mixed or unknown means stop. Record the digests privately.
  - **G, release.** Pass the write gate and write E. Dispatch with the full release SHA and E's digest. Before approval, the reviewer confirms the run commit, `ref`, the digest, the scope state, an unmoved `main` and the ECR digests. Never retry uncertain writes.
  - **H, verification.** Repeat the B queries and check that state matches the active definition. Make one live attempt with a test account on a public website and never save it. Recheck the scopes and close the window.
  - **Drift path.** Covers a moved `main`, a changed pin, scope, digest or tag, a rejected guard, a failed run or an automatic rollback. Stop and wait until no run is in progress. Reconcile the workflow outcome, ECS and Terraform state before anything else. Keep ownership and never rerun D or E blindly. Redo A, B and C, then F on the actual state, where an automatic rollback that reused E counts as E active. Stop if the state is mixed, unknown or drifting.
  - **Recovery.** It needs a separate human approval and the F "E active" result. Pass the write gate, write R and run the protected same-image deploy with R's digest. Never remove IAM first, never bypass the guard and never apply a rejected plan as administrator.
  - **Cleanup.** Removing the grant is a separate owner-approved change, run after verified stability and only for "Added by #281".

  Then run the existing onboarding checks without changing them.
- Files: docs/infra/pilot.md
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8
- Tests: no new tests. Run `python -B -m unittest discover.test_onboarding_draft discover.test_profile discover.test_profile_http`, `npm --prefix app run build` and `python -B -m unittest discover -s app -p test_onboarding.py`, which covers controlled `ready`, `needs_details` and `model_unavailable` responses. Report the exact commands and results.

## Duties outside child threads (no task files, no child-thread live operations)

**Before merge: independent reviewer and QA (local and offline only), criteria 4, 5 and 6**

| Duty | Evidence |
|---|---|
| Review the diff and ADR 0005 against the plan | Review verdict |
| `terraform fmt -check`, `validate` and `terraform test` in `infra/pilot` | Pass, including the unchanged `fit_check.tftest.hcl` |
| Both `node --test` files | Pass, with no values in the output |
| Backend onboarding tests and `app/test_onboarding.py` | Pass (criterion 6) |
| CI on the PR | Required checks green, with no cloud access |

**After merge: Platform, SRE & Load Lead (cloud and GitHub settings), criteria 1–5, 7 and 8**

| Duty | Evidence |
|---|---|
| A strict pins for each forward and recovery run | 12-hex release ID, one reachable 40-hex SHA with an exact prefix, three matching digests, or a stop |
| B scoped preflight, secret metadata and grant state | Exact or absent model ID, worker and migration facts, `AWSCURRENT`, an agreeing grant yes or no, or a stop with no write |
| C inputs and the write gate before every E or R write | Record source or confirmed absence, scope states, exclusive window, post-write confirmation, rechecks until completion |
| D baseline by grant | "Pre-existing" with all R plans no-op, or no-op plans on the prior inputs, or a stop on conflict |
| E grant, only if absent | Owner approval, verified state and IAM, "Added by #281" |
| F state-branched plans | Classification plus the allowed plans for that branch, digests recorded privately |
| G protected release | Run commit, `ref`, digest, scope state and the reviewer's checks and approval |
| H verification and one unsaved live attempt | Repeated queries and the single-attempt outcome |
| Drift path, if needed | Reconciled workflow, ECS and state, ownership kept, A–C and F redone on the actual state, or a stop |
| Recovery and cleanup, if needed | Separate approvals, an R deploy with digest after F "E active", cleanup only for "Added by #281" |

**Orchestrator, criterion 9**

| Duty | Evidence |
|---|---|
| Save ADR 0005 and mark it Accepted after owner approval | ADR file in the Issue branch |
| Update the handoff status | Prepared after F, released after G succeeds, and verified only after H succeeds. No premature success claims. |
