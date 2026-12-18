Status: Approved

Owner-approved design for #234 (design, feature) — 3-step onboarding revision.

## S1 (Paste URL)
Centered EarsBurning logo, welcome heading, and short explanation (matching Bazzly layout hierarchy with EarsBurning typography, colors, spacing, and non-gradient primary button).
One labeled `Product URL` input where the link icon sits neatly inside the left edge of the input field (never overlapping the `Product URL` label), clean spacing, helper text, wide primary button (`Analyze my product`), and fallback link (`No website? Describe your product instead`).
Show analysis progress. On unreadable or insufficient page data or model outage, stay on S1, preserve input, and offer retry, URL correction, or the short 2-field (`Product name`, `What does it do, and who is it for?`) fallback.

## S2 (Product details)
Opened only when `draft_status === "ready"` (`Step 2 of 3`).
Editable `Product name` and `What it does and who it's for` prefilled from the AI draft.
No competitors section and no `"Automatic discovery settings"` card/banner (AI-prepared discovery lists are kept in the background).
Action bar sits cleanly below the card content in normal flow (not sticky or overlapping): `Back` (to S1) and `Next` (validates product fields and advances to S3).

## S3 (Competitors & confirm)
Opened from S2 (`Step 3 of 3`).
Competitors selection card only (no `"Automatic discovery settings"` card/banner).
Initially nothing is selected. Wrapping `Suggested` competitors as rounded dashed `+ Name` buttons and `Selected` competitors as light gray filled `Name ×` chips with linked names (`http`/`https`) and independent remove (`×`) buttons. Move choices between groups without duplicates. Empty selection allowed.
Distinguish search failure (`failed`) and empty results (`empty`) and allow confirmation in both cases.
Action bar sits cleanly below the card content in normal flow (not sticky or overlapping): `Back` (to S2, preserving edits and selections) and `Save and start my feed` (`PUT /api/discover/profile` with `confirmed: true`, sending the edited profile, background discovery lists, and selected competitors) to open `/feed`.
