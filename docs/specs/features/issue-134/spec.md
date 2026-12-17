## Goal
The AI & Agent Systems Engineer runs the managed graph. In #129 all three PM turns passed on their own, but their combined summary was longer than 12000 characters. The graph escalated with "PM specification exceeds the storage limit" while both retries were still unused, so a recoverable run stopped and its budget was wasted. After this change, an oversized combined PM summary is sent back to PM with its measured length, using the existing shared retries and budget. Nothing is truncated or lost. Operators also get one strict, journal-based command that recovers that exact past escalation without resetting spend.

## Acceptance criteria
- [ ] At 12000 characters continue normally. Above it return to PM with measured length and concise correction guidance within remaining shared retries and budget. Never truncate or pass oversize output to review.
- [ ] Support explicit operator recovery of this exact prior overflow escalation via the existing journal, preserving charges, history and checks. Reject pending work, exhausted limits and unrelated escalations.
- [ ] Add offline regression tests for boundary, recovery, successful repair and exhaustion. Document recovery.
- [ ] When retries or budget run out, an oversized PM result ends in escalate or budget_exhausted. The reason includes the measured length, and the stored PM output, plan and tasks stay unchanged.
- [ ] A recovered run continues at the pm stage with the same retries, tokens, cost_usd, checks and earlier events, plus exactly one recovery event.
- [ ] Recovery is refused without any journal change when a pending node exists, including a PM claim saved after an earlier recovery. A repeated call on an already recovered journal with no pending node writes nothing.

## Out of scope
- Changing the 12000-character limit, the PM prompts or other stages' size limits.
- Hand-editing live ledgers, or recovering escalations for any reason other than the legacy PM overflow.
- UI, product code, CI and policy files.

## Constraints
- Change only orchestrator/ and operator docs under docs/agents/. Use role names only and no protected files.
- Measure the length on the unsliced combined PM summary in step(). Do this after the existing allowance and fatal checks and before the common summary slice, so no oversize text is ever stored or reviewed.
- Retries, tokens and USD come from the existing shared counters. They are never reset or refunded.
- Guidance stays under 500 characters. It contains only the length, the limit and generic shortening rules, with no raw output or secrets.
- Recovery uses the existing Journal API and adds a CLI subcommand that takes the issue number, in the same style as existing commands. Pending work is checked before idempotence.
- Tests are offline, use scripted agents and go in new files. Existing tests are read-only.
- Python 3.11+. Keep ruff, unittest, proof and node checks green.
