UI: required

# Plan for #293: affectUI registry components

Approved screens: `fields`, `select`, `tabs-theme`, `menu-button`, `account-menu`, `tooltip-hint`, `skeleton`, `empty-feed`, `badge`, `kept-components`, `catalog` (from `docs/specs/features/issue-293/ui-spec.md`).

Criteria are numbered 1–27 in the order they appear in `spec.md`: 1–6 are the original Issue checkboxes, 7–27 the specification checkboxes.

## Approach

We vendor ten free Classic items through a manual import script. That script and the separate version check are the only code that talks to the registry, and neither runs in the build, at runtime or in CI. The script writes:
- each component file unchanged except that its inline `<style>` element and its `css` constant are removed;
- one generated, bundled stylesheet;
- a lock file with hashes;
- the raw registry responses it was given.

Every ported file stays identical to that transform of its recorded source, which an offline test proves (criteria 1, 13, 14).

The current public components keep their names and props (`TextField`, `PasswordField`, `TextAreaField`, `ChoiceMenu`, `Tabs`, `ThemeSwitch`, `Skeleton`, `EmptyState`, `Tooltip`, `IconButton`, `Hint`, `Badge`, `ActivityBadge`, `MenuButton`). They become thin adapters that render the ported component. As a result `app/` and most of the design system need no call-site changes, and the hand-built implementations disappear (criteria 4, 7).

Where a ported component's built-in behavior conflicts with the approved spec, the adapter changes it from outside, never by editing the file:
- **Drag on the segmented control.** The adapter blocks the pointer events that drive the drag.
- **Links in menus.** The adapter adds our real link items into the component's own menu container.

DESIGN.md wins on visual conflicts through one hand-written stylesheet loaded after the generated one. It does three things:
- maps `--aui-*` onto our semantic tokens, which already switch with `html[data-theme]`, so one mapping covers both themes;
- overrides the component-level variables that the registry hard-codes in hex, plus the Still active badge's Warm look;
- adds the focus ring and neutralizes looping motion.

Every override carries a reason comment and appears in a patch table (criteria 3, 10, 15–18).

Pinned items: `text-field`, `text-area`, `select`, `segmented-control`, `skeleton`, `tooltip`, `dropdown-menu`, `profile-menu`, `empty-state`, `badge`. `otp-input` stays outside the pinned list because changes to the OTP component are out of scope; its older port is listed in the provenance README as a legacy port.

## Registry facts this plan relies on

I checked these against the live registry on 2026-12-20.
- **Shape of each item.** It has one file at `files[0].content` and has no `dependencies` and no version field. The version is therefore the SHA-256 of `files[0].content`.
- **How styles are embedded.** Each file renders `<style href="ui-<item>" precedence="default">{css}</style>`, usually preceded by one JSX comment line `{/* React 19 hoists … */}`. It ends with `const css = /* css */ \`…\`;`. `skeleton.tsx` has two such elements (`Skeleton` and `Loading`). `tooltip.tsx` has its element inside the popover span.
- **Imports.** The only import is `react`, plus `"use client"`. Icons are inline SVG paths: Hugeicons Free, MIT.
- **Top layer.** `select`, `dropdown-menu` and `tooltip` use the Popover API (`popover="manual"`). They position with React `style` props, which are applied through CSSOM and so are allowed under `default-src 'self'`.
- **Dark mode.** The selector is `:where(.dark, [data-theme="dark"]) .ui-*`, which already matches our `html[data-theme="dark"]`. Dark blocks use `var(--aui-x, <dark fallback>)`, so a defined `--aui-x` wins in both themes. Some variables are plain hex in both themes, for example `--ui-tf-text: #404040`, `--ui-tf-wash` and `--ui-tf-danger-edge`, and need per-component overrides. Field edges are drawn with `box-shadow: 0 0 0 1px`, not `border`.
- **Badge colors.** `badge` colors each tone through local custom properties (`--bg`, `--fg`, `--dot`, fed from `--ui-bdg-<tone>-*`), and it accepts `className`. A class-scoped override can therefore recolor one use without touching the ported file.
- **Focus.** `text-field` and `text-area` set `outline: 0` on the input and only darken the edge through `:focus-within`. `tooltip` shows on focus only when the trigger matches `:focus-visible`. Menu items are focused with `tabIndex={-1}`, and our `base.css:58` sets `[tabindex="-1"]:focus-visible { outline: none; }` at specificity (0,2,0).
- **Looping motion.** `skeleton` (`ui-skl-sweep`, infinite) and `badge` (`ui-bdg-live`, used only with `live`) loop. `segmented-control` has a two-edge "stretch" glide.
- **Segmented-control pointer drag.** `onPointerDown`, `onPointerMove`, `onPointerUp` and `onPointerCancel` are React handlers on the inner `.ui-seg__track`:
  - a mouse `pointerdown` already selects and captures the pointer;
  - `pointermove` drags the selection;
  - touch selects on lift.

  Each option button also selects through its own `onClick`, and keys are handled by `onKeyDown` on the track.
- **Menus can't carry links.**
  - `DropdownMenuItem` and `ProfileMenuItem` have a string `label` and `onSelect?: () => void`, with no `href` and no event, and both render items as `<button>`.
  - `dropdown-menu`:
    - it supports a controlled `open` with `onOpenChange`;
    - its list is `.ui-dm__list[role="menu"]`, and it moves between rows by querying the DOM for `:scope > [role^="menuitem"]:not([aria-disabled="true"])`;
    - it closes on a pointer down outside `.ui-dm__panel`, and a click inside the panel doesn't close it.
  - `profile-menu`:
    - it renders `.ui-pm__items[role="menu"]` even when `items` is empty;
    - its own arrow-key handler only moves between `button` elements inside that container.

