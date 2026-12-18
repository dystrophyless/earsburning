### billing-plan-spacing

- Goal: On the approved `billing-plans` screen at `/billing/plans`, add `margin-block-start: var(--space-md)` to `.plans-title + .billing-pricing`. This increases the gap when the comparison table directly follows "Choose your plan" and preserves the page's existing grid gap.
- Files: `app/src/app.css`
- Depends: none
- Criteria: 1, 2
- Tests: Capture the loaded page before and after at 1440 × 900 and 360 × 800 CSS pixels using identical data and zoom. At each size, verify that the distance from the heading's bottom edge to the table's top edge increases by the computed `--space-md` value and that both elements retain their horizontal positions. At 360 px wide, confirm "Starter" and "Pro" remain fully visible with the same wrapping.
