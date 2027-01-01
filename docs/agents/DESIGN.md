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
   (`issue-N/<slug>`) before page approval using the dedicated pre-approval
   dispatch path (never a raw launch or gate bypass):
   ```sh
   python -B -m orchestrator dispatch dev --issue N --component-only --component-kind <affect|custom> --component <slug> --task <slug> --files <paths>
   python -B -m orchestrator gate verify-wave --issue N --component-only --tasks <slug>
   python -B -m orchestrator dispatch record --issue N --thread <tid> --verdict DONE
   ```
   - `dev-critical` is also accepted. `--files` is repeatable or
     comma-separated and must list exact repository-relative POSIX paths inside
     the component allowlist (empty, duplicate, absolute, traversal, wildcard,
     Windows-alias, symlink-escape and out-of-scope paths are rejected).
   - **Preconditions:** `spec.md` must declare exactly one `Track: full` and
     one `UI class: required`, with no `plan.md` or `tasks.md`. `ui-spec.md` may
     be absent or a regular readable UTF-8 draft without a standalone
     `Status: Approved` line (included in the prompt read-only when present).
     Start from a clean worktree. If design paused with edits, either checkpoint
     them without granting design approval, or stash only the Designer-owned
     paths with a unique Issue label (`git stash push -u -m "issue-N-design-wip"
     -- <paths>`) and immediately record the exact stash object ID
     (`git rev-parse stash@{0}`).
   - **Registered bb environment and checkout-independent lookup:** A ready
     registered bb environment must exist for the dispatch project
     (`BB_PROJECT_ID`), local host (`BB_DATA_DIR/host-id`) and canonical Issue
     worktree root. Dispatch resolves it via bounded paginated `bb environment
     list`, confirms it with `bb environment show` and passes its ID to
     `bb thread spawn --environment <id>`. Configured hooks
     (`.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json`)
     resolve component runs and unclassified managed identities with one bounded
     `bb thread show <BB_THREAD_ID> --json` call, joining thread, project,
     environment, local host and canonical Git root to read
     `.runtime/gates/issue-N.json` in the registered worktree regardless of the
     hook process directory, payload `cwd` or target path. Ordinary bb threads
     with no local ledger row also make one bounded `bb thread show` call on
     guarded operations (writes, commits, pushes, thread changes and Stop) and
     fail closed if the lookup fails.
   - **Active ledger authorization and local boundary:** Only a single valid
     `active` ledger row grants writes, restricted strictly to its declared
     `allowed_files` (foreign directories, foreign targets and Codex moves with
     either endpoint out of scope are denied). `done`, `retired`, `invalid`,
     missing status, `readonly` and `INVALID` verdict deny writes. Raw
     launches, commits, pushes and `bb thread` mutations (`update`,
     `regenerate-title`, `edit-message`, `archive`, `delete`) stay blocked. An
     unknown spawn outcome keeps its pending reservation for reconciliation; a
     known child with mismatched metadata is recorded read-only as `invalid`
     and blocks overlapping dispatches until replaced with
     `--replace-thread <tid>` on a clean worktree before planning starts (note:
     a child placed in the wrong project by `bb` still fails audit after
     replacement). Hooks guard direct supported tools while wave verification
     catches indirect writes; hostile same-user execution remains outside the
     local authorization boundary.
   - **Mandatory component and catalog outputs:** Dedicated assets must be
     absent at both the frozen baseline (normally `origin/main`) and dispatch
     `HEAD`; affect slugs must be unpinned at both commits. Reserved shared
     paths (`affect-theme.css`, `affect-theme.test.mjs`, `affect-registry.css`)
     are affect-only regardless of slug. Dev leaves Designer-owned files
     untouched and keeps every existing line of shared files.
     - For a free affectUI Classic item (`affect`): required outputs under
       `design-system/` are `scripts/affect-registry.mjs` (`PINNED`),
       `affect/source/<slug>.json`, `src/ui/affect/<slug>.tsx`,
       `affect/registry.lock.json`, `src/styles/affect-registry.css`,
       `affect/README.md`, `src/catalog/Catalog.tsx` and `verify_affect.py`;
       optional outputs are wrapper `src/ui/<Pascal>.tsx` (required by
       `src/ui/index.ts`), `src/styles/<slug>.css` (required by
       `src/styles/index.css`), `src/styles/affect-theme.css` (required by
       `tests/affect-theme.test.mjs`) and `tests/<slug>.test.mjs`. Insert the
       new `"<slug>"` **immediately before `"badge"`** in `PINNED` so
       `"badge"` remains the last entry: `affect-import.mjs` writes
       `affect/registry.lock.json` `items` in `PINNED` order,
       `tests/affect-port.test.mjs` asserts `items` names match `PINNED`, and
       `tests/affect-transform.test.mjs` re-imports `"badge"` and asserts
       `updated.items.slice(0, -1)` matches `previous.items.slice(0, -1)` while
       `updated.items.at(-1).upstreamSha256` changes (appending after `"badge"`
       breaks existing verification). Every added theme rule must confine its
       selector to the component's own prefix or descendants (no sibling
       `+`/`~` of the component itself, `:not()`/`:has()` anchoring, escapes,
       nested rules, or `@` rules other than `@keyframes <prefix>`;
       `:is()`/`:where()` require every branch confined). The added
       `affect/README.md` provenance row must match the lock entry's `style`,
       `url`, `upstreamSha256` and `retrieved`. Import manually with
       `npm run affect:import -- <item>`.
     - For a custom component (`custom`): required outputs under
       `design-system/` are `src/ui/<Pascal>.tsx` (using project tokens) and
       `src/catalog/Catalog.tsx`; optional outputs are `src/ui/index.ts`,
       `src/styles/<slug>.css` (required by `src/styles/index.css`) and
       `tests/<slug>.test.mjs`.
     - **Catalog and affect lock preservation:** In `src/catalog/Catalog.tsx`,
       add exactly one balanced `RegistrySpecimen` (`name="<slug>"`, affect) or
       `Specimen` (custom) inside the real `function Components` JSX before
       `<Specimen title="Hand-built">`, rendering the imported component as an
       uppercase JSX tag not shadowed or referenced in expression code. A new
       `Catalog.tsx` import must be its own single line (adding a name to an
       existing multi-line `../ui` import is rejected). For affect ports,
       `affect/registry.lock.json` must preserve identical top-level keys and
       values outside `items`, reject duplicate object keys, duplicate item
       names and malformed JSON, and leave the exact same ordered array of
       complete retained entries (provenance, hashes, retrieval dates and
       metadata) when the one new item is removed.
   - **Verification and completion receipts:** During Dev self-check and QA,
     run `npm test`, `npm run build` and `npm run verify` from `design-system/`
     for both kinds, plus `npm run affect:check` for affectUI Classic ports.
     The offline browser equality check is
     `npm run build && python verify_affect.py` (`npm run verify` runs both
     `verify.py` and `verify_affect.py` against `dist/` on loopback and
     requires Playwright Chromium with `channel="chrome"`). The component wave
     runs targeted Node tests from `design-system/` (plus offline
     `npm run affect:check` and four-way equality across `PINNED`, lock names,
     Python `REGISTRY` keys and catalog `RegistrySpecimen` names for ports),
     then rechecks scope, outputs and byte snapshots after tests. A passing
     wave stores an atomic completion receipt bound to the selected thread IDs,
     `scope_digest`, dispatch `HEAD`, sorted unique in-scope `files` covering
     all required outputs, and worktree snapshot; a failed recheck clears only
     earlier receipts on the requested active runs (leaving `done`, `retired`
     and `invalid` history receipts untouched). `dispatch record --verdict DONE`
     requires that matching receipt plus a fresh corroborated `bb thread show`
     response with
     `status: "idle"` and `archivedAt` equal to `null` or a positive integer
     timestamp, and records `verdict: "DONE"` and `status: "done"` together to
     revoke writes immediately.
   - Commit the verified component-only change to the Issue branch with `#N`.
     If Designer WIP was stashed, restore the recorded entry with
     `git stash apply --index <object-id>` (never bare `stash@{0}`, which
     shifts if another worktree adds a stash). If restoration conflicts, retain
     the stash and pause before resuming design.
4. **Resume design:** Send the same Designer thread the new component's
   location and API so it resumes the affected design, uses the component in
   the prototype, and proceeds through the usual Design Critic review and
   [Design pictures](#design-pictures) step.
5. **Single PR and delivery gates:** The component and the page ship together
   in the same PR. Component history permanently blocks Fast Track
   reclassification. Page implementation and `gate audit-run --issue N` still
   require approved `ui-spec.md`, full page planning (`plan.md`, `tasks.md`),
   current plan review, verified QA, verified final review, a clean worktree,
   valid completion receipts for `done` runs and reviewer model separation
   (excluding active, done, retired and invalid component author models).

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
