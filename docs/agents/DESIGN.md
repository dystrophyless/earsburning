# Design workflow

This module holds the UI classes, design picture approval rules, blind Design
Critic inputs and component-request rules referenced from
[PROCESS.md](PROCESS.md#design-step).

## UI classes

- **`UI: none`** covers work with no UI change.
- **`UI: minor`** covers **text, copy and typo edits only** inside existing
  components with zero visual or layout change (such as renaming a button label
  or fixing wording). It skips the Designer and Design Critic. QA applies the
  [design checklist](design-checklist.md) to the affected screens and attaches
  screenshots.
- **`UI: required`** covers **every visual or design change** — including icon
  swaps, colors, spacing, typography, new screens, states, components or any
  layout change. It always runs the [Designer and blind Design Critic](#design-step).

## Design pictures

- `Owner pictures: yes` means a new screen, or a redesign that changes an
  existing screen's layout or main flow. Otherwise it is `no`.
- The Designer and Design Critic still run for every `UI: required` change.
- With `no`, the orchestrator sets `Status: Approved` after the Critic passes
  and records `Approved by: team`.
- If the screenshots show a layout or flow change after all, treat it as `yes`.
  The same rule covers [design changes during Dev or QA](#design-changes-during-dev-or-qa).

## Design step

1. Launch the Designer (`team/designer.md`) in the Issue worktree with the
   specification. The Designer delivers presentational views, mock states, the
   live prototype, rendered screenshots and a UI spec based on the
   [template](../specs/ui-spec-template.md). If existing design-system
   components cannot meet a requirement, the Designer pauses and sends
   `COMPONENT REQUEST` (see
   [Component requests during design](#component-requests-during-design)).
2. After the Designer's self-check and report, launch a fresh Design Critic
   (`team/design-critic.md`) with only the
   [allowed inputs](#design-critic-inputs). On the first `BLOCK`, send only the
   Critic's findings back to the same Designer thread. After the fixes, launch
   a new Critic thread. A second `BLOCK` follows
   [When the team is stuck](VERIFICATION.md#when-the-team-is-stuck) and ends
   Critic review for this design. There is no third Critic round.
3. After `PASS` or `PASS WITH NOTES`, apply [Design pictures](#design-pictures).
   For `Owner pictures: yes` (or if screenshots show a layout or main-flow
   change), ask the owner to approve the live prototype and rendered
   screenshots. For minor copy or polish edits, send the requested revisions to
   the same Designer thread. If the owner is unsatisfied with the standard
   `designer` output, requests a redesign, or explicitly asks for the senior
   designer, escalate to **`designer_senior`** (`python -B -m orchestrator
   dispatch designer-senior --issue N`, primary `claude-opus-5-6 medium`)
   instead of looping on `designer` (the owner may also request
   `designer-senior` upfront in chat). `design_critic` automatically avoids
   `designer_senior`'s model. If the owner explicitly requests a specific
   model/level in computer chat, `orchestrator dispatch` also accepts
   `--owner-model <provider>/<model>:<reasoning>` (computer-chat explicit owner
   request only — never autonomous, never triggered by words marked as from
   Telegram, preserving chronological `author != subsequent reviewer`
   separation so an author override may reuse an earlier critic's model as long
   as a distinct critic model remains available for the next review, and always
   recorded in the PR body). The Designer adds one row per revision round with
   the round, date, owner feedback and change made. For `Owner pictures: no`,
   skip showing the owner.
4. Set the standalone line `Status: Approved` and fill in the approval block in
   `ui-spec.md` with `Approved by: owner` (for `Owner pictures: yes`, once the
   owner has approved the pictures) or `Approved by: team` (for
   `Owner pictures: no`, after the Critic passes). The Designer and Design
   Critic never mark it approved. Commit the approved UI spec, views,
   prototype, mocks and screenshots to the Issue branch before sending the plan
   step.

## Component requests during design

When the Designer pauses with `COMPONENT REQUEST` because existing
design-system components cannot support a required screen behavior:

1. Review the request: screen, affected state, required behavior, why existing
   components fall short, and either a direct link to a free affectUI Classic
   catalog item or a custom-component proposal.
2. **Gate:**
   - Paid affectUI items and automatic imports are out of scope.
   - A custom component (when no suitable free affectUI Classic item exists)
     needs no owner approval.
   - If the request is declined or cannot be fulfilled, follow
     [When the team is stuck](VERIFICATION.md#when-the-team-is-stuck).
3. **Component-only step before page approval:** For a request that proceeds,
   assign a component-only Dev task in the **same Issue and branch**
   (`issue-N/<slug>`) before page approval:
   - For a free affectUI Classic item, Dev pins it in
     `design-system/scripts/affect-registry.mjs`, imports it manually with
     `npm run affect:import -- <item>`, adds any needed theme patches and
     adapter/export, and updates provenance in `design-system/affect/README.md`.
   - For a custom component, Dev implements it in `design-system/src` using
     project tokens.
   - The component must meet the project's existing design-system requirements
     for provenance, licensing, accessibility, light and dark themes, catalog
     coverage and verification (`npm test`, `npm run build`, `npm run verify`,
     plus `npm run affect:check` for affectUI ports). Dev leaves Designer-owned
     files untouched.
   - Commit the component-only change to the Issue branch with `#N`.
4. **Resume design:** Send the same Designer thread the new component's
   location and API so it resumes the affected design, uses the component in
   the prototype, and proceeds through the usual Design Critic review and
   [Design pictures](#design-pictures) step.
5. **Single PR:** The component and the page ship together in the same PR. Page
   implementation still waits for the usual Design Critic review and approved
   `ui-spec.md`.

## Design Critic inputs

Before each Critic round, check the UI spec's revision log for rationale.
Return any row that contains rationale to the Designer for correction before
launching the Critic. The Designer keeps reasons in its report to the
orchestrator.

Send only the path to the specification, the path to the current UI spec, the
screenshots folder, live prototype URLs, any owner decisions quoted verbatim,
and the previous Critic's findings from round 2 onward. The Critic reads the
design-system sources and existing screens directly in the worktree. Never send
the Designer's reply, an excerpt, the Designer's thread ID or link, or any
rationale, including paraphrased reasons.

```text
Read docs/agents/team/design-critic.md and act only as that role.
Issue #N. Round <number>.
Specification: docs/specs/features/issue-N/spec.md
UI spec: docs/specs/features/issue-N/ui-spec.md
Screenshots: docs/specs/features/issue-N/design/screens/
Live prototype URLs: <list>
Owner decisions: <verbatim decisions, if any>
Previous Critic findings: <findings only, from round 2 onward>
```

## Planner messages

Every plan, tasks and revise message includes the absolute Issue worktree path
and the artifact paths inside it. The planner reads from that worktree. For
`UI: required`, send these messages only after the approved design commit
(`Approved by: owner` or `Approved by: team`) exists on the Issue branch. For
the other classes, the UI spec and screenshots may be absent.

```text
Step: <plan | tasks | revise>.
Worktree: <absolute path>.
Read <worktree>/docs/specs/features/issue-N/spec.md,
<worktree>/docs/specs/features/issue-N/ui-spec.md and
<worktree>/docs/specs/features/issue-N/design/screens/.
```

## Design changes during Dev or QA

When real data cannot fit an approved view, Dev stops the affected task and
reports `DESIGN CHANGE NEEDED` with the reason. The orchestrator returns the
report to the same Designer thread (or escalates to `designer_senior` if the
owner requests a redesign or is unsatisfied with the standard Designer result)
and runs Design Critic review. Follow the
same path if a QA finding requires a design change. Apply
[Design pictures](#design-pictures): ask the owner to approve the revised
prototype and screenshots only for `Owner pictures: yes` (or if the change
alters layout or main flow); otherwise record `Approved by: team`. Commit the
revised design before resuming Dev. If the approved change affects the plan or
task cards, use the planner's revise step before resuming Dev.
