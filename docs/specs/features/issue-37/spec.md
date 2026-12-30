## Goal
A chat that needs a second opinion can directly start an advisor thread: a separate bb thread that only studies a question and proposes a solution. Today the command hook treats that launch as a raw role launch and blocks it, so it cannot be started without going around the hook. After this change, a direct launch titled `advisor: <topic>` is allowed, while raw role launches stay blocked and the process rules say what an advisor thread may and may not do.

## Acceptance criteria
- [ ] The hook allows a direct thread launch whose single title starts with `advisor: `, for all three providers, through the same launch commands it already guards.
- [ ] A launch without that exact prefix stays blocked as before, including a role title such as `#1 qa`, a repeated title option and a missing title.
- [ ] The process rules say what an advisor thread is: started only when the owner asks, titled `advisor: <topic>`, answers a question, edits no files, spawns nothing, and its answer is never a role verdict or an owner approval.

## Out of scope
- Enforcing read-only access for advisor threads.
- Any change to role dispatch.
- Any change to the merge gate.

## Constraints
- The `advisor: ` prefix is matched exactly, including its case, the colon and the space after it.
- Every other launch that the hook allows or blocks today behaves the same, including feature orchestrator launches titled `feature: `.
- The limits on advisor threads (no file edits, no spawning) are process rules only. The hook does not enforce them.
- An advisor thread does not replace any role, review or check in the process.

Track: fast
UI class: none
Owner pictures: no
