# ADR 0023. Forward privacy mail through ImprovMX

Status: Proposed. Issue #357.

## Context

The legal pages ask people to email `privacy@earsburning.app`, including for data deletion, and the domain received no mail. The owner wants a separate team mailbox, no recurring cost and receiving only. The destination address must stay out of the repository.

## Decision

Point the apex MX record at ImprovMX (free tier) and publish its SPF record, both managed in `infra/pilot`. ImprovMX forwards the single alias `privacy` to the team mailbox. There is no catch-all. The alias, destination and account are configured by hand in the ImprovMX dashboard.

## Alternatives

- Forward Email, free tier. The forwarding rule, including the destination address, would be public in DNS.
- Forward Email, paid tier. It hides the address but adds a recurring cost.
- AWS SES inbound. Mail stays in our cloud account, but we would have to build and run storage and forwarding.

## Consequences

A third party now handles privacy requests, which can contain personal data, and the privacy policy does not name it yet. The forwarding setup is not reproducible from `infra/`, so the runbook describes it. Replies come from the team mailbox address. Delivery depends on ImprovMX's free-tier limits. Any other apex address is rejected. Leaving ImprovMX means replacing the two records.