## Files and why

### Generated by the import script and committed

Dev runs `npm run affect:import` once and commits the output.
- `design-system/affect/registry.lock.json`: the pinned list and the provenance record (criteria 1, 13).
- `design-system/affect/source/<item>.json`: the exact registry responses used. They are the recorded source for the offline check (criterion 14) and the recorded responses for version-check tests (criterion 26).
- `design-system/src/ui/affect/<item>.tsx`: the ten ported components with upstream file names (`text-field.tsx` and so on).
- `design-system/src/styles/affect-registry.css`: the generated, bundled CSS for all items. It has a "generated, do not edit" banner and one section per item with its item name and hash.

### New hand-written files
- `design-system/scripts/affect-registry.mjs`: the shared library, with Node 22 and no dependencies. Interfaces are below.
- `design-system/scripts/affect-import.mjs`: the CLI for `import [item…]` (network) and `--check` (offline).
- `design-system/scripts/affect-versions.mjs`: the report-only CLI.
- `design-system/affect/README.md`: for every item, the provenance (name, style, URL, hash, retrieval date), the commands, the patch table (variable or rule, value, reason), the adapter compositions (drag blocking, link portals) with their reasons, and the list of controls that stay hand-built, each with its reason (criteria 3, 4, 13).
- `design-system/affect/LICENSE-affectui.txt`: the MIT license and copyright line of affectUI. It also carries the Hugeicons Free MIT notice for the inline glyphs (criterion 13 and the license constraint).
- `design-system/src/styles/affect-theme.css`: everything we change on top of the registry, each rule with a reason comment that matches the patch table (criteria 3, 10, 11, 12, 15–18):
  - the `--aui-*` mapping on `:root`;
  - per-component variable overrides;
  - the Still active override: `.ui-bdg.badge-active { --bg: var(--brand-tint); --fg: var(--brand-text); --dot: var(--brand); }`, with the reason "DESIGN.md Warm look: burn red means still warm (owner, 20 December 2026)". The tokens already switch with the theme, so this one rule covers light and dark;
  - the focus rules (see "Focus" below);
  - motion patches;
  - the Button, Chip, Notice, Feedback and Tray alignment.
- `design-system/src/ui/focus-source.ts`: owned by the fields task and imported only by the field adapters (criterion 15). Behavior:
  - It exports an idempotent `installFocusSource(): void`, which adds two document listeners in the capture phase.
  - On `pointerdown`, it sets `document.documentElement.dataset.focusSource = "pointer"`.
  - On `keydown`, it sets `"keyboard"` when the key is `Tab` (with or without modifiers), or when the event target is not a text-entry element (`input` of a text-like type, `textarea`, `[contenteditable]`). Typing inside a clicked field therefore never turns the ring on, while Tab, Shift+Tab, or Enter on a button that moves focus into a field does.
  - Until the first input, the attribute is absent, which counts as keyboard.
- New tests, listed under Verification.

### Changed files
- `design-system/package.json`: adds the scripts `affect:import`, `affect:check` and `affect:versions`, and changes `verify` to `python verify.py && python verify_affect.py`. No new dependencies. `build` and `test` never reach the network.
- `design-system/src/styles/index.css`: imports `affect-registry.css`, then `affect-theme.css`, both after `otp-input.css` and before `discover.css`. That order keeps the patch layer above the generated layer.
- `design-system/src/ui/TextField.tsx`: `TextField` and `PasswordField` become adapters over `affect/text-field`. The current props stay, following screen `fields`:
  - `label`, `error` and `id` pass straight through;
  - `hint` always sits below the input, and the error with its icon replaces it, linked through `aria-describedby`;
  - `hintBelow` stays in the props for compatibility but has no effect;
  - `leading` becomes a prefix wrapped in `<span className="input-leading">`, which `app/e2e.py` and `app/test_onboarding.py` measure;
  - `labelAction` renders in our label row;
  - `size="lg"` keeps 44 px.

  `PasswordField` keeps our Show/Hide text button with `aria-pressed` and the labels "Show password"/"Hide password" (which `verify.py` presses) as the trailing slot. If the registry reveal button can carry those exact labels, use it instead.

  Both call `installFocusSource()` when the module loads.
- `design-system/src/ui/Field.tsx`: `TextAreaField` becomes an adapter over `affect/text-area` that calls `installFocusSource()`. It keeps:
  - `context` above the field;
  - `hint` below the field, replaced by the linked error;
  - `status`;
  - `limit` (the count shows only when it is set);
  - growth with the text.

  No expand button and no send shortcut.
- `design-system/src/ui/ChoiceMenu.tsx`:
  - `ChoiceMenu` becomes an adapter over `affect/select` and keeps `label`, `prefix`, `value`, `options`, `onChange` and `bounded`, with labels and order unchanged;
  - `Hint` becomes an adapter over `affect/tooltip` whose trigger is `<span className={"hint " + className} tabIndex={0}>`. It keeps the class `hint` and stays a tab stop (`app/test_feed_match.py` focuses `.post-source .hint`).
