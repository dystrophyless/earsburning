# ADR 0029: Agents spend by estimate on a prepaid development key

Status: Proposed. Issue #382. Supersedes [ADR 0027](0027-provider-capped-keys-for-agents.md).

## Context

ADR 0027 gave agents a key with a daily provider limit, and a local command that stopped a task at its cap. The owner rejected spending limits: no daily limit, no reset and no cap that stops work. The owner still wants to decide on larger sums.

## Decision

Agents use only a separate development key on a prepaid balance without automatic top-up. They estimate the whole task, proceed up to 1 USD and ask once above that. They ask once more before the real cost passes both the estimate and 1 USD. Nothing cuts off a running request or task. The local command and the key's daily limit are removed. Saving paid results stays. Production credentials and other paid services stay out of agents' reach, and adding money or a service is the owner's decision.

## Alternatives

- Keep the limits of ADR 0027: rejected by the owner.
- Keep the command for estimates only: rejected, because a written rule is enough without a limit to enforce.

## Consequences

- The estimate and the question are followed by instruction, not enforced by code.
- The prepaid balance is the only hard bound, and a runaway script can use all of it.
- When the balance runs out, paid calls are refused until the owner adds money.
