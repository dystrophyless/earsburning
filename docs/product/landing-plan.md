# EarsBurning · Landing plan (#31)

16 December 2026 · Issue #31 · PR #34 · input to `/plan-design-review`, then `/plan-eng-review`

This plan records the experiment, its design revisions and the implementation rules for the landing page.

## Goal (D14, owner, 16 Dec 2026)

**The landing is a smoke test / fake-door page.** It shows clear pricing and measures high-intent actions, not just email sign-ups (for example a "Reserve early access" checkout-intent click, a paid pilot deposit or a booked 15-minute onboarding call).

- Supersedes `bf9d04d` ("The local landing is never a priced smoke test") and the constraints carried by spec change 6 that block it. The priced smoke test was already an open method in the Part 1.4 evidence register (`8a76800`, `84dffeb`).
- Tracking: Issue #31 is rewritten for the smoke-test landing (PR #34 stays). Publishing, domain, HTTPS and measurement get a separate Issue (#35) owned by the Platform, SRE & Load Lead.
- **D14.1 High-intent action: a two-step fake checkout.** "Reserve early access — $19/month" → an order summary with "Continue to payment" → an honest screen "Not open yet. You were not charged." with an optional email field to be notified. Both clicks and the optional email are counted. No payment provider, no money taken (consistent with D3).
- **D14.2 Three tiers on the page: $19 / $39 / $79** (Starter, Pro, Business from `pricing-strategy.md`), each with its own "Reserve early access" button. Amends D3 for the smoke test only: prices are shown to measure tier choice; no money is taken. Agency ($149+) is not shown.
- **D14.3 All tiers sell Discover; they differ by scale, not by module.** Starter $19: one founder, one product. Pro $39: one product, a team with a shared review queue, assignments and handoff history. Business $79: up to three products, separate product rules and queues, a cross-product report. Every tier: requirement check against product facts, "what changed since you last looked", optional draft on press. Monitor (Planned · stage 2) and Showcase (Planned · stage 3) appear below the tiers with "Pricing for Monitor and Showcase has not been decided. Neither is included in the proposed Discover prices above." Pro and Business features are unbuilt hypotheses. Basis: direct competitors (Bazzly, RedShip, Syften, F5Bot, Xquik) tier by scale; module bundles appear only in suites (EmbedSocial, Testimonial.to); independent monetization review `thr_8es4c2qry5` (Codex gpt-6.3-astra high).
- **D14.4 Success metric (frozen before the first external exposure).** Primary: unique qualified segment-A visitors whose first checkout continuation is "Continue to payment" on Starter $19, divided by all unique qualified segment-A visitors. Secondary: any-tier continuation; diagnostics: pricing exposure, step-1 clicks, step-2/step-1, optional email, source. Reading: fewer than 20 qualified visitors → counts only, no verdict; of the first 20: 3+ → prepare a small delivered-value and real-payment pilot (subject to authorization), 1–2 → inconclusive, 0 → review qualification, exposure, technical failures, credibility and other-tier behaviour before blaming the product. Window: first 20 qualified visitors or 14 days from the first measured external exposure, whichever comes first; no selective extension. Each visitor counted once. Clicks are reported as "priced checkout intent", never as orders, reservations or revenue. If nothing is exposed by 17 Dec: "The priced smoke test was designed but has not been launched … No external audience was measured." Basis: `thr_8es4c2qry5`, independent check `thr_53jtps57ez` (Codex gpt-6.3-astra high).
- **D14.5 Who counts as qualified, and how visitors arrive (owner, 16 Dec 2026):** no qualifying question anywhere above pricing. Qualification is established before the visit, by recruitment: about 20–30 solo founders found in public threads where someone asked for a tool and the founder personally replied in the last 90 days. Each gets a personal pseudonymous link (`?p=<id>`), so the visitor is qualified before they arrive. Every outreach message is shown to and approved by the owner before it is sent. This lifts the earlier "no outreach" rule for this recruitment only. Friends, classmates, course demo and internal QA get separate tagged links and are excluded from the primary metric. Untagged visits are reported as unknown. Publishing the page (domain, HTTPS) belongs to the separate Issue (#35) owned by the Platform, SRE & Load Lead. Basis: combined research of 16 Dec 2026 (own web research and an independent Astra 6.3 High review): practitioners control who receives the link rather than asking visitors; questions after the click cannot supply the denominator.
- **D14.6 Disclosure before the click (owner, 16 Dec 2026):** amends D14.1. Under the tier cards, one visible line: "Early access is planned. Nothing is charged." The order summary shows the proposed monthly price and "Due today $0". The step-2 button reads "Continue with Starter — $19/month" (plan and price follow the chosen tier) instead of "Continue to payment". The primary event in D14.4 is this button press. Basis: FTC dry-testing guidance places the "planned, not yet available" disclosure near the offer; the people are contacted personally (D14.5), so a reveal-only disclosure risks trust before any pilot.
- **D14.7 No email collection (owner, 16 Dec 2026):** amends D14.1. The reveal screen has no email field. Text: "Not open yet. You were not charged." / "You chose <Plan> — $<price>/month. No order was placed." / "Want early access? Reply to the message that brought you here." / [Back to the website]. Secondary signal: a reply to the outreach message, counted by hand. Reason: qualified visitors already have a channel with the owner (D14.5), and storing addresses would need a server, privacy text, retention rules and a check of Kazakhstan personal-data rules before the deadline.
- **D14.8 Measurement (proposed default, to confirm in /plan-eng-review):** the owner needs, per personal link, the sequence landing opened → tier Reserve pressed → "Continue with <Plan>" pressed. Proposed: each checkout step is its own URL carrying `?p=<id>` (for example `/?p=f07`, `/reserve/starter?p=f07`, `/reserved/starter?p=f07`), counted from the web server access log by a small script. No third-party scripts, cookies or paid services. Requires hosting with access logs (not GitHub Pages); hosting belongs to the publishing Issue (#35) owned by the Platform, SRE & Load Lead. Alternatives recorded: free hosted analytics (Umami Cloud, GoatCounter) or a first-party event endpoint.
- **D14.9 Timing (owner, 16 Dec 2026):** launch before the deadline. 16 Dec: build the page to DESIGN.md, design review and QA; the Platform, SRE & Load Lead sets up domain, HTTPS and a server with access logs. 17 Dec morning: find 20–30 qualifying founders, the owner approves each message, then send. 17 Dec 23:59 UTC+5: interim report "test running, interim counts" under the D14.4 rules (fewer than 20 qualified visitors → counts only). The test continues until 20 qualified visitors or 14 days. If the server is not live in time, report the designed, unexecuted test honestly.

## Sources (binding)

| Source | What it fixes |
|---|---|
| `docs/product/ceo-review.md` @ `15a1dec` (branch `issue-29/ceo-review`, PR #32, unmerged) | D7, D9, D10, D13; landing specification changes 1–6; Section 11 flow and states; Section 6 tests |
| `git show bf9d04d:docs/product/ceo-review.md`, "Landing prototype specification" | Constraints and claim checklist carried by change 6 ("Unchanged from bf9d04d") |
| `DESIGN.md` (this branch, `dad02c8`) | Tokens, type, layout, components, brand, mascot rules, motion |
| `brand/` (this branch) | Logo, favicon and mascot files |
| Issue #31 | Acceptance criteria |

The old `landing/` at `d6a6017` is context only. Its look (fox illustration, Bricolage Grotesque, DM Sans, `#ff7441`) is rejected and is not carried over.

## Constraints (carried, approved)

- English. One self-contained local page that opens from the file system or localhost.
- Zero network requests: no web fonts from a CDN, no analytics, embedded media or form endpoint. Source links leave the page only when clicked. **Superseded in part by D14.5, D14.8 and D14.9** (hosted page, per-step URLs, access-log measurement); the engineering resolution belongs to /plan-eng-review.
- ~~The call to action is inert and visibly says nothing was sent.~~ **Superseded by D14.1 and RC5:** Reserve opens the order summary; only the demo's Post reply stays simulated.
- No logos of other companies and no testimonials.
- No customer, user, lead or revenue counts for EarsBurning.
- Post Bridge is named only as "an example scheduling product from public historical posts, not a customer or partner".
- ~~Status line, verbatim: "Pilot proposal. No customers yet. Recruitment has not started."~~ **Superseded by RC3:** "Discover is a proposal. There are no customers yet." under the pricing heading.
- No source is promised. Reddit, X, Threads and Bluesky access are not cleared (#23).
- Claim checklist: every sentence maps to a row in `ceo-review.md` or a linked study. Every number on the page appears in the evidence with its date.
- Banned words: "AI finds buyers", "never miss", "guaranteed", "leads", "customers love". DESIGN.md adds: relevance scores as big numbers, flame emoji in the UI.
- No "Under consideration" wording, no availability dates, no mockup presented as a working service (D10).

## Original page flow (superseded by the revised page structure below)

```
[Hero: the job]
  -> [Discover: interactive demo card
        (status line -> paraphrase + link -> text field -> Generate (prepared) / Post (inert))]
  -> [simulated days 2-3 -> day 4 decision]
  -> [Monitor: labelled mockup]
  -> [Showcase: labelled mockup]
  -> [What it never does: vote, DM, post without your press]
  -> [Free alternatives]
  -> [Status: no customers]
  -> [Inert CTA]
```

## Section requirements (approved)

### Discover (local interactive demo) — D7, D9, D10, spec change 2

- Case 8 from `docs/product/publishing-alerts/screen.csv`: r/digital_marketing, 30 November 2026.
- Shown as a clearly labelled paraphrase ("Paraphrase of a public post") with a link to the original post. Keep the paraphrase until permission to show the original exists.
- After the request, compare the requirements with the historical product evidence (D9). Keep the change badge on the simulated result. Content: 15-account capacity against the $39 tier [P1, P2]; budget unknown; weekly volume unknown. Never "Fits 2/2".
- Reply composer labelled "Posting as u/…" with a text field, **Generate reply** and **Post reply**.
  - Generate reply acts only on press and shows a prepared example draft.
  - Generate never replaces typed text without asking ("Replace your text with a draft?").
  - Post reply acts only on press and shows "Demo: nothing was sent".
- Day 2 and day 3 branches are labelled "simulated". The decision is shown on day 4: resurface once, or close quietly.

### Monitor and Showcase (planned functions) — D10, spec change 3

- Each gets a full section with a description and a static interface mockup.
- Each mockup is visibly labelled as a mockup of a planned function. The label sits on the image itself (Section 11, issue 2).
- DESIGN.md: gray "Planned · stage N" badge, "Mockup of a planned function" note, disabled buttons. Never shown as if it works.
- No "Under consideration", no dates, no price.

### Price — spec change 4

- ~~"$19 per product per month for Discover" may appear only as a proposed price.~~ **Superseded by D14.2–D14.3 and RC4:** three proposed monthly prices on tier cards, each with its billing unit and scope.

### FAQ — spec change 1

- Replace "EarsBurning never posts, votes or sends private messages on your behalf". New meaning: the founder writes the reply, optionally starting from a draft generated on request. The founder publishes it by pressing Post reply under their own account. EarsBurning never votes, sends messages, or posts without that press. In this demo Post reply sends nothing. Live posting is not available.

### Coverage — spec change 5

- No source is promised.

### Free alternatives (carried from bf9d04d)

- "If a saved search, a sheet or a scheduled ChatGPT task already works for you, keep it." Link to Prompt C.

### Status and CTA (carried from bf9d04d)

- Status line verbatim (see Constraints).
- ~~Inert CTA: "Interested in a 14-day free pilot?"~~ and ~~optional pilot terms~~ **removed by RC2** (never approved by the owner). The page closes with a repeat of "See plans — from $19/month".

## Interaction states (Section 11, approved)

| Feature | Loading | Empty | Error | Success | Partial |
|---|---|---|---|---|---|
| Discover demo | none (static) | n/a | n/a | Card and toggle work | Scripts off: both branches stacked |
| Generate (demo) | none | n/a | n/a | Prepared example; own text needs consent | n/a |
| Post (demo) | none | n/a | n/a | "Demo: nothing was sent" | n/a |
| Monitor/Showcase mockups | none | n/a | n/a | Visible "mockup of a planned function" label | n/a |

## Design system binding (DESIGN.md, revised 16 Dec 2026)

- Use a split illustrated hero (1160 px), a single white example with dividers (960 px) and three equal plan cards (1104 px total). Stack columns below 900 px.
- Use self-hosted Inter. Set headings at weight 500. The hero uses up to 64 px, dropping to 40 px under 900 px and 34 px under 360 px.
- Keep primary buttons near-black. Reserve brand red for the logo, detective and Warm state. Use rose for errors. No pills, gloss, gradients or glow.
- Use the detective in the hero and expanded explanations only (DR25).
- Motion: no pulse (owner, 16 Dec 2026, DR41). The Warm dot is static red. Only short UI transitions from DESIGN.md; reduced motion turns all animation off.
- Logo `earsburning-light.svg`; favicon from `brand/`.

## Verification (Issue #31 and Section 6, approved)

- Responsive page with original identity, accessible controls and a clear primary action.
- Historical example interactive; each outcome traces to published research; demo status and limitations visible.
- Availability explained honestly. No live intake, external analytics, payments, outreach or deployment.
- Reproducible preview and test instructions; keyboard and mobile flows, local links and the mandatory check verified.
- `scripts/check-landing.cjs`: three module sections render, demo and mockups labelled; zero network requests; scripts off, keyboard only, narrow screen; repeated Post presses; hostile read for any live-posting, customer or coverage claim.

## Design review decisions (16 Dec 2026)

The owner approved the original decisions individually, then requested a redesign of the historical example and new mascot illustrations. The updated layout, reply disclosure and light theme below describe the current preview. The redesign leaves the D14 experiment unchanged.

| # | Decision | Where it applies |
|---|---|---|
| DR1 | **Revised 16 Dec 2026 after D14 (owner delegated the choice to an independent Astra 6.3 High review, thr_yrrpwrt55a, which chose this):** hero primary `button-primary` "See plans — from $19/month" scrolls to the tier cards; "Try the demo" is a text link beside it. Each tier card has an equal-weight `button-primary` "Reserve early access"; no recommended badge, highlighted Starter card or preselected plan. The disclosure "Early access is planned. Nothing is charged." stays next to the tiers. The hero click is navigation only and is not counted. Reason: pricing reachable in one press without steering visitors to the Starter tier that decides the metric. Supersedes the original "Try the demo" primary action. | Hero, pricing |
| DR2 | **First viewport = text + the top of the real demo card.** Centred logo, then a split hero with the detective illustration on the right and copy on the left. Stack the illustration below the actions on mobile. Display headline; one supporting sentence; "See plans — from $19/month" with the "Try the demo" text link (DR1 revised). Directly below, the Discover demo itself begins (one card, not a copy): at 1440×900 the full historical request is visible without scrolling. The demo link brings the complete comparison and selected result into view. On mobile the first viewport holds the headline, the sentence and the button. | Hero, Discover |
| DR3 | **Hero copy.** Headline (Display): "Find conversations where people ask for a tool like yours." Supporting sentence: "See what they need, what your product covers and what's still unknown, then reply in your own words." Final wording still passes the claim checklist. | Hero |
| DR4 | **Section headings name the user's job; the module name and status sit on a line below the heading** (never a kicker above it). h2 "Check the fit before you reply." + "Discover · Local demo"; h3 inside Discover summarises the historical request; h2 "See where people mention your product." + "Monitor · Planned · stage 2"; h2 "Share praise only with the author's yes." + "Showcase · Planned · stage 3"; h2 "You decide when to post."; h2 "Already have a routine that works? Keep it."; ~~status heading is the verbatim status line~~ (RC3: no status heading); h2 "Choose a Discover plan." for pricing (RC1); module line "Discover · Interactive demo" replaces "Discover · Local demo" (RC5). Wording passes the claim checklist. | All sections |
| DR5 | **Each disclosure sits where its question arises.** Coverage note (spec change 5): one line directly under the Discover card. FAQ (spec change 1): `<details>` questions inside "You decide when to post." Proposed price (spec change 4): plain text "$19 per product per month for Discover — proposed price" in the status block next to the pilot CTA. Post Bridge's $39 tier appears only inside the card. No pricing card. **Revised by RC4:** coverage note and FAQ placement stay; the plain-text $19 line, the status-block price and "No pricing card" are replaced by the pricing section; inside the card the price is named as Post Bridge's: "15 accounts supported on Post Bridge's $39 plan [P1, P2]". | Discover, safeguards, pricing |
| DR6 | **`noindex,nofollow`**, with a real title and description. Revisit only if publishing is ever authorized. | `<head>` |
| DR7 | **Persistent demo boundary in the composer.** Label "Posting as u/your-account (demo)". Always visible in the reply disclosure, with a reminder beside the actions: "No account connected. Nothing is sent." After Post reply: an inline `info` notice inside the card, "Demo: nothing was sent". Never a green Posted state, checkmark or success toast. | Discover composer |
| DR8 | **State badges speak plain language plus a time fact.** Warm → "Still active" + "new reply on day 3"; Cooling → "Going quiet" + "last reply 4 days ago"; Closed → "Closed" + "buyer chose a tool on day 2". Warm / Cooling / Closed remain token names only; colours stay as in DESIGN.md. (Owner: "Warm" alone is not understandable to a visitor.) Whether DESIGN.md and the app adopt the same wording is a separate open question. | Discover card |
| DR9 | **Replay = one segmented control, cause and effect side by side.** Lead with the dated historical request and original post link. Keep the product evidence beside a two-segment control "What happened next (simulated)": **Budget confirmed** (default) / **Another tool chosen**. Show one day-4 result and put days 2–4 in an expandable timeline with its source. The result includes a block with the state badge (DR8), the blue "Changed since you last looked" badge where applicable, the decision ("Bring back once for review" / "Close quietly") and its reason. Default is the warm scenario, so the red "Still active" dot is visible on first view; "Another tool chosen" turns it to gray "Closed". No pulse (DR41). Switching keeps the composer text. Events trace to replay rows 1–2 (`afd326d`, `kill-the-prompt/replay.md`). | Discover card |
| DR10 | **Reply field states inside the expandable “Try a day 1 reply” section.** Collapsing the editor keeps the text. Empty or whitespace only: Generate enabled, Post disabled with the hint "Write or generate a reply first". Generate on an empty field: inserts the prepared example at once, marked "Prepared example" (no fake loading). Generate over typed text: an inline row above the buttons, "Replace your text with a draft?" [Replace] [Keep my text]; Keep or Esc keeps the text and returns focus to Generate. Post: one inline notice (DR7); repeated presses show the same single notice. Character count always visible. | Discover composer |
| DR11 | **Draft lives only while the page is open.** Text survives scenario switches and scrolling, and is lost on reload. Nothing is written to browser storage. **RC5:** the promise is scoped to the composer ("Your draft stays on this page and is lost on reload"); no page-wide "Nothing was sent or stored", because the hosted page logs requests (D14.8). Documented landing exception to DESIGN.md's "keep typed text through every page leave", which still applies to the app. | Discover composer |
| DR12 | **Without JavaScript (or if the script fails): a static version, no dead controls.** Both outcomes stacked with native expandable timelines; the prepared example shown as plain text marked "Prepared example"; the reply field and buttons hidden and replaced by one line, "The interactive demo needs JavaScript." Links and in-page navigation keep working. | Discover |

### Page structure after D14, RC1–RC5 and the visual revision

```
HEADER     logo (earsburning-light.svg)
HERO       h1 Display "Find conversations where people ask for a tool like yours."
           sentence   "See what they need, what your product covers ..."
           [See plans — from $19/month] (button-primary)   Try the demo (text link)
           Detective finding one conversation
DISCOVER   h2 "Check the fit before you reply."   Discover · Interactive demo
           Historical example · 30 Nov 2026 | paraphrased request + original link
           ---- first viewport at 1440x900 ----
           How the requirements compare | What happened next (simulated)
           Requirements and sources | Day 4 result, expandable timeline
           Try a day 1 reply | No account connected. Nothing is sent.
           Expanded editor with Generate reply and simulated Post reply
           coverage note (one line)
PRICING    h2 "Choose a Discover plan."
           "Discover is a proposal. There are no customers yet."
           shared capability sentence
           [Starter $19] [Pro $39] [Business $79]  each [Reserve early access]
           "Early access is planned. Nothing is charged."
           "Pricing for Monitor and Showcase has not been decided. ..."
           Reserve -> order summary -> Continue with <Plan> -> reveal -> Back to the website
MONITOR    h2 "See where people mention your product."   line: Monitor · Planned · stage 2
SHOWCASE   h2 "Share praise only with the author's yes." line: Showcase · Planned · stage 3
SAFEGUARDS h2 "You decide when to post."   FAQ <details>
ALTERNATIVES h2 "Already have a routine that works? Keep it."  Prompt C
CLOSING    [See plans — from $19/month] -> PRICING
```

## Reconciliation after D14 (agreed 16 Dec 2026)

The owner delegated design-level decisions to agreement between Claude and an independent Codex `gpt-6.3-astra` medium review (`thr_m4ew8wthqu`). Both reached the same answers independently. Prices, entitlements, the measured action, outreach and publication remain owner decisions.

| # | Decision |
|---|---|
| RC1 | **Pricing section directly after the Discover demo**, before Monitor and Showcase (consistent with D14.3). h2 "Choose a Discover plan."; status sentence (RC3); one shared capability sentence ("Every proposed plan checks requirements against your product facts, shows what changed since your last visit, and offers a reply draft when you ask for one."); three equal tier cards (Starter $19/month, one founder, one product, individual review · Pro $39/month, one team, one product, shared review queue, assignments and handoff history · Business $79/month, up to three products, separate product rules and queues plus a cross-product report), each with `button-primary` "Reserve early access"; under the cards "Early access is planned. Nothing is charged." and "Pricing for Monitor and Showcase has not been decided. Neither is included in the proposed Discover prices above." Pro and Business capabilities are worded as proposed, never as working. No recommendation badge, contrasting card, coloured price, mascot or preselected plan. Mobile: cards stacked Starter, Pro, Business, the disclosure repeated under each button. |
| RC2 | **Closing action:** after Free alternatives, one `button-primary` "See plans — from $19/month" back to the pricing heading. Navigation only, not counted. The 14-day free pilot CTA, its confirmation, the optional pilot terms and the repeated "Try the demo" are removed (closes pending Issue 13). |
| RC3 | **Status sentence:** "Discover is a proposal. There are no customers yet." as body text directly under the pricing h2. No separate status section; the recruitment clause is dropped. Revisit when the first customer exists. |
| RC4 | **DR5 revised** (see the DR5 row). |
| RC5 | **Checkout screens** in the landing's visual language: one centred tray + card, no payment-provider branding, card fields or security badges. Order summary: "Discover <Plan>" / "Proposed monthly price $<n>/month" / "Due today $0" / [Continue with <Plan> — $<n>/month] / "Back to plans". Reveal: D14.7 text in a neutral `info` treatment, never a green check or success styling. Plan and price substituted consistently. "Continue to payment" and email wording in D14.1/D14.4 are read through D14.6/D14.7. |

**Interaction states added by RC5**

| Feature | Loading | Empty | Error | Success | Partial |
|---|---|---|---|---|---|
| Tier Reserve | none | n/a | step URL fails: plain error with "Back to plans" | order summary for the chosen plan | no JS: plain links still work |
| Order summary | none | n/a | as above | "Continue with <Plan>" opens the reveal; "Back to plans" returns | n/a |
| Reveal | none | n/a | n/a | neutral notice, never a purchase confirmation | n/a |

**Verification added by RC5:** disclosure visible next to the tiers on desktop and mobile; equal tier prominence; correct plan and price on every checkout step; no purchase or reservation confirmation wording anywhere.

**Engineering conflicts for /plan-eng-review (listed, not solved):** single-file local page vs hosted per-step URLs; zero network requests vs access-log measurement; "no analytics" constraint vs D14.8; existing `scripts/check-landing.cjs` checks vs the pricing and checkout journey; the D14.4 pricing-exposure diagnostic vs request-log measurement (a scroll exposure is not a request); Issue #31 verification excluding deployment and outreach vs D14.5/D14.9.

## Design review passes 3–7 (agreed 16 Dec 2026)

Passes 3–7 of `/plan-design-review` (`sections/review-sections.md`) were run by an independent Codex `gpt-6.3-astra` medium review (`thr_n7tasn82xf`) and checked by Claude; both agree on every item below; DR41 was decided by the owner. Scores: Pass 3 journey 8/10, Pass 4 AI slop 9/10 (0 hard rejections), Pass 5 design system 8/10, Pass 6 responsive and accessibility 5/10 before these decisions, Pass 7 decision completeness 6/10 before these decisions. No mockups: the gstack designer has no image API key. Full report: thread `thr_n7tasn82xf`.

Key specifics behind the lines: focus contract (See plans → pricing h2; Try the demo / See the example → Discover h2; Reserve → order summary h1; Continue → reveal h1; Back to plans → originating Reserve; Back to the website → pricing h2; error → error heading). Contrast facts from DESIGN.md tokens: `border` on white 1.26:1, `focus` at 70% on dark 2.0:1, `info-dark` on dark 7.66:1. Responsive targets: 1440×900, 1024×768, 900–1023, 768–899, 390–430, 360–389, 320–359; no horizontal scroll at 320 px; 200% text and 400% zoom usable.

- **DR13 — Header.** Use a centred, nonsticky logo-only header with a 32px desktop and 28px mobile lockup, required clear space and no additional navigation.
- **DR14 — Historical evidence.** Show the 30 November request separately from the Post Bridge plan checked on 14 December. Keep both facts unchanged across simulated scenarios. Frame the draft as practice responding to the original request before either update.
- **DR15 — Simulated updates.** Place subsequent facts and the Changed treatment with the simulated day-4 result, clearly separated from historical evidence.
- **DR16 — Summary disclosure.** Repeat “Early access is planned. Nothing is charged.” immediately before Continue on every order summary.
- **DR17 — Return journey.** Back to plans restores the originating Reserve control, while Back to the website returns to the pricing heading without preselection.
- **DR18 — Draft continuity.** Preserve draft text during in-document checkout navigation and explicitly disclose any document-navigation boundary that discards it.
- **DR19 — Pricing to demo.** Place a quiet “See the example” text link after the shared pricing capability sentence, pointing to Discover.
- **DR20 — Alignment.** Left-align the split hero on desktop and centre it on smaller screens. Centre the Discover and pricing introductions. Present Monitor and Showcase side by side above 899 px. Left-align evidence, timelines, tier contents, FAQs, checkout details and mockups.
- **DR21 — Pricing neutrality.** Use identical tier components, typography, price treatment, action styling and aligned desktop action rows without recommendation cues.
- **DR22 — Mobile comparison.** Show an equal-weight textual overview of Starter $19/month, Pro $39/month and Business $79/month above the stacked mobile tiers.
- **DR23 — Monitor.** Show one static illustrative mention record with context, an internal planned-function label and a disabled Review mention action.
- **DR24 — Showcase.** Show a static permission record with “Not received”, “Blocked” and a disabled Publish action, without fabricated praise.
- **DR25 — Mascot.** Show the detective finding a conversation in the hero. Use small illustrations in the comparison and simulated active timeline disclosures. Keep pricing, reply controls and checkout clear of illustrations.
- **DR26 — Theme.** Keep every step light regardless of system preference. The dark tokens stay in DESIGN.md for the app.
- **DR27 — State vocabulary.** Adopt Still active, Going quiet and Closed as public labels in DESIGN.md and future app surfaces, retaining existing internal token names.
- **DR28 — Pricing components.** Build each tier from the shared tray head, content card and action foot.
- **DR29 — Disclosures.** Use body-size text or larger at normal opacity for proposal status, availability and payment disclosures.
- **DR30 — Accessible tokens.** Provide visible field boundaries and keyboard focus with at least 3:1 adjacent contrast, using the dark information colour for dark focus.
- **DR31 — Browser details.** Define palette-based selection, caret, visited content links, underlines and tabular prices.
- **DR32 — Status reflow.** Treat the requirement row as one semantic group that wraps naturally at narrow widths without truncation, horizontal scrolling or reduced type.
- **DR33 — Mobile viewport.** Keep the complete headline, sentence and priced primary button visible at 390×844, 375×667 and 320×568 at normal text size.
- **DR34 — Mobile actions.** Stack hero actions, use full-width primary buttons with a 44px minimum height and permit complete labels to wrap.
- **DR35 — Checkout layout.** Use a top-aligned centred tray up to 480px wide, readable price and amount-due rows, full-width Continue and one return link.
- **DR36 — Reveal layout.** Present D14.7 in a neutral information treatment without receipt styling, celebration, mascot or additional conversion controls.
- **DR37 — Keyboard replay.** Implement the scenarios as a labelled native radio group with visible focus, arrow-key operation and preserved composer text.
- **DR38 — Focus.** Move focus to destination headings on navigation and restore the originating control on reversible actions according to the Pass 6 transition contract.
- **DR39 — Accessible actions.** Give each Reserve control an accessible name containing its visible label, plan and monthly price.
- **DR40 — Dynamic feedback.** Announce scenario outcomes, draft insertion and Post feedback politely without unnecessary focus movement or duplicate notices.
- **DR41 — Motion (owner, 16 Dec 2026).** No pulse anywhere: the Warm dot is static red. The owner does not like the pulse. Nothing moves on its own; reduced motion disables the remaining UI transitions.
- **DR42 — No-JS checkout.** Support native navigation through every tier, summary, reveal and return route without JavaScript, preserving hosted personal-link context.
- **DR43 — Mockup semantics.** Use readable semantic HTML, visible planned-function labels and genuinely disabled mockup controls.
- **DR44 — Checkout errors.** Show “This page couldn’t open. No order was placed.” with Back to plans, and never substitute a default tier.
- **DR45 — Measurement integrity.** Require intentional Continue activation as the measured action and exclude independent reveal loads, refreshes and history restoration.
- **DR46 — Evidence links.** Keep source references beside their claims, provide descriptive accessible names and expose only verified evidence destinations.
- **DR47 — Footer.** End after the closing CTA with quiet bottom spacing and omit an empty footer until genuine destinations or required disclosures exist.
- **DR48 — Verification.** Check light rendering under both system preferences, all three checkout journeys, keyboard and screen-reader operation, script failure, reduced motion, text enlargement and 320px reflow.

DR27 and DR30 change DESIGN.md itself; they are applied in the build on this branch. DR45 corrects the D14.8 mechanism (a reveal-page request alone is not a Continue press) and goes to `/plan-eng-review`; D14.4 and D14.6 are unchanged.

## Implementation and engineering resolution (16 Dec 2026)

The engineering conflicts listed under the reconciliation are resolved as below. The proposal was agreed with an independent Codex `gpt-6.3-astra` high review (`thr_9hhtkemau4`, "approve with changes"; every change adopted).

- **Stack.** React, TypeScript and Vite, as in the recommended product stack (`eng-review.md` 1.2; the owner confirmed React on 16 Dec 2026). Every page is prerendered to static HTML at build time, so the demo fallback and the whole checkout work without JavaScript (DR12, DR42). A zero-dependency Python 3 server (`landing/server.py`) serves the build and accepts the two measured actions. It is a temporary experiment server, bound to localhost behind an HTTPS reverse proxy (#35).
- **Profiles.** Local preview: loopback server, zero external requests, events go to a temporary log. Hosted experiment: same server behind HTTPS. A passing local check is not evidence that hosted measurement works; #35 verifies the full HTTPS-to-report journey before outreach.
- **Checkout routes.** `POST /reserve/<tier>?p=<id>` → 303 → `GET /reserve/<tier>?p=<id>` (order summary); `POST /continue/<tier>?p=<id>` → 303 → `GET /reserved/<tier>?p=<id>` (reveal). Unknown tiers get the DR44 error page and never fall back to a default tier. Checkout is full-page navigation; the composer discloses "It is lost on reload or when you open a plan" (DR18).
- **Privacy.** No cookies, no browser storage, no third-party requests, no IP addresses in the event log, Python's default access log disabled. `Referrer-Policy: same-origin` keeps the personal id off external sites while letting the browser send a correct `Origin` on form posts; CSP includes `form-action 'self'`.

## Measurement freeze (before the first external exposure)

Implements D14.4, D14.8 and DR45 without changing them. Frozen at `measurement_version` 1. Any change after the first exposure is reported as a change, with its time. Reviewed by independent Codex `gpt-6.3-astra` high reviews (`thr_9hhtkemau4`, `thr_vmz4qxbihc`).

| Rule | Frozen definition |
|---|---|
| Unit | A qualified personal-link id. Production ids are 128 random bits as 22 base64url characters (`landing/make_ids.py`), one per invitee. The server accepts 8–64 such characters so QA links stay readable; the syntax never qualifies anyone. |
| Recruitment register | id → cohort (`founder`, `internal`, `course`, `qa`, `friend`), kept privately outside the repository and frozen before the first message is sent. Only `founder` ids are qualified (D14.5). Ids not in the register, invalid or duplicated `p` values and untagged visits are `unknown` and excluded. |
| Rows considered | Only rows with this `experiment_id` and `measurement_version` 1, ordered by `seq` (strictly increasing). |
| First exposure | The time the first approved outreach message is sent, recorded by the owner. Rows before it are excluded (QA and rehearsal). |
| Window | Starts at the first exposure and ends 14 days later, exclusive. Included ids are the first 20 founder ids, in order of their first qualified visit inside the window; the twentieth is included. Their actions count until the window ends. A founder whose first qualified visit falls after the window ends is not included. Later ids are reported but excluded from the verdict. |
| Automated traffic | A row with `automated_ua` true or `prefetch` true never counts, whether it is a visit or an action. The automated-agent pattern is `PREVIEW_UA` in `landing/server.py` at this version. No case-by-case exclusions. |
| Qualified visit | A `landing_requested` row with status 200 for an included id that is not automated. |
| Reserve | An accepted `POST /reserve/<tier>`: `reserve_activated`, status 303, `origin_status` `same` or `absent`, not automated. Reported as distinct ids per tier. |
| Continue (the measured action) | An accepted `POST /continue/<tier>`: `continue_activated`, status 303, same origin rule, not automated, written durably before the redirect. Summary and reveal loads, refreshes and history navigation are diagnostics only. Rejected rows never count. |
| Matched journey | For one id: qualified visit `seq` < Reserve `seq` (tier T) < Continue `seq` (tier T). Any other Continue is unmatched and reported separately, once per id and tier. |
| Primary | Included ids whose first matched Continue (lowest `seq`) is Starter, divided by included ids. Pro then Starter counts as one any-tier continuation and zero Starter-first. |
| Secondary | Included ids with any matched Continue. Each id counts once. |
| Pricing exposure | A `pricing_visible` row: the pricing heading was in the viewport while the page was visible (JavaScript only). Missing means exposure unknown, including failed delivery. |
| Origin policy | Posts whose `Origin` is exactly `EB_PUBLIC_ORIGIN` (`scheme://host[:port]`, nothing after it, default port optional, port 0 malformed) or with no `Origin` are accepted. `Origin: null`, other origins and malformed origins are refused with 403 and logged as `rejected`. |
| Forwarding | A forwarded link cannot be detected and still counts once for its id. |
| Technical failures | The server writes failures to the operations log (`event_not_recorded`, `measurement_halted`, `measurement_still_halted`, `halt_marker_failed`, `log_repaired`, `page_unavailable`, `server_error`, `log_tail_repaired`, `log_invalid_line`, `log_sequence_error`). Every logged page and action is on disk before its response; a failed write is rolled back, so it never counts, and the visitor sees "This page couldn’t open. No order was placed." instead of the page. A rollback that fails or cannot be synced halts measurement across restarts (marker file and operations log) until the operator repairs the log; automatic repair removes only the unconfirmed row, anything else needs a manual check (`log_repaired` with `manual`). Any `event_not_recorded` (visit, summary, reveal, pricing, Reserve or Continue), any halt, or any log validation error inside the window makes the result technically compromised. If hosted measurement is missing or unreliable, the test is reported as technically inconclusive. |
| Interim report (17 Dec, 23:59 UTC+5) | Invitations sent, qualified visits, pricing exposure, Reserve per tier, Starter-first, any-tier, unmatched actions, manual replies, exclusions and technical failures. Fewer than 20 qualified visitors: counts only. Wording: "priced checkout intent", never orders, reservations, revenue or validated willingness to pay. |

The log schemas and synthetic fixtures with expected counts are in `landing/README.md` and `landing/fixtures/`. The per-id report script belongs to #35 and must reproduce `landing/fixtures/expected-sample.json`.

## Pending design decisions

Raised by `/plan-design-review`. Each stays **pending** until the owner decides it individually.

### Review paused (16 Dec 2026), goal now resolved

The owner paused the review at Pass 2, Issue 13, to revisit the page's goal. Resolved by D14–D14.9 (owner) and RC1–RC5 (agreed design reconciliation). Issue 13 is closed by RC2; DR1 and DR5 are revised.

- **Passes 3–7:** done, see "Design review passes 3–7".
- **Outside voices (completed, both Codex `gpt-6.3-astra` medium via bb sub-threads):** critique `thr_zi9gp5qgfa`, completeness `thr_ke2ifxa6yh`. Their remaining findings feed Passes 3–7.
