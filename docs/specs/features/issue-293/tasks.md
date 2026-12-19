# Tasks for #293

The orchestrator approved one exception for `affect-import`: it lists more than 8 files because 21 of them are written by the import script in one run, are never edited by hand and are verified byte for byte by the offline check.

### affect-tooling
- Goal: Build the offline-safe registry tooling from plan "Shared interfaces", with Node 22 and no dependencies.
  - `design-system/scripts/affect-registry.mjs` exports `PINNED`, the ten names in plan order: text-field, text-area, select, segmented-control, skeleton, tooltip, dropdown-menu, profile-menu, empty-state, badge. It also exports `sha256`, `transform`, `parseItem`, `renderStylesheet`, `check(root)`, `versions(lock, fetchImpl)` and `AffectError` (kind `network`, `invalid` or `transform`, plus `item`).
  - `transform` removes every `<style href=… precedence=…>{css}</style>` element and the JSX comment line directly above it. It also removes the trailing ``const css = /* css */ `…`;`` and returns `{ tsx, css }`. It throws `AffectError("transform")` unless it finds one or more elements and exactly one constant. `skeleton` has two elements.
  - `renderStylesheet` writes a "generated, do not edit" banner and one section per item with its name and hash.
  - `check(root)` is offline. It returns a list of problems covering lock hashes against `affect/source/*.json`, `transform` output against the files on disk, any `<style` or `precedence=` in a ported file, and a missing stylesheet section.
  - `versions` never writes. It compares the SHA-256 of `files[0].content` from `GET https://www.affectui.com/r/<item>.json` with `upstreamSha256` in the lock. It sends no credentials and no identifying headers.
  - `affect-import.mjs`: `import [items…]` fetches every item, stages everything in memory and writes only after all succeed. Exit 0 on success; exit 2 with the failing item named. `--check` exits 0 when clean, or 1 and prints the problems.
  - `affect-versions.mjs` exits 0 with "All N components are current", 1 with "Updates available: a, b", or 2 with "Could not check: <item>: <reason>". It never prints "current" on an error.
  - `package.json` gains the scripts `affect:import`, `affect:check` (`node scripts/affect-import.mjs --check`) and `affect:versions`. `verify` becomes `python verify.py && python verify_affect.py`. `test` and `build` stay as they are, with no network.
- Files: design-system/scripts/affect-registry.mjs, design-system/scripts/affect-import.mjs, design-system/scripts/affect-versions.mjs, design-system/package.json, design-system/tests/affect-transform.test.mjs, design-system/tests/affect-versions.test.mjs
- Depends: none
- Criteria: 23, 24, 25, 26
- Tests:
  - `transform` handles an inline fixture with one style element and one with two. It throws when the `css` constant is missing or duplicated.
  - `renderStylesheet` writes one section per item.
  - `versions` with an injected fetch over inline fixtures: all current gives exit 0; one changed item gives exit 1 with that item named; reject, 404, non-JSON and JSON without `files` each give exit 2 with the item and reason and no "current".
  - Running the CLI against a temporary copy of the root leaves every file byte-identical in every outcome.
  - `globalThis.fetch` is set to throw for the whole run.

### affect-import
- Goal: Run `npm run affect:import` once to vendor the ten pinned Classic items. Commit exactly what it writes, without hand edits:
  - `affect/source/<item>.json`, the raw responses;
  - `src/ui/affect/<item>.tsx`, upstream file names minus the style element and `css` constant;
  - `src/styles/affect-registry.css`;
  - `affect/registry.lock.json`, which follows the `Lock` and `LockItem` shapes in the plan with `style: "classic"`, `license: "MIT"` and an ISO retrieval date.
  
  Write `affect/LICENSE-affectui.txt` with the MIT text and affectUI's copyright line, taken from affectUI's published license or site footer, plus the Hugeicons Free MIT notice for the inline glyphs. If affectUI publishes no copyright line, stop and report back. `otp-input` stays outside the pinned list. Screens: all ported screens (the source of their components).
