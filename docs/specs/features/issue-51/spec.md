## Goal

The orchestrator and engineering team run UI-required features where the design workflow requires a narrow, shared design-system component Dev step before page design approval. Today, the deterministic dispatch path blocks any non-Fast-Track Dev launch unless the full page plan and plan review pass already exist, creating a deadlock because that plan cannot be created until page design is approved. This change provides a dedicated, narrowly scoped pre-approval component-only dispatch path that unblocks missing shared-component work while preserving all normal planning, scope, hook, model-separation, verification, and delivery gates.

## Acceptance criteria

- [ ] A dedicated pre-approval dispatch path accepts an explicitly scoped component-only task without the full page plan or page plan review.
- [ ] Invalid or missing scope, page files, and unrelated file changes are rejected by deterministic checks, with regression tests.
- [ ] Normal page Dev and delivery still require their existing gates, with regression tests.
- [ ] Pre-approval component-only dispatch is rejected when the Issue has no specification or is not classified as requiring UI design.
- [ ] Pre-approval component-only dispatch rejects empty, duplicate, absolute, parent-traversal, wildcard, or workspace-escaping paths, and rejects files outside the allowed shared design-system component area, including Designer-owned artifacts, application code, planning and specification files, documentation outside design-system provenance, and sensitive workflow, policy, infrastructure, auth, billing, migration, or API contract files.
- [ ] A dispatched component-only Dev role remains subject to raw-launch blocking, role write guards restricted strictly to its declared allowed files, and the prohibition on committing and pushing.
- [ ] Wave verification rejects any change outside the declared component-only file scope and accepts valid in-scope changes when no page plan exists yet.
- [ ] Pre-approval component-only dispatch records the Dev author model, role identity, and declared allowed files in the Issue gate state so that QA and final review cannot share a model with a component-only Dev author.
- [ ] Pre-merge audit still fails when required page planning, current plan review, verified QA, verified final review, clean worktree, or model separation is missing after one or more component-only Dev runs.
- [ ] Workflow guidance documents how to invoke the pre-approval component-only dispatch path without advising raw launches or gate bypasses.

## Out of scope

- Changes to #50, its worktree, or its branch.
- Changes to application code, views, prototypes, screenshots, or design-system assets (components, tokens, or catalog entries).
- Adding paid affectUI items or automatic upstream component imports.
- Weakening, bypassing, or removing any existing planning, review, QA, model-separation, hook, or merge gate.
- Changing Fast Track, non-UI Standard Track, watchdog, or Telegram bridge behavior.

## Constraints

- Only free affectUI Classic ports (manual import with pinning and provenance) and custom shared design-system components are supported by the component-only workflow; page implementation still waits for approved UI design, full planning, and plan review.
- Component-only work runs on the same Issue and branch as the eventual page work so both ship together in one pull request.
- Deterministic validation must fail closed on missing, unreadable, malformed, or ambiguous scope definitions, paths, or gate state.
- Existing normal dispatch, wave verification, hook, and audit behavior for Fast Track, Standard Track, and post-approval Design/Full Track Issues must remain backward-compatible.
- All changes must pass existing role-policy validation, linting, workflow tests, unit tests, and precheck gates without introducing new external dependencies or paid services.
- Keep runtime ledgers, credentials, private paths, and raw logs out of commits and GitHub text.

Track: standard
UI class: none
Owner pictures: no
