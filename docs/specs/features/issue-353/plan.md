UI: none

# Plan for #353: make the retired outage probe setup the only configuration

## Approach

Replace every stage conditional with its `retire` value and delete whatever existed only for the other stages. Retire is applied in production, so the retained resources keep the same planned values. The removed resources are already absent from state, so no `moved`, `removed` or import blocks are needed.

## Files to change

| File | Change | Why |
| --- | --- | --- |
| `infra/pilot/probe.tf` | Delete the `outage_probe_stage` variable and output, `local.probe_stage` and `aws_cloudwatch_metric_alarm.unreachable_shadow`. Drop "staged replacement" from the header comment. | Removes the stage switch. |
| `infra/pilot/observability.tf` | Delete `aws_route53_health_check.app` and update its section comment. Give the `unreachable` alarm and the dashboard widget their retire values (below). | One configuration. |
| `infra/pilot/tests/outage_probe.tftest.hcl` | Rewrite to one run (below). | Criterion 3. |
| `infra/chaos/test_fast_probe_tf.py` | Delete only the `("aws_cloudwatch_metric_alarm", "unreachable_shadow"),` line. | Criterion 10. |
| `infra/chaos/probe_ready.py`, `infra/chaos/test_probe_ready.py` | Delete. | Criterion 11. |
| `.github/workflows/agent-checks.yml` | Delete the `infra/chaos/test_probe_ready.py` line. | Criterion 11. |
| `docs/infra/RUNBOOKS.md` | Rewrite the rollout section. | Criteria 4 and 8. |
| `docs/infra/chaos-drills.md`, `docs/infra/finops.md` | Edit only the stage statements and links. | Criterion 9. |
| `docs/HANDOFF.md` | Rewrite only the "Outage alert and drills" row. | Criteria 4 and 7. |
| `docs/adr/0019-ten-second-lambda-outage-probe.md` | Turn the stage text into history. | Criterion 4. |

## Shared interfaces

### `infra/pilot/observability.tf`

`aws_cloudwatch_metric_alarm.unreachable` keeps `provider`, `count = local.alarm_count`, name, threshold, comparison, missing-data handling, actions, tags and `depends_on`. These attributes become plain values:

| Attribute | Value |
| --- | --- |
| `alarm_description` | `local.probe_description` |
| `namespace` | `local.probe_namespace` |
| `metric_name` | `local.probe_metric_name` |
| `dimensions` | `{ Host = local.hosts.app }` |
| `statistic` | `"Maximum"` |
| `period` | `10` |
| `evaluation_periods`, `datapoints_to_alarm` | `3` |

In the dashboard widget at `x = 12, y = 21`:

- `title = "External probe (Lambda, us-east-1)"`
- `metrics = [[local.probe_namespace, local.probe_metric_name, "Host", local.hosts.app]]`
- Region, statistic, period and view stay as they are.

"Always configured" means independent of any stage. The probe and alarm keep the existing `local.alarm_count` gate, so they exist only when `app_release` is set.

### Removed interfaces

- **Variable and output `outage_probe_stage`:** nothing in the workflows or scripts reads the output.
- **Leftover value in a `-var-file`:** Terraform warns "Value for undeclared variable" and continues. The production deploy passes the inputs this way.
- **Leftover `-var=outage_probe_stage=...`:** Terraform fails. No repository workflow passes it.
- **Leftover `TF_VAR_outage_probe_stage`:** Terraform ignores it.
- **Gate script:** `probe_ready.py` has no replacement.
- **Runbook anchor:** `#external-outage-probe-rollout` becomes `#external-outage-probe`.

### `outage_probe.tftest.hcl`

- Keep both `mock_provider "aws"` lines adjacent and unchanged. `test_fast_probe_tf.py` checks them.
- Remove the `override_resource` for `aws_route53_health_check.app`.
- Replace the four runs with one plan run, targeting `aws_cloudwatch_metric_alarm.unreachable` and `aws_cloudwatch_dashboard.prod`, with no stage variable.
- Assert the full live alarm, including actions and tags `Issue = "195"`, `Stage = "production"`.
- Keep the existing assertions for the probe role policy, Lambda, log group, schedule, permission and retry limits.
- Assert the widget title and metric.
- A test cannot reference deleted resources. Their absence is proved by search and by the production plan.

## Documentation content

**Runbook.** Rename the heading to `### External outage probe`.

- Keep the first paragraph (ALARM, OK, operator checks, relay), without "Once switched,".
- Add one sentence: the #310 rollout finished on 21 Dec 2026 and this is the only configuration.
- Delete the stage instructions, the stage table, the gate and rollback paragraphs, and the rollout release-evidence paragraph with its command.

**Chaos drills.**

- Detector section: start with "`earsburning-prod-unreachable` evaluates …" and link to `RUNBOOKS.md#external-outage-probe`.
- Drill 3: remove "after completing stage `switch`".
- Checklist: "For full-outage, confirm the live alarm uses the probe metric and is OK before starting."

**FinOps.**

