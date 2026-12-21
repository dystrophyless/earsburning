# ADR 0021. A script watchdog recovers stalled orchestrator chats

Status: Proposed. Issue #344.

## Context

[ADR 0002](0002-markdown-orchestrator.md) keeps routing and retries as written rules, and [ADR 0015](0015-remove-deterministic-graph.md) limits `orchestrator/` to role tools. A rule cannot act when the chat that should follow it has failed. bb retries only Codex and Claude turns, and a Gemini quota limit ends as a successful turn. Live checks showed that a script automation on the owner's machine can start threads, move children and send notifications.

## Decision

- A script automation checks explicitly marked main chats every 5 minutes. It waits, resumes once or starts a replacement.
- The same code tells orchestrators when to wait or switch a role thread.
- A local, ignored record names the one chat allowed to act for each piece of work.
- The tool does not run roles, choose tasks, publish or merge. Managed work still follows ADR 0002.

This narrows ADR 0002 for failure handling and ADR 0015 for what `orchestrator/` holds.

## Alternatives

- **Instructions only.** They cannot run when the orchestrator has failed.
- **bb provider retry only.** It misses Gemini, long resets and other failures.
- **A scheduled agent.** It costs tokens on every check and can hit the same limit.
- **Restoring the deterministic graph.** It is far more than recovery needs.
- **Archiving the replaced chat.** It hides the conversation and the pointer from the owner.

## Consequences

- Work continues without the owner while bb and the laptop are on.
- Ownership relies on orchestrators following `mark` and `check`.
- Gemini detection depends on the warning's wording.
- The main checkout must be kept current for fixes to apply.
