UI: none

# Plan for #281: turn on AI profile drafts in production

## Approach

#281 makes no application changes and edits no existing tests. It first lands one guardrail PR. That PR adds a default-off Terraform recovery switch, binds dispatch inputs to a digest, adds two new focused offline tests, adds an operator section and ADR 0005. The owner reviews and merges it before any dispatch.

The Platform, SRE & Load Lead (the operator) then turns on the existing feature with a recovery path proven beforehand and every input pinned. Child threads never take cloud, secret or release actions. The orchestrator owns the handoff status.

**Shared enablement.** The web app's single `OPENROUTER_API_KEY` drives both AI profile drafts and AI reply drafts. The owner's approved question disclosed this. No reply code changes. The fit check stays off and the worker gets no key.

**Workflow facts.**
- GitHub gates the deploy job before Terraform runs.
- Images are built from `ref`, and existing `<kind>-<release>` tags are reused after a scan.
- Terraform runs from the dispatch revision.
- The guard allows only a new `aws_ecs_task_definition.app[0]` revision, an `update` of `aws_ecs_service.app[0]` and a new migrate revision. It does not compare container fields.
- Both `aws_ecs_service.app` and `aws_ecs_task_definition.app_migrate` depend on `aws_iam_role_policy.app_exec`, so the guard rejects any policy diff in a release.
- The automatic rollback after a failed apply or smoke check reuses the current inputs.

## Guardrail PR

**1. Recovery switch in `infra/pilot/app.tf`**
- Add the variable `suppress_model_drafts` of type `bool`, default `false`. With the default, every existing plan stays identical.
- Add a validation `!var.suppress_model_drafts || (var.model_secret_arn != "" && var.model_id != "" && !var.fit_check)`. Suppression needs the ARN and a non-empty model ID, so the existing `local.model` stays true and keeps the grant. The fit check must be off.
- Add `local.model_web = local.model && !var.suppress_model_drafts`. Only the `app` container's `EB_MODEL_ID` environment entry and `OPENROUTER_API_KEY` secret use it.
- `local.app_secret` and `local.fit` stay on `local.model`. `app_data.tf`, the worker and the migration stay unchanged.
- Turning the switch either way changes only the `app` revision and the service. That path is guard-compatible on the same image, even when an older revision is inactive.

**2. New test `infra/pilot/tests/model_drafts.tftest.hcl`**
- It uses the same mocks as `fit_check.tftest.hcl`, and CI `terraform test` runs it.
- Three sequential `command = apply` runs go enabled, then suppressed, then enabled again.
- The policy includes the ARN in every run.
- `app` has the key and model ID only when enabled.
- The worker never has the key or `--fit-check`.
- The migration ARN never changes.
- The service task ARN changes at each transition.
- `expect_failures` rejects suppression without an ARN, with an empty `model_id` and with `fit_check = true`.

**3. Input binding in `.github/workflows/deploy-production.yml`**
- Add an optional input `tf_vars_sha256`. Bind it only through `env: TF_VARS_SHA256: ${{ inputs.tf_vars_sha256 }}` and use it only as the quoted `"$TF_VARS_SHA256"`.
- Place a block between `# BEGIN tf-vars-digest` and `# END tf-vars-digest`. It comes right after the existing object check and before the `del(.db_password_version)` filter, `bundle.py`, `source prod.sh` and any AWS call.
- When the input is set, the block requires all of the following.
  - The input matches `^[0-9a-f]{64}$`.
  - `jq -s 'length == 1 and (.[0] | type == "object")'` holds on the vars file.
  - The `jq -cS . | sha256sum` value matches. These are the canonical bytes with a final LF.
- Any failure prints only `PROD_TF_VARS digest check failed` and exits 1.
- When the input is empty, behavior stays as today.

**4. New offline test `.github/scripts/deploy-tf-vars.test.mjs`**
- It uses `node:test` to extract and run the real block with `bash`.
- It covers a match, re-ordered keys, a mismatch, malformed digests, multiple objects, non-objects and an empty input. No values appear in the output.
- Add one `node --test` step to `.github/workflows/agent-checks.yml`.

**5. Docs**
- Add an "AI profile drafts" subsection to `docs/infra/pilot.md` that covers steps A–H, the drift path, recovery and cleanup.
- Add `docs/adr/0005-bound-deploy-inputs-and-draft-suppression.md` as Proposed. Mark it Accepted in the PR after owner approval.

## Operator sequence after the merge

