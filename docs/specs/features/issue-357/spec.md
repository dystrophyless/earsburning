# Specification for #357: receive mail at privacy@earsburning.app

## Goal

People who follow the privacy policy, terms or data deletion instructions email `privacy@earsburning.app`, but `earsburning.app` receives no mail, so their requests, including deletion requests, are lost. After this change, mail to that address is forwarded through ImprovMX (free tier) to a team mailbox used only for it, which anyone on the team can check.

## Acceptance criteria

- [ ] A test message to `privacy@earsburning.app` arrives in a mailbox the team reads.
- [ ] The DNS records are managed in `infra/`, and existing sending records and website records are unchanged.
- [ ] The destination mailbox address is not written into the repository.
- [ ] `docs/HANDOFF.md` reflects the setup.
- [ ] The destination mailbox is newly created for `privacy@earsburning.app`, is nobody's personal address and is not the test mailbox from #356.
- [ ] A test message to another, unused address at `earsburning.app` does not arrive in that mailbox.
- [ ] `docs/HANDOFF.md` states that mail is forwarded through ImprovMX, that anyone on the team checks the mailbox and that privacy requests are answered within 30 days.

## Out of scope

- Changing the legal texts, including naming ImprovMX as a processor in the privacy policy. That is a possible follow-up.
- The test catch-all mailbox on `test.earsburning.app` (#356).
- Sending or replying as `privacy@earsburning.app`. Replies go from the team mailbox, so recipients see its address.
- Any other address at `earsburning.app`, including a catch-all.
- Naming a single role responsible for the mailbox, or adding reminders or alerts for new messages.

## Constraints

- The mailbox and the ImprovMX account do not exist yet. The owner creates both, with the orchestrator's help in the browser, before delivery can be verified.
- Only the ImprovMX free tier is used, with no recurring cost.
- The mailbox address, account passwords and any keys stay out of the repository, Issues, PRs, commit messages and shared logs.
- The DNS change needs owner approval before it is applied to production.
- Applying this change must not also apply other pending production changes unless the owner separately approves them.
- Public DNS showed no MX or TXT record on `earsburning.app` on 23 December 2026. The new records must not alter the records under `send`, `rsend`, `resend._domainkey` or `_dmarc`, or block records planned for `test.earsburning.app`.
- Test messages contain no real user data.

Track: standard
UI class: none