- Files: design-system/affect/registry.lock.json, design-system/affect/source/text-field.json, design-system/affect/source/text-area.json, design-system/affect/source/select.json, design-system/affect/source/segmented-control.json, design-system/affect/source/skeleton.json, design-system/affect/source/tooltip.json, design-system/affect/source/dropdown-menu.json, design-system/affect/source/profile-menu.json, design-system/affect/source/empty-state.json, design-system/affect/source/badge.json, design-system/src/ui/affect/text-field.tsx, design-system/src/ui/affect/text-area.tsx, design-system/src/ui/affect/select.tsx, design-system/src/ui/affect/segmented-control.tsx, design-system/src/ui/affect/skeleton.tsx, design-system/src/ui/affect/tooltip.tsx, design-system/src/ui/affect/dropdown-menu.tsx, design-system/src/ui/affect/profile-menu.tsx, design-system/src/ui/affect/empty-state.tsx, design-system/src/ui/affect/badge.tsx, design-system/src/styles/affect-registry.css, design-system/affect/LICENSE-affectui.txt, design-system/tests/affect-port.test.mjs (24 files; the exception that needs approval)
- Depends: affect-tooling
- Criteria: 1, 2, 13, 14, 26
- Tests:
  - `check()` on the repository returns no problems.
  - No ported file contains `<style` or `precedence=`.
  - Every lock item has `name`, `style: "classic"`, `url`, a 64-hex `upstreamSha256`, an ISO `retrieved` date and `license: "MIT"`.
  - The license file exists and contains "MIT".
  - The `test` and `build` scripts in `package.json` never call `affect:import` or `affect:versions`.

### affect-theme
- Goal: Write the project patch layer from plan "Approach" and "Focus". Screens: all, plus `kept-components` and `badge`.
  - **`affect-theme.css`**, loaded after `affect-registry.css`:
    - **Variable mapping.** Map every `--aui-*` used by the generated CSS to semantic tokens on `:root`. Map the component variables the registry hard-codes in hex (such as `--ui-tf-text`, washes, danger edges and `--ui-bdg-purple-*`) to tokens. No raw colors: only `var(--…)`, `transparent` or `color-mix` of tokens.
    - **Still active.** Use `.ui-bdg.badge-active { --bg: var(--brand-tint); --fg: var(--brand-text); --dot: var(--brand); }`.
    - **Focus.** Write the two focus rules exactly as in plan "Focus":
      - `html:not([data-focus-source="pointer"]) :is(.ui-tf__box, .ui-ta__box):has(:focus-visible)`;
      - `html :is(.ui-sel__field, .ui-seg__opt, .ui-dm__item, .ui-pm__item, .menu-trigger, .hint):focus-visible`;
      - each gives a 2 px solid `var(--focus)` ring with a 2 px offset.

      Never use `:where()` for these selectors: it has zero specificity and loses to `[tabindex="-1"]:focus-visible { outline: none }` in `base.css:58`. This task only uses the `data-focus-source` attribute. The fields task sets it.
    - **Motion.** The skeleton is static: the sweep is `none` on the element and its pseudo-elements. The badge live animation is `none`. The segmented indicator moves both edges with one transition. All animations and transitions are removed under reduced motion.
    - **Link items.** Style the portaled link items (`a.ui-dm__item`, `a.ui-pm__item`) like the registry buttons: no underline, same color, hover and highlight.
    - **Hand-built components.** Align Button (all variants and states: matte, no gradient, glow or pill), Chip, Notice, Feedback and Tray to Classic radius, edge, spacing, type and color tokens.
    
    Confirm class and variable names from the ported files.
  - **Rule comments.** Every rule carries a reason comment.
  - **`affect/README.md`.** It holds:
    - the provenance per item (name, style, URL, hash, date) and the commands;
    - a patch table with one row per override (rule, value, reason);
    - the adapter compositions with their reasons and the internal selectors they rely on (drag blocking on the segmented control; link portals into `.ui-dm__list` and `.ui-pm__items`);
    - the hand-built list with reasons: Button, Chip, Notice, Feedback, Tray, Match, Recent post, Popular, the catalog's tool selects, and the reply field if it stays hand-built.
  - **`index.css`.** Import `affect-registry.css`, then `affect-theme.css`, after `otp-input.css` and before `discover.css`.
  - **Old CSS.** Delete the CSS of replaced controls from `components.css` and `app.css`: `.input*` except the `.input-leading` layout, `.textarea`, `.choice*`, `.tabs`, `.segmented`, the `.skeleton` sheen, `.tooltip*`, the `.hint` popup, `.menu-list`, `.badge-*` and `.empty`. Keep any rule an existing test measures.
  - **Profile card.** Position it under `.shell-profile` (opens up) and `.profile-compact` (opens down).
