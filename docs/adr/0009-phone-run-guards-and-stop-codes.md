# ADR 0009. Phone runs use per-turn spend guards, compact planning and fixed stop reason codes

Status: Proposed. Issue #286.

## Context

Phone-triggered graph runs stalled before reaching a PR. #51 ran out of budget at PM. #68 stopped at review. #88 spent $7.83 against a $3 limit, because a bb turn has no spend cap, and then failed on an unparseable PM reply. The graph checked the allowance only after a turn and treated parse errors as fatal. Stop notifications gave the owner a stage and outcome but no cause or cost. The managed graph is still used for the Telegram path, and existing runs and tests must keep their behavior.

## Decision

- `Budget` gains an optional per-turn minimum and an uncapped-turn maximum, both defaulting to 0.
- Agents declare `caps_spend`. Before each turn the graph refuses to start when the remaining allowance is below the minimum, or below the maximum for a provider that cannot cap its spend. ClaudeCli caps each call at the remaining allowance. An overrun stays terminal (`budget_exhausted`).
- The phone listener defaults to $5 and 1,000,000 tokens per run, with a $0.25 and 25,000-token per-turn minimum.
- Runs handed off from phone Intake carry `compact`. Compact mode allows at most 3 task cards with short goals, one repair turn per malformed PM reply, and at most 2 full PM passes.
- Intake asks the owner to split requests that are too large or touch infrastructure, using a fixed `SPLIT` prefix.
- Every stop maps through one pure function to a fixed set of 11 reason codes. The owner gets one templated stop message with the code, the Issue link and the per-stage budget.

## Alternatives

- **Apply the guards and compact mode to every run.** This changes non-phone behavior and breaks existing pinned tests and ledgers.
- **Make bb parse failures return a result instead of raising.** This changes the bb contract that existing tests pin.
- **Forward sanitized agent text as the reason.** Pattern checks cannot catch every secret, and the phone rules forbid free text.
- **Keep the run budget only.** This does not prevent #88-style overspend before the check.

## Consequences

- Phone runs stop earlier and more predictably. Some allowance is deliberately left unused when it cannot cover one turn.
- Large requests must be split by the owner before work starts.
- New graph stop reasons must be added to the reason-code mapping and its tests.
- Uncapped providers can still overrun by up to one turn. The guard limits this but cannot remove it.
