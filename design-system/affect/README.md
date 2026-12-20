# affectUI Classic in earsburning

The bundled components use the [MIT license notices](LICENSE-affectui.txt) for affectUI and the Hugeicons Free glyphs. The import moves each item's embedded styles into the bundled stylesheet. The project theme loads after the bundle.

## Provenance

The hash is the SHA-256 of the registry item's upstream file content. The committed [lock](registry.lock.json) also records the output hashes.

| Item | Style | Source | Upstream SHA-256 | Retrieved |
| --- | --- | --- | --- | --- |
| `text-field` | Classic | [Registry item](https://www.affectui.com/r/text-field.json) | `466dc0c3d4eaf6bcfb7a0eca035b6d4affd26dc254f6f5a0ff985d660cbfb1b6` | 2026-12-20 |
| `text-area` | Classic | [Registry item](https://www.affectui.com/r/text-area.json) | `1ad809803815e0b6908e07f81b1db18a4b3c3b3ecbfb9d8bf09b70bcce8dd50e` | 2026-12-20 |
| `select` | Classic | [Registry item](https://www.affectui.com/r/select.json) | `38183275b398d0dc6ef3d4616f73e016a7876f896f35c16cbb7b33e99873bc14` | 2026-12-20 |
| `segmented-control` | Classic | [Registry item](https://www.affectui.com/r/segmented-control.json) | `6e4303382350f70b232e451816113855311512e7197410984bac4a764064f730` | 2026-12-20 |
| `skeleton` | Classic | [Registry item](https://www.affectui.com/r/skeleton.json) | `a2e1dffc943448bbae17d83170cd4ff6d4940dd1e8da90fcc428d04eeac4b759` | 2026-12-20 |
| `tooltip` | Classic | [Registry item](https://www.affectui.com/r/tooltip.json) | `8d1634b5f7ea343fee1439fd87c110c175e5abba832fa2fc962fde9d7ab4b6e7` | 2026-12-20 |
| `dropdown-menu` | Classic | [Registry item](https://www.affectui.com/r/dropdown-menu.json) | `4dd402c22bff7ba4cb40958278f53dc78832f842c33b409b31ae1f1d87d7508d` | 2026-12-20 |
| `profile-menu` | Classic | [Registry item](https://www.affectui.com/r/profile-menu.json) | `608da39abcdc3cc651fe12298f763db0b05ef6e94de00a19714b53e509946b5b` | 2026-12-20 |
| `empty-state` | Classic | [Registry item](https://www.affectui.com/r/empty-state.json) | `425c9c03937cbb1d289cc1632958f4b94e018bcdb9de2c980b60968ff929793f` | 2026-12-20 |
| `toggle-group` | Classic | [Registry item](https://www.affectui.com/r/toggle-group.json) | `1ddf35a0ed451bfcf2c53715d0dcb90ac15321f32db8d3b369534743c3e045d1` | 2026-12-20 |
| `badge` | Classic | [Registry item](https://www.affectui.com/r/badge.json) | `d08ed5ce421b57d2aeee7c7863d6d10f5b65defc0f91b0297fc2ccd21d2b7244` | 2026-12-20 |

The [legacy OTP input](../src/ui/OtpInput.tsx) is the earlier Classic port of [otp-input](https://www.affectui.com/r/otp-input.json). It is first visible in the worktree history on 18 December 2026. That port did not record an upstream hash or retrieval date. Its stylesheet retains the approved email-code shimmer.

## Commands

Run from `design-system/`.

- `npm run affect:import` retrieves every pinned item and updates the recorded source, component files, CSS bundle and lock.
- `npm run affect:import -- <item>` refreshes the named item.
- `npm run affect:check` verifies the checked-in files against the recorded source and lock offline.
- `npm run affect:versions` reports registry updates without changing files. It exits with 0 when current, 1 when updates are available and 2 when a registry check fails.
- To add a new free affectUI Classic item, add its slug to `PINNED` in `design-system/scripts/affect-registry.mjs`, run `npm run affect:import -- <item>`, record provenance above, add any theme patches and adapter exports, and run `npm run affect:check` alongside the design-system tests and `verify`.

## Adapter composition

- Tabs stop pointer-down, move, up and cancel in capture on `.seg-host`. The captured events would otherwise drive the registry's drag selection on `.ui-seg__track`. The `.ui-seg__opt` click handlers and keyboard paths still select.
- The theme switch uses `toggle-group` in single mode. Pressing the current option emits `null`, which the adapter ignores to keep a theme selected. Arrow keys move focus and Space or Enter applies the theme.
- The product menu portals real links into `.ui-dm__list[role="menu"]` with `.ui-dm__item` and `.ui-dm__sep`. This preserves ordinary, modified and middle clicks and lets the registry's row query include the links alongside its buttons.
- The account menu portals real links and the Sign out button into `.ui-pm__items[role="menu"]` using `.ui-pm__item`. Its adapter moves focus across links and buttons because the registry's keyboard handler only queries buttons. The card is anchored from `.shell-profile` or `.profile-compact`.

## Hand-built components

| Component | Reason |
| --- | --- |
| Button | The application uses a matte button with its own action variants and loading and disabled states. |
| Chip | The application needs removable selections and actionable suggestions. |
| Notice | Inline messages combine long copy, an icon and optional actions. |
| Feedback | Feedback uses the application's live announcements and transient actions. |
| Tray | The tray groups surface cards with shared header and footer actions. |
| Match | The percentage and in-place explanation communicate how checked requirements fit the post. |
| Recent post and Popular | These are compact post details with explanations. |
| Catalog tool selects | Native selects operate the catalog's own scenario controls. |

## Theme patches

Values below are applied in [affect-theme.css](../src/styles/affect-theme.css). The semantic tokens supply the light and dark values.

| Rule | Value | Reason |
| --- | --- | --- |
| `:root` | `--aui-blue: var(--info); --aui-border: var(--border); --aui-border-strong: var(--field-border); --aui-danger: var(--error); --aui-danger-soft: var(--error-tint); --aui-ease: var(--ease-out); --aui-focus: var(--focus); --aui-font: var(--font); --aui-info: var(--info); --aui-info-soft: var(--info-tint); --aui-ink: var(--ink); --aui-muted: var(--text-muted); --aui-overlay: var(--surface); --aui-placeholder: var(--text-muted); --aui-radius: var(--radius-md); --aui-radius-lg: var(--radius-lg); --aui-radius-sm: var(--radius-sm); --aui-red: var(--error); --aui-shadow-popover: var(--shadow-pop), 0 0 0 1px var(--border); --aui-subtle: var(--subtle); --aui-success: var(--success); --aui-success-soft: var(--success-tint); --aui-surface: var(--surface); --aui-warning: var(--cooling); --aui-warning-soft: var(--cooling-tint)` | Use application tokens for Classic surfaces and ensure placeholder and count text stay legible. |
| `.ui-tf` | `--ui-tf-line: var(--field-border); --ui-tf-text: var(--text); --ui-tf-wash: var(--subtle); --ui-tf-readonly: var(--subtle); --ui-tf-danger-edge: var(--error); --ui-tf-danger-edge-focus: var(--error); --ui-tf-danger-wash: var(--error-tint)` | Keep text-field edges and messages legible in both themes. |
| `.ui-ta` | `--ui-ta-line: var(--field-border); --ui-ta-text: var(--text); --ui-ta-wash: var(--subtle); --ui-ta-readonly: var(--subtle); --ui-ta-danger-edge: var(--error); --ui-ta-danger-edge-focus: var(--error); --ui-ta-danger-wash: var(--error-tint)` | Give text areas the same edge and message contrast as text fields. |
| `.ui-sel` | `--ui-sel-line: var(--field-border); --ui-sel-glow: var(--subtle); --ui-sel-readonly: var(--subtle); --ui-sel-shadow-menu: var(--aui-shadow-popover); --ui-sel-danger-edge: var(--error); --ui-sel-danger-wash: var(--error-tint)` | Match the select edge, option highlight and error colors to the fields. |
| `.ui-tf__message, .ui-ta__message, .ui-sel__message` | `animation: none` | Show field hints and errors at full contrast as soon as they appear. |
| `.ui-tf .ui-tf__input, .ui-ta .ui-ta__input` | `font-size: var(--type-reading-size); line-height: var(--type-reading-line)` | Use the reading type size for text users enter. |
| `.ui-tf[data-size="lg"], .ui-sel[data-size="lg"]` | `--h: var(--control-lg)` | Keep large fields at the application control height. |
| `@media (max-width: 680px), (pointer: coarse)` | `See scoped rules below` | Give fields full-size targets on phones and touch screens. |
| `.ui-tf[data-size], .ui-sel[data-size]` | `--h: var(--target-min)` | Apply the minimum target across all field and select sizes. |
| `.ui-seg__opt` | `min-height: var(--target-min)` | Keep tabs at the 44 px target on every screen. |
| `.ui-tf__box:has(.input-leading)` | `position: relative` | Keep the leading icon inside the input geometry used by the onboarding forms. |
| `.ui-tf__affix[data-side="start"]:has(> .input-leading)` | `position: absolute; inset-inline-start: var(--px); margin: 0` | Overlay the leading icon while leaving the registry affix in its own slot. |
| `.ui-tf__box:has(.input-leading) .ui-tf__input` | `padding-inline-start: calc(var(--space-lg) + var(--space-sm))` | Reserve the leading icon's space inside the native input. |
| `.ui-seg` | `--ui-seg-count: var(--selected-row); --ui-seg-accent-soft: var(--info-tint); --ui-seg-pill-shadow: var(--shadow-card), 0 0 0 1px var(--border)` | Use the application tray and selection colors for segmented controls. |
| `.ui-tgl` | `--ui-tgl-tray: var(--tray); --ui-tgl-pill-shadow: var(--shadow-card), 0 0 0 1px var(--border); --ui-tgl-line-strong: var(--field-border); --ui-tgl-fill: var(--selected-row); --ui-tgl-wash: var(--ghost-hover)` | Use themed selection colors, edges and shadows for both toggle group variants. |
| `.ui-tgl[data-size]` | `--ui-tgl-h: var(--target-min)` | Keep every toggle button at least 44 px tall and wide at every input size. |
| `.ui-tgl[data-variant="tray"]` | `padding: max(var(--ui-tgl-pad), var(--space-xs)); scroll-padding-inline: var(--space-xs)` | Reserve room for the keyboard ring inside the scrolling toggle tray. |
| `.ui-tgl[data-variant] .ui-tgl__item:focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px; z-index: 2` | Draw the full keyboard ring above adjacent buttons, including in the tray. |
| `.ui-tgl[data-variant="buttons"] .ui-tgl__item:not([aria-pressed="true"])` | `box-shadow: inset 0 0 0 1px var(--ui-tgl-line), var(--shadow-card)` | Use the themed edge and shadow on unpressed buttons. |
| `@media (hover: hover)` | `See scoped rules below` | Use the themed shadow and stronger edge on hover. |
| `.ui-tgl[data-variant="buttons"] .ui-tgl__item:not([aria-pressed="true"]):not(:disabled):hover` | `box-shadow: inset 0 0 0 1px var(--ui-tgl-line-strong), var(--shadow-card)` | Keep the stronger hover edge on available, unpressed buttons. |
| `.ui-skl` | `--ui-skl-fill: var(--tray); --ui-skl-sheen: transparent` | Use the application tray as the static loading fill. |
| `.ui-tip` | `--ui-tip-bg: var(--primary); --ui-tip-ink: var(--on-primary); --ui-tip-muted: var(--on-primary); --ui-tip-key: color-mix(in srgb, var(--on-primary) 12%, var(--primary)); --ui-tip-shadow: var(--aui-shadow-popover)` | Keep the tooltip and its keyboard hint legible in both themes. |
| `.ui-dm` | `--ui-dm-glow: var(--subtle); --ui-dm-danger-glow: var(--error-tint)` | Use the same row highlight and danger wash throughout the menu. |
| `.ui-pm` | `--ui-pm-off: var(--subtle); --ui-pm-badge: var(--error); --ui-pm-badge-wash: var(--error-tint); --ui-pm-tray: var(--tray); font-size: var(--type-body-size); line-height: var(--type-body-line)` | Match the profile frame and optional setup colors to the application. |
| `.ui-pm__card` | `box-shadow: var(--shadow-card)` | Match the shadow on the profile card to the other application cards. |
| `.ui-pm--account .ui-pm__card > .ui-pm__user` | `display: none` | Hide the duplicate profile header when the account identity is inside the menu. |
| `.ui-pm--account .ui-pm__item` | `min-height: var(--target-min)` | Keep account actions at the 44 px touch target on every screen. |
| `.ui-dm__item` | `min-height: var(--target-min)` | Give each dropdown row a 44 px clickable area on every screen. |
| `.ui-sel__option` | `min-height: calc(var(--target-min) + 1px)` | Allow for Chromium snapping hit tests at fractional select popup edges. |
| `.ui-pm__item:active` | `background: var(--selected-row)` | Use the normal row selection fill while a profile item is pressed. |
| `.ui-pm__track` | `background: var(--border)` | Use the application edge token on the profile setup track. |
| `.ui-est` | `--ui-est-tile-shadow: var(--shadow-card); --ui-est-frame: var(--subtle)` | Give the empty state a themed frame and a muted icon tile. |
| `.ui-bdg` | `--ui-bdg-neutral-bg: var(--closed-tint); --ui-bdg-neutral-fg: var(--closed); --ui-bdg-neutral-dot: var(--closed); --ui-bdg-purple-bg: var(--closed-tint); --ui-bdg-purple-fg: var(--closed)` | Use closed colors for neutral and planned statuses in both themes. |
| `.ui-bdg.badge-active` | `--bg: var(--brand-tint); --fg: var(--brand-text); --dot: var(--brand)` | DESIGN.md Warm look: burn red means still warm (owner, 20 December 2026). |
| `html:not([data-focus-source="pointer"]) :is(.ui-tf__box, .ui-ta__box):has(:focus-visible)` | `outline: 2px solid var(--focus); outline-offset: 2px` | Show keyboard focus on the field box while keeping mouse-focused text entry ring-free. |
| `html :is(.ui-sel__field, .ui-seg__opt, .ui-dm__item, .ui-pm__item, .menu-trigger, .hint):focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px` | Keep the keyboard ring visible on controls and programmatically focused menu items. |
| `html :is(.ui-sel__trigger, .ui-tf__action, .ui-ta__expand):focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px` | Give upstream Select triggers and optional field actions the keyboard ring too. |
| `html[data-focus-source="pointer"] :is(.ui-sel__field, .ui-sel__trigger):focus-visible` | `outline: none` | Gate the select ring on keyboard input even when the browser retains focus-visible after a click. |
| `.ui-seg[data-variant="underline"] .ui-seg__opt:focus-visible` | `outline-offset: 2px` | Override Classic's inset ring on underlined options. |
| `.ui-seg .ui-seg__scroller, .ui-seg[data-variant="underline"] .ui-seg__scroller` | `padding: max(var(--ui-seg-pad), var(--space-xs))` | Reserve room for the segment focus ring inside the scrolling container. |
| `.ui-dm__list` | `padding: var(--space-xs)` | Reserve room for the focus ring inside the scrolling menu list. |
| `.ui-pm__items` | `padding: var(--space-xs); scroll-padding: var(--space-xs)` | Keep the full keyboard ring inside the profile menu scroll area. |
| `.ui-dm__glow` | `inset-inline: var(--space-xs)` | Keep the moving menu highlight aligned with the padded list rows. |
| `.ui-skl, .ui-skl::before, .ui-skl::after, .ui-skl-loading` | `animation: none` | Keep loading placeholders and their sheen layers still. |
| `.ui-bdg__dot[data-live]::after` | `animation: none; content: none` | Suppress the live halo even if a caller enables the registry's live prop. |
| `.ui-seg__pill, .ui-seg__pill[data-dir]` | `transition: left var(--dur-control) var(--ease-out), right var(--dur-control) var(--ease-out)` | Move both edges of the segmented indicator together in either direction. |
| `a.ui-dm__item, a.ui-pm__item` | `text-decoration: none` | Portaled links share the registry item layout without link underlines. |
| `a.ui-dm__item:hover, a.ui-dm__item:focus-visible` | `background: var(--ui-dm-glow); color: var(--ui-dm-ink)` | Highlight a portaled dropdown link where the button highlight would appear. |
| `.shell-profile .ui-pm` | `position: absolute; z-index: 20; inset: auto 0 calc(100% + var(--space-xs)); width: 100%` | Anchor the sidebar profile card above its trigger. |
| `.profile-compact .ui-pm` | `position: absolute; z-index: 20; inset: calc(100% + var(--space-xs)) 0 auto auto; width: min(240px, calc(100vw - 2 * var(--space-lg)))` | Anchor the compact profile card below its trigger and inside the viewport. |
| `@media (prefers-reduced-motion: reduce)` | `See scoped rules below` | Respect reduced motion on ported controls and their pseudo-elements. |
| `:is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg), :is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg) *, :is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg)::before, :is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg)::after, :is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg) *::before, :is(.ui-tf, .ui-ta, .ui-sel, .ui-seg, .ui-skl, .ui-skl-loading, .ui-tip, .ui-dm, .ui-pm, .ui-est, .ui-bdg) *::after` | `animation: none; transition: none` | Disable registry transitions and animations for each affected subtree. |
| `.button` | `--h: var(--control-md); position: relative; display: inline-flex; align-items: center; justify-content: center; gap: var(--space-sm); min-height: var(--h); padding: 0 var(--space-lg); border: 1px solid transparent; border-radius: var(--radius-lg); font-size: var(--type-body-size); font-weight: 500; line-height: 1.2; white-space: nowrap; text-decoration: none; transition: background-color var(--dur-press) var(--ease-out), transform var(--dur-press) var(--ease-out)` | Keep the base button matte with a Classic control edge and type size. |
| `.button svg` | `flex: none` | Keep button icons from shrinking next to a long label. |
| `.button:active:not(:disabled, [aria-disabled="true"])` | `transform: translateY(1px)` | Give enabled buttons a short press response. |
| `.button:disabled, .button[aria-disabled="true"]` | `opacity: .45; cursor: not-allowed` | Show unavailable buttons with reduced emphasis. |
| `.button.is-loading` | `cursor: progress; opacity: 1` | Keep a loading button readable while its action is pending. |
| `.button-primary` | `background: var(--primary); color: var(--on-primary); border-color: var(--primary)` | Use the solid primary treatment and a flat edge. |
| `.button-primary:hover:not(:disabled, [aria-disabled="true"])` | `background: var(--primary-hover); border-color: var(--primary-hover)` | Use the primary hover color only when the action is available. |
| `.button-secondary` | `background: var(--secondary); color: var(--on-secondary); border-color: var(--secondary-border)` | Draw the secondary edge with a border. |
| `.button-secondary:hover:not(:disabled, [aria-disabled="true"])` | `background: var(--secondary-hover)` | Use the secondary hover color only when the action is available. |
| `.button-ghost` | `background: transparent; color: var(--ink)` | Keep the ghost button transparent at rest. |
| `.button-ghost:hover:not(:disabled, [aria-disabled="true"])` | `background: var(--ghost-hover)` | Give enabled ghost buttons the application hover wash. |
| `.button-danger` | `background: var(--error-tint); color: var(--error)` | Use the destructive text and wash tokens for danger actions. |
| `.button-danger:hover:not(:disabled, [aria-disabled="true"])` | `background: color-mix(in srgb, var(--error) 8%, var(--error-tint))` | Show a matte hover state on available danger actions. |
| `.button-xs` | `--h: var(--control-xs); padding: 0 var(--space-sm); border-radius: var(--radius-sm); font-size: var(--type-meta-size)` | Keep the smallest button on the compact type and spacing scale. |
| `.button-sm` | `--h: var(--control-sm); padding: 0 var(--space-md); border-radius: var(--radius-md)` | Keep small buttons on the Classic field radius. |
| `.button-lg` | `--h: var(--control-lg); padding: 0 var(--space-xl)` | Give large buttons the full target height and room for their label. |
| `.button-block` | `width: 100%` | Allow block buttons to fill their column. |
| `.icon-button` | `--h: var(--control-md); width: var(--h); padding: 0` | Keep icon-only buttons square. |
| `.icon-button.button-sm` | `width: var(--control-sm)` | Keep the small icon-only button square at its own size. |
| `.chip, .chip-suggest` | `display: inline-flex; align-items: center; gap: var(--space-xs); min-height: var(--control-sm); border-radius: var(--radius-md); font-size: var(--type-body-size); line-height: var(--type-body-line); color: var(--ink)` | Keep chips on the Classic field radius, body type and compact control height. |
| `.chip-suggest` | `padding: 0 var(--space-md) 0 var(--space-sm); border: 1px dashed var(--field-border); background: var(--surface); transition: background-color var(--dur-control) var(--ease-out), border-color var(--dur-control) var(--ease-out)` | Distinguish suggestions with a dashed field edge. |
| `.chip-suggest:hover` | `border-style: solid; background: var(--secondary-hover)` | Make a suggested chip look actionable on hover. |
| `.chip-suggest:focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px` | Show the keyboard ring on suggestions. |
| `.chip` | `padding: 0 var(--space-xs) 0 var(--space-md); background: var(--closed-tint); border: 1px solid var(--border)` | Give a selected chip a matte neutral fill and a quiet edge. |
| `.chip-link` | `color: inherit; text-decoration: none` | Keep linked chip text the same color as the chip label. |
| `.chip-link:hover` | `text-decoration: underline; text-underline-offset: 3px` | Reveal the link underline on hover. |
| `.chip-link:focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px; border-radius: var(--radius-xs)` | Show the keyboard ring on linked chips. |
| `.chip-remove` | `display: inline-grid; place-items: center; width: calc(var(--control-sm) - var(--space-sm)); aspect-ratio: 1; padding: 0; border: 0; border-radius: var(--radius-xs); background: transparent; color: var(--text-muted); transition: background-color var(--dur-press) var(--ease-out), color var(--dur-press) var(--ease-out)` | Keep the chip removal control compact with a square hit area. |
| `.chip-remove:hover` | `background: var(--ghost-hover); color: var(--ink)` | Show a hover wash on the chip removal control. |
| `.chip-remove:focus-visible` | `outline: 2px solid var(--focus); outline-offset: 2px` | Show the keyboard ring on the chip removal control. |
| `.notice` | `display: flex; gap: var(--space-sm); align-items: flex-start; padding: var(--space-md) var(--space-md); border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--closed-tint); color: var(--ink); font-size: var(--type-body-size); line-height: var(--type-body-line); min-width: 0` | Give notices a Classic radius, quiet edge and compact type and spacing. |
| `.notice > svg` | `flex: none; margin-top: 2px` | Keep notice icons aligned at the start of the text. |
| `.notice-body` | `display: grid; gap: var(--space-xs); min-width: 0; flex: 1` | Keep notice copy and actions together across narrow widths. |
| `.notice-title` | `font-weight: 500` | Use the label weight for the notice title. |
| `.notice-actions` | `display: flex; flex-wrap: wrap; gap: var(--space-sm); margin-top: var(--space-xs)` | Allow notice actions to wrap with enough spacing. |
| `.notice-info` | `background: var(--info-tint)` | Use the informational wash for informational notices. |
| `.notice-info > svg` | `color: var(--info)` | Use the informational color on the informational notice icon. |
| `.notice-success` | `background: var(--success-tint)` | Use the success wash for successful outcomes. |
| `.notice-success > svg` | `color: var(--success)` | Use the success color on the success notice icon. |
| `.notice-error` | `background: var(--error-tint)` | Use the error wash for errors. |
| `.notice-error > svg` | `color: var(--error)` | Use the error color on the notice icon. |
| `.toast-region` | `position: fixed; z-index: 50; left: 50%; bottom: var(--space-xl); transform: translateX(-50%); width: min(420px, calc(100vw - 2 * var(--space-lg))); pointer-events: none` | Position feedback over the page with room on narrow screens. |
| `.toast` | `pointer-events: auto; display: flex; align-items: center; justify-content: space-between; gap: var(--space-md); padding: var(--space-sm) var(--space-sm) var(--space-sm) var(--space-lg); border-radius: var(--radius-lg); background: var(--primary); color: var(--on-primary); box-shadow: var(--shadow-pop), 0 0 0 1px var(--pop-ring); animation: toast-in var(--dur-dialog) var(--ease-out)` | Give feedback Classic spacing, radius, popover edge and readable colors. |
| `.toast .button` | `--focus: var(--on-primary)` | Keep the button focus ring legible against feedback. |
| `.toast .button-ghost` | `color: var(--on-primary); --ghost-hover: color-mix(in srgb, var(--on-primary) 14%, var(--primary))` | Keep ghost actions legible against feedback in either theme. |
| `.toast .button-ghost:not(.icon-button)` | `text-decoration: underline; text-underline-offset: 3px` | Identify text actions in the feedback without underlining icon buttons. |
| `.toast .button-primary` | `background: var(--on-primary); color: var(--primary); border-color: transparent; --primary-hover: color-mix(in srgb, var(--on-primary) 86%, var(--primary))` | Use the inverse solid treatment for feedback actions. |
| `@keyframes toast-in` | `See scoped rules below` | Animate feedback once when it arrives. |
| `from` | `opacity: 0; transform: translateY(8px)` | Bring new feedback into view with a short rise. |
| `.tray` | `background: var(--tray); border-radius: var(--radius-tray); padding: var(--space-xs)` | Use the application tray radius, matte fill and spacing around cards. |
| `.tray-head, .tray-foot` | `display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-sm) var(--space-md); padding: var(--space-md) var(--space-md) var(--space-md) var(--space-lg)` | Align tray actions to the Classic spacing scale. |
| `.tray-head` | `padding-top: var(--space-sm)` | Keep the tray header compact. |
| `.tray-foot` | `justify-content: space-between` | Keep tray footer actions at opposite ends when space permits. |
| `.hint` | `display: inline-flex; align-items: center; cursor: help` | Keep the tooltip trigger inline and identifiable as help. |
| `.hint.match [role="tooltip"]` | `position: fixed; z-index: 80; width: max-content; max-width: min(240px, 90vw); padding: var(--space-sm) var(--space-md); border-radius: var(--radius-sm); color: var(--on-primary); background: var(--primary); box-shadow: var(--shadow-pop); font-size: var(--type-meta-size); line-height: var(--type-meta-line); font-weight: 400; white-space: normal` | Preserve the inline Match explanation and its themed popover layout. |
| `.hint.match` | `position: relative` | Anchor the Match hit area without changing its layout. |
| `@media (pointer: coarse), (max-width: 680px)` | `See scoped rules below` | Keep the compact Match badge easy to reach on a touch screen. |
| `.hint.match::before` | `content: ""; position: absolute; inset-inline: 0; top: 50%; height: var(--target-min); transform: translateY(-50%)` | Enlarge the Match trigger without shifting the post details. |
