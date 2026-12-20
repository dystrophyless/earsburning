## Goal
When the owner asks for a feature with a user interface, the earsburning process currently has no Designer and no Design Critic. A plan marked `UI: required` stops unless the owner has approved `docs/specs/features/issue-N/ui-spec.md`, and no process step says who produces that file. Design work has therefore been ad hoc. An unguided "design critic" run tends to turn into a Design QA or UX checklist pass. It anchors on the designer's own reasons and barely judges how the screens look.

After this change, the managed process has two formal roles, each with its own role file and model policy:
- **Designer.** After the specification is approved, the Designer delivers a finished design in real, kept code. That is presentational views, mock data for every state, a prototype where every state can be reached, rendered screenshots and a `ui-spec.md` built from a fixed template.
- **Design Critic.** An adversarial reviewer that judges the design in every respect, starting with the visual UI. It inspects the rendered screens itself, never receives the Designer's reasons, and checks fixes live in later rounds.

The owner approves the design before planning starts. Dev only connects the approved views to logic and data. QA checks that the result looks like the approved screenshots, using a written design checklist. `PROCESS.md` also explains why every other role that exists in the project is not a process role.

## Acceptance criteria
- [ ] A Designer role file exists in the role folder. It defines the Designer's inputs (the approved specification, `DESIGN.md`, the design-system sources and the existing app screens), its outputs, its self-check, how it handles revisions, and what it must never do.
- [ ] A Design Critic role file exists in the role folder. It requires a visual diagnosis first: composition, proportions, hierarchy, typography, density and whitespace, competing elements, generic look, and consistency with the strongest existing screens. Each finding has a concrete fix inside the design system.
- [ ] The Design Critic role file also requires review of flow and states, copy, responsive behavior at the documented widths, accessibility and design-system compliance. It states that the Critic is adversarial and is not a checklist-conformance (Design QA) pass.
- [ ] The Design Critic role file requires the Critic to open the rendered screenshots and the live prototype itself. In rounds after the first, it re-verifies each earlier finding on the live prototype and not from any Designer report.
- [ ] The Design Critic returns exactly one verdict, `PASS`, `PASS WITH NOTES` or `BLOCK`, followed by findings ranked by severity. Each finding names the screen, the state and the screenshot.
- [ ] The documented inputs for the Design Critic are listed: the approved specification, `ui-spec.md`, the screenshots, the prototype address, the design-system documents and existing screens, the owner's stated decisions, and its own earlier findings. The list excludes the Designer's report, the Designer's thread and any rationale.
- [ ] The `ui-spec.md` template has no section for rationale, justification or reasoning. Its revision log records only the owner's feedback and the change made.
- [ ] The Designer role file says that the Designer's reasons go only in its report to the orchestrator, never in `ui-spec.md`, code comments or the revision log. `PROCESS.md` forbids the orchestrator from passing that report or the Designer's thread to the Design Critic.
- [ ] A `ui-spec.md` template exists. Its sections are: a status line, a screens table (route, layout, purpose), per-screen layout regions that name existing components, an exact copy table, a state table giving the real-page trigger and prototype state key for each state, interactions, responsive notes, test hooks, components (a new component only with a justification of need), a typed props contract for each view, open questions, a revision log and an approval block.
- [ ] The template keeps a single line `Status: Approved` as the approved form. The existing design-readiness check still accepts a filled template.
- [ ] The Designer builds each screen as a presentational view that takes props and renders markup. A view does no data fetching and does not read the URL. Views use only existing design-system components and tokens. Every state has mock data.
- [ ] A prototype entry point in the development build of the app renders each designed screen in each state, selected by a `state` query parameter.
- [ ] The production build does not contain or serve the prototype entry point.
- [ ] One documented command renders every screen × state at a desktop width and a mobile width into `docs/specs/features/issue-N/design/screens/`. It exits non-zero if a listed state cannot be rendered.
- [ ] The Designer role file requires a self-check before every report: build, existing design-system checks, screenshots of every screen × state × width, and a pass against the design checklist. The Designer reports only when the self-check is clean or when it lists what it could not resolve.
- [ ] `PROCESS.md` places the design step after the owner approves the specification and before the plan step: Designer, then a fresh Design Critic, then Designer revisions, then the owner's review of the live prototype and screenshots, then approval.
- [ ] A Design Critic `BLOCK` returns only its findings to the same Designer thread. A new Critic thread then re-reviews. A second `BLOCK` goes to the owner, never to a third Critic round.
- [ ] Only the orchestrator writes `Status: Approved`, and only after the owner's explicit approval. The Designer and the Critic never mark the design approved.
- [ ] Owner revision requests go to the same Designer thread, and each round adds one row to the revision log.
- [ ] The planner's specification step states a proposed UI class in Constraints: `UI: none`, `UI: minor` or `UI: required`. The owner's approval of the specification confirms the class.
- [ ] `UI: minor` is defined as small edits that use existing components without changing the layout, such as copy, a label or an icon swap. It skips the Designer and Critic and still requires QA screenshots of the affected screens.
- [ ] A change that adds a screen, a state, a component or a layout change cannot be classed `UI: minor`. The reviewer treats such a misclassification as a blocker.
- [ ] A `UI: required` plan step without an Approved `ui-spec.md` stops and produces no plan or task cards.
- [ ] The reviewer blocks task cards for a `UI: required` feature when `ui-spec.md` is not Approved.
- [ ] Task cards for a `UI: required` feature reference the approved screen IDs. No Dev task card lists a Designer-owned view, mock or prototype file.
- [ ] The Dev role file forbids changing the look of an approved view. When real data cannot fit the approved design, Dev stops and reports instead of changing the view, and `PROCESS.md` routes that report back to the Designer and the owner.
- [ ] A written design checklist exists. QA's role file requires it for every `UI: required` and `UI: minor` change: render the implemented screens in every reachable state at both widths, compare them side by side with the approved screenshots, and report each difference with a `file:line` fix.
- [ ] A visible difference from the approved screenshots that the owner did not approve is a QA `FAIL`.
- [ ] `.bb/roles.json` has keys for the Designer and the Design Critic, each with provider, model, reasoning level and a fallback on the other provider, matching the models in Constraints.
- [ ] A role policy in which the Designer and the Design Critic share a model on any primary or fallback route is rejected, with an error that names both roles.
- [ ] The existing dev/qa and pm/consistency_review separation checks still reject a shared model.
- [ ] A role policy whose digest does not match the pinned value is still rejected.
- [ ] The legacy Python graph runs with the extended policy. Its offline proof, unit tests and lint commands from `AGENTS.md` pass. Its plan header still accepts only `UI: none` and `UI: required`, and it gains no design stage.
- [ ] The `PROCESS.md` roles table lists the Designer and the Design Critic: file, model key and which files each role may edit.
- [ ] A second table in `PROCESS.md` lists every other role that exists in the project and gives the reason it is not a process role (a manual skill, the legacy graph, or covered by Reviewer or QA). The roles are intake, incident, the gstack CEO, engineering and design plan reviews, Design QA, and red-team QA.
- [ ] The bb checkout instructions and the eb-workflow skill describe the design step and the new model keys consistently with `PROCESS.md`.
- [ ] The bb checkout instructions allow the Designer, as well as Dev, to edit files, limited to its design files.
- [ ] No repository file added or changed by this work names the owner's other project, or links or copies its private details.

