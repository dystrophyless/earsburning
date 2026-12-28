# ADR 0028: The team merges its own changes behind automated gates

Status: Accepted. Issue #382. Narrows [ADR 0002](0002-markdown-orchestrator.md) (owner approval of the specification) and [ADR 0012](0012-designer-and-blind-design-critic.md) (owner approval of every design). Affects the approval steps of [ADR 0024](0024-telegram-bridge-to-bb.md).

## Context

The owner does not review pull requests and does not decide technical questions. Approvals given without reading add delay and no safety. The owner accepts that a bug can reach the live site with no person looking at it.

## Decision

The team merges when required checks, fresh QA and a fresh independent review all pass for the same commit. GitHub branch protection requires every check, and the merge names the reviewed commit. The owner decides only product questions, major design pictures, money, irreversible deletion and outward communication.

## Alternatives

- Keep owner approval: rejected, because it was not a real review.
- A repository merge command that checks the gates itself: rejected for now, because GitHub already enforces the checks and QA and review results stay model judgments either way.
- Run merging chats with unrestricted access: rejected, because one narrow permission exception is enough.

## Consequences

- QA and review verdicts are enforced by instructions, not code.
- The laptop needs a personal permission exception that only the owner adds.
- Every change, however small, costs a final review thread.