- Files: design-system/src/styles/affect-theme.css, design-system/src/styles/index.css, design-system/src/styles/components.css, design-system/src/styles/app.css, design-system/affect/README.md, design-system/tests/affect-theme.test.mjs
- Depends: affect-import
- Criteria: 3, 4, 10, 11, 12, 15, 16, 17, 18
- Tests:
  - Every `--aui-*` name in `affect-registry.css` is defined in `affect-theme.css`.
  - No raw color value remains in `affect-theme.css`.
  - Every override has a reason comment that also appears in the README patch table.
  - The `.ui-bdg.badge-active` rule sets the three brand tokens.
  - Focus rules:
    - the text-box focus rule is scoped under `html:not([data-focus-source="pointer"])`, and no other rule in the file sets `outline` on those boxes;
    - neither focus selector uses `:where(`;
    - using a small specificity calculator: every rule in `base.css` and `affect-registry.css` that sets `outline` to `none` or `0` on a `:focus-visible` selector able to match the focus-ring controls (one of the listed classes, or `[tabindex="-1"]`) has lower specificity than our rule for that control.
  - The `.button*`, chip, notice, feedback and tray rules contain no `gradient`, glow `box-shadow` or 999px/9999px radius.

### adapt-fields
- Goal: Screen `fields`.
  - **`focus-source.ts`.** Create it with an idempotent `installFocusSource()`, which adds capture-phase document listeners:
    - `pointerdown` sets `html[data-focus-source="pointer"]`;
    - `keydown` sets `"keyboard"` when the key is `Tab`, or when the target is not a text-entry element (`input` of a text-like type, `textarea`, `[contenteditable]`);
    - the attribute is absent until the first input.
  - **`TextField` and `PasswordField`** become adapters over `ui/affect/text-field` and call `installFocusSource()` when the module loads. They keep their current props and exports:
    - `label`, `error` and `id` pass through;
    - `hint` always renders below the input, and the error with its icon replaces it and is linked through `aria-describedby`;
    - `hintBelow` is accepted and has no effect;
    - `leading` becomes a prefix wrapped in `<span className="input-leading">`;
    - `labelAction` stays in our label row;
    - `size="lg"` gives 44 px, and 44 px also applies on touch screens and at 680 px and narrower;
    - text is 16 px.
    
    `PasswordField` keeps the Show/Hide text button with `aria-pressed` and the labels "Show password"/"Hide password".
  - **`TextAreaField`** becomes an adapter over `ui/affect/text-area` and calls `installFocusSource()`:
    - `context` stays above the field;
    - `hint` sits below it, replaced by the linked error;
    - it keeps `status` and `limit` (the count shows only when set) and grows with the text;
    - it has no expand button and no send shortcut;
    - it forwards its ref to the native textarea.
  - **The reply field in `FeedPost`** becomes `TextAreaField`. It keeps the same ref, the label "Reply to u/author", value, growth, focus-on-open and return focus, and Enter never sends. If the ref cannot reach the native textarea, keep the reply field hand-built and report that so it is listed (plan risk 8).
- Files: design-system/src/ui/focus-source.ts, design-system/src/ui/TextField.tsx, design-system/src/ui/Field.tsx, design-system/src/discover/FeedPost.tsx
- Depends: affect-import
- Criteria: 7, 15, 20, 21, 22
- Tests: No new file. Browser checks live in `verify-design-system`. The existing `verify.py`, `app/e2e.py` and `app/test_onboarding.py` must pass unchanged.

### adapt-select-tooltip
- Goal: Screens `select` and `tooltip-hint`, plus the Match part of screen `badge`.
  - **`ChoiceMenu`** becomes an adapter over `ui/affect/select`. It keeps `label`, `prefix`, `value`, `options`, `onChange` and `bounded`. Option labels and order stay the same, with no icons or second lines. Typing jumps to an option, and Escape returns focus to the field.
  - **`Hint`** becomes an adapter over `ui/affect/tooltip`. Its trigger is `<span className={"hint " + className} tabIndex={0}>`, so it keeps the class and stays a tab stop. It opens after a wait on hover and at once on keyboard focus, and Escape closes it while focus stays on the trigger.
  - **`Tooltip` and `IconButton`** in `Button.tsx` move onto `ui/affect/tooltip`, with the same props. `Button` itself is unchanged.
  - **`Match`** in `PostMetrics.tsx` keeps the current in-place explanation as a local `MatchHint`, moved here from `ChoiceMenu.tsx` without behavior changes. Tests look for `[role="tooltip"]` inside `.match`. Recent post, Popular and engagement keep `Hint`.
  - **`ProductForm`.** The native `<select className="select">` for the fact kind becomes `ChoiceMenu`, and its `data-key` moves to the trigger.
