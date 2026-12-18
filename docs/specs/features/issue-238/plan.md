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