- `design-system/src/ui/Button.tsx`: `Tooltip` and `IconButton` move onto `affect/tooltip`. `Button` keeps its markup, and its visual alignment lives in `affect-theme.css` (criterion 12).
- `design-system/src/ui/Tabs.tsx` and `ThemeSwitch.tsx`: adapters over `affect/segmented-control`.
  - **Tabs** use `kind="tabs"`. They keep `idPrefix`, so tab IDs and `aria-controls` stay `${idPrefix}-tab-${id}` and `${idPrefix}-panel`, and counts move to `count`.
  - **ThemeSwitch** uses `kind="radio"` with Light, Dark and System. Icons show only with `icons`.
  - **No drag (screen `tabs-theme`).** Both wrap the control in `<div className="seg-host" onPointerDownCapture={stop} onPointerMoveCapture={stop} onPointerUpCapture={stop} onPointerCancelCapture={stop}>`, where `stop = (e) => e.stopPropagation()`. In React, stopping propagation during the capture phase keeps the track's own handlers from running. So:
    - there is no press state, drag or pointer capture;
    - a click selects through the option's `onClick`;
    - a press on one option released over another selects nothing, which matches native buttons;
    - touch taps select through `click`;
    - the keyboard is unaffected.
- `design-system/src/ui/States.tsx`: `Skeleton` and `EmptyState` become adapters.
  - `Skeleton` forwards `width` and `height` and adds `className="skeleton"`, which `verify.py` selects.
  - `EmptyState` maps `title`, `children` to `text`, `actions` to `action`, and `icon` to our `<Icon>`. A heading level is not available on the registry title, so the adapter keeps `headingLevel` only if the registry markup allows it. Otherwise Dev reports back (risk 6).
- `design-system/src/ui/Badge.tsx`: `Badge` and `ActivityBadge` become adapters over `affect/badge`. The `BadgeTone` type and both components' props stay unchanged. Tone mapping (screen `badge`):

  | Our tone | Registry badge |
  | --- | --- |
  | `active` | `success` with `dot`, plus `className="badge-active"`; the theme override gives it the Warm look (`brand-tint` background, `brand-text` label, static `brand` dot) |
  | `quiet` | `warning` |
  | `closed` | `neutral` |
  | `error` | `danger` |
  | `planned` | `purple` |
  | `info`, `success`, `neutral` | the same names |

  The base tone for `active` doesn't show; it only gives the badge a defined structure.

  `live` is never passed. A `dot` passed to any other tone stays a still dot in that tone's color.
- `design-system/src/discover/PostMetrics.tsx`: `Match` keeps the in-place hand-built explanation as a local `MatchHint`, which moves here from `ChoiceMenu.tsx` without behavior changes. The match percentage stays hand-built (screen `badge`). `verify.py:431` and `app/test_feed_match.py:128` look for `[role="tooltip"]` inside `.match`, but the registry tooltip is a top-layer sibling. Recent post, Popular and engagement keep using `Hint`, which becomes the registry tooltip.
- `design-system/src/app/Menu.tsx`: see "Menu composition" below.
  - `MenuButton` becomes an adapter over a controlled `affect/dropdown-menu`.
  - A new `ProfileMenuButton` wraps `affect/profile-menu`.
  - Items with `href` stay real `AppLink` anchors, so the existing `followLink` behavior in `app/src/router.ts:46-47` keeps working: plain clicks route in place, and middle or modified clicks are left to the browser.
- `design-system/src/app/AppShell.tsx`: both account menus (sidebar foot with `up`, top-bar avatar) use `ProfileMenuButton` with Billing (link), Settings (link) and Sign out (action). These are all the current items, of which ui-spec names Settings and Sign out. The product switcher stays on `MenuButton`, with Product settings as a link.
- `design-system/src/app/ProductForm.tsx`: the native `<select className="select">` for the fact kind becomes `ChoiceMenu`, and its `data-key` stays on the trigger.
- `design-system/src/discover/FeedPost.tsx`: the reply `<textarea>` becomes `TextAreaField` with the same ref, label "Reply to u/author", value, growth and focus-on-open. Enter must not send. This is the "multi-line field" of screen `fields`; see the risks.
- `design-system/src/styles/components.css` and `app.css`: delete the CSS of replaced controls (`.input*` except `.input-leading` layout, `.textarea`, `.choice*`, `.tabs`, `.segmented`, `.skeleton` sheen, `.tooltip*`, `.hint` popup, `.menu-list`, `.badge-*`, `.empty`). Keep any rule an existing test measures and check the deletions with `rg`. Add positioning for the profile card under `.shell-profile` and `.profile-compact`.
- `design-system/src/catalog/Catalog.tsx` and `catalog.css`:
  - one section per ported component with the ui-spec states in both themes, plus item name, retrieval date and license, read from `affect/registry.lock.json` through a JSON import;
  - a "Hand-built" section listing Button, Chip, Notice, Feedback, Tray, Match, Recent post and Popular, each with its reason;
  - the catalog's own tool `<select>`s stay native catalog chrome, listed with that reason (screen `catalog`, criteria 4, 5).
- `DESIGN.md`: a Decisions Log row and short component notes. They cover:
  - the registry source and the patch-layer rule;
  - adapter composition instead of edits to ported files;
  - status labels on the registry badge without the live dot, with Still active keeping the Warm look (brand tint, brand-text label, static brand-red dot);
  - hints below the input;
  - the matte Button kept.
  
  The OTP shimmer exception stays unchanged (criterion 5).
- `docs/HANDOFF.md`: the matching row.

## Menu composition

This section covers screens `menu-button` and `account-menu`.