- Delete the "Temporary shadow alarm" row.
- Replace the `retire` sentence with "The #310 rollout removed the old Route 53 health check and its charge."
- Point the link to `#external-outage-probe`, labelled "probe runbook".

**Handoff row.**

- State: #310 replaced the Route 53 signal. The rollout finished on 21 Dec 2026, with `retire` applied and the health check removed. Two full-outage drills reached Telegram within 66–108 s and recovered. The rolling release raised no ALARM.
- Next: #353 removes the stage variable. After merge, remove the value from the production deploy inputs with owner approval. #354 covers the 5xx rate fix. Keep "consider an Issue to bound relay wait".

**ADR 0019.**

- Replace the "Staged rollout" bullet with a past-tense "Staged rollout (completed)" account of the three stages and their gates. Say that #353 removed the variable and gate script.
- Put the shadow alarm wording in Alternatives and the cost line in the past tense.
- Change the consequence to "Operators carried `outage_probe_stage` … until #353 removed it."
- Leave the decision and status line unchanged.

## Risks and edge cases

- **A plan without `app_release` would propose destroying the app, probe and alarms.** The deploy inputs do not contain it, so every production plan must pass the running release explicitly. Nothing is applied.
- **Package hashes.** A local Windows build may show a probe Lambda `source_code_hash` change. Only the exception in the spec covers it.
- **Drift.** Any other difference in a covered resource fails criterion 2, even if the baseline shows it too. Report it to the owner and do not widen this change.
- **Moving `main`.** Bring the branch up to date with `main` first, so both plans differ only by this Issue.
- **Parallel Issues.** `HANDOFF.md`, `RUNBOOKS.md`, `finops.md` and `agent-checks.yml` may conflict. Resolve by keeping the other Issue's lines.
- **Old links.** Historical specifications may still use the old runbook anchor. They stay unchanged.
- **Drill results table.** Its pending rows in `chaos-drills.md` are not stage statements, so they stay even though the handoff row reports the results.
- **PR plan inputs.** If the CI plan's separate inputs still hold the value, it only warns.

## Verification

### Local checks

Run from the worktree root:

```sh
python -B pilot/bundle.py
terraform -chdir=infra/pilot fmt -check -recursive
terraform -chdir=infra/pilot init -backend=false -input=false
terraform -chdir=infra/pilot validate
terraform -chdir=infra/pilot test
python -B -m unittest infra/pilot/test_alert_lambda.py infra/pilot/test_oncall_lambda.py infra/pilot/test_probe_lambda.py
python -B -m unittest infra/chaos/test_drill.py infra/chaos/test_fast_probe_tf.py infra/chaos/test_drill_full_outage.py
node --test .github/scripts/issue-workflow.test.mjs .github/scripts/deploy-tf-vars.test.mjs
```

Do not commit lock file changes made by `init`.

### Production plan (orchestrator, criteria 2 and 6)

1. Check the inputs digest the way the deploy workflow does (`jq -bcS . <file> | sha256sum`) against #310.
2. Make working copies outside the repository and delete `db_password_version`, as the deploy does. Do not supply `db_password`.
3. Read the running release with `terraform output -raw app_release`.
4. From a clean checkout of current `main` and from the Issue worktree, build the bundle and initialize the real backend.
5. Run three full plans with `-var-file`, `-var="app_release=<running>"` and `-out` outside the repository, with no `-target`:
   - **A, baseline:** `main` with the current inputs.
   - **B:** Issue branch with the current inputs. It must succeed with the undeclared-variable warning.
   - **C:** Issue branch with `outage_probe_stage` deleted from the copy.
6. Compare `resource_changes` and `output_changes` from `terraform show -json`. B and C must match. Neither may create the health check or shadow alarm.
7. Apply the spec's rule to C against A. Covered resources are:
   - every resource named `app_probe`
   - the `us_east_1` alert topic, its subscription and permission
   - every `aws_cloudwatch_metric_alarm`
   - `aws_cloudwatch_dashboard.prod`
   - any `aws_route53_*`
8. Only if the probe package hash differs, download the deployed package into a new empty directory. Compare its `handler.py` with the repository copy, ignoring line endings, without running it.
9. Record addresses, actions and the verdict only. Delete the input copies, plan files and downloaded package.

### Criteria

| Criterion | Proof |
| --- | --- |
| 1 | No match in `infra/pilot` for `outage_probe_stage`, `probe_stage`, `unreachable_shadow` or `aws_route53_health_check`, and `terraform validate` passes. |
| 2 | Plans A and C. |
| 3 | `terraform test`. |
| 4 | Read the three documents for current-tense stage instructions. |
| 5 | Pending until after merge. With owner approval, remove the value from the deploy inputs and record the new digest on #353. |
| 6 | Plan B. |
| 7 | Compare the handoff row with each fact in the criterion. |
| 8 | Read the new runbook section. |
| 9 | Search both documents for stage wording and check that each runbook link matches a heading. |
| 10 | The diff is one deleted line and the test passes. |
| 11 | Both files and the CI line are gone, `probe_ready` appears only in historical records, and CI is green. |

No ADR needed: the detection decision in ADR 0019 is unchanged, and this completes the follow-up it already names.
