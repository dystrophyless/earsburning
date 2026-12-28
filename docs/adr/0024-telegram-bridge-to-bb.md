# ADR 0024. Phone requests use a local Telegram bridge and a bb dispatch guard

Status: Superseded by [ADR 0032](0032-telegram-relay-to-ordinary-chats.md). Issue #317.

## Context

[ADR 0015](0015-remove-deterministic-graph.md) removed the previous phone runner. The owner still needs to start and steer managed work from the phone, under the same process as a chat on the computer, with limits that hold even when an agent starts threads directly.

## Decision

- A local Python process connects one allowed Telegram account to one bb chat session at a time. It runs on the owner's laptop and opens no inbound port.
- The session sends owner-facing text through an explicit report command. The bridge does not forward thread output, and takes Issue, PR and check facts from the watchdog record and GitHub.
- The bridge reconciles a request with those sources before it routes a message.
- External actions run at most once. Uncertain ones are reported, not retried. The exception is stopping work: commands that publish nothing repeat until termination is verified, and the request cannot end before that.
- A bb plugin enforces the role thread limit and automatic permission review at message dispatch. It serializes its decisions.
- Phone work is marked in the [watchdog](0021-orchestrator-watchdog.md) record. Only the bridge closes it, and replacements use providers with automatic review.

## Alternatives

- **Limits inside the bridge only.** Threads started directly with bb would not be limited.
- **Forwarding thread output.** It risks sending raw agent text and needs fragile parsing.
- **Ending a cancelled request after best-effort stops.** Recovery could restart cancelled work.
- **A hosted bot or exposing bb to the internet.** It adds infrastructure and a remote attack surface.
- **Restoring the deterministic graph.** It duplicates the Markdown process.

## Consequences

- The phone path works only while the laptop, bb and the bridge are running.
- The plugin is full-trust code installed on the owner's bb, and a fault in its hook can block messages.
- While termination cannot be verified, no new phone request starts.
- Antigravity is not used for phone work until bb offers it automatic review.
- Approval and merge rules still depend on agents following PROCESS.md.
