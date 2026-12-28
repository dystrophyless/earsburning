# UI spec for #N: <feature name>

Status: Draft
<!-- Allowed values of the status line: Draft, In review (round N), Approved. Exactly one status line stands alone in this file. Only the orchestrator sets Approved, after asking the owner to approve the pictures and receiving approval (Owner pictures: yes), or after the Design Critic passes (Owner pictures: no). -->
<!-- Reasons for decisions belong only in the Designer's reply to the orchestrator. Never write them in this file, in code comments or in the revision log. -->

## Screens

| ID | Route | Layout | Purpose | Prototype key |
|---|---|---|---|---|
| S1 | `/<route>` | <layout name> | <what the screen is for> | `S1` |

## Layout regions

### S1 <screen name>

| Region | Components | Content |
|---|---|---|
| <region> | <existing design-system components> | <what it holds> |

## Copy

| Screen | Element | Exact text |
|---|---|---|
| S1 | <element> | <text> |

## States

| Screen | `?state=` key | What the user sees | Trigger in the real page |
|---|---|---|---|
| S1 | `default` | <description> | <how the real page reaches it> |

## Interactions

- <action> → <result>

## Responsive notes

- 1440: <layout>
- 390: <layout; primary action reachable>

## Test hooks

| Screen | Role or label | `data-testid` |
|---|---|---|
| S1 | <role and accessible name> | `<testid>` |

## Components

| Component | Existing or new | Need (only for a new component) |
|---|---|---|
| <name> | existing | |

## Props contract

```ts
// One typed props type per view.
export type ExampleViewProps = {
  // field: type;
};
```

## Open questions

- <question, or "None">

## Revision log

| Round | Date | Owner feedback | Change made |
|---|---|---|---|
| 0 | <YYYY-MM-DD> | Initial design | First version |

## Approval

- Approved on: <YYYY-MM-DD, written by the orchestrator>
- Approved by: <owner or team>
- Screenshots: `docs/specs/features/issue-N/design/screens/`