**`MenuButton`.** It renders `<DropdownMenu open={open} onOpenChange={setOpen} …>`.
- The trigger render prop renders `<button className="menu-trigger hit">` with `triggerProps` spread. `verify.py` selects it under `.product-switch` and `.shell-profile`.
- Items without `href` become `DropdownMenuItem`s (`checked` makes a radio choice with a check; `divider` and `icon` are mapped) and run their `onSelect`. That covers the products and Add product.
- Items with `href` are taken out of the registry list. While the menu is open, the adapter finds `.ui-dm__list[role="menu"]` inside its own wrapper in a layout effect and uses `createPortal` to render the following at the end of that list:
  - a `<span className="ui-dm__sep" role="separator">` when `divider` is set;
  - `<AppLink href={href} role="menuitem" tabIndex={-1} className="ui-dm__item" data-menu-link …>` with the registry's item inner structure (icon span, label span), so the generated CSS styles it.
- Link items always come after action items. That matches today's order, where Product settings comes last.
- The registry's arrow keys reach the links, because rows are found through the DOM. Keys pressed while a link is focused don't reach the registry's handler, because portal events bubble through our React tree. So the link gets its own `onKeyDown` with the same row selector:
  - ArrowUp and ArrowDown move with wrap-around, and Home and End jump;
  - Escape closes and returns focus to the trigger;
  - Tab closes;
  - Enter is left to the browser and the link.
- Clicking a link closes the menu after `followLink` has run. Middle, Ctrl, Cmd and Shift clicks are left to the browser, and the page stays as it is.

**`ProfileMenuButton({ label, up, account, items, children })`** renders our trigger: the existing markup, `className="menu-trigger hit"`, `aria-haspopup="menu"` and `aria-expanded`.
- While open, it renders `<ProfileMenu name email avatar={<initials>} items={[]} />` inside a wrapper positioned up or down. It never passes `setup`.
- The adapter portals every item into `.ui-pm__items[role="menu"]` as `AppLink` anchors or `<button>`s. Each has `role="menuitem"`, `tabIndex={-1}` and `className="ui-pm__item"` with the registry inner spans. The registry's own button-only handler never runs, because the list holds none of its buttons and portal events bypass it.
- It focuses the first item on open. ArrowUp and ArrowDown wrap, Home and End jump. Escape closes and returns focus to the trigger. Tab and a pointer down outside close it.
- It unmounts the card when closed, because `verify.py` expects no `[role="menu"]` after Escape.

Both adapters rely on these internal selectors of the ported files: `.ui-dm__list`, `.ui-dm__item`, `.ui-dm__sep`, `.ui-pm__items` and `.ui-pm__item`. The README records them. The browser checks fail if a re-import changes them (risk 5).

**Modified clicks in the catalog.** `design-system/src/app/AppDemo.tsx:73,157` intercepts every click on Settings and Product settings to drive the catalog demo, including modified clicks. So the catalog can only check link structure and plain clicks. Modified clicks and middle-clicks are checked in `app/e2e_affect.py` against the real router (rows 8, 9).

## Shared interfaces

These live in `design-system/scripts/affect-registry.mjs` as ESM with no dependencies.

```ts
type LockItem = {
  name: string;               // "text-field"
  style: "classic";
  url: string;                // "https://www.affectui.com/r/text-field.json"
  upstreamPath: string;       // files[0].path
  upstreamSha256: string;     // hex sha256 of files[0].content (the version)
  componentPath: string;      // "src/ui/affect/text-field.tsx"
  componentSha256: string;    // of the written file
  cssSha256: string;          // of this item's CSS section
  retrieved: string;          // "YYYY-MM-DD"
  license: "MIT";
};
type Lock = { registry: "https://www.affectui.com/r"; stylesheet: "src/styles/affect-registry.css"; items: LockItem[] };

export const PINNED: readonly string[];      // the ten names
export function sha256(text: string): string;
/** Pure. Removes every `<style href=… precedence=…>{css}</style>` element (and the
 *  JSX comment line directly above it) and the trailing `const css = /* css *\/ `…`;`.
 *  Throws AffectError("transform", item) if the counts differ from expected
 *  (≥1 element, exactly 1 constant), so an upstream format change stops the import. */
export function transform(item: string, content: string): { tsx: string; css: string };
export function parseItem(json: unknown, item: string): string;  // returns files[0].content or throws AffectError("invalid", item)
export function renderStylesheet(parts: { item: string; sha256: string; css: string }[]): string;
/** Offline. Recomputes from source/*.json: hashes, transform output vs files on disk,
 *  no "<style" in any ported file, stylesheet section per item. Returns problems; [] = ok. */
export function check(root: string): string[];
/** Report-only. `fetchImpl` is injected; never touches the filesystem except reading the lock. */
export async function versions(lock: Lock, fetchImpl: typeof fetch):
  Promise<{ current: string[]; changed: string[]; errors: { item: string; reason: string }[] }>;