- Files: design-system/src/ui/ChoiceMenu.tsx, design-system/src/ui/Button.tsx, design-system/src/discover/PostMetrics.tsx, design-system/src/app/ProductForm.tsx
- Depends: affect-import
- Criteria: 7, 20, 21
- Tests: No new file. Covered in `verify-design-system`. The existing `verify.py` match tooltip check and `app/test_feed_match.py` must pass unchanged.

### adapt-segments-states-badge
- Goal: Screens `tabs-theme`, `skeleton`, `empty-feed` and `badge`.
  - **`Tabs`** becomes an adapter over `ui/affect/segmented-control` with `kind="tabs"`:
    - IDs stay `${idPrefix}-tab-${id}`, and `aria-controls` stays `${idPrefix}-panel`;
    - counts go to `count`;
    - tabs are 44 px targets on phones.
  - **`ThemeSwitch`** uses `kind="radio"` with Light, Dark and System. Icons show only when `icons` is set.
  - **No drag.** Both wrap the control in `<div className="seg-host">` with `onPointerDownCapture`, `onPointerMoveCapture`, `onPointerUpCapture` and `onPointerCancelCapture`, each calling `e.stopPropagation()`. The track's drag handlers never run, while clicks and taps select through each option's `onClick` and the keyboard is untouched.
  - **`Skeleton`** becomes an adapter over `ui/affect/skeleton`. It forwards `width` and `height` and adds `className="skeleton"`.
  - **`EmptyState`** becomes an adapter over `ui/affect/empty-state`: `title` and `children` map to `text`, `actions` to `action`, `icon` to our `<Icon>`. Keep `headingLevel`, and the heading outline, where the ported markup allows it. Otherwise stop and report (plan risk 6).
  - **`Badge` and `ActivityBadge`** become adapters over `ui/affect/badge`, and `BadgeTone` and the props stay as they are. Tone mapping:
    - `active` maps to `success` with `dot` and `className="badge-active"`, which gives the Warm look;
    - `quiet` maps to `warning`, `closed` to `neutral`, `error` to `danger` and `planned` to `purple`;
    - `info`, `success` and `neutral` keep their names;
    - `live` is never passed.
- Files: design-system/src/ui/Tabs.tsx, design-system/src/ui/ThemeSwitch.tsx, design-system/src/ui/States.tsx, design-system/src/ui/Badge.tsx
- Depends: affect-import
- Criteria: 7, 10, 17, 20, 21
- Tests: No new file. The drag regression and other checks are in `verify-design-system`. The existing `verify.py` reduced-motion `.skeleton` check and the 44 px tab-target check must pass unchanged.

