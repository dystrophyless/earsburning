## Goal
Merged changes reach the live site with backup, health check and rollback.

## Acceptance criteria
- [ ] Each merged change that affects the live site is released without the owner, one release at a time, after a successful database backup and followed by a health check.
- [ ] If the backup fails, the release does not start.
- [ ] If the health check fails, the previous version is restored and the owner is told; if restoring also fails, the owner is told at once that the site needs attention.
- [ ] "On the site" is reported only after the health check passes for that change; before production is first set up, the team reports "ready, not yet live".
- [ ] The team holds no server or cloud credential: merging is its only release access. The server applies every merged change, its own configuration included, and the server cannot delete its backups.
- [ ] Every merged change is released without a manual step, after a fresh backup, including unusual database changes. A change that deletes user data gets the owner's decision in plain words before it is merged.

## Out of scope
- Changes to what the product itself does, apart from finishing already open work under [F].
- Buying new services, plans or capacity.
- Limits on the existing model subscriptions that run the team's chats.
- Approval or notification rules in other projects.
- Recovering data from the lost cloud account.
- Undoing database changes automatically during a rollback.

## Constraints
- The owner accepts that a faulty change missed by the checks can break the server or the database with no person looking, and that a restore loses what users did after the last backup.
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
Owner pictures: no