export class AffectError extends Error { kind: "network" | "invalid" | "transform"; item: string }
```

CLI behavior:
- **`affect:import [items…]`:** network; writes `source/`, the components, the stylesheet and the lock. Run on demand only. It changes nothing on any failure: it stages everything in memory and writes only after every item succeeds. Exit 0 on success, 2 on an error with a message naming the item.
- **`affect:check`:** offline. Exit 0 when clean; otherwise exit 1 and print each problem.
- **`affect:versions`:**
  - exit 0 with "All N components are current";
  - exit 1 with "Updates available: a, b";
  - exit 2 with "Could not check: <item>: <reason>" on any network, HTTP, JSON or shape error, without printing "current".

  It sends only `GET <registry>/<item>.json`, with no credentials, cookies or custom identifying headers, and never writes files (criteria 23–25).

### Focus

These rules live in `affect-theme.css`.

```css
/* Text-entry boxes: Chrome matches :focus-visible on a mouse click into a text input,
   so the ring is gated on the absence of pointer mode instead of overridden.
   Specificity (0,3,1). */
html:not([data-focus-source="pointer"]) :is(.ui-tf__box, .ui-ta__box):has(:focus-visible) {
  outline: 2px solid var(--focus); outline-offset: 2px;
}
/* Everything else: the browser's own :focus-visible already excludes mouse clicks on buttons.
   Specificity (0,2,1) beats base.css `[tabindex="-1"]:focus-visible { outline: none }` (0,2,0),
   which would otherwise hide the ring on menu items focused with tabIndex -1. */
html :is(.ui-sel__field, .ui-seg__opt, .ui-dm__item, .ui-pm__item, .menu-trigger, .hint):focus-visible {
  outline: 2px solid var(--focus); outline-offset: 2px;
}
```

`:is()` takes the specificity of its most specific argument, which here is one class. So both rules beat any single-class or single-attribute focus rule in `base.css` and in the generated stylesheet, whatever the stylesheet order.

`affect-theme.test.mjs` checks that statically. For every rule in `base.css` and `affect-registry.css` that sets `outline: none` or `outline: 0` on `:focus-visible` and could match these controls (one of the listed classes, or `[tabindex="-1"]`), its specificity must be lower than our matching rule's.

No rule competes with these, so specificity can't reintroduce a ring on click. Dev confirms the exact class and custom-property names from the ported files: the field box, select field, segment option, menu and profile item classes, and the badge's `--bg`, `--fg` and `--dot`.

## Risks and edge cases
1. **Focus on text inputs: resolved.** The reviewer accepted the listener. The ring rule for text boxes only applies outside pointer mode, and the keyboard rule in `focus-source.ts` keeps typing from turning the ring on. The focus selectors use `:is()` with an `html` prefix, so `base.css`'s `[tabindex="-1"]:focus-visible` reset and the registry's own focus rules can't hide the ring on menu items focused with `tabIndex={-1}`. The current hand-built inputs show the ring on click today, so this is a small behavior change in favor of the criterion.
2. **Still active color: resolved.** The owner confirmed on 20 December 2026 that Still active keeps the DESIGN.md Warm look, and ui-spec screen `badge` records it. The override is one class-scoped rule in `affect-theme.css`. `brand-text` on `brand-tint` is already a tested pair, and the dot repeats the text label. If a re-import renames the badge's `--bg`, `--fg` or `--dot` properties, the override silently stops applying. Verification row 10 catches that through computed colors.
3. **Segmented drag: handled by the adapter.** Capture-phase interception relies on React's synthetic event order, which is stable in React 17 and later, and on the drag living in React handlers on the track, as the ported file does today. Side effects:
   - clicks in the track padding between options no longer select the nearest option (the registry's `optionAt` fallback);
   - a press released on a different option selects nothing.

   Nothing today depends on either. The drag regression check (row 20) fails if a re-import moves the drag to native listeners.
4. **Tooltip DOM placement.** The registry tooltip is a top-layer sibling of its trigger, not a child. That is why the Match explanation stays in place and hand-built, which ui-spec allows because the match percentage stays hand-built. Any other test that looks for a tooltip inside its trigger would break; only those two exist (`verify.py:431`, `test_feed_match.py:128`).
5. **Link portals depend on internal markup.** Neither registry menu can render a link itself, so link items are portaled into the menu's own container (see "Menu composition"). The adapters depend on the class names `.ui-dm__list`, `.ui-dm__item`, `.ui-dm__sep`, `.ui-pm__items` and `.ui-pm__item`, on the registry finding rows through the DOM, and on clicks inside `.ui-dm__panel` not closing the menu.
   - **Rendering order.** React renders the registry's own rows in that container too. The adapter's nodes are appended last, and the registry list doesn't change while open, apart from its glow span, which comes before the first row.
   - **Upstream changes.** A re-import that changes any of this fails rows 8, 9 and 20.
   - **Owner fallbacks.** If the owner rejects this coupling:
     - **A.** Registry styling on our own menu markup: robust, but criteria 7 and 8 would need rewording to "registry look".
     - **C.** Buttons that imitate modified clicks: open-in-new-tab is still lost, and the reviewer rejected it.
6. **Empty-state heading level.** If the registry title is not a heading, or has a fixed level, `headingLevel` and the screens' one-`h1` and heading outline could change. Dev checks the ported markup. If needed, the adapter renders our heading through `title` as a node, provided the prop type allows a node. Otherwise Dev reports back before shipping.
7. **Existing tests are a hard contract (criterion 27).** These must survive: `.skeleton` with `animationName: none` under reduced motion, `.menu-trigger` under `.product-switch` and `.shell-profile`, `menuitemradio[aria-checked]` focused on ArrowDown from the closed switcher, `menuitem` "Sign out", no `[role="menu"]` after Escape, `.input-leading`, "Show password", `.post-source .hint` as a tab stop before `.match`, and 44 px targets for `[role="tab"]` on phones (`verify.py:50`). The adapters are designed around each of these. Dev runs all three suites before handing over.
8. **The reply field is the riskiest swap.** It carries a ref, focus-on-open, return focus, draft restore and `verify.py`'s `input_value()` checks. If the ported text area cannot forward a ref to the native textarea, the reply field stays hand-built and aligned, listed with that reason (criterion 4 allows it).
9. **Live registry vs recorded copy.** The live registry can differ from the copy recorded in this plan, so Dev imports once and commits. `transform` stops on any change in the embedding format instead of writing a half-ported file.
10. **License text.** The registry items contain no license or copyright line. Dev takes the MIT copyright line from affectUI's site (license or footer) and stops and asks if none is published.
11. **Contrast.** Some hard-coded hex in the ported CSS (`#404040`, hover washes, danger edges) would bypass the token contrast test. Every override maps onto tokens. Row 16 measures the rendered pairs, because tokens alone don't prove what the composited result looks like.
12. **Reduced motion.** Under reduced motion, every ported animation and transition is removed, matching `verify.py`'s reduced-motion checks. One-shot open and close transitions remain otherwise, as ui-spec allows.
13. **The app has no node tests today.** `app/` has no `tests/*.test.mjs`. Its tests are `app/e2e.py`, `app/test_feed_match.py` and `app/test_onboarding.py`, and those count as the "tests pass in `app/`" of criterion 6.
14. **Hints move below the input.** Screens that placed hints above the input (fields without `hintBelow`) change layout. Existing browser tests check text and labels, not hint position, but Dev runs `verify.py`, `e2e.py` and `test_onboarding.py` to confirm.
15. **Measuring rendered contrast.** Edges are box-shadows, and some colors are `rgba` or `color-mix` (Chrome reports `color(srgb …)`). The measurement parses `rgb`, `rgba` and `color(srgb …)`, composites alpha over the effective background found by walking up the ancestors, and reads edge colors from the first `0 0 0 1px` box-shadow when there is no border.
16. **The catalog demo intercepts link clicks.** `AppDemo.tsx:73,157` handles every click on Settings and Product settings, including modified clicks, so new-tab behavior can't be observed in the catalog. Those checks run against the real app in `app/e2e_affect.py` (rows 8, 9). The expected routes come from `app/src/router.ts`: Settings goes to `/settings`, Billing to `/billing` and Product settings to `/product`.
   - **What counts as proof.** For both Ctrl or Cmd+click and middle-click, the only accepted proof is a new page on the browser context (`context.expect_page`) whose URL path, after it loads, equals the expected route. The original page must keep its URL. There is no fallback. A missing `preventDefault`, an unchanged original page or any other indirect signal never counts as a pass.
   - **When Chromium opens no page.** If Chromium opens no new page within the timeout, or opens one at a different URL, the check records that case as "unverified: <link> <click type>". The run then exits non-zero, so the check fails and lists every unverified case.
   - **If Chromium can't do it.** If a Chromium build turns out unable to open a new page on middle-click, that is reported to the orchestrator as a failing check. Nobody loosens the test.

