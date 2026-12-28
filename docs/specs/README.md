# Feature planning contract

The Feature Planner works in separate steps, one per orchestrator message: clarifying questions, specification, plan and tasks. See [the engineering process](../agents/PROCESS.md) and [the planner role](../agents/team/pm.md). The orchestrator saves each accepted reply under `docs/specs/features/issue-N/`. Keep private examples, chat text, credentials and operator notes out of all files.

1. **spec.md** has exactly four level-two headings: Goal, Acceptance criteria, Out of scope and Constraints. Goal names the user, problem and intended outcome. Acceptance criteria contains one independently testable checkbox per line. Preserve original checkboxes verbatim and include meaningful negative cases. Out of scope lists exclusions. Constraints captures common rules, compatibility and security and ends with `Track:` (`Track: fast`, `Track: standard` or `Track: full`), `UI class:` (`UI class: none`, `UI class: minor` or `UI class: required`) and `Owner pictures: yes|no`. The owner does not approve the specification; see the [request flow](../agents/PROCESS.md). On **Fast Track** (`Track: fast`: 1–3 files, `UI: none` or text-only `UI: minor`, no `infra/`, `auth`, `billing`, migrations, OpenAPI or `.bb/roles.json`), `plan.md` and `tasks.md` are skipped and a single Dev thread implements directly from `spec.md`.
2. **plan.md** starts with `UI: none`, `UI: minor` or `UI: required`, matching the specification's UI class. It explains the chosen approach, files, contracts, applicable state/security/performance invariants, a structured `Unproven` table (owner, verify-before, fallback), and verification. External CLI/API formats are recorded as sanitized raw samples in `docs/specs/features/issue-N/fixtures/` with `contracts.md`. Keep each Issue within the complexity budget (≤16 criteria, ≤6 Dev cards, ≤15 production files, ≤1,200 added production lines) or justify atomicity. For `UI: required`, the planner needs the absolute Issue worktree path and a `ui-spec.md` there with the standalone line `Status: Approved`. If either is missing, the planner stops without producing a plan or task cards. Significant decisions get an [ADR](../adr/README.md) in the same step.
3. **tasks.md** has one `### <task-id>` section per task with Goal, Files, Depends, Criteria, Contracts and Verification. Task files are disjoint across all cards, every criterion is covered, every wave stays importable, and external contracts link to fixtures rather than prose paraphrase. Prefer extending existing tests and a shared harness over isolated per-card mock files. For `UI: required`, task goals reference approved screen IDs and Dev cards exclude Designer-owned files. Up to three ready tasks run together.

## UI design

- `UI: none` covers changes with no UI impact.
- `UI: minor` covers **text, copy and typo edits only** inside existing components with zero visual or layout change. It skips design review and requires QA screenshots of the affected screens.
- `UI: required` covers **every visual or design change**, including icon swaps, colors, spacing, new screens, states, components or layout changes. The Designer uses the [UI spec template](ui-spec-template.md) for `docs/specs/features/issue-N/ui-spec.md` and saves rendered screenshots in `docs/specs/features/issue-N/design/screens/`. Only `Owner pictures: yes` asks the owner to approve the pictures; otherwise the orchestrator sets `Status: Approved` and records `Approved by: team` after the Design Critic passes (see [PROCESS.md](../agents/PROCESS.md)). The orchestrator commits the approved design to the Issue branch before asking for the plan.

The [Markdown lifecycle](../agents/PROCESS.md#design-step) defines the design step.

## Example

````markdown
## Goal
A reviewer can see whether a draft has been saved.
## Acceptance criteria
- [ ] Saving a valid draft returns its revision.
- [ ] An invalid draft leaves the previous revision unchanged.
## Out of scope
Sharing.
## Constraints
Keep the existing response format.
````

````markdown
UI: none
Validate before writing in drafts.py. Return the stored revision. Test both paths against a temporary store.
No ADR needed: the change stays inside the existing drafts module.
````

````markdown
### save
- Goal: Validate before writing in drafts.py and return the stored revision
- Files: drafts.py, test_drafts.py
- Depends: none
- Criteria: 1, 2
- Contracts: none
- Verification:
  - Existing evidence to reuse: test_drafts.py temporary store fixture
  - Failure or invariant to prove: invalid edit must not advance stored revision
  - Minimal behavioral scenario: save a valid draft, then reject an invalid edit against the temporary store
  - Real boundary / fixture required: real temporary SQLite/file store
````

## Delivery

The reviewer reads all three documents before Dev starts. Dev reads the specification, the plan and its own card. QA checks every criterion in `spec.md` against the change. Clean content of keys, private paths, personal addresses, private conversation text and account names before each publication: every Issue write or comment, every branch push (files, screenshots and commit messages) and the PR title or body. Checking only before merge is too late. Inspect the specification diff in the PR and verify CI as part of the [merge rule](../agents/PROCESS.md). Only submit public-safe requests to this process.
