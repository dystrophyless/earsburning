# Deploy production in Mumbai on the available Lightsail bundle

## Goal

The owner can deploy earsburning production on the new AWS account, which only allows the Mumbai region (`ap-south-1`) and is on the Free plan. The server settings match what Lightsail offers there, and the privacy policy and current documents tell users and the owner where data is kept and how to set the account up. No AWS resources are created by this change.

## Acceptance criteria

- [ ] With no region given, the infrastructure definition places the server and backup storage in `ap-south-1`, on an `ubuntu_24_04` server of bundle `small_3_1`, and an automated test fails if the region, zone, blueprint or bundle differs.
- [ ] A newly prepared server gets `ap-south-1` as the default region for backups.
- [ ] No current setting, example, test or current document describes Frankfurt, `eu-central-1` or `small_3_0` as the production setup. Documents marked as history, course presentation files and dated product analyses stay unchanged.
- [ ] The privacy policy names Amazon Web Services in Mumbai (`ap-south-1`) for hosting, database, backups and logs, and carries a new effective date. Its other statements are unchanged.
- [ ] The README, architecture overview, server guide, the production server decision record and the handoff state Mumbai and `small_3_1`.
- [ ] The server guide has the owner sign in with `aws login` using AWS Builder ID. No step requires the root user or a long-lived administrator access key; the write-only backup key remains the only access key created.
- [ ] The server guide does not require a paid plan. It says that the Free plan closes the account when the credits or the term end, that this stops the site and cuts off the server and backups, and what to do beforehand: upgrade, or keep a downloaded database backup and the infrastructure state.
- [ ] **(live, read-only)** Signed in as the guide describes, a preview of the infrastructure changes on the new account completes without a sign-in or region error and creates nothing.
- [ ] All required checks pass, including the server stack test.
- [ ] No automated run gains AWS access or creates AWS resources.

## Out of scope

- Creating AWS resources, setting DNS records, releasing the site and the live checks still pending from #377.
- Changing the account plan, the $20 budget alert or the backup retention rules.
- Support for choosing between several regions or bundles beyond what exists today.
- Rewriting historical documents, the course presentation or dated product analyses.

## Constraints

- The server stays one 2 GB instance at about $12/month with IPv4 only.
- If the infrastructure tool cannot use the `aws login` session directly, the guide gives the step that hands it temporary credentials. No long-lived key is created for this.
- Secrets, infrastructure state, account identifiers and mailbox addresses stay out of the repository.
- Restrictions found only when resources are actually created are reported and handled as a follow-up.

Track: standard
UI class: none
