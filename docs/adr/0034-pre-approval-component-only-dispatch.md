# ADR 0034. Pre-approval component-only dispatch for shared design-system components

Status: Proposed. Issue #51.

## Context

The design workflow needs a scoped shared-component task in the same Issue branch before page approval. Existing non-Fast-Track Dev dispatch requires the page plan, task cards, and a verified plan-review pass. The planner needs approved page designs to produce that plan.

The configured Codex and Antigravity hooks load from the process checkout. A component run’s ledger remains in its assigned Issue worktree even if a later hook starts elsewhere. Installed bb 0.52.1 can resolve the executing thread’s registered environment and worktree from its thread ID.

The catalog route renders `Components`. The affectUI checks verify registry membership and generated output, but a format-valid change to retained lock provenance can pass those checks.

## Decision

1. Extend existing Dev dispatch with a component-only pre-approval mode for Full Track, UI-required Issues. Component history keeps the full page planning and review gates mandatory. The component and page use one Issue branch and PR.
2. Bind a component launch to one registered local bb environment. Hooks use the executing thread’s production `BB_THREAD_ID` and the bb environment binding to locate its Issue worktree ledger independently of the checkout executing the hook. The ledger grants exact paths to a unique active run. Resolve both sides of patch moves against the authorizing root. Unresolved managed identity fails closed on guarded operations. Preserve established local legacy role authorization and explicit non-bb scope.
3. Require new dedicated assets at the baseline and dispatch `HEAD`. Reserve shared paths independently of slug matching. Require a specimen inside the actual `Components` function for both kinds. For an affect port, permit only the new item in the lock and preserve every retained entry and all other top-level metadata. Keep offline import checks, four-way name equality, and the full browser verification.
4. Reserve scope through pending and active states. Bind successful wave verification to the exact run and checked snapshot. `DONE` requires current evidence and freshly corroborated bb identity and completion. Atomically revoke write authorization on completion. Confirmed replacement cleanup also revokes the old authorization. Preserve all author history for model separation.
5. Keep full Dev and QA verification and the existing page delivery gates. Draft PR CI and fresh independent QA and final review inspect the pushed diff.

## Alternatives

- Looking only beside the running hook or proposed target leaves a component child unidentified in another checkout.
- A custom environment marker would require a supported spawn mechanism. The installed CLI supplies thread identity and registered environment metadata.
- Filename-only authorization treats different worktrees as the same target. Broad filename patterns also allow unrelated shared assets.
- Registry name equality misses modifications to retained objects and top-level metadata. A nonempty diff or idle thread alone leaves required outputs and verification unproven.

## Consequences

The component step can proceed before page planning, and current hook installations can enforce scope from another checkout. Guarded calls needing checkout-independent identity depend on the local bb lookup. A failed lookup stops the guarded operation until identity can be confirmed. The scope digest and mutable bb title are consistency evidence within the local same-user boundary. The checked commit and external review remain the delivery backstop.
