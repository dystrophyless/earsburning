## Goal

The people who operate earsburning production, led by the Platform, SRE & Load Lead, can run Terraform against production without naming an outage probe rollout stage. The #310 rollout is finished, but the stage still defaults to `probe`, so a run without it would recreate the Route 53 health check and the shadow alarm and point the main alarm back at Route 53. After this change, the retired setup is the only configuration, the live production setup stays as it is, and the documents and tooling no longer present the rollout stages as current.

## Acceptance criteria

- [ ] `infra/pilot` has no `outage_probe_stage` variable. The probe Lambda, its schedule and the ten-second `earsburning-prod-unreachable` alarm are always configured, and the Route 53 health check and shadow alarm resources are removed from the configuration.
- [ ] A full read-only plan against production, with `outage_probe_stage` removed from the deploy inputs, shows no changes to the probe, the alarms, the dashboard or Route 53.
- [ ] `infra/pilot/tests/outage_probe.tftest.hcl` covers the single remaining configuration and passes.
- [ ] `docs/infra/RUNBOOKS.md`, `docs/HANDOFF.md` and ADR 0019 no longer describe stage switching, except as history.
- [ ] After merge, `outage_probe_stage` is removed from the production deploy inputs with owner approval.
- [ ] A plan run with the old `outage_probe_stage` value still in the deploy inputs succeeds and recreates neither the Route 53 health check nor the shadow alarm.
- [ ] The #310 row in `docs/HANDOFF.md` records that the rollout finished on 21 Dec 2026: `retire` stage applied, Route 53 health check removed, two full-outage drills reached Telegram within 66–108 s and recovered, and no ALARM during the rolling release. It points to #354 for the 5xx rate fix and no longer lists removing `outage_probe_stage` as an unstarted follow-up.
- [ ] `docs/infra/RUNBOOKS.md` still explains what ALARM and OK mean for `earsburning-prod-unreachable` and what the operator checks, and gives no instruction to set, gate or roll back a stage.
- [ ] `docs/infra/chaos-drills.md` and `docs/infra/finops.md` no longer describe rollout stages as current, and every link from them to the runbook resolves.
- [ ] `infra/chaos/test_fast_probe_tf.py` no longer requires or mentions the shadow alarm, has no other change, and passes.
- [ ] `infra/chaos/probe_ready.py`, `infra/chaos/test_probe_ready.py` and the CI entry that runs that test are removed, no current instruction refers to the script, and the remaining CI checks pass.

## Out of scope

- Changing the probe frequency, region or alarm thresholds.
- Changing the probe code, the alert relay, the on-call responder or the message format.
- Applying anything to production as part of this work.
- Fixing plan differences that exist without this change, such as locally built Lambda package hashes and the legacy pilot image digest.
- The 5xx rate fix (#354) and bounding the alert relay wait.
- Rewriting historical records, including the #310 specification documents and postmortems.
- Any replacement for the removed rollout gate script.

## Constraints

- **Parallel work.** #341 and #348–#354 are in progress. Change only what these criteria need. In shared documents, edit only the statements this Issue owns.
- **Production safety.** The orchestrator runs the production plan from the owner's laptop before merge. It is a full plan with no resource targeting. No apply, import or state change is allowed.
- **Secrets.** The production inputs used must match the digest recorded on #310. Do not put the inputs' location or contents, a plan file or raw plan output in the repository, the Issue or the PR. Record only resource addresses, planned actions and the verdict.
- **How the second criterion is judged.** On the same machine with the same tool versions, run a baseline plan from current `main` with the current inputs and a candidate plan from the Issue branch with `outage_probe_stage` removed from a copy of those inputs.
  - The criterion covers the probe and all its supporting resources, every CloudWatch alarm, the dashboard and any Route 53 resource. None of them may be created, updated, replaced or destroyed.
  - The only exception is a difference in the probe Lambda's package hash, which comes from the local package build and not from the deploy inputs. It is excluded only if both plans show the same difference and a read-only comparison shows that the deployed probe code matches the repository code, ignoring line endings. The verdict must list it.
  - Differences outside the covered resources do not fail the criterion if they appear identically in both plans. Any difference that appears only in the candidate plan fails it, except removal of the `outage_probe_stage` output.
- **Compatibility.** Resources that remain keep their Terraform addresses, names and settings.
- **Tests.** The only permitted changes to existing tests are the rewrite of `outage_probe.tftest.hcl`, the shadow alarm removal in `test_fast_probe_tf.py` and the deletion of `test_probe_ready.py`. Terraform tests keep the mock for the aliased `us_east_1` provider.
- **ADR 0019.** Present the staged rollout as completed history without changing the decision to detect outages with the probe.
- **After merge.** Removing the value from the production deploy inputs needs the owner's approval, and the new inputs digest is recorded on #353. Until then, the fifth criterion is pending and does not fail review before merge. The PR uses `Refs #353`, and the Issue closes after the removal is done.

Track: standard
UI class: none
