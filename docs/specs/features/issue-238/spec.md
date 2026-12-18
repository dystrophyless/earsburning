## Goal

Give people comparing Starter and Pro on `/billing/plans` more vertical space between the "Choose your plan" heading and the comparison table.

## Acceptance criteria

- [ ] At desktop width, a before-and-after comparison at the same viewport size shows a larger vertical gap between the bottom of the heading and the top of the table.
- [ ] At a narrow mobile width, the same comparison shows a larger vertical gap, and both plan names remain as readable as before.

- [ ] Selecting Dark applies the dark treatment to the entire table, including headers, feature rows, both plan columns and their action buttons. Pro retains its warm accent.
- [ ] Selecting System matches the operating system preference and updates the open page when that preference changes. Explicit Light and Dark are preserved through the same system change.
- [ ] Dark text, including secondary labels and enabled button labels in interactive states, meets 4.5:1 contrast, or 3:1 for large text. Meaningful icons, necessary boundaries and focus indicators meet 3:1.
- [ ] Row hover and button interactions preserve legibility. Enabled buttons have visible keyboard focus. Existing disabled states remain distinguishable and inactive.
- [ ] At 1440 and 360 CSS px, both themes measure a 28 px heading-to-table gap, with the existing alignment and both plan names readable.
- [ ] The Light table's appearance matches the existing spacing-adjusted preview at both widths.
- [ ] A working local preview URL is available, with dark views at both widths and measured contrast ratios.

## Out of scope

Billing copy, prices, plan features, checkout behavior, theme settings, and other screens.

## Constraints

Keep the adjustment within issue #238 and PR #241. Preserve the heading and table's existing horizontal alignment and responsive behavior.
