UI: none

## Approach
Add one boolean Terraform switch, `fit_check`, to `infra/pilot` and change no application code. With the switch on, two containers in the existing app task definition change:
- The web container gets `--fit-check` added to its command. It already receives `OPENROUTER_API_KEY` from `var.model_secret_arn` for drafts (#218).
- The worker container gets `--fit-check` and a new `OPENROUTER_API_KEY` secret reference to the same `var.model_secret_arn`.

The execution role permission already lists that ARN whenever drafts are configured (`local.app_secret`, `infra/pilot/app.tf:53`), so the switch adds no IAM change. With the switch off, every new term is an empty list, so the rendered task definitions are byte-identical to today's. A variable validation makes turning the switch on without drafts configured a plan error.

A new `terraform test` file with mocked providers proves the on, off and misconfigured cases offline, and the existing Terraform validate job in CI runs it. The CI pilot plan job currently publishes only total create, update and delete counts. It will now also publish each changed resource address with its actions, so reviewers and QA can check exactly which resources a plan touches.

The rest is documentation:
- the switch-on and switch-off order
- rollback guidance
- rotating the shared secret
- shared spend and the cost per post
- the CI plan variables

The production switch-on and its verification happen after merge, with the owner's approval.

## Files
1. **`infra/pilot/app.tf`**
   - New variable:
     ```hcl
     variable "fit_check" {
       type        = bool
       default     = false
       description = "Run the Discover fit check (#224) in the web app and the queue worker with the drafts OpenRouter key (#226). Needs model_secret_arn and model_id."
       validation {
         condition     = !var.fit_check || (var.model_secret_arn != "" && var.model_id != "")
         error_message = "fit_check needs model_secret_arn and model_id: the fit check uses the drafts OpenRouter key."
       }
     }
     ```
     A validation that refers to other variables needs Terraform 1.9 or later. The pinned range is `>= 1.11`, and CI uses 1.13.5.
   - New local in the `locals` block: `fit = var.fit_check && local.model`.
   - Web container command: `concat(["--sources", local.collection_sources], local.verify ? ["--verify-email"] : [], local.fit ? ["--fit-check"] : [])`. Its `environment` and `secrets` don't change.
   - `local.app_secret` and the `app_exec` policy don't change.
2. **`infra/pilot/app_data.tf`**, in `app_worker_container`:
   - `command = concat(["-m", "discover.worker"], local.fit ? ["--fit-check"] : [])`
   - `secrets = concat([local.app_db_secret], local.fit ? [{ name = "OPENROUTER_API_KEY", valueFrom = var.model_secret_arn }] : [])`
   - The worker's `environment`, the pool container, the migrate task, the proxy, `proxy-init` and `adot` don't change.
3. **`infra/pilot/tests/fit_check.tftest.hcl`** (new). It uses `mock_provider "aws" {}` and `mock_provider "archive" {}`, with `app_release` set to a fixed 12-character hex value so `aws_ecr_image` data and the app task definition exist. Each `run` block uses `command = apply`, so the mocked computed values are known and the tests can `jsondecode` `aws_ecs_task_definition.app[0].container_definitions` and `aws_iam_role_policy.app_exec.policy`.
   - **`off_is_unchanged`**: drafts ARN set, switch at its default.
     - The web command equals exactly `["--sources", "hn,stackexchange,lemmy"]`.
     - The worker command equals `["-m", "discover.worker"]`.
     - The worker secrets are exactly `[PGPASSWORD]`.
     - No container's command contains `--fit-check`.
     - The `secretsmanager:GetSecretValue` resources are exactly the database secret plus the drafts ARN.
   - **`on_with_drafts_key`**: drafts ARN set, `fit_check = true`.
     - The web and worker commands end with `--fit-check`.
     - The worker has exactly one `OPENROUTER_API_KEY` secret, whose `valueFrom` is the drafts ARN.
     - The web secrets and environment equal those from the off run, so drafts are unchanged.
     - `pgbouncer`, `proxy`, `proxy-init` and `adot` have no `OPENROUTER_API_KEY` secret and no `--fit-check`, and neither does the migrate task's container.
     - No container has `OPENROUTER_API_KEY` or `EB_SCORER` as a plain `environment` entry.
     - The execution role's secret resources equal those from the off run.
   - **`on_without_drafts_key`**: `fit_check = true`, `model_secret_arn = ""`, `command = plan`, `expect_failures = [var.fit_check]`.
   - **`on_without_model_id`**: the same, with `model_id = ""`.
4. **`.github/workflows/security.yml`**
   - **Terraform validate job.** In the step "Check formatting and validate without the backend", add `if [[ -d tests ]]; then terraform test -no-color; fi` after `terraform validate -no-color`. This runs only for roots that have a `tests` directory, today only `pilot`. Mocked providers need no credentials, and the job already builds the pilot bundle and runs `init -backend=false`.
   - **Terraform plan job, when the plan has changes (`status == 2`).** Keep the existing count line. Below it, write a sorted Markdown list with one line per managed resource whose actions aren't `["no-op"]`. Use the address, its actions joined with `+` (so a replacement shows `delete+create` or `create+delete`), and `(moved from <previous_address>)` or `(import)` where those apply. The jq input is `terraform show -json "$plan"`, and the fields are `.resource_changes[] | select(.change.actions != ["no-op"]) | .address, .change.actions, .previous_address, .change.importing`.
   - **Sanitizing.** Print only addresses and actions: never `before`, `after`, `after_unknown` or any attribute value. Pilot and standing addresses use static names and numeric indexes, so they carry no secret or user data. Drop `.resource_changes[].change` attribute content entirely, and don't print variables or outputs.
   - **Example summary line:** `` - `aws_ecs_task_definition.app[0]`: delete+create `` and `` - `aws_ecs_service.app[0]`: update ``.
   - **Unchanged:** the plan job's trigger conditions, permissions and inputs, and `deploy-production.yml`.
5. **`docs/infra/pilot.md`**
   - Extend the "Optional keys" bullet with a one-line pointer.
   - Add a subsection, "Discover fit check (#226)", covering:
     - **The switch.** The web and worker share the drafts secret `earsburning/prod/openrouter-key`, so spend and revocation are shared with drafts.
     - **Creating and rotating the secret value.** Use `aws secretsmanager put-secret-value` with input from a file or prompt, never echoed. ECS picks up the new value only when tasks start, so run a normal deploy afterwards.
     - **Switching on, in order:**
       1. A normal deploy of a main revision that includes #225, with the switch off. It applies migration 0003 through the migrate task, and a failed migration stops the release.
       2. Only if `model_secret_arn` isn't in `PROD_TF_VARS` yet: an administrator plan and apply targeted at `aws_iam_role_policy.app_exec` with the drafts ARN. This never changes the service. Without it, the deploy guard stops with "Administrator apply required".
       3. Add `"fit_check": true`, plus the ARN if needed, to `PROD_TF_VARS`.
       4. A normal deploy.
     - **Switching off.** Set `"fit_check": false` in `PROD_TF_VARS` and run a normal deploy. Cards return to "Not checked yet" with the "fit check is off" tooltip, and drafts keep working. The permission stays, because drafts use it.
     - **Rollback and the switch.** The workflow's automatic rollback, and any manual recovery plan, use the current `PROD_TF_VARS` with the previous image release. So they keep `--fit-check` whenever `fit_check` is true. A rollback reverts the image, not the switch. To revert the switch, explicitly set `"fit_check": false` in `PROD_TF_VARS` (or in the administrator's variables file for a manual recovery) and run a new deploy. While `fit_check` is true, never deploy or roll back to a release older than #225: its web and worker processes don't accept `--fit-check` and would fail to start. If the step 4 deploy fails and rolls back, the service runs the step 1 release with the fit check on. Then either fix forward, or set the switch off and redeploy.
     - **Cost:** about $0.00014 per post on the #225 sample. At most 100 posts per refresh, and the cache means each post and facts version is checked once (`discover/README.md`).
     - **Verification after the switch-on.** On an existing owner or team account with confirmed facts, trigger a refresh and check `GET /api/discover` for a checked percentage. In `/earsburning/app` logs, check the per-attempt provider, tokens and cost, and confirm there is no key, post text or facts. In the deploy run summary, check that the task definition has `--fit-check`, and in ECS check the worker's secret reference.
   - **Settings table.** Extend the `PROD_TF_VARS` and `TF_PLAN_PILOT_VARS` rows: add `fit_check` and `model_secret_arn` so a PR plan shows the switch-on changes. Mention that the plan summary now lists changed resource addresses.
