## Goal
The owner is asked only about product and owner-level decisions; research has a fixed end.

## Acceptance criteria
- [ ] A change request leads to product questions when something that changes the result is open, then one short plain-language "this is what I understood" message, and work starts without waiting for a reply.
- [ ] The team never asks the owner to approve a specification, plan, track, technical choice, custom component, review or QA disagreement, merge or release.
- [ ] The team merges a change itself only after all required automated checks, QA and an independent review of the final change have passed, including for the smallest changes.
- [ ] A change with a failed or missing check, QA or review is not merged, and the team never bypasses or weakens a check or branch protection to get it through.
- [ ] The owner is asked to approve pictures only for a new screen or a redesign that changes an existing screen's layout or main flow; smaller visual changes go ahead without the owner.
- [ ] Spending money or adding a paid service, irreversibly deleting user data, a database, a server or backups, and sending anything outward in the owner's name (email, post, price or promise on the site) do not happen without the owner's explicit decision.
- [ ] When part or all of a request cannot be completed, the team first tries to fix it itself, then asks the owner with what was tried, the options with their cost and effect (including releasing the part that works), and one recommendation; it never reports a problem without options.
- [ ] While that question waits, work that does not depend on the answer continues.
- [ ] Unprompted, the owner receives only product questions, design pictures, the "understood" message, completion and release-failure messages, decisions reserved to the owner, one-time actions only the owner can perform, research results and the backlog summary.
- [ ] Stage progress, retries, model switches and chat replacements send the owner no message or notification.
- [ ] No chat waits for a permission click for an action these rules allow; an action they forbid is refused and the rest of the work continues.
- [ ] No instruction the team reads, in the repository or in the owner's personal settings on the laptop, still requires an approval that these rules remove.
- [ ] Research that runs experiments, spends money or needs more than one reply records its done criterion, money estimate and time cap before the first experiment.
- [ ] Such research first studies existing practice and reports what it found and why it is or is not enough.
- [ ] An independent check reviews the research direction, not each experiment, and the owner is not asked to review either.
- [ ] Research ends with exactly one recommendation when the done criterion or the time cap is reached, never asks "continue?", and never extends its own time cap.
- [ ] Before paid work the team estimates the cost of the whole task. Up to 1 USD it proceeds without asking; above that it asks once, for the whole task, with the sum and the purpose.
- [ ] No daily limit and no per-task stop: a running paid request or task is never cut off by a money rule, and the ones delivered in #381 are removed.
- [ ] If the real cost is about to pass both the estimate and 1 USD, the team asks once before the next batch, with what is spent and the new total; results already paid for are kept.
- [ ] A task is never split to stay under 1 USD, and the actual spend is stated when the task is reported.
- [ ] Agents use only the separate development key on a prepaid balance without automatic top-up; adding money is the owner's decision.

## Out of scope
- Changes to what the product itself does, apart from finishing already open work under [F].
- Buying new services, plans or capacity.
- Limits on the existing model subscriptions that run the team's chats.
- Approval or notification rules in other projects.
- Recovering data from the lost cloud account.
- Undoing database changes automatically during a rollback.

## Constraints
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