**A. Pins (criteria 1 and 4)** apply to every forward and recovery run.
- Pin the infrastructure SHA, which is the merged `main` tip used for dispatch.
- Read the release ID with `terraform output -raw app_release`. It must match `^[0-9a-f]{12}$` exactly.
- Run `git fetch origin main && git rev-list origin/main | grep -E '^<release>'`. The output must meet all of the following.
  - It is exactly one line.
  - That line matches `^[0-9a-f]{40}$`.
  - `git merge-base --is-ancestor <sha> origin/main` succeeds.
  - The first 12 characters of the SHA equal the release ID exactly.
- Otherwise stop.
- Pin the app, proxy and pgbouncer digests. Confirm them with `aws ecr describe-images --repository-name earsburning-app --image-ids imageTag=app-<release> imageTag=proxy-<release> imageTag=pgbouncer-<release> --query 'imageDetails[].{d:imageDigest,t:imageTags}'`. Any mismatch means stop.

**B. Scoped read-only preflight (criteria 1 and 2)**
Evidence records values, names or absence only.
- Active definition `aws ecs describe-services --cluster earsburning-pilot --services earsburning-app --query 'services[0].{td:taskDefinition,deployments:deployments[].{status:status,td:taskDefinition}}'`.
- App container `aws ecs describe-task-definition --task-definition <td> --query "taskDefinition.containerDefinitions[?name=='app'].{image:image,command:command,secrets:secrets[].name,model:environment[?name=='EB_MODEL_ID'].value|[0]}"`. Record `EB_MODEL_ID` exactly, or `absent`.
- All containers, including the worker, with `--query "taskDefinition.containerDefinitions[].{name:name,image:image,secrets:secrets[].name}"`.
- Migration definition from `terraform output -raw app_migration_task_arn`, then `describe-task-definition` with `--query "taskDefinition.containerDefinitions[?name=='migrate'].{image:image,secrets:secrets[].name}"`.
- Secret metadata `aws secretsmanager describe-secret --secret-id earsburning/prod/openrouter-key --query '{deleted:DeletedDate,stages:VersionIdsToStages}'`. The secret must exist, must not be scheduled for deletion and must have `AWSCURRENT`. Never call `get-secret-value`.
- Exact role grant. Read `aws_iam_role_policy.app_exec` from both state and IAM read-only, and record yes or no for whether its `secretsmanager:GetSecretValue` resources include the designated ARN. If state and IAM disagree, stop.
- If anything is missing, stop. Never create, rotate or copy a key.

**C. Inputs, scope and the write gate (criterion 4)**
- Use the authoritative full record of the prior effective inputs. Without one, confirm by name that `PROD_TF_VARS` is absent in every applicable scope and that the prior run used the `{}` fallback. Otherwise stop.
- Candidate E is the prior inputs plus `model_secret_arn`.
- Candidate R is the prior inputs plus `model_secret_arn` and `"suppress_model_drafts": true`.
- Record the reconciled scope state for the production environment, the repository and an owner organization if there is one. Each is either absent or has an exact `updated_at`, for example from `gh api repos/dystrophyless/earsburning/environments/production/secrets/PROD_TF_VARS --jq .updated_at`.
- **The write gate runs immediately before every E or R write.**
  - Recheck all scopes against the last reconciled state, which includes our own earlier writes.
  - Confirm an exclusive single-writer window.
  - Write the full canonical file.
  - Confirm afterwards that only the production environment entry changed, then record its new `updated_at` as the reconciled state.
- Recheck before approval and after the run completes. Any drift means stop.

**D. Baseline, chosen by the actual grant (criteria 3, 4 and 5)**
- If the grant already exists, record "Pre-existing" and never revoke it. The baseline is candidate R (the prior inputs plus the same ARN and suppression, with the default model ID), even if the prior inputs lacked the ARN. Its service, migrate and policy plans must all be no-op.
- If the grant is absent, the baseline is the prior authoritative inputs. Targeted service and migrate plans with `-var="app_release=<release>"` must be no-op.
- If the grant state conflicts with the plans, for example a policy diff other than the expected one, stop.

**E. Narrow grant and ownership (criterion 3)**
- This step runs only when the grant is absent. Run a targeted `aws_iam_role_policy.app_exec` plan with `model_secret_arn` added. It may only add that ARN.
- Apply it after owner approval. Then reread state and IAM, and record "Added by #281" only after both show the grant.
- If the apply was uncertain, reconcile without retrying. If the two sources disagree, stop.
- Ownership is recorded once and kept permanently.

