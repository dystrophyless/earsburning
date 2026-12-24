UI: none

> **Historical plan for the first delivery (PR #370).** Its mailbox and team-access statements were superseded on 24 December 2026 by the revised [spec.md](spec.md) and [ADR 0023](../../../adr/0023-inbound-privacy-mail-through-improvmx.md).

# Plan for #357: receive mail at privacy@earsburning.app

## Approach

Publish two apex records from the existing `infra/pilot` root: an MX record pointing at ImprovMX and ImprovMX's SPF TXT record. ImprovMX holds one alias, `privacy`, which forwards to the new team mailbox. The alias and the destination address exist only in the ImprovMX dashboard, so neither the address nor a credential reaches Terraform variables, state or the repository.

The Resend records (#242) are plain `aws_route53_record` resources in `infra/pilot/hosts.tf`. They were published by hand and then imported into state. The new records do not exist yet, so they need no import.

## Interfaces

`infra/pilot/hosts.tf`, after `aws_route53_record.mail_dmarc`:

| Resource address | `name` | `type` | `ttl` | `records` |
| --- | --- | --- | --- | --- |
| `aws_route53_record.mail_inbound_mx` | `local.domain` | `MX` | 300 | `10 mx1.improvmx.com`, `20 mx2.improvmx.com` |
| `aws_route53_record.mail_inbound_spf` | `local.domain` | `TXT` | 300 | `v=spf1 include:spf.improvmx.com ~all` |

Both use `zone_id = aws_route53_zone.pilot.zone_id`. There are no new variables or outputs. `allow_overwrite` stays unset, so an unexpected existing record makes the apply fail instead of being replaced.

## Files

| File | Change and reason |
| --- | --- |
| `infra/pilot/hosts.tf` | Add the two records, with a comment saying the alias is configured in ImprovMX and apex TXT values share this one record set. |
| `infra/pilot/tests/mail_inbound.tftest.hcl` (new) | Mocked, targeted plan that asserts both records' name, type, TTL and values, and that the `send`, `rsend`, DKIM and DMARC names and values are what they were. |
| `docs/infra/pilot.md` | New section "Inbound mail for privacy@ (#357)" with the ImprovMX setup, targeted apply, live checks and rollback below. |
| `docs/HANDOFF.md` | One new row, written after production verification: the setup, the actual apply state, sanitized evidence and the next action. |
| `docs/adr/0023-inbound-privacy-mail-through-improvmx.md` (new) | Already saved by the orchestrator. |

## Production apply and unrelated pending changes

- **Full plan:** it would also pick up other changes that are merged but not applied. `docs/HANDOFF.md` lists, among others, the 5xx alarm and dashboard (#354), the outage probe rollout and the HTTPS listener security headers. Do not run or apply a full plan for this Issue.
- **Targeted plan:** target only the two new addresses. Their only dependency is `aws_route53_zone.pilot`. The plan must report exactly 2 to add, 0 to change and 0 to destroy. Anything else stops the apply, including a change to the zone.
- **Deploy production workflow:** it targets only the migration task and the app service. Neither depends on these records, so a release will not publish them and they will not block a release.
- **Window before merge:** after the apply, state holds records that `main` does not yet have. A full administrator apply from `main` during this window would delete them. Merge soon after verification and run no full apply from `main` until then.

## Order of work

1. Dev adds the records, the test and the runbook. Dev has no cloud or dashboard access. These are reviewed and committed.
2. The owner, with the orchestrator's help in the browser, creates the new mailbox and the ImprovMX account. In ImprovMX, add `earsburning.app`, create the `privacy` alias to the mailbox and **delete the default `*` catch-all alias** that ImprovMX creates for a new domain. Do this before the DNS records exist. Keep credentials and the address outside the repository.
3. Confirm the dashboard asks for the MX and SPF values above. If they differ, stop and change the code first. Do not add any DKIM or DMARC record it suggests.
4. Record the public answers for the apex A, `www`, `app`, `api`, `obs`, `dev`, `send`, `rsend`, `resend._domainkey` and `_dmarc` records.
5. With the owner's approval of the saved plan, apply from the Issue worktree at the reviewed commit, using an administrator AWS session:

```sh
python -B pilot/bundle.py
terraform -chdir=infra/pilot init -input=false -backend-config="bucket=$STATE_BUCKET"
terraform -chdir=infra/pilot plan -target=aws_route53_record.mail_inbound_mx -target=aws_route53_record.mail_inbound_spf -out=mail.tfplan
terraform -chdir=infra/pilot show mail.tfplan
terraform -chdir=infra/pilot apply mail.tfplan
```

Do not commit the plan file or any lock file change that `init` makes. If the apply result is uncertain, compare state with Route 53 before doing anything else and do not retry blindly.

6. Run the live checks in the verification table.
7. After the apply and all live checks succeed, a second Dev thread writes the `docs/HANDOFF.md` row from the orchestrator's sanitized results: apply date and time (UTC), plan summary, DNS and health results, test message times and outcomes, and the owner's confirmation about the mailbox. No email addresses. The row is committed before QA.
8. QA checks every criterion. Then open the PR with `Closes #357`.

If the apply or a check fails or is uncertain, do not start step 7, QA or closure. Fix the cause and repeat the affected steps. If a later change alters the records or a result, apply and verify again and update the row.

## Rollback

The apex MX and TXT record sets may later hold values that have nothing to do with ImprovMX. Never destroy a record set without reading it first.

1. Read both apex record sets from Route 53:

```sh
aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" --query "ResourceRecordSets[?Name=='earsburning.app.' && (Type=='MX' || Type=='TXT')]"
```

2. For a set that holds **only** the ImprovMX values, save a destroy plan targeted at that resource (`plan -destroy -target=<address>`).
3. For a set that holds **anything else**, do not destroy it. Change `records` in code (and its test) to keep every other value and remove only the ImprovMX ones, including values that were added by hand. If another sender's include shares the SPF string, remove only `include:spf.improvmx.com`. Then save a plan targeted at that address. It must show an in-place change.
4. Review the saved plan with `terraform show`: only the intended addresses, and the exact old and new values. Every value that must stay is still there. Stop on any other change.
5. Get the owner's approval. Read the record sets again just before applying. If they changed, discard the plan and start over.
6. Apply the saved plan and read the record sets back. Before any full apply, make sure a tracked change has removed destroyed resources from the code, or they will be created again.

## Risks and edge cases

- **Catch-all left in place:** mail to any address would reach the mailbox. Step 2 and the negative test cover this.
- **Negative DNS cache:** senders may remember that there was no MX record. Wait up to 15 minutes after the apply before testing.
- **Spam folder:** forwarded mail may land there. Check it during the test, and add a mailbox filter that keeps mail sent to `privacy@` out of spam.
- **Apex TXT:** any later apex TXT value, such as a domain verification token, must be added to this record set. A second apex TXT resource would conflict, and a second SPF value would break SPF.
- **Sending and website:** Resend uses `send`, `rsend` and its DKIM name, so apex SPF does not change code delivery. The apex A record is untouched.
- **#356:** an apex MX record does not apply to `test.earsburning.app`, which can have its own records.
- **Service limits:** the free tier forwards at most 500 messages a day and keeps logs for 7 days.

## Verification

| Criterion | How |
| --- | --- |
| 1. Test message arrives | Send from an address outside the team mailbox, with a unique subject and no real user data. Confirm arrival and record the UTC time and subject, not either address. |
| 2. Records in `infra/`, others unchanged | `terraform test`, the saved plan summary, `MX` and `TXT` lookups on the apex, the before and after comparison from step 4, and `https://earsburning.app/healthz` returning 200. |
| 3. Address not in the repository | Search the branch diff and commit messages for email addresses. The orchestrator also checks the Issue and PR text. |
| 4. HANDOFF reflects the setup | Compare the row written in step 7 with the applied state and the recorded results. |
| 5. New, non-personal, separate mailbox | The owner confirms it in chat. |
| 6. Unused address does not arrive | After criterion 1 passes, send to a random unused address at `earsburning.app`. Expect a bounce or rejection, and nothing in the inbox or spam after 10 minutes. The dashboard lists only the `privacy` alias. |
| 7. HANDOFF wording | Check the row names ImprovMX, anyone on the team, and 30 days. |

QA cannot see the mailbox or dashboard, so the orchestrator passes it the recorded results for criteria 1, 5 and 6.

Also run `terraform fmt -check -recursive`, `terraform validate` and `terraform test` in `infra/pilot`.
