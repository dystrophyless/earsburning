### infra-switch
- **Goal:** Add the Discover fit check switch to `infra/pilot`, with no application code changes.
  - **Variable.** In `infra/pilot/app.tf`, add `variable "fit_check"`: `type = bool`, `default = false`, description "Run the Discover fit check (#224) in the web app and the queue worker with the drafts OpenRouter key (#226). Needs model_secret_arn and model_id." Give it a validation with `condition = !var.fit_check || (var.model_secret_arn != "" && var.model_id != "")` and `error_message = "fit_check needs model_secret_arn and model_id: the fit check uses the drafts OpenRouter key."`
  - **Local.** Add `fit = var.fit_check && local.model` to the `locals` block in `app.tf`.
  - **Web container.** Its command becomes `concat(["--sources", local.collection_sources], local.verify ? ["--verify-email"] : [], local.fit ? ["--fit-check"] : [])`. Its `environment` and `secrets` stay unchanged.
  - **Worker container.** In `infra/pilot/app_data.tf`, inside `app_worker_container`:
    - `command = concat(["-m", "discover.worker"], local.fit ? ["--fit-check"] : [])`
    - `secrets = concat([local.app_db_secret], local.fit ? [{ name = "OPENROUTER_API_KEY", valueFrom = var.model_secret_arn }] : [])`
  - **Do not change:**
    - `local.app_secret`, the `app_exec` policy and outputs.
    - The worker `environment`, which gets no `EB_SCORER`.
    - The `pgbouncer`, `proxy`, `proxy-init` and `adot` containers, the migrate task, and egress rules.
  - With the switch off, every added term must be an empty list, so the rendered JSON stays identical to today's.
  - Run `terraform fmt -check -recursive`, `terraform init -backend=false` and `terraform validate` in `infra/pilot`.
- **Files:** `infra/pilot/app.tf`, `infra/pilot/app_data.tf`
- **Depends:** none
- **Criteria:** 1, 2, 3, 4, 5, 6, 7, 8, 10, 15
- **Tests:** None in this task. The `infra-tests` task covers them. Run `terraform validate` plus a local `terraform plan` with `fit_check=true` and `model_secret_arn=""` to show the validation error.

### infra-tests
- **Goal:** Prove the switch offline with `terraform test`.
  - **Test file.** Create `infra/pilot/tests/fit_check.tftest.hcl` with `mock_provider "aws" {}` and `mock_provider "archive" {}`. Set `app_release` to a fixed 12-character lowercase hex value and `model_secret_arn` to a fixed fake Secrets Manager ARN in eu-central-1. Decode `aws_ecs_task_definition.app[0].container_definitions` and `aws_iam_role_policy.app_exec.policy` with `jsondecode`, and the migrate task's container definitions too.
  - **Run blocks.** Each uses `command = apply`, except for the expected-failure runs.
    1. `off_is_unchanged`, with the switch at its default:
       - The web command is exactly `["--sources", "hn,stackexchange,lemmy"]`, and the worker command is exactly `["-m", "discover.worker"]`.
       - The worker secrets are exactly the `PGPASSWORD` reference.
       - No container's command contains `--fit-check`.
       - The `secretsmanager:GetSecretValue` resources are exactly the database secret ARN plus the drafts ARN.
    2. `on_with_drafts_key`, with `fit_check = true`:
       - The web and worker commands end with `--fit-check`.
       - The worker has exactly one `OPENROUTER_API_KEY` secret, with `valueFrom` equal to the drafts ARN.
       - The web `environment` and `secrets` equal the values asserted for the off case.
       - `pgbouncer`, `proxy`, `proxy-init`, `adot` and the migrate container have no `OPENROUTER_API_KEY` secret and no `--fit-check`.
       - No container has a plain `environment` entry named `OPENROUTER_API_KEY` or `EB_SCORER`.
       - The `GetSecretValue` resources equal those in the off case.
    3. `on_without_drafts_key`: `fit_check = true`, `model_secret_arn = ""`, `command = plan`, `expect_failures = [var.fit_check]`.
    4. `on_without_model_id`: the same, with `model_id = ""`.
  - **Mocked values.** If the mocked apply rejects synthetic data (subnets, archive, caller identity), add `override_data` or `override_resource` blocks in this test file only. If `terraform test` can't work at all, stop and report. Don't drop it silently.
  - Run `terraform test -no-color` in `infra/pilot` after `terraform init -backend=false`. The pilot bundle comes from `python3.12 -B pilot/bundle.py` at the repository root.
