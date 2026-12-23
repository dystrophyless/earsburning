# Task cards for #341

Splitting the plan turned up two inconsistencies. The plan's file table puts the plan-table rule and the `.group-stage` specimen layout in `action-groups.css`, but its own interface section and static test allow only `min-height` and three tokens there. The cards keep only group rules in that file, put the 44 px plan-table change in `app/src/app.css`, and leave `.group-stage` in the Designer's `button-groups.css`. Also, the route walk expects page-header, form and empty-state groups on real routes, but the app renders none of them with two or more buttons (no `PageHeader` there has actions). Its "assert each expected group is present" step would therefore fail, so the cards check the reachable ones as lone buttons and leave the multi-button cases to the catalog fixtures.

### group-rules
- Goal: Ship the approved equal-height rules (screens S1–S4, S6) to the app and the catalog. This is CSS only: no TSX, label or `size` prop changes.

  1. Create `design-system/src/styles/action-groups.css` with exactly these rules. Keep a one-line comment on each. It is the approved reference `app/src/views/button-groups.css` without the `.eb-groups` scope, the plan-table rule or the `.group-stage` layout.
  ```css
  :is(.post-actions, .reply-actions) { --action-h: var(--control-sm); }
  :is(.notice-actions, .tray-foot, .settings-actions, .form-actions, .billing-actions, .ui-est__action, .page-head-actions, .copy-popup .toast) { --action-h: var(--control-md); }
  .notice-actions:not(:has(> .button:not(.icon-button, .button-sm, .button-xs))) { --action-h: var(--control-sm); }
  @media (pointer: coarse) {
    :is(.post-actions, .reply-actions, .notice-actions, .tray-foot, .settings-actions, .form-actions, .billing-actions, .ui-est__action, .page-head-actions, .copy-popup .toast) { --action-touch: var(--target-min); }
  }
  :is(.post-actions, .reply-actions, .copy-popup .toast) > .button:not(.icon-button),
  :is(.notice-actions, .tray-foot, .settings-actions, .form-actions, .billing-actions, .ui-est__action, .page-head-actions)
    > .button:not(.icon-button):is(:has(~ .button:not(.icon-button)), .button:not(.icon-button) ~ *) {
    min-height: var(--action-touch, var(--action-h));
  }
  ```
  2. In `design-system/src/styles/index.css`, add `@import "./action-groups.css";` as the last import, so it loads after `components.css`, `discover.css` and `app.css`.
  3. In `app/src/app.css`, change `min-height: 43px` to `min-height: var(--control-lg)` on both `.billing-pricing .btn` and `.billing-current` (S4). Change nothing else.

  Width, padding, radius, font, colours and states stay as they are. Do not edit `app/src/views/*`, prototypes or existing tests. Run `npm test` and `npm run build` in `design-system/` and in `app/`.
- Files: `design-system/src/styles/action-groups.css`, `design-system/src/styles/index.css`, `app/src/app.css`, `design-system/tests/action-groups.test.mjs`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 8, 10
- Tests: One `node --test` file, with CSS comments stripped before checking:
  - `index.css` imports `action-groups.css` last.
  - The new file has no `.eb-groups`. Its declarations are only `--action-h`, `--action-touch` and `min-height`, so none for width, padding, background, colour, border, radius, font or transform.
  - Every `var()` is one of `--control-sm`, `--control-md`, `--target-min`, `--action-h` or `--action-touch`.
  - All ten group selectors are present.
  - The `--action-touch` rule sits inside `@media (pointer: coarse)`.

