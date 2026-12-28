UI: required

# Implementation plan for #341: Equal button heights in action rows and groups

## Approach

Only CSS changes, plus one Design-document rule and new checks. The approved reference rules in `app/src/views/button-groups.css` (scoped to `.eb-groups`, owned by the Designer) are copied into production without the scope. The production copy changes only `min-height`: width, padding, radius, font, colours and states stay as they are (ui-spec, "Height rules"). No component's TSX changes, so the screen layout, labels and the `size` values each screen passes are unchanged. Groups line up because the group rule outranks the per-size height rule. Specificity of `:is(group) > .button:not(.icon-button)` is at least 0,3,0, against `.button-sm` / `.button-lg` at 0,1,0.

Approved screens are cited throughout: S1 notice actions, S2 post and reply actions, S3 dialog and page footers, S4 billing plan actions, S5 buttons that stand alone, S6 form, empty-state and page-header actions.

## Files to change and why

| File | Change | Why |
|---|---|---|
| `design-system/src/styles/action-groups.css` (new) | Production group rules: the reference rules without `.eb-groups`, the plan-table rule and the `.group-stage` specimen layout. | A single source of truth. The app and the catalog both load it through `index.css` (spec constraint "catalog and app show the same heights"). |
| `design-system/src/styles/index.css` | Add `@import "./action-groups.css";` as the last import. | Loads after `components.css`, whose coarse-pointer `.button { min-height: 44px }` must not override it, and after `discover.css` and `app.css`. |
| `app/src/app.css` | `.billing-pricing .btn` and `.billing-current`: change `min-height: 43px` to `var(--control-lg)`. | The approved plan-table row (S4) is 44 px, an existing height (criterion 2). These selectors exist only in the app. |
| `DESIGN.md` | Record the approved rule (see below). | Requested; the rule must outlive the prototype. |
| `design-system/tests/action-groups.test.mjs` (new) | Static check of the production stylesheet. | Fast guard for criteria 2, 4 and 8, and the import order. |
| `design-system/verify_groups.py` (new) | Browser check of the catalog and of the measuring logic. | Criterion 9 plus mixed-size regression fixtures. |
| `app/e2e_groups.py` (new) | Browser check of the real routes against the real Discover server with fakes. | Measures criteria 1–8 and 10 on actual routes. |
| `app/package.json`, `design-system/package.json` | Add scripts `e2e:groups` (app) and `verify:groups` (design-system). | Makes the new checks runnable by QA and CI. |
| `docs/HANDOFF.md` | Update the Design row for #341. | AGENTS.md requires the handoff in the same PR. |

Not touched: `app/src/views/*`, `app/src/prototypes/issue-341*`, `ui-spec.md`, `design/screens/` (Designer-owned), and every existing test file (`e2e.py`, `verify.py`, `verify_affect.py`, `tests/*.mjs`).

## Shared interfaces

### Production stylesheet `design-system/src/styles/action-groups.css`

```css
/* Each group names its shared height. Post and reply bars are compact. */
:is(.post-actions, .reply-actions) { --action-h: var(--control-sm); }
:is(.notice-actions, .tray-foot, .settings-actions, .form-actions, .billing-actions,
    .ui-est__action, .page-head-actions, .copy-popup .toast) { --action-h: var(--control-md); }

/* A notice whose text buttons are all small stays compact. */
.notice-actions:not(:has(> .button:not(.icon-button, .button-sm, .button-xs))) { --action-h: var(--control-sm); }

@media (pointer: coarse) {
  :is(<all ten group selectors>) { --action-touch: var(--target-min); }
}

/* Always-group rows (any count) and two-or-more rows. */
:is(.post-actions, .reply-actions, .copy-popup .toast) > .button:not(.icon-button),
:is(.notice-actions, .tray-foot, .settings-actions, .form-actions, .billing-actions,
    .ui-est__action, .page-head-actions)
  > .button:not(.icon-button):is(:has(~ .button:not(.icon-button)), .button:not(.icon-button) ~ *) {
  min-height: var(--action-touch, var(--action-h));
}
```

- Each rule gets a one-line comment, as in the reference file.
- The only properties allowed are the custom properties `--action-h` and `--action-touch`, plus `min-height`.
- The only tokens allowed are `--control-sm` (32), `--control-md` (40) and `--target-min` (44).
- "Text button" means `.button:not(.icon-button)`, which includes links styled as buttons through `buttonClass`.
- Rows that wrap keep one height because the rule targets each button, not each line.

### Shared measuring function

Both browser scripts use the same in-page function, written once in each new file because no shared module exists and existing files may not be modified:

```js
// returns [{group, index, heights:[...], labels:[...]}] for every visible group
// with ≥1 (post/reply/copy) or ≥2 (others) visible text buttons
measureGroups(selectors: string[]) => GroupResult[]
```

