## Goal
The owner does not want agents to spend unreasonable money on paid APIs, or to be asked about each call. Agents use paid services only inside a hard limit enforced by the provider.

## Acceptance criteria
- [ ] Agents can use a paid service only through a separate development key whose limit the provider itself enforces; all such limits together are at most 0.50 USD per day by default.
- [ ] A call beyond the limit is refused by the provider, and agents do not switch to another key or ask the owner to approve individual calls within the limit.
- [ ] A paid service that cannot enforce such a limit is unavailable to agents.
- [ ] Agents can reach no uncapped paid key, and earlier uncapped keys that were within their reach are revoked or replaced without interrupting the live site.
- [ ] Only the owner changes a limit, and the owner has short plain instructions for doing so.
- [ ] Before paid work starts, the team records an estimated cost and a cap for that task, and stops the task at its cap.
- [ ] Paid work whose estimate exceeds what is left of the daily limit is not started: it waits for the reset, or, if it is urgent, the owner is asked with the amount.
- [ ] Results of paid calls already made are saved as they arrive, so a refused call does not lose them.

## Out of scope
- Changes to what the product itself does, apart from finishing already open work under [F].
- Buying new services, plans or capacity.
- Limits on the existing model subscriptions that run the team's chats.
- Approval or notification rules in other projects.
- Recovering data from the lost cloud account.
- Undoing database changes automatically during a rollback.

## Constraints
- The provider refuses new requests once the daily limit is spent; requests already running can pass it, bounded by a small prepaid development balance with no automatic top-up, which the owner funds.
- The owner accepts that a bug can reach the live site with no person looking at it, and that rollback does not revert database changes.
- One Issue, one branch and one pull request per part below. Commit, authorship and ownership rules stay as they are.
- Public files, Issues and pull requests contain no keys, private paths, personal addresses, private conversation text or account names.
- Agents do not use the owner's signed-in sessions to create keys, change limits or buy anything. A provider limit does not protect against this, so it remains a rule.
- A chat that Telegram can reach never runs with unrestricted access.
- The dispatcher only takes requests, orders work and reports. Delegated roles do the work, to stay within subscription limits. Authors and reviewers remain different models.
- Until the dispatcher and automatic release exist, the other new rules apply to the current chats, and merged work is not described as live.
- One-time actions only the owner can perform (first production setup, issuing limited keys, creating the Telegram bot) are collected into one short plain-language list per part.

Track: standard
UI class: none
