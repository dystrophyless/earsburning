# Feature planning contract

The Feature Planner works in separate steps, one per orchestrator message: clarifying questions, specification, plan and tasks. See [the engineering process](../agents/PROCESS.md) and [the planner role](../agents/team/pm.md). The orchestrator saves each accepted reply under `docs/specs/features/issue-N/`. Keep private examples, chat text, credentials and operator notes out of all files.

1. **spec.md** has exactly four level-two headings: Goal, Acceptance criteria, Out of scope and Constraints. Goal names the user, problem and intended outcome. Acceptance criteria contains one independently testable checkbox per line. Preserve original checkboxes verbatim and include meaningful negative cases. Out of scope lists exclusions. Constraints captures common rules, compatibility and security. The owner approves it before the Issue is created.
2. **plan.md** starts with `UI: none` or `UI: required`. It explains the chosen approach, files, contracts, risks and verification. A UI feature needs `docs/specs/features/issue-N/ui-spec.md` with a single line `Status: Approved`, recorded by the owner through a labeled design change. Task goals reference the approved screen IDs. Without it the planner stops for clarification. Significant decisions get an [ADR](../adr/README.md) in the same step.
3. **tasks.md** has one `### <task-id>` section per task with Goal, Files, Depends, Criteria and Tests. Files are disjoint and every criterion is covered. Up to three ready tasks run together.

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

Folders for earlier Issues may hold `tasks.json` from the [Python graph](../agents/GRAPH.md). That format still applies to runs on that graph.

## Delivery

The reviewer reads all three documents before Dev starts. Dev reads the specification, the plan and its own card. QA checks every criterion in `spec.md` against the change. Inspect the specification diff in the PR, verify CI and check for personal data before approval. Only submit public-safe requests to this process.
