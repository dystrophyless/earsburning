> **Historical plan for the first delivery (PR #370).** Its mailbox and team-access statements were superseded on 24 December 2026 by the revised [spec.md](spec.md) and [ADR 0023](../../../adr/0023-inbound-privacy-mail-through-improvmx.md).

### terraform-records
- Goal: Make `earsburning.app` receive mail through ImprovMX (#357) by adding two Route 53 records to `infra/pilot/hosts.tf`, after `aws_route53_record.mail_dmarc`. Both use `zone_id = aws_route53_zone.pilot.zone_id`, `name = local.domain` and `ttl = 300`.
  - `aws_route53_record.mail_inbound_mx`: type `MX`, records `10 mx1.improvmx.com` and `20 mx2.improvmx.com`.
  - `aws_route53_record.mail_inbound_spf`: type `TXT`, records `v=spf1 include:spf.improvmx.com ~all`.

  Add no variables or outputs, and leave `allow_overwrite` unset. Add a short comment: the `privacy` alias and its destination are configured by hand in the ImprovMX dashboard and must not be written into the repository, and every apex TXT value belongs in this one record set. Do not change the existing `send`, `rsend`, `resend._domainkey`, `_dmarc` or website records.

  Add a test in the style of the other files in `infra/pilot/tests/`, with mock providers, `command = plan` and `plan_options` targeting the records it reads, so it needs no AWS access. To run the checks, run `python -B pilot/bundle.py` from the repository root, then in `infra/pilot` run `terraform init -backend=false -input=false -lockfile=readonly`, `terraform fmt -check -recursive`, `terraform validate` and `terraform test`. Leave `.terraform.lock.hcl` unchanged and commit no `bundle.zip`. Never run `plan` or `apply` against real state.
- Files: `infra/pilot/hosts.tf`, `infra/pilot/tests/mail_inbound.tftest.hcl`
- Depends: none
- Criteria: 1, 2, 3
- Tests: one new test file with two runs or assert groups: the two apex records have the exact name, type, TTL and values; the `send` and `rsend` CNAMEs (`send.forge.rmta.net`, `rsend-euw1.forge.rmta.net`), the DKIM record name and the DMARC value `v=DMARC1; p=none; adkim=r; aspf=r` are unchanged.

### runbook
- Goal: Document inbound mail for `privacy@earsburning.app` (#357). Mail is forwarded through ImprovMX (free tier) to a new team mailbox used only for it. Never write the mailbox address, credentials or keys into any file.

  In `docs/infra/pilot.md`, add a section "Inbound mail for privacy@ (#357)" before "Remaining project requirements", covering these in order:
  1. **Setup by hand.** Create a new mailbox that is nobody's personal address and is not the #356 test mailbox. Create the ImprovMX account and add `earsburning.app`. Create the `privacy` alias to the mailbox. Delete the default `*` catch-all alias before the DNS records are published. Add a mailbox filter that keeps mail sent to `privacy@` out of spam. Keep credentials and the address outside the repository.
  2. **Records.** `aws_route53_record.mail_inbound_mx` (`10 mx1.improvmx.com`, `20 mx2.improvmx.com`) and `aws_route53_record.mail_inbound_spf` (`v=spf1 include:spf.improvmx.com ~all`) on the apex. If the dashboard asks for different values, stop and change the code first. Add no DKIM or DMARC record it suggests. Later apex TXT values join the same record set.
  3. **Before applying.** Record the public answers for the apex A, `www`, `app`, `api`, `obs`, `dev`, `send`, `rsend`, `resend._domainkey` and `_dmarc` records.
  4. **Targeted apply only**, with owner approval of the saved plan, from an administrator session, on the reviewed commit. `STATE_BUCKET` is the production state bucket (`PROD_STATE_BUCKET`):
     ```sh
     python -B pilot/bundle.py
     terraform -chdir=infra/pilot init -input=false -backend-config="bucket=$STATE_BUCKET"
     terraform -chdir=infra/pilot plan -target=aws_route53_record.mail_inbound_mx -target=aws_route53_record.mail_inbound_spf -out=mail.tfplan
     terraform -chdir=infra/pilot show mail.tfplan
     terraform -chdir=infra/pilot apply mail.tfplan
     ```
     The plan must show exactly 2 to add, 0 to change and 0 to destroy, or the apply stops. A full plan would also pick up unrelated merged changes. Do not commit the plan file or lock file changes. After an uncertain apply, compare state with Route 53 and do not retry blindly. Until the change is merged, run no full apply from `main`, because it would delete the two records.
  5. **Live checks.** Look up `MX` and `TXT` on the apex, compare the records from step 3 and check that `https://earsburning.app/healthz` returns 200. Wait up to 15 minutes for cached "no MX" answers. From an address outside the team mailbox, send a message with a unique subject and no real user data to `privacy@`, and check the inbox and spam. After it arrives, send to a random unused address at the domain: expect a bounce or rejection, and nothing in the mailbox after 10 minutes. Record only UTC times, subjects and results, then update `docs/HANDOFF.md`.
  6. **Rollback.** Never destroy an apex record set without reading it, because it may hold unrelated values added later.
     - Read both sets (`ZONE_ID` is the `earsburning.app` hosted zone):
       ```sh
       aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" --query "ResourceRecordSets[?Name=='earsburning.app.' && (Type=='MX' || Type=='TXT')]"
       ```
     - A set with only ImprovMX values: save a plan with `plan -destroy -target=<that address>`.
     - A set with anything else: do not destroy it. Change `records` in code (and its test) to keep every other value, including values added by hand, and remove only ImprovMX's. In a shared SPF string, remove only `include:spf.improvmx.com`. Save a plan targeted at that address, which must show an in-place change.
     - Review the saved plan with `terraform show`: only the intended addresses and values change, and every value that must stay is there. Stop on anything else.
     - Get the owner's approval, read the sets again just before applying, and start over if they changed. Apply the saved plan and read the sets back.
     - Before any full apply, remove destroyed resources from the code through a tracked change, or they will be created again.

  Note the free-tier limits: 500 forwarded messages a day and 7 days of logs. Do not edit the legal texts.
- Files: `docs/infra/pilot.md`
- Depends: none
- Criteria: 1, 3, 5, 6
- Tests: none; documentation only, checked by review.

### handoff-evidence
- Goal: Record the verified state of inbound mail (#357) in `docs/HANDOFF.md`. Start this task only after the production apply and all live checks have succeeded, and before QA. The orchestrator's message must give: the apply date and time (UTC), the plan summary, the apex `MX` and `TXT` results, the comparison of the other DNS records, the `https://earsburning.app/healthz` result, the time and outcome of the test to `privacy@`, the time and outcome of the test to an unused address, confirmation that only the `privacy` alias exists, and the owner's confirmation that the mailbox is new, dedicated, nobody's personal address and not the #356 mailbox. If any item is missing, failed or uncertain, edit nothing and report it. Do not infer or invent results.

  Add one row to the "Priorities and evidence" table linking Issue #357, ADR 0023 (`adr/0023-inbound-privacy-mail-through-improvmx.md`) and the "Inbound mail for privacy@ (#357)" section of `infra/pilot.md`. State that mail to `privacy@earsburning.app` is forwarded through ImprovMX to a dedicated team mailbox, that anyone on the team checks it (including spam) and that privacy requests are answered within 30 days. State what was applied and when, and summarize the evidence above briefly. The next action is owner review and merge, with no full apply from `main` until merged, and a possible follow-up to name ImprovMX in the privacy policy. Write no email address other than `privacy@earsburning.app`, and no credentials.
- Files: `docs/HANDOFF.md`
- Depends: terraform-records, runbook
- Criteria: 1, 3, 4, 5, 6, 7
- Tests: none; documentation only, checked by QA against the recorded results.