## Out of scope
- Page archetypes with live reference templates, a decision tree and a NEW-ARCHETYPE stop. Proposed follow-up Issue.
- A senior escalation designer for a new archetype or after the owner rejects the same point twice. Until then, escalation goes to the owner. Proposed follow-up Issue, together with archetypes.
- A design-token lint gate for raw colors, sizes and radii in app code. Proposed follow-up Issue.
- Approved screenshot baselines for screens that already exist and were designed before this change. Proposed follow-up Issue.
- Formalizing red-team QA, the gstack plan reviews or a separate Design QA/UX role as process roles.
- Redesigning any existing screen, or changing `DESIGN.md` tokens or design-system components.
- A design stage, or `UI: minor`, in the legacy Python graph.
- The pending model change for the reviewer and Dev. This change does not alter those entries.

## Constraints
- Approved models. Separation must hold on every primary and fallback route.
  - Designer (`designer`): `claude-code` `claude-opus-5-5`, reasoning `medium`. Fallback: `codex` `gpt-6.2-astra`, reasoning `medium`.
  - Design Critic (`design_critic`): `codex` `gpt-6.3-astra`, reasoning `high`. Fallback: `claude-code` `claude-sonnet-5-5`, reasoning `high`.
  - The Designer and Critic model sets do not overlap. Both use providers the policy validator already accepts, so they do not depend on the pending `acp-antigravity` provider.
- The pending roles.json change touches the same file and pinned digest. Whichever change merges second must rebase, re-pin the digest and keep every separation pair valid. The new entries must not change the existing `pm`, `dev`, `qa`, `consistency_review`, `intake` or `incident` entries.
- The Design Critic is read-only and keeps its own screenshots outside the repository. The Designer edits only its view, mock, prototype, screenshot and `ui-spec.md` files in the Issue worktree. Neither role commits, pushes, spawns threads or contacts GitHub.
- Every Design Critic review runs in a fresh thread. It never continues a Designer thread or a previous Critic thread.
- Prototype and screenshot rendering run locally on fixed mock data. They never contact a real source, a third-party host or production, and never post anything.
- The prototype must be absent from production builds.
- Views and prototypes use only existing design-system components and tokens. A new component needs a ui-spec entry that justifies the need.
- Keep the existing `Status: Approved` line format and the existing planning contract headings. The specification still has exactly four headings.
- Repository files use role names only. Keep private conversation text, credentials and raw tool logs out of commits, Issues and PRs.