### catalog-check
- Goal: Add a browser check of the group rules on the design-system catalog, `design-system/verify_groups.py` (S1–S6), and the script `"verify:groups": "python verify_groups.py"`. It runs after `npm run build` and serves `dist/` as `verify.py` does (import its helpers if that is side-effect free). Do not modify `verify.py` or any existing test. Exit 0 when all checks pass, otherwise 1 with a failure list.

  **Measuring function** (in-page): `measureGroups(selectors)` returns `[{group, index, heights, labels}]` for every visible group.
  - Text buttons are direct children matching `.button:not(.icon-button)`, including links with the button class.
  - `.post-actions`, `.reply-actions` and `.copy-popup .toast` count with one or more buttons. `.notice-actions`, `.tray-foot`, `.settings-actions`, `.form-actions`, `.billing-actions`, `.ui-est__action` and `.page-head-actions` count with two or more.
  - Height is `getBoundingClientRect().height` rounded to 0.5 px. Visible means width and height above 2 px and not `display:none` or `visibility:hidden`.
  - A group fails if its heights differ, if on a fine pointer its height is not 28, 32, 40 or 44, or if on a coarse pointer it is below 44.
  - Each failure names page, viewport, pointer, theme, group selector and every label with its height.

  **Runs:** 1440 px with a fine pointer, and 390 px with `has_touch=True` and `is_mobile=True`, each in light and dark.

  **Positive checks:**
  - Every group on the catalog pages that contain one (the `Catalog` and `AppPages` sources).
  - Fixtures injected into a blank catalog page with the real stylesheet and real `.button` markup, expecting these fine-pointer heights (44 on coarse):
    - small + default notice: 40
    - wrapping small + default + large notice: 40
    - all-small notice: 32
    - post bar with small Skip and default Reply: 32
    - dialog footer with small Reset and Cancel and default Save: 40
    - form actions with small ghost, extra-small danger and large primary: 40
    - two-button empty state: 40
    - page header with small ghost and default primary: 40
    - loading, `aria-disabled` and icon-plus-label buttons, each in a group: the group's height
    - a primary button swapped to ghost in place: height unchanged

  **Negative checks** (fine pointer):
  - A lone button in `.notice-actions`, `.ui-est__action`, `.form-actions`, `.tray-foot` and `.page-head-actions` keeps its size class height (`sm` 32, default 40).
  - `.icon-button` stays square.
  - The catalog size specimen row stays 28 / 32 / 40 / 44.

  **Self-test:** on a fresh page, disable the `CSSStyleRule`s that come from `action-groups.css`, then assert `measureGroups` reports at least one mismatch on the mixed fixtures. If it reports none, fail with "checker cannot detect unequal heights".
- Files: `design-system/verify_groups.py`, `design-system/package.json`
- Depends: group-rules
- Criteria: 1, 2, 3, 5, 6, 9, 10
- Tests: `verify_groups.py` is the test: group heights and fixtures, lone-button negatives, and the disabled-rules self-test.

