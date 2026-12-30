# ADR 0033. The watchdog watches helpers and wakes the chat that decides

Status: Proposed. Issue #29.

## Context

Waiting chats scheduled messages to themselves. Each one spent model capacity and usually found nothing. bb wakes a parent when a child finishes or fails, but not when it hangs, when a report is lost or ignored, or when another chat's work is released. [ADR 0031](0031-parallel-feature-orchestrators.md) left feature orchestrators to written rules and queued checks, and [ADR 0021](0021-orchestrator-watchdog.md) limited the script to marked chats.

## Decision

- The existing script also reads the helpers of open marked work.
- It detects a hung helper, a stalled or unhandled feature orchestrator, a stuck failure and a finished wait, using fixed times and no model.
- Its only new action is a message to the chat that must act. It never stops, retries or replaces a helper.
- A chat records a wait for another chat or for a provider in its watchdog record.
- Chats schedule no messages to themselves. Scheduled retries of helpers remain.

This replaces ADR 0031's queued checks and its choice not to watch feature orchestrators in the script. It extends ADR 0021 without changing handover.

## Alternatives

- **Keep the self-messages.** They cost a model turn each time and notice little.
- **Let the script recover helpers.** It needs handover paths and judgement about partial edits.
- **Read the role gate records.** They do not list every helper.
- **Read the feature list to find waits.** It is free-form text written by a model, and a chat running one feature may have none.

## Consequences

- Idle waiting costs no model capacity.
- Watching helpers now depends on bb, the laptop and the automation. If the script fails, hangs and lost reports go unnoticed until the owner writes.
- Recognizing a feature orchestrator depends on its title convention.
- The script depends on the status block format and on bb thread, log and queue shapes.
- A long silent command can be reported as a hang.