- **Files:** `infra/pilot/tests/fit_check.tftest.hcl`
- **Depends:** infra-switch
- **Criteria:** 1, 2, 3, 5, 6, 7, 8, 15
- **Tests:**
  - Off: the task definition and policy are unchanged.
  - On: the web and worker get the flag, and the worker gets the drafts key reference. Other containers are clean, and drafts and the policy are unchanged.
  - On without the drafts ARN fails validation.
  - On without `model_id` fails validation.

### ci-checks
- **Goal:** Make CI run the Terraform tests and show exactly which resources a PR plan changes. Edit only `.github/workflows/security.yml`.
  1. **Terraform validate job.** In the step "Check formatting and validate without the backend", add `if [[ -d tests ]]; then terraform test -no-color; fi` after `terraform validate -no-color`. It's a no-op for roots without a `tests` directory.
  2. **Terraform plan job, `status == 2` branch.** Keep the existing count line. Then run a second jq over the same `terraform show -json "$plan"` output. Write a sorted Markdown list with one line per entry in `.resource_changes[]` where `.mode == "managed"` and `.change.actions != ["no-op"]`, formatted as `` - `<address>`: <actions joined with "+"> ``.
     - Append ` (moved from <previous_address>)` when `.previous_address` is set, and ` (import)` when `.change.importing` is set.
     - Read only `.address`, `.mode`, `.change.actions`, `.previous_address` and `.change.importing`. Never print `before`, `after`, `after_unknown`, variables, outputs or any attribute value.
     - If the list is empty while `status == 2` (output-only changes), print `No resource changes.`.
     - The plan file and inputs stay temporary and are removed by the existing trap.
  - **Unchanged:** job triggers, permissions, inputs and other steps, and `.github/workflows/deploy-production.yml`.
  - Check the YAML with `actionlint` if it's available, or else `python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" .github/workflows/security.yml`.
  - Prove the jq filter locally: run it against a small hand-written `show -json`-shaped fixture with an update, a replacement, a moved resource and a no-op, and attach the output to the Dev report. Don't commit the fixture.
- **Files:** `.github/workflows/security.yml`
- **Depends:** none
- **Criteria:** 4, 11
- **Tests:** No repository test files. A local jq run on a fixture shows the update, replace, moved and no-op cases, with no attribute values in the output.

