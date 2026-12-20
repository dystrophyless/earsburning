# Feature planning contract

The Feature Planner works in separate steps, one per orchestrator message: clarifying questions, specification, plan and tasks. See [the engineering process](../agents/PROCESS.md) and [the planner role](../agents/team/pm.md). The orchestrator saves each accepted reply under `docs/specs/features/issue-N/`. Keep private examples, chat text, credentials and operator notes out of all files.

1. **spec.md** has exactly four level-two headings: Goal, Acceptance criteria, Out of scope and Constraints. Goal names the user, problem and intended outcome. Acceptance criteria contains one independently testable checkbox per line. Preserve original checkboxes verbatim and include meaningful negative cases. Out of scope lists exclusions. Constraints captures common rules, compatibility and security and ends with the proposed track (`Track: fast`, `Track: standard` or `Track: full`) and UI class (`UI class: none`, `UI class: minor` or `UI class: required`). The owner's approval confirms both before the Issue is created. On **Fast Track** (`Track: fast`: 1–3 files, `UI: none` or text-only `UI: minor`, no `infra/`, `auth`, `billing`, migrations, OpenAPI or `.bb/roles.json`), `plan.md` and `tasks.md` are skipped and a single Dev thread implements directly from `spec.md`.
2. **plan.md** starts with `UI: none`, `UI: minor` or `UI: required`, matching the approved class. It explains the chosen approach, files, contracts, risks and verification. For `UI: required`, the planner needs the absolute Issue worktree path and a `ui-spec.md` there with the standalone line `Status: Approved`. If either is missing, the planner stops without producing a plan or task cards. Significant decisions get an [ADR](../adr/README.md) in the same step.
3. **tasks.md** has one `### <task-id>` section per task with Goal, Files, Depends, Criteria and Tests. Files are disjoint and every criterion is covered. For `UI: required`, task goals reference approved screen IDs and Dev cards exclude Designer-owned files. Up to three ready tasks run together.

## UI design

- `UI: none` covers changes with no UI impact.
- `UI: minor` covers **text, copy and typo edits only** inside existing components with zero visual or layout change. It skips design review and requires QA screenshots of the affected screens.
- `UI: required` covers **every visual or design change**, including icon swaps, colors, spacing, new screens, states, components or layout changes. The Designer uses the [UI spec template](ui-spec-template.md) for `docs/specs/features/issue-N/ui-spec.md` and saves rendered screenshots in `docs/specs/features/issue-N/design/screens/`. After explicit owner approval, the orchestrator records `Status: Approved` and fills in the approval block. The orchestrator commits the approved design to the Issue branch before asking for the plan.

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
- Files: drafts.py, test_drafts_new.py
- Depends: none
- Criteria: 1, 2
- Tests: Save a valid draft, then reject an invalid edit without advancing its revision
````

## Delivery

The reviewer reads all three documents before Dev starts. Dev reads the specification, the plan and its own card. QA checks every criterion in `spec.md` against the change. Inspect the specification diff in the PR, verify CI and check for personal data before approval. Only submit public-safe requests to this process.
