## Goal
A signed-in founder using earsburning on a phone gets a bottom navigation bar that fits in one row with every label on one line. Today the bar has five tabs in space laid out for four, so Settings drops to a second row. Billing becomes a subsection of Settings, which leaves four tabs: Feed, Brand Signals, Product and Settings.

## Acceptance criteria
- [ ] At 360, 375, 390 and 430 px viewport widths every bottom navigation label renders on one line, in light and dark themes.
- [ ] All tabs keep equal height and touch targets of at least 44 px.
- [ ] Labels are not truncated at 390 px and wider.
- [ ] An app end-to-end or screenshot check covers 360 and 390 px.
- [ ] The bottom navigation shows exactly Feed, Brand Signals, Product and Settings, in that order, in a single row, and has no Billing tab.
- [ ] At 360 and 375 px all four labels also show their full text.
- [ ] At 320 px the four tabs stay in one row with no horizontal page scrolling, and a label that does not fit is truncated on one line instead of wrapping.
- [ ] The desktop sidebar shows the same four destinations and no Billing item.
- [ ] The Settings page has a Billing subsection with a control that opens the existing Billing page, usable by mouse, keyboard and touch, with a touch target of at least 44 px.
- [ ] On the Billing page, Settings is marked as the current destination in both the bottom navigation and the desktop sidebar.
- [ ] Opening `/billing`, `/billing?paid=1` or `/billing/plans` directly still shows the same content as before, and existing links to these addresses still work.
- [ ] The account menu still offers Billing, Settings and Sign out.
- [ ] `DESIGN.md` describes the four destinations and Billing as part of Settings, and its Decisions Log records the change.

## Out of scope
- Adding, renaming or reordering navigation destinations, apart from removing Billing.
- Changing the content of the Billing or Plans pages, prices, checkout, the payment portal or any server behavior.
- New addresses such as `/settings/billing`, or redirects from the current ones.
- Embedding the plan details and invoices in the Settings page.
- Other changes to the Settings page, the top bar or the account menu.
- Button heights in action groups (#341).

## Constraints
- The owner's decision to move Billing under Settings replaces the Issue's earlier exclusion, "Changing which tabs the navigation shows".
- Use only existing design-system tokens and components, as `design-system/AGENTS.md` requires. Keep the current label text size.
- Navigation keeps its accessibility behavior: the current destination is announced, keyboard focus is visible, and the skip link still works.
- The name is written "earsburning", lowercase.
- Update the matching row in `docs/HANDOFF.md`.
- #341 is in progress on `issue-341/equal-action-button-heights`. Both changes edit `DESIGN.md` (including the Decisions Log) and `docs/HANDOFF.md`, so whichever merges second must bring in `main` and keep both entries.
- #341 also edits `app/src/app.css`, `design-system/src/styles/index.css` and both `package.json` files. This change should avoid those files where possible and must not alter the button-group rules.

Track: full
UI class: required