6. **`docs/HANDOFF.md`**: update the "V1 app" row's next step. The production fit check is behind `fit_check` (#226). The switch-on waits for the owner, following the order in `docs/infra/pilot.md`. Reverting it means turning the switch off and redeploying; a rollback is not enough.

## Contracts
- **Terraform input:** `fit_check` (bool, default `false`). It's valid only with a non-empty `model_secret_arn` and `model_id`. Otherwise the plan fails on `var.fit_check` with the message above.
- **Container contract with the switch on:** the same contract that `discover/__main__.py` and `discover/worker.py` already define.
  - Web: `--fit-check` plus the existing `OPENROUTER_API_KEY`.
  - Worker: `--fit-check` plus `OPENROUTER_API_KEY`.
  - If the key is missing at runtime, `make_fit_check` logs `invalid_route_config` or shows "off" and keeps serving. No code changes.
- **CI plan summary:** the existing count line, then one line per changed managed resource: `` - `<address>`: <action>[+<action>] `` with optional ` (moved from <address>)` or ` (import)`. Addresses and actions only.
- **Expected PR plan with the switch on**, where `TF_PLAN_PILOT_VARS` holds the running `app_release`, `model_secret_arn` and `fit_check: true`:
  - `aws_ecs_task_definition.app[0]`: replaced.
  - `aws_ecs_service.app[0]`: update, for its `task_definition`.
  - `aws_iam_role_policy.app_exec`: update, only if the drafts ARN is new to those variables.
  - No other address.
