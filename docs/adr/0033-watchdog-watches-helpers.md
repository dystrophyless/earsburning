# ADR 0033. The watchdog watches helpers and wakes the chat that decides

Status: Proposed. Issue #29.

## Context

Waiting chats scheduled messages to themselves. Each one spent model capacity and usually found nothing. bb wakes a parent when a child finishes or fails, but not when it hangs, when a report is lost or ignored, or when another chat's work is released. [ADR 0031](0031-parallel-feature-orchestrators.md) left feature orchestrators to written rules and queued checks, and [ADR 0021](0021-orchestrator-watchdog.md) limited the script to marked chats.

## Decision

- The existing script also reads the helpers of open marked work.
- It detects a hung helper, a stalled or unhandled feature orchestrator, a stuck failure and a finished wait, using fixed times and no model.
- Its only new action is a message to the chat that must act. It never stops, retries or replaces a helper, and that chat checks the current state before it stops one.
- Each wake-up carries a token. The target's own bb log and queue show whether it was accepted, so an unknown send outcome is neither lost nor repeated.
- Status blocks number their items, so a held question is recognized however it is worded.
- An orchestrator records a wait for another chat or for a provider in the watchdog record.
- Chats schedule no messages to themselves. Scheduled retries of helpers remain.

This replaces ADR 0031's queued checks and its choice not to watch feature orchestrators in the script. It extends ADR 0021 without changing handover.

## Alternatives

- **Keep the self-messages.** They cost a model turn each time and notice little.
- **Let the script recover helpers.** It needs handover paths and judgement about partial edits.
- **Compare report text.** Rewording repeats a wake-up and identical wording hides a new question.
- **Record the intent to send locally.** It cannot tell whether bb accepted the message.
- **Cache by thread timestamps.** They are not proven to move on every change.
- **Read the role gate records.** They do not list every helper.

## Consequences

- Idle waiting costs no model capacity.
- Watching helpers now depends on bb, the laptop and the automation. If the script fails, hangs and lost reports go unnoticed until the owner writes.
- Feature orchestrators must keep their title convention and item numbers.
- The script depends on the status block format and on bb thread, log and queue shapes.
- A long silent command can be reported as a hang.
