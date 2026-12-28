## Goal

The owner asks for changes in business terms, in any new chat, and the team handles the rest, including several features at once. There is no permanent dispatcher chat. The chat that receives a request is the only one that talks to the owner. It runs a single feature itself, or starts one orchestrator sub-thread per feature. Parallel features are ordered, recovered and reported without the owner having to track them.

## Acceptance criteria

- [ ] Every new change request can be written in any new chat; the owner never has to count features.
- [ ] One feature is run by that chat as its orchestrator. For several features the chat starts one orchestrator sub-thread per feature, each running the normal process with its own role threads; they report to that chat when they have a question and when they finish.
- [ ] Features that depend on or collide with each other, or with work already open, are ordered by the team.
- [ ] The owner talks only to the chat that received the request: it gathers the questions, passes the answers on and reports the overall result.
- [ ] A feature waiting for the owner does not stop the others.
- [ ] Before starting, a chat reads the open Issues, branches and pull requests, and each change is checked against the latest accepted code before merging.
- [ ] Fixes for breakage on the live site go first; other requests start in the order received.
- [ ] The team asks the owner about order or priority only when two requests contradict each other in meaning.
- [ ] Asked what is in progress, any chat lists the open requests with their state in plain language.
- [ ] On the computer, questions to the owner are asked through the chat's question dialog with selectable options and a free-text answer, and as plain numbered text only when the model has no such dialog.
- [ ] A new, separate change written in a chat that is already running one gets its own feature orchestrator, and the earlier work continues. A correction to the running feature does not.
- [ ] Only the chat that received the request can start feature orchestrators. A role thread never acts as an orchestrator, and a feature orchestrator never starts another one.
- [ ] A feature orchestrator starts its role threads and continues when they finish, without the owner doing anything.
- [ ] A feature orchestrator never asks the owner directly and sends no notification. It sends the receiving chat its questions, its completion or the reason it cannot continue, plus the facts that chat needs for coordination, and the receiving chat passes no progress reports to the owner.
- [ ] A feature orchestrator counts an owner decision only when the receiving chat passes on the owner's actual answer and names the question. The receiving chat never answers or approves for the owner.
- [ ] The receiving chat alone holds the ownership record: it records each feature's Issue and keeps the record open until every feature is delivered or cancelled. `watch mark` still refuses a thread with a parent. If an Issue is already held by another chat, no second orchestrator works on it.
- [ ] A feature orchestrator may change things without its own ownership record, but stops when the ownership check says it was replaced.
- [ ] When the receiving chat is replaced, feature orchestrators continue and report to the replacement. The replacement picks up unanswered questions and results, including ones never delivered to it, and starts no duplicate orchestrator.
- [ ] A feature orchestrator that fails, is interrupted, or ends with only a provider quota warning is noticed by the receiving chat and recovered without losing its role threads or partial work.
- [ ] Cancelling one feature stops only that feature's orchestrator and role threads.
- [ ] When more features are requested than can run at once, the rest wait in order and start without the owner. Waiting orchestrators never keep role threads from starting.

## Out of scope

- Telegram, including questions and reports through it (a separate later Issue), and the paused phone bridge.
- Changes to what the product itself does, apart from finishing already open work, which is tracked in its own part.
- Buying new services, plans or capacity, and changing bb's running-thread limit.
- Limits on the existing model subscriptions that run the team's chats.
- Approval or notification rules in other projects.
- Recovering data from the lost cloud account.
- Undoing database changes automatically during a rollback.
- Having the watchdog script watch feature orchestrators directly.

## Constraints

- The owner accepts that a bug can reach the live site with no person looking at it, and that rollback does not revert database changes.
- One Issue, one branch and one pull request for each feature and for each part of this change. Commit, authorship and ownership rules stay as they are.
- Public files, Issues and pull requests contain no keys, private paths, personal addresses, private conversation text or account names.
- Agents do not use the owner's signed-in sessions to create keys, change limits or buy anything. A provider limit does not protect against this, so it remains a rule.
- A chat that Telegram can reach never runs with unrestricted access, and neither do the threads it starts.
- A feature orchestrator never gets wider permissions than the chat that received the request. Role threads keep the existing permission policy, including Antigravity role threads running in full, except in work a Telegram or phone chat can reach, where the existing restrictions apply.
- A chat coordinating several features only takes requests, starts one orchestrator per feature, orders work, passes questions and answers, watches its orchestrators and reports. Orchestrators coordinate; delegated roles do the work, to stay within subscription limits. Authors and reviewers remain different models.
- Feature orchestrators use the main session model order. Role threads keep following the role policy.
- A thread is a feature orchestrator only if the receiving chat's first message says so. A thread told to read a role file is only that role.
- A report goes to the orchestrator's current parent, not to a remembered one.
- Across different chats, "order received" means the order in which the Issues were created.
- Until production is set up, merged work is reported as ready, not yet live.
- One-time actions only the owner can perform (first production setup, issuing limited keys, creating the Telegram bot) are collected into one short plain-language list per part.

Track: standard
UI class: none
Owner pictures: no
