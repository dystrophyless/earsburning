# Architecture decision records

An ADR records one significant decision, its context and its consequences, so later work does not reopen it by accident.

## When to write one

Write an ADR when a plan:

- adds or replaces a framework, library, storage, queue or external service;
- defines or changes a public API, data model or contract between modules;
- moves a security, privacy or trust boundary;
- changes how the system is deployed, scaled or observed;
- reverses or narrows an earlier ADR.

Routine changes inside an existing design need no ADR.

## How

The planner drafts the ADR in its plan step. The orchestrator saves it as `NNNN-<slug>.md` with the next free number. It goes into the same Issue branch as the plan. The reviewer checks that significant decisions have one. Never edit an accepted ADR's decision. Write a new ADR and mark the old one `Superseded by NNNN`.

```md
# ADR NNNN. <Decision in a short sentence>

Status: Proposed | Accepted | Superseded by NNNN. Issue #N.

## Context
What forces the decision, including constraints and evidence.

## Decision
What we do.

## Alternatives
Options considered and why they lost.

## Consequences
What becomes easier, harder or required.
```

The ADR is `Proposed` until the PR merges. Mark it `Accepted` in that PR once the final review passes.