- **Height:** taken from `getBoundingClientRect().height`, rounded to 0.5 px.
- **Visible:** width and height above 2 px, and not `display:none` or `visibility:hidden`.
- **Mismatch error:** a group fails when `new Set(heights).size > 1`. The error message names the route, viewport, pointer, theme, group selector and every label with its height.
- **Height-value error:** a group fails when its height is not in {28, 32, 40, 44} on a fine pointer, or is below 44 on a coarse pointer.

### `app/e2e_groups.py`

**Command line:**
- `python e2e_groups.py [--record FILE | --compare FILE] [--shots DIR]`
- Run after `npm run build`.
- It reuses `serve`, `launch`, the signup helpers and the fakes from `app/e2e.py` by import. `e2e.py` already guards `main()` with `if __name__ == "__main__"`.
- Exit code: `0` when every check passes, `1` otherwise. The failure list is printed in the same format as `e2e.py`.

**Runs:**
- **Viewports:** desktop 1440 px with a fine pointer, and 390 px with `has_touch=True` and `is_mobile=True` (coarse pointer).
- **Themes:** light and dark.

**Route walk** (for states the fakes cannot produce, use Playwright `page.route` stubs or `navigator.clipboard` overrides):

| Approved screen | Route and state |
|---|---|
| S1, S2 | `/feed`: post action bar (Skip and Reply; Skip leaves, Reply stays) and reply editor with no draft. |
| S2 | `/feed`: drafting (loading), with a draft ("Draft with AI" becomes "Redraft with AI") and the unavailable redraft with its reason (draft-limit stub). |
| S1 | `/feed`: draft-replace prompt, copy confirmation toast and copy-failed notice (clipboard rejects). |
| S1, S3 | `/onboarding`: replace-your-edits notice and tray footer Back / Next. |
| S1, S6 | `/product`: unsaved-changes notice and form actions. |
| S3, S6 | `/signals`: Manage competitors dialog footer, empty states and page-header actions. |
| S4 | `/billing` with the no-plan-unused state stubbed, and `/billing/plans` plan table. |
| S5 | `/settings`: Sign out alone, form actions. |
| S5 | `/login`, `/signup`: the large main button that stands alone. |
| S3 | `/feed` Feed preferences dialog footer. |

**Record and compare** (criteria 7 and 8). For every button in a measured group and every standalone S5 button, it writes:
- bounding box (x, width, height)
- computed `background-color`, `color`, `border-*-color` and `-width`, `border-radius`, `font-weight`, `font-size`, `padding-inline`
- the same set under `:hover` and `:focus-visible` (focus via keyboard Tab, plus `outline` and `box-shadow`), and the pressed `transform` read during `mouse.down`

`--record` on the base commit writes JSON. `--compare` on the head commit fails on any difference except:
- `height` of buttons inside measured groups
- the 43 to 44 px change in the plan table

For the standalone main buttons on `/login`, `/signup` and the Onboarding first step, `x`, `y`, `width`, `height` and the gap to the previous field must be identical.

**Screenshots:** `--shots` saves named screenshots of each changed group in both themes for the before and after visual comparison.

### `design-system/verify_groups.py`

Serves `dist/` the same way `verify.py` does.

**Positive checks:**
1. Measures every group on the catalog pages that contain one (`Catalog`, `AppPages`) at 1440 px with a fine pointer and at 390 px with touch, in light and dark.
2. Injects fixtures into a blank catalog page, using the real stylesheet and real `.button` markup. The fixtures are:
   - small and default buttons in a notice (40)
   - small, default and large buttons that wrap (40)
   - all-small notice (32)
   - post bar with small Skip and default Reply (32)
   - dialog footer with small Reset and Cancel and default Save (40)
   - form actions with small ghost, extra-small danger and large primary (40)
   - empty state with two buttons (40)
   - page header with small ghost and default primary (40)
   - a loading button, an `aria-disabled` button and an icon-plus-label button, each in a group
   - a variant swapped from primary to ghost in place
3. Expects the approved heights from the ui-spec table.

**Negative checks:**
- A lone button in `.notice-actions`, `.ui-est__action`, `.form-actions` and `.tray-foot` keeps its own size class height: `sm` stays 32, and a lone default stays 40.
- `.icon-button` keeps its square size.
- The catalog size specimen row stays 28 / 32 / 40 / 44.

**Self-test** (criterion 9 "fails when…"):
- Remove the `action-groups.css` rules from a cloned page by disabling the matching `CSSStyleRule`s.
- Assert that `measureGroups` reports at least one mismatch on the mixed fixtures.
- If it reports none, the script fails ("checker cannot detect unequal heights").

