# UI spec for #341: Equal button heights in action rows and groups

Status: Approved
<!-- Allowed values of the status line: Draft, In review (round N), Approved. Exactly one status line stands alone in this file. Only the orchestrator sets Approved, after the owner's explicit approval. -->
<!-- Reasons for decisions belong only in the Designer's reply to the orchestrator. Never write them in this file, in code comments or in the revision log. -->

## Screens

| ID | Route | Layout | Purpose | Prototype key |
|---|---|---|---|---|
| S1 | `/feed`, `/onboarding`, `/product` | Existing page | Notice actions | `S1` |
| S2 | `/feed` | Existing post card, reply editor, copy popup | Post and reply actions | `S2` |
| S3 | `/feed`, `/signals`, `/onboarding` | Existing dialogs and footers | Footer actions | `S3` |
| S4 | `/billing`, `/billing/plans` | Existing billing pages | Plan actions | `S4` |
| S5 | `/settings`, `/billing`, `/login` | Existing page | Buttons that keep their current size | `S5` |
| S6 | `/product`, `/feed`, `/signals` | Existing forms, empty states and page headers | Form, empty state and header actions | `S6` |

The prototype screens are specimens of these groups. Page layouts do not change.

## Layout regions

### Height rules

| Group | Selector | Fine pointer | Coarse pointer |
|---|---|---|---|
| Post action bar | `.post-actions` | 32 | 44, also with one button |
| Reply editor actions | `.reply-actions` | 32 | 44, also with one button |
| Copy confirmation | `.copy-popup .toast` | 40 | 44, also with one button |
| Notice actions, all small | `.notice-actions` | 32 | 44 with two or more text buttons |
| Notice actions, any default or large | `.notice-actions` | 40 | 44 with two or more text buttons |
| Tray footer | `.tray-foot` | 40 | 44 with two or more text buttons |
| Dialog footer | `.settings-actions` | 40 | 44 with two or more text buttons |
| Form actions | `.form-actions` | 40 | 44 with two or more text buttons |
| Billing actions | `.billing-actions` | 40 | 44 with two or more text buttons |
| Empty state actions | `.ui-est__action` | 40 | 44 with two or more text buttons |
| Page header actions | `.page-head-actions` | 40 | 44 with two or more text buttons |
| Plan table | `.billing-pricing .btn`, `.billing-current` | 44 | 44 |

With a fine pointer, rows other than post, reply and copy confirmation take these heights when they hold two or more text buttons. The height applies to every variant and requested size, on every wrapped line.

- Text buttons are `.button:not(.icon-button)`, including links with the button class, and `.billing-pricing .btn`.
- Only the minimum height changes. Width, padding, radius, font, colours and states stay as they are.
- A button outside these selectors keeps its current size. So does a single button in a row marked "two or more".
- Icon-only buttons, chips, tabs, choice menus, toggles, segmented controls and link-style buttons keep their current size.
- The catalog size specimen row is not an action group.
- The reference rules are in `app/src/views/button-groups.css`, scoped to `.eb-groups`. Production rules carry no `.eb-groups` scope and apply in both the app and the catalog.

### S1 Notice actions

| Region | Components | Content |
|---|---|---|
| Feed banner | `Notice`, `Button`, button-class link | Two default buttons |
| Onboarding replace prompt | `Notice`, `Button` | Two small buttons |
| Draft replace prompt | `Notice`, `Button` | Two small buttons |
| Copy failed | `Notice`, `Button`, button-class link | Three small buttons |
| Unsaved product changes | `Notice`, `Button` | Two small buttons |
| Notice, mixed sizes | `Notice`, `Button` | Small and default buttons (regression specimen) |
| Notice, mixed sizes that wrap | `Notice`, `Button`, button-class link | Small, default and large buttons (regression specimen) |

### S2 Post and reply actions

| Region | Components | Content |
|---|---|---|
| Post action bar | `Button` | Skip, Reply |
| Post action bar, mixed sizes | `Button` | Small Skip, default-size Reply (regression specimen) |
| Reply editor | `Button` | No draft, drafting, with a draft and an unavailable redraft with its reason |
| Copy confirmation | `Button`, `IconButton` | Replied, close |

### S3 Dialog and page footers

