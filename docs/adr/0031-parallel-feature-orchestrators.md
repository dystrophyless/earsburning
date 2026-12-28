# ADR 0031. The receiving chat coordinates feature orchestrators by rules

Status: Accepted. Issue #383.

## Context

The owner writes requests in any chat and there is no permanent dispatcher. Several features may run at once. The watchdog ([ADR 0021](0021-orchestrator-watchdog.md)) records and recovers only chats without a parent. bb supports nested threads, wakes a parent on a child's outcomes, and holds new turns while its running-thread limit is reached.

## Decision

- The chat that receives several features starts one child orchestrator per feature and alone talks to the owner.
- That chat holds the one watchdog record with every feature's Issue, and watches its feature orchestrators itself.
- Feature orchestrators wake their parent only on failures and blockers, and otherwise report by message. Each turn ends with a complete status, so a lost message loses nothing.
- Orchestrators end their turns while waiting and queue a check for themselves.
- The list of features is a local ignored file keyed by the watchdog work ID.
- These are process rules. No code is added.

## Alternatives

- **A permanent dispatcher chat.** The owner rejected it.
- **Separate top-level chats per feature.** The watchdog would cover each, but the owner would have to talk to all of them.
- **Waking the parent on every finished turn.** Simple and reliable, but it spends much subscription capacity on turns that carry nothing.
- **Blocking waits.** They hold running slots and can stop role threads from starting.
- **Watching feature orchestrators in the watchdog script.** It needs a new record model and handover paths. Reconsider if the rules prove unreliable.

## Consequences

- The owner sees one chat for all features of a request.
- Recovery of a feature orchestrator depends on the receiving chat following the rules, and a silent stop can take up to 30 minutes to notice.
- A feature orchestrator never gets wider permissions than the receiving chat, so a provider without a suitable mode is skipped for it. Role threads keep the existing permission policy.
- The watchdog's one-owner record and handover stay unchanged.