### Static test `design-system/tests/action-groups.test.mjs` (`node --test`)

- `index.css` imports `action-groups.css` last.
- The file contains no `.eb-groups`, `width`, `padding`, `background`, `color`, `border`, `radius`, `font` or `transform` declarations.
- Every `var(--…)` used is one of `--control-sm`, `--control-md`, `--target-min`, `--action-h` or `--action-touch`.
- All ten group selectors from the ui-spec are present.
- The coarse block sits inside `@media (pointer: coarse)`.

### `DESIGN.md`

- **Components → Buttons:** add a paragraph with the group rule:
  - Text buttons of any variant in one action group share one height. Post and reply bars use 32 with a fine pointer. Notices with only small buttons use 32. Footers, forms, billing, empty-state, page-header and copy-confirmation groups use 40. Every group uses 44 on touch.
  - Rows other than post, reply and copy confirmation count as groups only with two or more text buttons.
  - Width follows the label. Lone buttons, icon-only buttons and the standalone large main button keep their size.
  - The plan table uses 44.
- **Layout → Control heights:** add one sentence pointing to that rule.
- **Decisions Log:** add a row dated 2026-12-23 with "Equal button heights in action groups (#341)" and the owner-approved reason (uneven rows make the main and secondary choices look unequal).
- The Decisions Log follows the existing log format, and the reason recorded there is the owner's stated one.

## Risks and edge cases

- **Large buttons in groups shrink to 40 on desktop.** This is approved (ui-spec: "every variant and requested size"). The Onboarding submit, `Auth.tsx` and `ClassicAuthViews` main buttons are direct children of the form, not of any group selector, so criterion 7 holds. The `--compare` geometry check enforces this.
- **`:has()` support.** Chrome, Edge and Safari 15.4+ support it, and Playwright Chromium covers the checks. Firefox 121+ also supports it.
- **Specificity conflicts.**
  - `discover.css` `.settings-actions .button` at ≤480 px changes only padding and font. It is untouched and still allowed by criterion 8's "padding" exception, since it is not new.
  - `.toast .button` changes only colours.
  - The group rule never sets `height`, so content taller than `min-height` (wrapped label) could still differ. Button labels are `white-space: nowrap`, so this cannot happen in practice.
- **Single-button rows.** Post, reply and copy rows apply the height to one button too, so a remaining Reply after Skip leaves keeps 32 / 44. Other single-button rows keep their own size (criterion 10).
- **The prototype `before` state** in `app/src/prototypes/issue-341*` will render with the production rules once they load globally. The approved PNGs in `design/screens/` are frozen and are not regenerated. Dev does not edit prototype files.
- **Billing stubs.** The response shapes must match `app/src/screens/Billing.tsx` (see `app/tests/billing-state.test.mjs` for states). A wrong stub would silently skip a group. To prevent that, the route walk asserts that each expected group is present before measuring.
- **The feed toolbar (`.feed-tools`)** stays unchanged at 36 px. This is an open note in the ui-spec, and it is not a group selector.

## Verification per criterion

| # | Criterion | How it is verified |
|---|---|---|
| 1 | Equal heights in every group, desktop and 390 px touch | `app/e2e_groups.py` route walk (S1–S6) and `verify_groups.py` on the catalog and fixtures |
| 2 | Only 28 / 32 / 40 / 44 | Height-value check in both scripts; static token test |
| 3 | Touch ≥44 and equal | Coarse-pointer runs in both scripts |
| 4 | Width follows the label | `--compare`: the width of each grouped button is unchanged from base; static test forbids `width` |
| 5 | Loading, icon and unavailable states keep their height | Reply editor drafting and draft-limit states on `/feed`; catalog fixtures |
| 6 | Variant swap keeps equal heights | "Draft with AI" to "Redraft with AI" on `/feed`; in-place swap fixture |
| 7 | Standalone main button unchanged | `--compare` geometry on `/login`, `/signup` and Onboarding step 1, plus screenshots |
| 8 | Colours, borders, radius, weight, hover, press and focus unchanged, light and dark | `--compare` computed styles on base vs head, both themes; screenshots attached to the PR |
| 9 | Automated check fails on unequal heights | `verify_groups.py` self-test with the rules disabled; both scripts run in QA |
| 10 | Lone buttons keep their size | `/settings` Sign out, lone notice and empty-state actions in the route walk; negative catalog fixtures |

Regression runs:
- `npm test`, `npm run build` and `npm run verify` in `design-system/`
- `npm test`, `npm run build` and `npm run e2e` in `app/`
- the new `verify:groups` and `e2e:groups` scripts, with `--record` taken on `main` at `06df79e` and `--compare` on the branch head

No ADR needed: this is a scoped stylesheet rule inside the existing design system, with no new architecture, dependency or data decision.