## Verification by criterion

New test files:
- `design-system/tests/affect-transform.test.mjs`
- `design-system/tests/affect-versions.test.mjs`
- `design-system/tests/affect-port.test.mjs`
- `design-system/tests/affect-theme.test.mjs`
- `design-system/verify_affect.py`, a Playwright check over `dist/`, on the same pattern as `verify.py`
- `app/e2e_affect.py`, a Playwright check against the real Discover server, on the same pattern as `e2e.py`

| # | How it is verified |
| --- | --- |
| 1 | `affect-port.test.mjs` runs `check()` offline: lock hashes match `source/`, `transform()` output equals the files on disk, and the stylesheet has one section per pinned item. `affect-transform.test.mjs` unit-tests `transform` on a fixture with one, then two, style elements, and checks that a fixture without a `css` constant throws. |
| 2 | `affect-port.test.mjs`: no `<style` and no `precedence=` in `src/ui/affect/*.tsx`. The Discover CSP assertion in `discover/test_web.py` stays unchanged. `e2e_affect.py`: after visiting every screen, `document.querySelectorAll('style').length === 0`. |
| 3 | `affect-theme.test.mjs`: every `--aui-*` name used by the generated CSS is defined in `affect-theme.css`, and every override rule has a reason comment that appears in the `affect/README.md` patch table. |
| 4 | `rg` shows no hand-built markup left for the replaced controls (`role="menu"` only inside `affect/` or the menu portals, no `className="tabs"`, `.choice-list`, `.tooltip`). README and catalog list Button, Chip, Notice, Feedback, Tray, Match, Recent post and Popular, plus catalog chrome, each with a reason. |
| 5 | `verify_affect.py` opens the catalog: one section per pinned item showing its name, date and license, and a Hand-built section. QA reads the DESIGN.md log row. |
| 6 | In `design-system/`: `npm test`, `npm run build` and `npm run verify`. In `app/`: `npx tsc --noEmit`, `npm run build`, `python e2e.py`, `python test_feed_match.py`, `python test_onboarding.py` and `python e2e_affect.py`. Then `python -m unittest discover -s discover`. |
| 7 | `verify_affect.py` checks each control's root class (`.ui-tf`, `.ui-ta`, `.ui-sel`, `.ui-seg`, `.ui-skl`, `.ui-tip`, `.ui-dm__panel`, `.ui-pm`, `.ui-est`) on the feed, onboarding, product and settings screens. |
| 8 | **Catalog (`verify_affect.py`)** at 1440 px and 390 px, for each account menu:<ul><li>`.ui-pm` opens from the sidebar row (above the trigger) and from the top-bar avatar (below it), shows name, email and initials, and has no setup bar.</li><li>It offers Billing, Settings and Sign out as `menuitem`s.</li><li>Billing and Settings are `a[href]` with the expected `href` values.</li><li>A plain click on Settings changes the demo screen and closes the menu.</li><li>Sign out runs its action.</li></ul>**Real app (`e2e_affect.py`)**, signed in, on the sidebar menu at 1440 px and the top-bar menu at 390 px, for Settings (`/settings`) and Billing (`/billing`):<ul><li>**Plain click:** routes in place, the URL path becomes the expected route with no new document, and the menu closes.</li><li>**Ctrl+click** (Cmd on macOS) **and middle-click** (`click(button="middle")`): each must open a new page (`context.expect_page`) whose URL path, after it loads, equals the expected route, while the original page keeps its URL.</li><li>**No fallback:** a case that produces no new page, or a page at another URL, is reported as "unverified" and fails the run.</li></ul> |
| 9 | **Catalog:** existing `verify.py` switcher checks, plus `verify_affect.py`:<ul><li>Every product is listed as `menuitemradio`, the current one checked, followed by a separator, Add product, then Product settings.</li><li>Product settings is an `a[href]` with `role="menuitem"` and the expected `href`.</li><li>ArrowDown and ArrowUp move from the last product through Add product to Product settings and back, wrapping at both ends.</li><li>Escape on Product settings closes the menu and focuses the trigger.</li><li>A plain click changes the demo screen.</li></ul>**Real app (`e2e_affect.py`):** on Product settings in the product switcher, the same plain-click, Ctrl or Cmd+click and middle-click checks as row 8, each new page landing on the product settings destination while the original page keeps its URL. |
| 10 | `verify_affect.py` on the catalog status section and a feed card, in light and dark themes. (a) Each label in the criterion renders in `.ui-bdg`, and no `.ui-bdg` carries the live marker. (b) The Still active badge's computed background equals the resolved `--brand-tint`, its text color equals `--brand-text`, and its dot's background equals `--brand`. All three are read from `getComputedStyle(document.documentElement)` for the current theme. (c) The dot has `animationName` `none` and no running `getAnimations()`, on the dot and its pseudo-elements, and it reports the same `opacity` and `transform` when sampled twice 1 s apart. (d) Going quiet, Closed, Posting failed and Planned resolve to the warning, neutral, danger and purple tone colors and never to the brand colors. (e) Match, Recent post and Popular have no `.ui-bdg`. Unit level: `affect-theme.test.mjs` checks that the `.ui-bdg.badge-active` rule sets `--bg`, `--fg` and `--dot` to `var(--brand-tint)`, `var(--brand-text)` and `var(--brand)`. |
| 11, 12 | `affect-theme.test.mjs`: the Button, Chip, Notice, Feedback and Tray rules use only radius, edge, spacing, type and color tokens, with no `gradient`, `box-shadow` glow or `border-radius: 9999px`/`999px` on `.button*`. `verify_affect.py`: computed `background-image: none` on every button variant and state, in both themes. QA compares against screen `kept-components`. |
| 13 | `affect-port.test.mjs`: every lock item has `name`, `style: "classic"`, `url`, a 64-hex `upstreamSha256`, an ISO `retrieved` date and `license: "MIT"`, and `LICENSE-affectui.txt` exists and contains "MIT". |
| 14 | Same as 1: byte equality of transform(recorded source) against the file on disk, plus the `affect-theme.css` override rule from 3. |
| 15 | `verify_affect.py`, in light and dark themes. "Ring" means a computed outline of 2 px, solid, in the resolved `--focus` color, offset 2 px; for fields it is measured on the `.ui-tf__box`/`.ui-ta__box`.<ul><li>**Keyboard focus:** Tab to every ported control and expect the ring.</li><li>**Menu items with `tabIndex={-1}`:** use the arrow keys to reach the registry action items, the portaled link items (Product settings, Billing, Settings) and Sign out, and expect the ring on each one.</li><li>**Mouse focus:** click each control and expect no ring.</li><li>**Mouse to keyboard:** click field A (no ring), press Tab (field B shows the ring), press Shift+Tab (field A shows the ring).</li><li>**Keyboard to mouse:** Tab into field A (ring), then click field B (no ring on either).</li><li>**Typing:** click field A and type text (still no ring).</li><li>**Enter on a button:** Tab to the Reply button and press Enter (the focused reply field shows the ring).</li><li>**Clicked menu, then keys:** click the product switcher and press ArrowDown (the focused menu item shows the ring).</li></ul>`affect-theme.test.mjs`: no outline-removing `:focus-visible` rule in `base.css` or `affect-registry.css` that can match these controls (including `[tabindex="-1"]:focus-visible`) has specificity at or above our matching rule's. |
| 16 | `verify_affect.py` measures rendered contrast in both themes, on the catalog and on the feed, onboarding and settings screens, in each state (rest, hover, keyboard focus, error, disabled excluded). A page helper resolves every color to sRGB, composites alpha over the effective background behind the element (walking up the ancestors), and computes the WCAG ratio.<ul><li>**Text, 4.5:1 or more:** label, value, hint, error, count, select value and options, tab and segment labels, menu and profile items, profile name and email, tooltip text, badge text and empty-state title and text, each against its own effective background.</li><li>**Field edges, 3:1 or more:** the edge color of `.ui-tf__box`, `.ui-ta__box` and `.ui-sel__field` (border, or the first `0 0 0 1px` box-shadow) against the effective background of the surface around the box, and against the box's own fill.</li><li>**Focus rings, 3:1 or more:** the outline color against the surface outside the ring and against the control's fill.</li></ul>The existing `contrast.test.mjs` keeps checking the tokens. `affect-theme.test.mjs` checks that `affect-theme.css` contains no raw colors. |
| 17 | `verify_affect.py`: on the loading feed and the catalog, every `.ui-skl` and its `::before`/`::after` reports `animationName` `none` (static) at normal motion, and every running animation on the page has a finite iteration count. The OTP shimmer checks in `verify.py` still pass. |
| 18 | `verify_affect.py` in dark theme: the computed background and text of each ported root equal our dark tokens, and no computed color equals a registry light fallback (`#ffffff`, `#171717`, `#e6e6e8`). |
| 19 | `e2e_affect.py` against the Discover server: collect `securitypolicyviolation` events and console CSP errors across sign-in, onboarding, feed, product, signals, settings and billing. Expect zero violations and styled controls (for example a non-zero edge on `.ui-tf__box`). |
| 20 | `verify_affect.py`, keyboard only: Tab order unchanged on each screen. Arrows move in select, menus and tabs; Home and End work. Enter or Space activates. Escape closes the select, menu and tooltip, with focus back on the trigger. **Drag regression**, on the tabs and the theme switch, with a mouse and with a touch context:<ul><li>`mouse.down` on the selected option, move across the other options in steps, then `mouse.up` over the last one: the value and `aria-selected`/`aria-checked` never change during the move, and no `[data-pressed]` appears.</li><li>A plain click on another option selects it.</li><li>A tap selects it.</li><li>Arrow keys still select.</li></ul>The existing `verify.py` keyboard and mobile pass. |
| 21 | `verify_affect.py` reads the accessibility snapshot (`page.accessibility.snapshot()`) of each replaced control. Expect the same name and role as the baseline values written in the test, `aria-selected` on tabs, `aria-checked` on radios and menu choices, `aria-expanded` on triggers, `aria-current` on navigation, and `aria-invalid` plus `aria-describedby` pointing at the hint or error text on fields. Link menu items keep role `menuitem` and their names. |
| 22 | `verify_affect.py`, for every field with a hint (screen `fields`):<ul><li>The label stays visible above the input.</li><li>The hint's bounding box is below the input's, on every screen, including fields that pass `hintBelow` and fields that don't.</li><li>With an error, the hint is gone and the error with its icon sits below the input, and the input's `aria-describedby` names the error.</li><li>Show/Hide works.</li><li>The computed font size is 16 px, and the input height is 44 px at 680 px and in a touch (coarse-pointer) context.</li></ul> |
| 23 | `affect-versions.test.mjs` uses a fake `fetch` over inline fixtures and expects all current and exit 0. With one item changed, it expects `changed` to equal that item and exit 1, with the item named in the output. |
| 24 | The same test runs the CLI against a temporary copy of the root and checks that no file changed (byte comparison before and after), with every outcome covered. |
| 25 | Fake `fetch` rejects, returns 404, returns non-JSON, or returns JSON without `files`: expect exit 2, the item and reason printed, and no "current" text. |
| 26 | The tests set `globalThis.fetch` to throw. CI and `npm test` never call `affect:import` or `affect:versions`, which `affect-port.test.mjs` checks by reading the `test` and `build` scripts in `package.json`. The existing CI job is unchanged. |
| 27 | `git diff main -- design-system/verify.py design-system/tests/*.test.mjs app/e2e.py app/test_*.py discover/test_*.py` is empty, except for the new test files, and all suites pass (row 6). |