### adapt-menus
- Goal: Screens `menu-button` and `account-menu`, following plan "Menu composition". Real links stay real anchors: `AppLink` with `href`, routed by the existing `LinkProvider` and `followLink`.
  - **`MenuButton`** becomes an adapter over a controlled `ui/affect/dropdown-menu` (`open` and `onOpenChange`), keeping its props:
    - **Trigger.** A `<button className="menu-trigger hit">` with `triggerProps` spread.
    - **Action items.** Items without `href` become registry items (`checked` for a radio choice with a check, `divider`, `icon`) and run their `onSelect`.
    - **Link items.** Items with `href` are portaled with `createPortal` to the end of `.ui-dm__list[role="menu"]` inside the adapter's own wrapper. Each is an optional `<span className="ui-dm__sep" role="separator">` followed by `<AppLink href role="menuitem" tabIndex={-1} className="ui-dm__item">` with the registry's inner spans.
    - **Keys on a link.** ArrowUp and ArrowDown wrap through `:scope > [role^="menuitem"]:not([aria-disabled="true"])`, and Home and End jump. Escape closes and focuses the trigger. Tab closes. Enter is left to the link.
    - **Clicks on a link.** A plain click closes after routing. Modified and middle clicks are left to the browser: no `preventDefault` and no close handler that cancels them.
    - **ArrowDown on the closed switcher** opens it with the checked item focused.
    - **Product switcher.** Every product with a check on the current one, then a separator, Add product, and Product settings as a link.
  - **`ProfileMenuButton({ label, up, account, items, children })`** is new:
    - it renders our trigger (`menu-trigger hit`, `aria-haspopup="menu"`, `aria-expanded`);
    - while open, it renders `ProfileMenu` with `name`, `email`, an initials avatar and `items={[]}`, and never passes `setup`;
    - it portals Billing and Settings as `AppLink` anchors, and Sign out as a `<button>`, into `.ui-pm__items[role="menu"]`, each with `role="menuitem"`, `tabIndex={-1}`, `className="ui-pm__item"` and the registry's inner spans;
    - it focuses the first item on open; ArrowUp and ArrowDown wrap, and Home and End jump;
    - Escape closes and focuses the trigger; Tab and a pointer down outside close it;
    - it opens upward with `up`, and unmounts when closed.
  - **`AppShell`** uses `ProfileMenuButton` in the sidebar foot (up) and the top-bar avatar (down).
- Files: design-system/src/app/Menu.tsx, design-system/src/app/AppShell.tsx
- Depends: affect-import
- Criteria: 7, 8, 9, 20, 21
- Tests: No new file. Covered in `verify-design-system` (structure, keys, plain clicks) and `verify-app` (modified and middle clicks on the real router). The existing `verify.py` switcher and profile checks (`.product-switch .menu-trigger`, `.shell-profile .menu-trigger`, `menuitem` "Sign out", no `[role="menu"]` after Escape) must pass unchanged.

### catalog-docs
- Goal: Screen `catalog`.
  - **Catalog sections.** Show one section per ported component with the ui-spec states in light and dark themes. Each section shows the item name, retrieval date and license, read from `design-system/affect/registry.lock.json` through a JSON import.
  - **Status labels.** The status section shows every status label from screen `badge`.
  - **Hand-built section.** List Button, Chip, Notice, Feedback, Tray, Match, Recent post, Popular and the catalog's own tool selects, each with its reason.
  - **`DESIGN.md`.** Add a Decisions Log row and short notes covering:
    - the registry source and the patch-layer rule;
    - adapter composition instead of edits to ported files (no drag, link items as real anchors);
    - status labels on the registry badge without the live dot, with Still active in the Warm look;
    - hints below the input;
    - the matte Button kept;
    - the OTP exception unchanged.
  - **`docs/HANDOFF.md`.** Update the #293 row.
- Files: design-system/src/catalog/Catalog.tsx, design-system/src/styles/catalog.css, DESIGN.md, docs/HANDOFF.md
- Depends: affect-theme, adapt-fields, adapt-select-tooltip, adapt-segments-states-badge, adapt-menus
- Criteria: 4, 5
- Tests: No new file. Covered by the catalog checks in `verify-design-system`. `npm test`, including the DESIGN.md token-drift test, must pass.

### verify-design-system
- Goal: Write a Playwright browser check over `dist/`, on the same pattern as `verify.py`: no network, both themes, the same widths, axe included. It implements plan verification rows 4, 5, 7–12, 15–18 and 20–22 exactly as written there, with the catalog parts of rows 8 and 9.
  - Modified clicks and middle-clicks are **not** checked here, because `AppDemo.tsx:73,157` intercepts them. They belong to `verify-app`.
  - It includes a page helper that resolves computed colors (`rgb`, `rgba`, `color(srgb …)`), composites alpha over the effective background behind the element, reads edges from border or the first `0 0 0 1px` box-shadow, and computes the WCAG ratio.
  - Run `npm test`, `npm run build` and `npm run verify` in `design-system/`.
