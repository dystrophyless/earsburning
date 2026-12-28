### terraform-single-config
- Goal: In `infra/pilot`, make the retired outage probe setup the only configuration. The #310 rollout is finished and `retire` is applied in production, so retained resources must keep their addresses, names, settings and planned values. No `moved`, `removed` or import blocks.
  - `probe.tf`: delete the `outage_probe_stage` variable and output, `local.probe_stage` and `aws_cloudwatch_metric_alarm.unreachable_shadow`. Drop "staged replacement" from the header comment.
  - `observability.tf`: delete `aws_route53_health_check.app` and update its section comment (the probe alarm is in `us-east-1`; no Route 53 health check).
  - In `aws_cloudwatch_metric_alarm.unreachable`, set `alarm_description = local.probe_description`, `namespace = local.probe_namespace`, `metric_name = local.probe_metric_name`, `dimensions = { Host = local.hosts.app }`, `statistic = "Maximum"`, `period = 10`, `evaluation_periods = 3` and `datapoints_to_alarm = 3`. Keep everything else, including `count = local.alarm_count`, actions, tags and `depends_on`.
  - In the dashboard widget at `x = 12, y = 21`, set `title = "External probe (Lambda, us-east-1)"` and `metrics = [[local.probe_namespace, local.probe_metric_name, "Host", local.hosts.app]]`. Leave the other properties unchanged.
  - `outage_probe.tftest.hcl` (the owner permits rewriting this existing test): keep both `mock_provider "aws"` lines adjacent and unchanged, and remove the `override_resource` for the health check. Replace the four runs with one plan run that sets no stage and targets `aws_cloudwatch_metric_alarm.unreachable` and `aws_cloudwatch_dashboard.prod`.
  - Verify from the worktree root: `python -B pilot/bundle.py`, then `terraform -chdir=infra/pilot fmt -check -recursive`, `init -backend=false -input=false -lockfile=readonly`, `validate` and `test`. Do not run a plan against production.
- Files: `infra/pilot/probe.tf`, `infra/pilot/observability.tf`, `infra/pilot/tests/outage_probe.tftest.hcl`
- Depends: none
- Criteria: 1, 2, 3, 6
- Tests: one `terraform test` run asserting the full live alarm (including both actions and tags `Issue = "195"`, `Stage = "production"`), the dashboard widget title and metric, and the existing probe role policy, Lambda, log group, schedule, permission and retry settings.

### rollout-gate-removal
- Goal: Remove the tooling that only served the finished #310 rollout stages. The owner permits exactly these changes to existing tests.
  - Delete `infra/chaos/probe_ready.py` and `infra/chaos/test_probe_ready.py`. The script gets no replacement.
  - In `.github/workflows/agent-checks.yml`, delete only the `infra/chaos/test_probe_ready.py` line and keep the command valid.
  - In `infra/chaos/test_fast_probe_tf.py`, delete only the line `("aws_cloudwatch_metric_alarm", "unreachable_shadow"),`. Make no other change.
  - Verify with `python -B -m unittest infra/chaos/test_drill.py infra/chaos/test_fast_probe_tf.py infra/chaos/test_drill_full_outage.py`.
- Files: `infra/chaos/probe_ready.py`, `infra/chaos/test_probe_ready.py`, `.github/workflows/agent-checks.yml`, `infra/chaos/test_fast_probe_tf.py`
- Depends: none
- Criteria: 10, 11
- Tests: no new tests. The remaining chaos tests pass.

### operator-docs
- Goal: Stop the operator documents from presenting the #310 rollout stages as current. The rollout finished on 21 Dec 2026, and the 10-second probe is the only configuration. `outage_probe_stage` and `probe_ready.py` are being removed. Edit only stage statements and links. Parallel Issues may edit these documents.
  - `RUNBOOKS.md`:
    - Rename `### External outage probe rollout` to `### External outage probe`.
    - Keep its first paragraph (ALARM and OK meaning, operator checks, relay) without "Once switched,".
    - Add one sentence saying that the #310 rollout finished on 21 Dec 2026 and this is the only configuration.
    - Delete the rest of the section: stage instructions, table, gate, rollback and rollout release-evidence paragraphs, and their command.
    - Give no instruction to set, gate or roll back a stage.
  - `chaos-drills.md`:
    - In the detector section, start the paragraph with "`earsburning-prod-unreachable` evaluates …" and keep a runbook link to `RUNBOOKS.md#external-outage-probe`.
    - In Drill 3, remove "after completing stage `switch`".
    - Make the checklist item read "For full-outage, confirm the live alarm uses the probe metric and is OK before starting."
    - Leave the results tables unchanged.
  - `finops.md`:
    - Delete the "Temporary shadow alarm" row.
    - Replace the sentence about stage `retire` with "The #310 rollout removed the old Route 53 health check and its charge."
    - Replace the "rollout stages" link with "probe runbook", pointing to `RUNBOOKS.md#external-outage-probe`.
- Files: `docs/infra/RUNBOOKS.md`, `docs/infra/chaos-drills.md`, `docs/infra/finops.md`
- Depends: none
- Criteria: 4, 8, 9
- Tests: no new tests. Search the three documents for leftover stage wording and check that every runbook link matches a heading.

### handoff-and-adr
- Goal: Record the finished #310 rollout and turn the stage description into history.
  - `HANDOFF.md`: rewrite only the "Outage alert and drills" row, keeping its three columns.
    - State: #310 replaced the slow Route 53 signal from #285 with a 10-second Lambda probe in `us-east-1` and added the full-outage drill. The rollout finished on 21 Dec 2026: the `retire` stage was applied and the Route 53 health check removed. Two full-outage drills reached Telegram within 66–108 s and recovered. There was no ALARM during the rolling release.
    - Next: [#353](https://github.com/dystrophyless/earsburning/issues/353) removes the stage variable. After merge, `outage_probe_stage` is removed from the production deploy inputs with owner approval. [#354](https://github.com/dystrophyless/earsburning/issues/354) covers the 5xx rate fix. Keep "consider an Issue to bound relay wait".
    - Remove the old stage instructions. Any runbook link must use `infra/RUNBOOKS.md#external-outage-probe`, a heading another task creates.
  - `0019-ten-second-lambda-outage-probe.md`:
    - Replace the "Staged rollout" bullet with a past-tense "Staged rollout (completed)" account of the `probe`, `switch` and `retire` steps and their gates. Say that the rollout finished on 21 Dec 2026 and that #353 removed the variable and gate script.
    - Put the shadow alarm statements under Alternatives and the cost consequence in the past tense.
    - Change the tfvars consequence to say that operators carried `outage_probe_stage` until #353 removed it.
    - Do not change the probe decision or the status line.
- Files: `docs/HANDOFF.md`, `docs/adr/0019-ten-second-lambda-outage-probe.md`
- Depends: none
- Criteria: 4, 5, 7
- Tests: no new tests. Compare the row with each fact in criterion 7 and check that neither file describes stage switching as current.
