UI: required

## Approved screen

`billing-plans` on `/billing/plans`, specified in [ui-spec.md](ui-spec.md).

## Implementation

On the existing #238 branch and PR #241, add `margin-block-start: var(--space-md)` to `.plans-title + .billing-pricing` beside `.plans-title` in `app/src/app.css`. The adjacent-sibling selector applies the extra space when the loaded comparison table follows the heading. The existing grid gap governs the Back button, loading state, and error notice. The change requires no markup, API, or type changes.

## Verification

Capture the loaded page before and after at 1440 × 900 and 360 × 800 CSS pixels using matching data and zoom.

1. Desktop. Measure the gap from the heading's bottom edge to the table's top edge. Confirm it increases by the computed `--space-md` and that horizontal positions stay the same.
2. Narrow mobile. Repeat the measurements and check that Starter and Pro are fully visible with the same wrapping.

No ADR needed because the adjustment uses an existing spacing token in one CSS rule.

## Dark treatment for the approved billing-plans screen

Capture the Light baseline at 1440 and 360 CSS px with matching fixture, font, browser and viewport settings. Record heading and table bounds.

Scope production changes to app/src/app.css under html[data-theme="dark"] .billing-pricing. Leave theme resolution to the app. Use design tokens where applicable and set variables at the elements that declare them. Cover base table surfaces and text, dividers, row hover, warm Pro borders and gradients, tooltip, channel and row icons, and the Pro flame. In Dark, give the Telegram plane a contrasting fill against the currentColor disk. Cover default, hover, pressed, keyboard focus and disabled CTA states, current-plan label and unavailable note. Preserve the existing layout and checked spacing.

Verify Light parity at both widths. Measure 28 px in both themes at both widths, confirm alignment and inspect plan names. Verify live System switching and persistence of explicit Light and Dark. Measure worst-case contrast for text, icons, important boundaries and focus rings against actual surfaces including gradient and hover colors. Check current, unavailable and pending states using fixtures. Build the app, give the owner a loopback preview and provide dark captures at both widths.

No ADR needed because the existing theme contract serves the change.
