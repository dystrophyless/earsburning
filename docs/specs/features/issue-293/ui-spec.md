# UI specification for #293

Status: Approved

The owner approved these screens in chat on 20 December 2026, with option A for status labels.

Each screen below applies in light and dark themes. "Registry item" means the
free affectUI Classic component at `https://www.affectui.com/r/<item>.json`,
shown on the affectUI site under the same name. The DESIGN.md rules always
apply on top of it and live in the project stylesheet:

- **Focus.** Keyboard focus shows a 2 px solid ring with a 2 px offset. A mouse click shows no ring.
- **Contrast.** Gray text is at least 4.5:1. Field edges and the focus ring are at least 3:1.
- **Motion.** Nothing pulses, blinks, shimmers or sweeps. Short opening and closing transitions stay, and are removed under reduced motion.
- **No gloss.** No gloss, gradient, glow or pill-shaped buttons.

## Screen `fields`: text, password and multi-line fields

Registry items: `text-field` and `text-area`.

- States: rest, hover, keyboard focus, filled, error with hint, and disabled.
- The label is always visible above the input.
- The hint sits under the input. When there is an error, the error with its icon replaces the hint and is linked to the field.
- Password fields keep the Show and Hide button.
- Text is 16 px. On touch screens and at 680 px and narrower, the input is 44 px tall.
- The multi-line field grows with the text. The character count shows only where the app has a limit today. No send shortcut is added.
- No clear, copy, prefix or suffix buttons are added unless the current field has one.

## Screen `select`: choice menus and the form select

Toolbar choice menus (Folder, Sort posts, Filter by competitor, Sort mentions) use registry item `dropdown-menu` with radio items. They keep today's button trigger with the current value, and the `button` and `menuitemradio` roles that screen readers and existing tests rely on.

The form select that is a native `<select>` today (the fact kind in the product form) uses registry item `select`, which keeps its `combobox` role.

- Closed: the trigger shows the selected value and a chevron. The form select uses the field look from `fields`.
- Open: a list under the trigger. The highlight follows the pointer and the arrow keys, and the selected option has a check.
- Typing jumps to an option where the registry item supports it. Escape closes the list and returns focus to the trigger.
- Options keep their current labels and order. No icons or second lines are added.

Orchestrator decision on 20 December 2026: the approved draft put every choice menu on `select`. That would change the toolbar menus' roles from `button` and `menuitemradio` to `combobox` and `option`, which breaks criteria 21 and 27. The split above keeps each control's current role.

## Screen `tabs-theme`: tabs and theme switch

Registry item: `segmented-control`.

- Tabs use its tab mode: a tab list that switches panels, with the selected tab marked. The highlight moves to the chosen tab without a stretch or drag effect.
- The theme switch uses registry item `toggle-group` in single mode with the current Light, Dark and System options. It keeps today's `group` of toggle buttons with `aria-pressed`. Choosing the pressed option again leaves it on. Icons appear where they appear today.
- Orchestrator decision on 20 December 2026: the approved draft put the theme switch on `segmented-control`, whose choice mode exposes radios. That breaks the `button` role that screen readers and existing tests rely on (criteria 21 and 27), so the theme switch moves to `toggle-group`.
- Arrow keys move between options, and keyboard focus shows the ring from the shared rules.

## Screen `menu-button`: menus and the product switcher

Registry item: `dropdown-menu`.

- A button opens a list under it. It closes on Escape or a click outside, and focus returns to the button.
- The product switcher lists every product. The current product has a check, followed by a separator, then Add product and Product settings.
- Other menus keep their current items, order and labels.

## Screen `account-menu`: account menu

Registry item: `profile-menu`, opened from the current trigger.

- At 900 px and wider, the trigger is the account row in the sidebar footer, and the menu opens upward.
- Below 900 px, the trigger is the avatar in the top bar, and the menu opens downward.
- The card shows the name, email and avatar or initials, then Settings and Sign out.
- The setup progress bar and the default extra items (language, docs, apps) are hidden.

## Screen `tooltip-hint`: tooltips and hints

Registry item: `tooltip`.

- A tooltip opens after a short wait on mouse hover and at once on keyboard focus.
- Escape closes it, and focus stays on the control.
- It covers icon-button labels and the hints on post details, such as Recent post and Popular. The text of each hint is unchanged.

## Screen `skeleton`: loading placeholder

Registry item: `skeleton`.

- Gray blocks in the size of the content they replace, in the app start-up shell and the feed.
- The blocks are static, with no sheen.
- The email-code shimmer stays as it is.

## Screen `empty-feed`: empty state

Registry item: `empty-state`.

- The feed without posts shows an icon, a title, one line of text and the current action.
- Other empty states use the same layout with their current texts.

## Screen `badge`: status labels

Registry item: `badge`.

- The status label uses the registry badge: Still active, Going quiet, Closed, invoice status, Posted, Posting failed, Planned, New and Changed since you last looked.
- Its tones map by meaning: quiet to warning, closed to neutral and error to danger. Planned keeps the gray "Planned · stage N" look that DESIGN.md requires, through the neutral closed colors. The pulsing live dot is never used.
- Still active keeps the DESIGN.md Warm look: `brand-tint` background, `brand-text` label and a static dot in the brand red. The owner confirmed this on 20 December 2026. It is one override in the project stylesheet.
- The match percentage, Recent post and Popular are post details, not status labels. They stay hand-built and are aligned visually.

## Screen `kept-components`: components that stay hand-built

These match affectUI Classic in radius, edge, spacing, type and color tokens.

- **Button.** The team's matte button in default, primary, ghost, destructive, hover, keyboard focus, loading and disabled states. It has no gloss, gradient, glow or pill shape.
- **Chip, Notice, Feedback toast and Tray.** They keep their current layout and behavior.

## Screen `catalog`: design-system catalog

- One section per ported component shows the states listed above in light and dark themes.
- Each section names its registry item, retrieval date and license.
- A separate section lists the hand-built components and why each one stays.