**F. Both directions against the actual state (criteria 4 and 5)**
- Classify the actual state from the B queries.
  - **Not active.** `app` has neither the key nor the model ID. This covers both before activation and with R active.
  - **E active.** `app` has both.
  - **Mixed or unknown.** Anything else, or state differing from ECS. Stop.
- **Not active.**
  - R must be no-op for the service, migrate and policy plans.
  - The E plan for `aws_ecs_task_definition.app[0]` may only add `OPENROUTER_API_KEY` and `EB_MODEL_ID` to `app`, plus ordinary revision mechanics, and `aws_ecs_service.app[0]` may only update.
  - The migrate and policy plans must be no-op, and the pins unchanged.
- **E active.**
  - E must be no-op.
  - R may only remove the two `app` settings, with a new task definition revision and an update of the service pointer.
  - The migrate and policy plans must be no-op, and the pins unchanged.
- Make canonical files with `jq -cS . <candidate> > <canonical>`, stored privately, and record the digests of E and R.

**G. Protected release (criteria 4 and 5)**
- Pass the C write gate, write canonical E, then dispatch **Deploy production** from `main` with the full release SHA as `ref` and E's digest as `tf_vars_sha256`. The digest is required for #281.
- Before approval, the separate human reviewer confirms these points.
  - The run commit equals the infrastructure SHA.
  - `ref` matches the A checks.
  - The digest equals E.
  - The scope state equals the reconciled state.
  - `main` has not moved.
  - The ECR tags still resolve to the pinned digests.
- Never retry uncertain writes.

**H. Verification after release (criteria 7 and 8)**
- Repeat the B queries. `app` shows the key by name only and the exact model ID. The pins, worker and migration are unchanged, `--fit-check` is absent, and `app_service_task_arn` equals the active definition.
- Make one live attempt with a test account on a public website at step 1 of onboarding. Never save it, and make no second attempt.
- Recheck the scopes, then close the window.

**Drift path**
- Drift means any of these.
  - `main` moved.
  - A pin, scope state, digest or tag changed.
  - The guard rejected the run, or the run failed.
  - The automatic rollback ran.
- Respond as follows.
  - Stop or reject the run and wait until no run is in progress.
  - Reconcile the workflow run outcome, the actual ECS service and task definitions, and Terraform state before anything else. Never retry uncertain writes.
  - After the grant, keep ownership and never rerun D or E blindly.
  - Redo A, B and C, then branch F on the actual state. An automatic rollback that reused E counts as E active.
  - If the state is mixed, unknown or still drifting, stop.

**Recovery and cleanup**
- R requires a separate human approval and the F "E active" result. Pass the C write gate, write canonical R, and run the protected same-image deploy with R's digest and the G checks.
- Then verify a stable service, matching state, no key or model ID in `app`, unchanged pins and passing smoke checks.
- Never remove IAM first, never bypass the guard, and never apply a rejected plan as administrator.
- Grant removal is a separate, owner-approved cleanup. It runs only after verified stability and only for "Added by #281", never for "Pre-existing".

## Verification phases

- **Before merge** (independent reviewer and QA, local and offline).
  - Review the diff and the ADR.
  - Run `terraform fmt -check`, `validate` and `terraform test` in `infra/pilot`.
  - Run both `node --test` files.
  - Run the backend onboarding tests, `npm --prefix app run build` and `app/test_onboarding.py` (criterion 6).
  - CI must pass. No cloud access.
- **After merge** (operator and human reviewer only). Steps A–H, without values, private context or raw logs. Live QA is the single unsaved attempt. Recovery runs only with a separate approval.

## Criteria mapping

| # | Evidence |
|---|---|
| 1 | A strict pins and B scoped queries, including `AWSCURRENT` and the grant state |
| 2 | B stop rule with no write |
| 3 | B grant check, D choice, E verified apply or "Pre-existing", permanent ownership |
| 4 | C write gate, D baseline, F state-branched plans, the digest bound in the job, G checks, the drift path |
| 5 | Mocked transition plus F and H show no fit check, an unchanged worker and migration, the default model and limits |
| 6 | Pre-merge QA runs of the backend tests and `app/test_onboarding.py` |
| 7 | H repeated queries |
| 8 | H single unsaved attempt |
| 9 | The orchestrator marks prepared after F, released after G and verified only after H |

## Risks

- **The digest is public in run metadata.** It covers only ARNs and switches.
- **The digest is optional for other deploys.** The docs require it for #281.
- **A revoked key passes the metadata check.** The single live attempt catches it. Report it, and recover with R after approval.
- **The reply-draft spend is shared.** The existing limits stay unchanged.

No ADR needed beyond the proposed ADR 0005 already issued.