- Files: design-system/verify_affect.py
- Depends: catalog-docs
- Criteria: 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 18, 20, 21, 22, 27
- Tests:
  - Each screen shows the registry root classes.
  - Account menus (row 8, catalog part): the profile card opens up at 1440 px and down at 390 px, with name, email and initials and no setup bar. Billing and Settings are `a[href]` menu items with the expected `href`. A plain click on Settings changes the demo screen and closes the menu. Sign out runs its action.
  - Product switcher (row 9, catalog part): products are `menuitemradio`, the current one checked, then a separator, Add product and Product settings as `a[href]` with the expected `href`. Arrow keys wrap across actions and links. Escape on the link returns focus. A plain click changes the demo screen.
  - Still active's computed background, text and dot equal the resolved `--brand-tint`, `--brand-text` and `--brand` in both themes. The dot has no animation and stays stable when sampled 1 s apart. Other tones never use brand colors, no badge is live, and Match, Recent post and Popular have no `.ui-bdg`.
  - Buttons have `background-image: none` in every variant and state.
  - Focus ring in both themes:
    - Tab gives the ring, and a click gives none;
    - arrowing onto `tabIndex={-1}` menu items gives the ring on registry action items, portaled link items (Product settings, Billing, Settings) and Sign out;
    - click A, then Tab to B (ring), then Shift+Tab back to A (ring);
    - Tab into A, then click B (no ring);
    - typing after a click gives no ring;
    - Enter on Reply puts the ring on the reply field;
    - after clicking the switcher, ArrowDown puts the ring on the focused item.
  - Rendered contrast in both themes and in each state: text at least 4.5:1 against its effective background; field edges and focus rings at least 3:1 against the adjacent surface and the control's fill.
  - The skeleton and its pseudo-elements show `animationName: none`, and every running animation has a finite iteration count.
  - In dark theme, no ported root uses a registry light fallback color.
  - Keyboard: Tab order, arrows, Home and End, Enter and Space work, and Escape returns focus.
  - Drag regression on the tabs and the theme switch, with a mouse and with touch: pressing and moving across the options never changes the value and never sets `[data-pressed]`. A click and a tap each select, and so do the arrow keys.
  - Accessibility snapshot: names, roles and the states selected, checked, expanded, current, invalid and described-by match the baselines written in the test.
  - Fields: the label is visible; the hint sits below the input on every field; the error replaces it and is linked; Show/Hide works; text is 16 px; and the input is 44 px at 680 px and on coarse pointers.
  - `git diff main` is empty for the existing test files.

### verify-app
- Goal: Write a Playwright check against the real Discover server with its unchanged CSP, on the same pattern as `app/e2e.py`: temporary database, fake mailer and source, nothing leaves the machine.
  - It walks sign-in, onboarding, feed, product, signals, settings and billing.
  - It owns the real-router link checks of plan rows 8 and 9 for three links: Settings to `/settings` and Billing to `/billing`, in the sidebar account menu at 1440 px and the top-bar menu at 390 px, and Product settings to `/product`, in the product switcher.
  - The proof rules are those of plan risk 16:
    - A Ctrl or Cmd+click or middle-click passes only when it opens a new page on the browser context whose URL path, after it loads, equals the expected route, while the original page keeps its URL.
    - There is no fallback. If no page opens, or one opens at another URL, the case is recorded as "unverified: <link> <click type>", and the script exits non-zero and lists all unverified cases.
  - Run the full app and Discover suites as the final step.
- Files: app/e2e_affect.py
- Depends: catalog-docs
- Criteria: 2, 6, 8, 9, 19, 27
- Tests:
  - No `securitypolicyviolation` events and no console CSP errors on any screen.
  - `document.querySelectorAll('style').length === 0` after every screen.
  - Controls are styled, for example `.ui-tf__box` has a non-zero edge.
  - For each of the three links:
    - a plain click routes in place to the expected route with no new document and closes the menu;
    - Ctrl or Cmd+click opens a new page whose URL path equals the expected route, and the original URL is unchanged;
    - a middle-click (`click(button="middle")`) opens a new page whose URL path equals the expected route, and the original URL is unchanged;
    - any case without such a page fails as unverified.
  - Then these pass: `npx tsc --noEmit`, `npm run build`, `python e2e.py`, `python test_feed_match.py`, `python test_onboarding.py` and `python -m unittest discover -s discover`, with the existing test files unchanged.

**Order:**
1. `affect-tooling`.
2. `affect-import`.
3. `affect-theme`, `adapt-fields`, `adapt-select-tooltip`, `adapt-segments-states-badge` and `adapt-menus`. These five can run in parallel, at most three at a time.
4. `catalog-docs`.
5. `verify-design-system` and `verify-app`, in parallel.
