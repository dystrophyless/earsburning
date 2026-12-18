### billing-plan-spacing

- Goal: On the approved `billing-plans` screen at `/billing/plans`, add `margin-block-start: var(--space-md)` to `.plans-title + .billing-pricing`. This increases the gap when the comparison table directly follows "Choose your plan" and preserves the page's existing grid gap.
- Files: `app/src/app.css`
- Depends: none
- Criteria: 1, 2
- Tests: Capture the loaded page before and after at 1440 × 900 and 360 × 800 CSS pixels using identical data and zoom. At each size, verify that the distance from the heading's bottom edge to the table's top edge increases by the computed `--space-md` value and that both elements retain their horizontal positions. At 360 px wide, confirm "Starter" and "Pro" remain fully visible with the same wrapping.

### dark-pricing-table

- Goal: Adapt the approved billing-plans table to Dark on #238 and PR #241. Scope color rules to html[data-theme="dark"] .billing-pricing, including internal palette variables, text, dividers, gradients, row hover, icons, tooltips and controls. Preserve the Pro accent, Light appearance and 28 px gap.
- Files: app/src/app.css
- Depends: none
- Criteria: 1?9. The orchestrator publishes the local preview.
- Tests: Build, capture both themes at 1440 and 360 CSS px, compare Light with its baseline, measure the gap and verify horizontal alignment and plan-name readability. Verify live System preference tracking, explicit-choice persistence, hover, tooltips, keyboard focus and CTA states. Measure contrast across actual surfaces, including gradients and Telegram plane/disk and disk/cell.