### app-check
- Goal: Add `app/e2e_groups.py`, a browser check of the real routes against the real Discover server with fakes (S1–S6), and the script `"e2e:groups": "python e2e_groups.py"`.

  **Command:** `python e2e_groups.py [--record FILE | --compare FILE] [--shots DIR]`, run after `npm run build`. Import `serve`, `launch`, the signup helpers and the fakes from `app/e2e.py`. Do not modify it or any existing test. Exit 0 when all checks pass, otherwise 1, printing failures in the `e2e.py` format.

  **Measuring function** (in-page): `measureGroups(selectors)` returns `[{group, index, heights, labels}]`.
  - Text buttons are direct children matching `.button:not(.icon-button)`, including links with the button class.
  - `.post-actions`, `.reply-actions` and `.copy-popup .toast` count with one or more buttons. `.notice-actions`, `.tray-foot`, `.settings-actions`, `.form-actions`, `.billing-actions`, `.ui-est__action` and `.page-head-actions` count with two or more.
  - The plan table group is `.billing-pricing .btn` plus `.billing-current`.
  - Height is `getBoundingClientRect().height` rounded to 0.5 px. Visible means width and height above 2 px and not hidden.
  - A group fails if its heights differ, if on a fine pointer its height is not 28, 32, 40 or 44, or if on a coarse pointer it is below 44.
  - Each failure names route, viewport, pointer, theme, group selector and every label with its height.

  **Runs:** 1440 px with a fine pointer, and 390 px with `has_touch=True` and `is_mobile=True`, each in light and dark.

  **Route walk.** Use `page.route` stubs or `navigator.clipboard` overrides for states the fakes cannot produce. Before measuring each state below, assert that its expected container and every listed label are visible, so a wrong stub cannot silently skip it. Match stubs to the response types in `app/src/generated/openapi.ts`. Restricted feed states come from `GET /api/access` and `GET /api/free-check` (see `app/src/feed-access.ts` and `app/src/free-check-view.ts`). Match Billing stubs to `app/src/screens/Billing.tsx` (`app/tests/billing-state.test.mjs` lists the states).
  - `/feed`: post action bar with Skip + Reply, then its one-button state (opening the editor removes Reply and leaves Skip).
  - `/feed` reply editor: no draft, drafting, with a draft ("Draft with AI" becomes "Redraft with AI"), and unavailable redraft with its reason (draft-limit stub).
  - `/feed`: draft-replace prompt, copy confirmation toast, copy-failed notice (clipboard rejects), Feed preferences footer.
  - `/feed` feed banner (S1, `app/src/screens/Feed.tsx`), restricted access with a paused feed. Cover both two-button variants: "Run free check" + "See plans" (no free check used, no ended plan), and "Choose a plan" + "Run free check" (ended plan). Both buttons share 40 px on a fine pointer and 44 px on coarse.
  - `/feed` free-check start row (S3, `app/src/screens/FreeCheck.tsx`): "Run free check", "Edit product first" and "Skip and see plans" share 40 / 44 px.
  - `/feed` free-check confirmation row (S3): from a result with `rerun` `"available"`, press "Check again". "Run check" and "Cancel" in the dialog share 40 / 44 px.
  - `/onboarding`: replace-your-edits notice and tray footer Back / Next.
  - `/product`: unsaved-changes notice.
  - `/signals`: Manage competitors dialog footer.
  - `/billing` with the no-plan-unused state.
  - `/billing/plans` plan table with a current Starter plan, so "Current plan" and the Pro button both render.

  **Feedback toast** (S5, `design-system/src/ui/Feedback.tsx`): skip a post on `/feed`, then assert that `.toast-region:not(.copy-popup) .toast` is visible with exactly one text button, "Undo". It is a lone button, not a group, so it keeps its current size: its height is 32 px with both a fine and a coarse pointer, identical to the base. Do not apply the 44 px touch check to it. The toast closes after 6 seconds unless it is hovered or focused, so hover or focus it before measuring.

  **Lone buttons** (must keep their own size): the feedback toast Undo, `/settings` Sign out, `/product` Save product, a single-button notice (for example the paused-feed banner after a used free check, which has only the plan link), the free-check "Check again" button, a reachable single-button empty state (for example on `/signals`), and the large main button on `/login` and `/signup`. The app has no multi-button page-header, form or empty-state group, so do not expect one.

  **Record and compare.** Cover every button in a measured group, every lone button above and the `.billing-current` indicator.
  - **All of them, including `.billing-current`:** bounding box `x`, `width`, `height`, and computed `background-color`, `color`, border colours and widths, `border-radius`, `font-weight`, `font-size`, `padding-inline` and `box-shadow`.
  - **Interaction checks** apply only to `button` and `a[href]` elements. `.billing-current` is a non-focusable span: never hover, focus or press it.
    - Hover: the same style set under `:hover`.
    - Focus: only controls without native `disabled`. Reach them with Tab and record the style set plus `outline` under `:focus-visible`. `aria-disabled` buttons stay focusable and are included.
    - Press: only controls with neither `disabled` nor `aria-disabled="true"`. Read `transform` during `mouse.down`, then move the pointer off the control before `mouse.up`, so the action does not run.

  `--record` writes JSON even when height checks fail, as they will on the base. `--compare` fails on any difference except the height of buttons in measured groups and of `.billing-current`, including the plan table's 43 to 44. For the main buttons on `/login`, `/signup` and the Onboarding first step, `x`, `y`, `width`, `height` and the gap to the previous field must be identical.

  `--shots` saves named screenshots of each changed group in both themes.

  **Base run.** The base is commit `06df79e`, which does not contain this script. Export it outside the worktree (`git archive`), install and build there, copy the script into the export's `app/`, and run `--record`. Then run `--compare` on the branch, plus `npm test`, `npm run build` and `npm run e2e` in `app/`. Report the results and the screenshot directory.
- Files: `app/e2e_groups.py`, `app/package.json`
- Depends: group-rules
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
- Tests: `e2e_groups.py` is the test: route group heights including the feed banner and free-check rows, lone-button sizes including the toast Undo, and base-versus-head geometry and style comparison.

### design-docs
- Goal: Record the approved group rule (S1–S6) so it outlives the prototype.

  **`DESIGN.md`, Components → Buttons.** Add a paragraph saying:
  - Text buttons of any variant in one action group share one height, including after wrapping.
  - With a fine pointer, post and reply bars use 32, as do notices with only small buttons. Footers, forms, billing, empty-state, page-header and copy-confirmation groups use 40. The plan table uses 44.
  - On touch every group uses 44.
  - Rows other than post, reply and copy confirmation count as groups only with two or more text buttons.
  - Width follows the label. Lone buttons, icon-only buttons and the standalone large main button keep their size.

  **`DESIGN.md`, Layout → Control heights.** Add one sentence pointing to that paragraph.

  **`DESIGN.md`, Decisions Log.** Add a row in the existing format, dated 2026-12-23: "Equal button heights in action groups (#341)", with the reason "uneven rows make the main and secondary choices look unequal".

  **`docs/HANDOFF.md`.** Update the Design row for #341: the rule lives in `design-system/src/styles/action-groups.css`, the checks are `npm run verify:groups` (design-system) and `npm run e2e:groups` (app), and independent QA is pending. Do not claim results you did not run.
- Files: `DESIGN.md`, `docs/HANDOFF.md`
- Depends: group-rules
- Criteria: 1, 2, 3, 10
- Tests: none (documentation only)
