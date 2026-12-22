## Goal

The owner can give earsburning's main orchestrator chat a task and not have to restart work that stops on a provider limit or other failure. Role threads and background orchestrators are restored by the orchestrator that started them. A failed main orchestrator is resumed or replaced automatically, the work continues from where it stopped, and the owner is told where to find it.

## Acceptance criteria

- [ ] Before the dependent behavior is built, live evidence shows whether a script automation runs on this Windows machine and can read bb state.
- [ ] Before the dependent behavior is built, live evidence shows whether an automation run can start a thread and send the owner a notification.
- [ ] Before the dependent behavior is built, live evidence shows whether a running child can be re-parented so that its later outcome reaches the new parent and not the old one.
- [ ] Before the dependent behavior is built, live evidence shows how a deliberate owner stop can be told apart from a failure.
- [ ] If any of these capabilities does not work, work that depends on it stops and the owner receives the finding and the available alternatives.
- [ ] A Codex or Claude limit failure is recognized as a limit failure and its reset time is determined.
- [ ] A completed, idle Gemini turn whose final reply consists only of a provider quota warning is recognized as a limit failure with the reset time stated in that warning.
- [ ] A completed reply that discusses, quotes or reports on limits alongside other content does not trigger recovery.
- [ ] A Codex or Claude provider's reset time is the earliest time at which any of its enabled pool accounts becomes usable, counting every exhausted window and hold on that account.
- [ ] A disabled account, or an account with a free short window but an exhausted weekly window, does not make its provider count as usable.
- [ ] When the failed provider becomes usable in less than 30 minutes, the orchestrator waits and then resumes the same role thread without the owner, including for Gemini.
- [ ] When the failed provider becomes usable in 30 minutes or more, the orchestrator starts the role's next usable fallback without asking the owner.
- [ ] When the reset time is unknown, it is treated as 30 minutes or more away.
- [ ] A role or background orchestrator with a non-limit failure still unresolved after 15 minutes is restored by the orchestrator that started it.
- [ ] Before a Dev or Designer fallback starts, the failed thread is prevented from resuming and its partial edits are checked against its allowed files.
- [ ] Allowed partial edits are given to the fallback for review and completion, while unexpected edits are reported and are neither discarded nor committed silently.
- [ ] A main chat is explicitly marked as an orchestrator when it takes on managed work, and the mark stops applying when that work is delivered or cancelled.
- [ ] Ordinary chats, unmarked chats, role threads and background orchestrators are never resumed or replaced directly by the watchdog.
- [ ] A chat that the owner deliberately stopped, or that is idle while waiting for the owner's answer or approval, is not resumed or replaced.
- [ ] For a marked main chat that failed on a limit, the watchdog applies the same reset calculation and 30-minute rule, then resumes it or starts a replacement.
- [ ] A marked main chat with a non-limit failure still unresolved after 15 minutes is replaced without the owner.
- [ ] A marked main chat that recovers by itself before recovery is due is not replaced.
- [ ] The replacement uses the first usable model in the orchestrator's model order and never a model outside that order.
- [ ] After a non-limit failure, the replacement avoids the provider that failed when another listed provider is usable.
- [ ] The replacement continues from the next unfinished step using the old conversation, the Issue worktree and current GitHub state.
- [ ] Results that children finished during the outage are reused, and running children report to the replacement without being started twice.
- [ ] A replacement keeps only the approvals the owner actually gave and continues to wait for any approval or merge still pending.
- [ ] A replacement does not repeat an uncertain remote write or create a second Issue, branch or pull request for the same work.
- [ ] A superseded orchestrator woken by a child notification, queued retry or later message makes no change and points to its replacement.
- [ ] Repeated or overlapping checks of the same failed turn produce at most one resume or one replacement, including after an interrupted or uncertain start.
- [ ] No Issue ever has two orchestrators allowed to act on it at the same time.
- [ ] One piece of managed work gets at most 3 main-chat handovers in 24 hours, after which automatic handover stops and the owner receives one notification.
- [ ] Each successful handover sends the owner one notification with a link to the new chat.
- [ ] When all three providers are unavailable, work waits for the nearest known reset, continues automatically and sends only one notification for that outage.
- [ ] When all three providers are unavailable and no reset time is known, availability is tried again every 30 minutes without further notifications.
- [ ] The orchestrator instructions describe waiting, fallback, Gemini limit recognition, child restoration, marking and supersession consistently with these criteria.
- [ ] The owner-facing instructions explain how to see the watchdog's status, pause it, resume it and remove it.
- [ ] Recovery records, handover messages, notifications and logs contain no credentials, account emails or account names.

## Out of scope

- Watchdog coverage for background orchestrators, role threads or ordinary chats.
- Switching accounts within a provider, which the Account Pooler already does.
- Changing account settings, enabling disabled accounts, buying usage or changing provider quotas.
- Changing the role model policy.
- Recovery while bb or the laptop is off. Checks continue after both are running again.
- Detecting a thread that still appears to be working but has stopped making progress.
- Automatically marking main chats that began before this change.
- Automatic merging or production promotion.

## Constraints

- The 30-minute rule applies to limit failures. Exactly 30 minutes means switching. If a chat waited for a reset and has not resumed 15 minutes after it, it is treated as an unresolved failure.
- The orchestrator's model order for replacements is `acp-antigravity/gemini-helium` (medium), then `codex/gpt-6.2-sol` (low), then `claude-code/claude-sonnet-5-6` (medium). The third entry is new, so that the order covers all three providers.
- Role fallbacks stay those in the current role policy, including its rule that planner and reviewer, Designer and Design Critic, and Dev and QA use different models.
- Gemini is not covered by the Account Pooler. Its known reset time comes only from the quota warning. If the warning's wording changes, a Gemini limit may go unrecognized.
- The watchdog checks at least every 5 minutes and uses no model tokens when there is nothing to recover.
- Live evidence uses only temporary threads and automations created for the test, leaves the owner's active threads untouched and is cleaned up afterwards.
- Creating the live automation changes bb state outside the repository. It happens after the owner merges the pull request. The orchestrator tells the owner at that moment how to pause or remove it.
- The existing rules on owner approval, failed checks, uncertain remote writes, merging and production still apply.
- Changes to role tooling meet the repository's existing lint and test requirements.

Track: standard
UI class: none