### infra-docs
- **Goal:** Document the production fit check switch, including rollback, and update the handoff. Use role names only, and never include secret values.
  - **Optional keys bullet.** In `docs/infra/pilot.md`, add one sentence pointing to the new subsection.
  - **New subsection "Discover fit check (#226)"** in `docs/infra/pilot.md`, covering:
    - **The switch.** `fit_check` (bool, default false) adds `--fit-check` to the web app and the queue worker, and gives the worker `OPENROUTER_API_KEY` from the drafts secret `earsburning/prod/openrouter-key` (`model_secret_arn`). It needs `model_secret_arn` and `model_id`, or the plan fails.
    - **The shared key.** Drafts and the fit check share one key, so spend and revocation are shared.
    - **Creating and rotating the secret.** Use `aws secretsmanager put-secret-value` with the value from a file or a prompt, never echoed. Running tasks pick up a new value only when they start, so run a normal deploy afterwards.
    - **Switch-on order.**
      1. A normal "Deploy production" run, with the switch off, of a main revision that includes #225. It applies migration `0003_fit_matches.sql` through the migrate task, and a failed migration stops the release.
      2. Only if `model_secret_arn` isn't in `PROD_TF_VARS` yet: an owner-approved administrator plan and apply targeted at `aws_iam_role_policy.app_exec`, with the drafts ARN. This never changes the app service. Otherwise the release stops with "Administrator apply required".
      3. Add `"fit_check": true`, plus the ARN if it's missing, to `PROD_TF_VARS`.
      4. A normal deploy.
    - **Switching off.** Set `"fit_check": false` in `PROD_TF_VARS` and run a normal deploy. Cards return to "Not checked yet" with the "fit check is off" tooltip. Drafts keep working, and the permission stays.
    - **Rollback and the switch.** The automatic rollback in the deploy workflow, and any manual recovery plan, use the current `PROD_TF_VARS` with the previous image release. So they keep `--fit-check` while `fit_check` is true. A rollback reverts the image, not the switch. To revert the switch, explicitly set `"fit_check": false` in `PROD_TF_VARS` (or in the administrator's variables file for a manual recovery) and run a new deploy. While `fit_check` is true, never deploy or roll back to a release older than #225: its processes reject `--fit-check` and would fail to start. If the step 4 deploy fails and rolls back, the service runs the step 1 release with the fit check on. Then either fix forward, or set the switch off and redeploy.
    - **Cost.** About $0.00014 per post on the #225 sample. At most 100 posts per refresh, and the cache checks each post and facts version once.
    - **Outbound access.** Outbound HTTPS is already open on 443, so no change is needed.
    - **Verification after the switch-on.** Use an existing owner or team account with confirmed product facts. Create no new account or data. Trigger a refresh, check `GET /api/discover` for a checked percentage, and check the `/earsburning/app` logs for per-attempt provider, tokens and cost with no key, post text or facts.
  - **Settings table.** Extend the `PROD_TF_VARS` and `TF_PLAN_PILOT_VARS` rows with `fit_check` and `model_secret_arn`. A PR plan shows the switch-on changes only after the owner adds them to `TF_PLAN_PILOT_VARS`. The plan summary lists each changed resource address and its actions.
  - **Handoff.** In `docs/HANDOFF.md`, update the "V1 app" row's next step. The production fit check is behind `fit_check` (#226). The switch-on waits for the owner and follows the order in `docs/infra/pilot.md`. Reverting it means setting `fit_check` to false and redeploying; a rollback is not enough.
- **Files:** `docs/infra/pilot.md`, `docs/HANDOFF.md`
- **Depends:** none
- **Criteria:** 9, 10, 12, 13, 16, 17, 18, 19, 20, 21
- **Tests:** None; documentation only. QA reviews it against criteria 16 to 20, including the rollback paragraph.

### Coverage outside the task cards
These go to the orchestrator and QA.
- **Criterion 4.** QA confirms there's no diff to Terraform outputs, that Gitleaks passes in CI, and that this PR's plan summary prints addresses and actions only.
- **Criteria 9, 12 and 13.** QA confirms `.github/workflows/deploy-production.yml` has no diff. It cites the migrate-before-service steps and the guard's jq filter (lines 140-156), which rejects an `aws_iam_role_policy.app_exec` change.
- **Criterion 11.** The PR's "Terraform validate (pilot)" check must pass, including the new `terraform test` step. After the owner adds `fit_check: true` and `model_secret_arn` to `TF_PLAN_PILOT_VARS`, the PR's "Terraform plan (pilot)" summary must list exactly:
  - `aws_ecs_task_definition.app[0]`, replaced (`delete+create` or `create+delete`)
  - `aws_ecs_service.app[0]`, `update`
  - `aws_iam_role_policy.app_exec`, `update`, only if the drafts ARN is new to those variables

  It must list nothing else.
- **Criteria 14 and 21.** After merge, the owner approves and runs the switch-on in the documented order, then verifies on an existing account. The evidence is recorded on #226.
- **Criterion 22.** The PR body uses `Refs #226`. The Issue closes only after the recorded production verification.

`infra-switch`, `ci-checks` and `infra-docs` can run in parallel. `infra-tests` starts after `infra-switch`.