- **Deploy workflow:** unchanged. A switch-on where drafts are already configured shows only `aws_ecs_task_definition.app[0]` replaced and `aws_ecs_service.app[0]` updated, which the guard allows. A switch-on that also adds the drafts ARN changes `aws_iam_role_policy.app_exec`, and the guard rejects that with "Administrator apply required".

## Risks and edge cases
- **Migration order.** Production has never deployed #225. The documented order deploys #225 with the switch off first, so migration 0003 is applied and a migration failure is separated from the switch-on. Rollback keeps 0003, and the cache table is harmless when the check is off.
- **A rollback keeps the switch.** The automatic rollback in `deploy-production.yml` (`release_apply "$PREVIOUS" aws_ecs_service.app`) reuses the current `PROD_TF_VARS`. Any manual recovery plan uses whatever variables the administrator supplies. Neither one turns `fit_check` off.
  - Guidance: to revert the switch, explicitly set `fit_check` to false and run a new deploy. Never treat a rollback as switching off.
  - With `fit_check` true, never target a release older than #225, because its processes would reject `--fit-check`. The documented order makes the step 1 release (#225 or newer) the rollback target of the switch-on deploy, so an automatic rollback right after the switch-on still starts.
  - The workflow isn't changed, per the spec. The guidance lives in `docs/infra/pilot.md` and `docs/HANDOFF.md`.
- **Mocked provider limits.** The mocked `aws_subnets`, `archive_file` and `aws_caller_identity` return synthetic values. If some resource rejects them during the mocked apply, Dev adds `override_data` or `override_resource` blocks in the test file only. If `terraform test` turns out to be impossible, Dev reports it and doesn't drop it silently. The fallback is local test output attached to the PR, with the `terraform test` line removed from `security.yml`.
- **Plan summary disclosure.** Addresses are static resource names with `[0]` indexes. The jq filter must not read attribute values. QA checks the summary of this PR's own plan run.
- **Wider reach of the shared key.** The worker now holds the drafts key. The worker doesn't set `EB_SCORER`, so `discover/scoring.py:181` keeps rule-based scoring. The test asserts there is no plain `EB_SCORER` entry.
- **Secret rotation** needs a new task start. This is documented.
- **The worker container's CPU and memory don't change.** Fit calls are network-bound. Watch task memory after the switch-on, as the existing collection bullet already advises.

## Verification by criterion
| # | How |
| --- | --- |
| 1 | `off_is_unchanged` asserts today's exact commands, secrets and policy resources. A CI plan with the switch off lists no `aws_ecs_task_definition.app[0]`, `aws_ecs_task_definition.app_migrate[0]` or `aws_iam_role_policy.app_exec` change. |
| 2, 6, 8 | `on_with_drafts_key` checks: web and worker flag, a worker secret reference to the drafts ARN, other containers and migrate clean, no plain environment key. |
| 3 | The two runs give equal execution-role secret resources. The CI plan summary lists no `aws_iam_role_policy.app_exec` when the drafts ARN was already configured. |
| 4 | No output or variable carries the value. The ARN only references the secret. Review that `outputs` are unchanged, and that the new plan summary prints addresses and actions only. Gitleaks runs in CI. |
| 5 | `on_without_drafts_key` and `on_without_model_id` expect a failure on `var.fit_check`. |
| 7 | No `EB_SCORER` environment entry is added in the on run. Code reference `discover/scoring.py:181`. |
| 9, 12, 13 | `deploy-production.yml` has no diff. Its migrate-before-service steps and guard are cited in the PR. The guard's rejection of an `app_exec` change is shown by its jq filter (lines 140-156). |
| 10 | The existing `app_https` rule allows 0.0.0.0/0:443. No allowlist exists, so nothing changes. |
| 11 | The CI "Terraform validate (pilot)", with the new `terraform test` step, passes. After the owner updates `TF_PLAN_PILOT_VARS`, the PR "Terraform plan (pilot)" summary lists exactly `aws_ecs_task_definition.app[0]` (replaced) and `aws_ecs_service.app[0]` (update), plus `aws_iam_role_policy.app_exec` (update) only if the drafts ARN is new. QA compares that list with the contract above. |
| 14, 21, 22 | After merge: the owner-approved deploy and switch-on, a refresh on an existing account, `GET /api/discover` and log evidence recorded on #226. The PR body uses `Refs #226`. |
| 15 | The web `environment` and `secrets` in the on run equal those in the off run. The drafts code path is untouched (no diff under `discover/`). |
| 16–20 | Review of the `docs/infra/pilot.md` subsection, including the rollback paragraph, and the settings table rows. |

No ADR needed: this is an optional configuration switch in an existing stack that reuses an existing secret and follows the existing optional-feature pattern. The plan summary change only adds detail to an existing CI report. ADR 0003 doesn't cover key handling, and no architecture decision changes.
