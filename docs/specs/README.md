# Feature planning contract

The `pm` role is a single planning session per attempt. Study the current Issue, product requirements when available, applicable ADRs, data flows and affected code. Return one public Markdown document in order, within 12,000 characters. The runner separates it into three artifacts. Keep private examples, chat text, credentials and operator notes out of all three.

1. **spec.md** has exactly four level-two headings. Goal names the user, problem and intended outcome. Acceptance criteria contains one independently testable checkbox per line. Preserve original checkboxes verbatim. Include meaningful negative cases. Out of scope lists exclusions. Constraints captures common rules, compatibility and security.
2. **plan.md** starts after the exact delimiter `## Implementation plan` with `UI: none` or `UI: required`. Explain the chosen approach, files, contracts, risks and verification. For a UI feature, the owner first reviews the prototype and records approval in `docs/specs/features/issue-N/ui-spec.md` on the trusted base through a labeled design change. Use a single line `Status: Approved` and reference approved screen IDs in task goals. The runner checks the marker, not the identity of the approver. Without it the run stops for clarification. Labels and common frontend paths also trigger the check. The reviewer must check less obvious user-facing work.
3. **tasks.json** comes from one fenced `json tasks` array. Every card has an id, self-contained goal, owned files, dependency IDs, one-based criterion numbers and tests. Use disjoint files and cover every criterion. Up to three ready tasks run together.

## Example planner response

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
## Implementation plan
UI: none
Validate before writing in drafts.py. Return the stored revision. Test both paths against a temporary store.
```json tasks
[{"id":"save","goal":"Validate before writing and return the stored revision","files":["drafts.py","test_drafts_new.py"],"depends":[],"criteria":[1,2],"tests":["Save a valid draft then reject an invalid edit without advancing its revision"]}]
```
````

## Delivery

The engineering reviewer gets the complete proposal. Notes pass. Blockers permit one correction when enabled. A correction reissues all artifacts in a fresh planner call. The Dev sees its own card, shared sections and assigned criteria. Before QA the coordinator writes the three documents under `docs/specs/features/issue-N/`. Retry-only fix cards stay private. A conflicting file stops the run. The reviewed digest includes documents and implementation. Inspect the Spec diff in the partial PR, verify CI and review for personal data before approval. Only submit public-safe requests to this pipeline. The secret scanner cannot establish that content is anonymous.
