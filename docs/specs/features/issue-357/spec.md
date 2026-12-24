# Specification for #357: receive mail at privacy@earsburning.app

## Goal

People who follow the privacy policy, terms or data deletion instructions email `privacy@earsburning.app`, including to request deletion of their data. That mail is forwarded through ImprovMX (free tier) to the owner's existing personal mailbox, which is the permanent destination. The owner is responsible for answering privacy requests within 30 days, and the repository documents describe this arrangement.

## Acceptance criteria

- [ ] A test message to `privacy@earsburning.app` arrives in a mailbox the team reads.
- [ ] The DNS records are managed in `infra/`, and existing sending records and website records are unchanged.
- [ ] The destination mailbox address is not written into the repository.
- [ ] `docs/HANDOFF.md` reflects the setup.
- [ ] The destination of `privacy@earsburning.app` is the owner's existing personal mailbox, kept as the permanent destination, and is not the test mailbox from #356.
- [ ] A test message to another, unused address at `earsburning.app` does not arrive in that mailbox.
- [ ] `docs/HANDOFF.md` states that mail is forwarded through ImprovMX to the owner's personal mailbox as a permanent arrangement, that the owner checks it, including spam, and answers privacy requests within 30 days, and that other team members cannot see the requests.

## Out of scope

- Changing the legal texts, including naming ImprovMX as a processor in the privacy policy. That is a possible follow-up.
- The test catch-all mailbox on `test.earsburning.app` (#356).
- Sending or replying as `privacy@earsburning.app`. Replies go from the owner's personal mailbox, so recipients see that address.
- Any other address at `earsburning.app`, including a catch-all.
- Creating a team or dedicated mailbox, or giving other team members access to the requests.
- Adding a backup reader, reminders or alerts for new messages.

## Constraints

- The remaining change is documentation only. It changes no DNS record, infrastructure, ImprovMX setting or application code.
- The ImprovMX account, the `privacy` alias and the DNS records are already in place, and only the free tier is used, with no recurring cost.
- Only the owner can read the mailbox. Other team members cannot see privacy requests, so no one else can notice or answer a request if the owner is unavailable.
- Because of the owner's decision, "a mailbox the team reads" in the first criterion means the owner's mailbox, read by the owner on the team's behalf.
- No repository document may still describe the destination as a team mailbox, a dedicated mailbox or a temporary arrangement as the current or planned setup. Changes to the decision record follow the ADR rules.
- The mailbox address, account passwords and any keys stay out of the repository, Issues, PRs, commit messages and shared logs.
- Recorded delivery evidence stays as observed. Details that were not reported, such as test send times and subjects, are not filled in.
- Test messages contain no real user data.

Track: fast
UI class: none