| Region | Components | Content |
|---|---|---|
| Feed preferences | `Button` | Reset, Cancel, Save changes |
| Manage competitors | `Button` | Cancel, Saving |
| Onboarding step | `Tray`, `TrayFoot`, `Button` | Back, Next |
| Free check | `Button`, button-class link | Confirmation and start rows |
| Dialog footer, mixed sizes | `Button` | Small Reset and Cancel, default Save changes (regression specimen) |
| Onboarding step, mixed sizes | `Tray`, `TrayFoot`, `Button` | Small Back, default Next (regression specimen) |

### S4 Billing plan actions

| Region | Components | Content |
|---|---|---|
| No plan yet | `Button` | Two default buttons |
| No plan yet, mixed sizes | `Button` | Small Run free check, default Compare plans (regression specimen) |
| Plan table | Existing pricing table | Current plan, Choose Pro |

### S5 Buttons that stand alone

| Region | Components | Content |
|---|---|---|
| Settings sign out, lone notice, section header, feedback toast, main button | `Button`, `Notice`, `Tray` | One button each |

### S6 Form, empty state and page header actions

| Region | Components | Content |
|---|---|---|
| Form actions | `Button` | Two default buttons |
| Form actions, mixed | `Button` | Small ghost, extra-small danger, large primary (regression specimen) |
| Empty state actions, mixed | `EmptyState`, `Button` | Small and default buttons (regression specimen) |
| Page header actions, mixed | `Button` | Small ghost, default primary (regression specimen) |
| Empty state, one action | `EmptyState`, `Button` | One small button that keeps its size |

## Copy

| Screen | Element | Exact text |
|---|---|---|
| S2 | Reason under the unavailable "Redraft with AI", linked with `aria-describedby` | You've used your 3 free AI drafts. See plans |
| S1–S6 | All labels | No text or label changes in the app. Prototype headings and specimen sentences are not app copy. |

## States

| Screen | `?state=` key | What the user sees | Trigger in the real page |
|---|---|---|---|
| S1–S6 | `default` | Group rules in the light theme | Light theme |
| S1–S6 | `dark` | Group rules in the dark theme | Dark theme |
| S1–S6 | `before` | Current rendering, for comparison | None |

Screenshots named `<screen>--touch-<state>--mobile.png` are taken at 390 px with touch emulation. The other `mobile` screenshots are 390 px with a fine pointer.

## Interactions

- A button enters the loading or unavailable state → its height stays the same.
- "Draft with AI" becomes "Redraft with AI" → the reply actions keep one height.
- Skip or Reply leaves the post action bar → the remaining button keeps its height.

## Responsive notes

- 1440: heights follow the fine-pointer column.
- 390: wrapping, stretching and order stay as they are. With touch, heights follow the coarse-pointer column.

## Test hooks

| Screen | Role or label | `data-testid` |
|---|---|---|
| S1–S6 | `region` named by the group title (prototype only) | None |

The automated check reads the selectors in "Height rules" and fails when the visible text buttons of one group differ in rendered height. It runs at desktop width with a fine pointer and at 390 px with touch emulation.

## Components

| Component | Existing or new | Need (only for a new component) |
|---|---|---|
| `Button`, `IconButton`, `Notice`, `Tray`, `TrayHead`, `TrayFoot`, `Card`, `buttonClass` | existing | |

## Props contract

```ts
export type ActionGroupsViewProps = {
  grouped: boolean;
};
```

## Open questions

- The feed toolbar (`.feed-tools`) holds a choice menu and one text button, both 36 px. It is not listed as a button group and stays unchanged.

## Revision log

| Round | Date | Owner feedback | Change made |
|---|---|---|---|
| 0 | 2026-12-23 | Initial design | First version |
| 1 | 2026-12-23 | Critic: a default-size Reply renders 40 px beside a 32 px Skip on desktop; unavailable "Redraft with AI" has no linked explanation | Post and reply actions share 32 px with a fine pointer; added a mixed-size specimen; added the visible draft-limit reason linked with `aria-describedby` |
| 2 | 2026-12-23 | Critic: on desktop a small Reset, Cancel, Back or Run free check renders 32 px beside 40 px siblings | Grouped dialog footer, tray footer and billing actions share 40 px with a fine pointer; added mixed-size specimens |
| 3 | 2026-12-23 | Owner: text buttons in an explicit action group share one height across variants and mixed sizes, including after wrapping; cover notices, forms and empty states | Extended the height rules to notice, form, empty state and page header actions; added S6 and mixed-size specimens |

## Approval

- Approved on: 2026-12-23
- Screenshots: `docs/specs/features/issue-341/design/screens/`