## Orchestrator decision during implementation

On 20 December 2026 the `adapt-select-tooltip` Dev found that `affect/select` exposes `combobox` and `option`, while the toolbar `ChoiceMenu` exposes `button` and `menuitemradio`, which `app/test_feed_match.py` and screen readers rely on (criteria 21, 27). Decision, recorded in ui-spec screen `select`:
- `ChoiceMenu` becomes an adapter over `affect/dropdown-menu` with radio items (`checked` set on every item), keeping its props, the `button` trigger with the current value and the `menuitemradio` roles.
- The product form's fact kind, a native `<select>` today, uses a new `SelectField` adapter over `affect/select` exported from `ChoiceMenu.tsx`. It keeps the `combobox` role and its `data-key` on the trigger.
- Both stay in the `adapt-select-tooltip` card's files. Criterion 7's "choice menu (select)" is met by these two registry components.

On 20 December 2026 the `verify-app` Dev found that the `ThemeSwitch` adapter over `affect/segmented-control` exposes Light, Dark and System as radios, while main exposes toggle buttons with `aria-pressed` inside a `group`, which `app/e2e.py:529` relies on (criteria 21, 27). Decision, recorded in ui-spec screen `tabs-theme`:
- `toggle-group` becomes the eleventh pinned item, imported with the same script and checked by the same offline check.
- `ThemeSwitch` becomes an adapter over `affect/toggle-group` with `type="single"`. It ignores the `null` that a second press on the pressed item emits, so one option always stays on. `Tabs` stays on `affect/segmented-control`.
- The patch layer covers `toggle-group` like the other items (token mapping, 44 px targets, focus ring), and every "ten items" text becomes "eleven".

