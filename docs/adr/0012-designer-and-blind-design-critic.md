# 0012. Designer and blind Design Critic roles

Status: Proposed

## Context

Plans marked `UI: required` must cite an owner-approved `ui-spec.md`, but no process role produced one, and design work was ad hoc. When an agent was simply asked to "critique the design", it behaved like Design QA. It checked UX and conformance, barely judged how the screens look, and anchored on the designer's own reasons when it saw them.

## Decision

- Add two Markdown-process roles, Designer and Design Critic. The design step runs after the owner approves the specification and before the plan.
- The Designer delivers the design as kept code: presentational views fed by props, mocks for every state, a development-only prototype entry where every state is reachable with `?state=`, and screenshots of every screen × state at desktop and mobile widths. Dev later wires these views to data and does not change their look.
- The Design Critic is adversarial. It covers every aspect, with the visual diagnosis first, and inspects the rendered screens itself. It is kept blind to the Designer's reasons by its inputs: `ui-spec.md` has no rationale section, the revision log records only feedback and change, the Designer's reasons go only to the orchestrator, and each Critic round is a fresh thread. The Critic returns `PASS`, `PASS WITH NOTES` or `BLOCK`. Two `BLOCK` rounds escalate to the owner, who alone approves the design.
- QA takes over the post-implementation design check with a written checklist and a side-by-side comparison with the approved screenshots. Small edits on existing components without layout change are `UI: minor` and skip the Designer and Critic.
- The new role keys live in the shared `.bb/roles.json`. `orchestrator/bb.py` validates the whole file and enforces Designer/Critic model separation on every route, like dev/qa and pm/consistency_review. It exposes only the legacy roles to the Python graph, which gets no design stage.

## Consequences

- UI work costs one Designer thread and at least one Critic thread before planning, plus committed screenshots.
- Approved views become the visual contract for Dev and QA. A data mismatch returns to the Designer and the owner instead of being fixed silently in code.
- The legacy graph and its `UI: none | UI: required` header are unchanged. `UI: minor` exists only in the Markdown process.
- Page archetypes with reference templates, a senior escalation designer, a token lint gate and baselines for existing screens are deferred to separate Issues.
