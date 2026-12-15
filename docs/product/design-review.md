# Design review · What makes this thread worth a reply?

15 December 2026 · [Issue #30](https://github.com/dystrophyless/earsburning/issues/30) · Part 1.2 · `/plan-design-review`

## Target and scope

Review the [CEO decision](https://github.com/dystrophyless/earsburning/blob/bf9d04dc79b2b14c57b9073d9bc1407a8ac5cd17/docs/product/ceo-review.md) and the [narrowed plan](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md) as a local landing page with a working example. A founder has a moment between tasks. Can they see whether new information should bring a saved request back?

The owner delegated decisions through the landing page. The changes below are reviewer decisions under that delegation. No customer or owner has rated the design. The project has no application shell, DESIGN.md or reusable UI library. The [review form](publishing-alerts/review.html) serves a different purpose. Reuse its research references and keep its blind labels out of this explanatory demo.

## Pass 1 · Information architecture · 4 → 9

The plan described an operator workflow. A first-time visitor needs to understand the benefit before learning the rules. Use one action, **Try the demo**, in the header, opening and closing. Every instance reaches the same example. Use a short title, description and noindex for the private preview.

```
Brand home       How it works     Demo     FAQ       Try the demo
One founder problem + action       illustrated listener
How a request becomes a decision
Example   →  choose simulated update  →  reasoning  →  source
Questions about access, cost and who replies. Pilot preview only
Repeat demo action                                      Home
```

Lead with a human question about finding conversations worth joining. Put evidence in the example, at the point of judgment. Cut claims about speed, platform coverage, customer logos, accuracy and sales. Nobody has rated the cards. No account, card or payment is needed. No availability or trial promise.

## Pass 2 · Interaction states · 3 → 9

| Surface | First paint / loading | Success | Empty, error or partial |
|---|---|---|---|
| Navigation | Real links available immediately | Scroll to named heading and allow keyboard continuation | On small screens use a native disclosure or retain visible links. No menu dependent on a script. |
| Demo | Start with the dated example. Evidence is local. | Keep the original request visible while switching between two hypothetical outcomes. Update the recommendation, reason and next question together. | Without scripting keep both outcomes readable and hide unavailable controls. Missing evidence means check or skip. |
| Original discussion | Show date and community before departure | Explicit link opens original in a new tab | Original may disappear. Keep the summary and decision local. |
| FAQ | Closed questions | Open and close independently | No remote loading, no required order. |

No requests occur while the reader changes a case. Avoid skeletons, timers and empty spinners. A skipped match explains why and never suggests contacting the author.

## Pass 3 · Journey · 5 → 9

1. Skeptical founder arrives. Name the problem and offer an example without collecting a URL.
2. They recognize the five-venue scheduling request in [case 8](publishing-alerts/README.md). Show the fifteen-account constraint before the verdict.
3. Simulate day three. A buyer accepts the historical $39 tier and confirms modest volume. Surface the request for manual review. A second path closes the card when the buyer picks another service.
4. Drop the proposed second product selector and case 14. Holding the original case fixed isolates why an update matters. Keep an inert pilot disclosure with a notice that nothing was sent or saved.
5. They can check the dated source, read the limitations or leave. Nobody receives a reply. This is an illustration of a decision, with no collection of intent.

## Pass 4 · Visual identity · 3 → 8

Persuade with a specific editorial illustration and a real decision. Use a listening character with oversized ears and a warm orange accent, ink linework, a pale cool field and open space. Give the illustration and the headline comparable weight on desktop. A playful identity should make the first screen recognizable. Keep the reading surface quieter. Cut the generic dashboard mockup, fabricated lead counters, social proof carousel and floating notification badges. Text carries all meaning without the art.

## Pass 5 · System · 2 → 9

Use one local stylesheet. Shared roles cover ink, muted text, cool paper, warm accent, focus, positive, uncertain and negative outcomes. Use local variable fonts for display and body, with system fallbacks. Keep body text at least 16px where possible, line height near 1.5, and use a tighter display face. Use a four-pixel spacing unit, a centered content width near 1150px, rounded primary buttons, one selected-control treatment and a distinct focus ring. Write all states in words. Use illustrations for identity and small line icons for actions. Defer a standalone component gallery until a second surface needs it.

## Pass 6 · Responsive and accessible · 3 → 8

At 320–430px, prioritize headline, action, art, then the example. Wrap long product labels. At tablet sizes test the transition between stacked and split layouts. At 1280px and above cap the measure. Keep the anchored heading visible, allow 200% zoom and avoid forced full-screen sections. Target 44px controls, 4.5:1 normal text contrast, keyboard navigation, visible focus, skip link and reduced motion. Announce the result without moving focus. Decorative images are silent.

## Pass 7 · Unresolved decisions

The choice of example, placement, failure states and wording above are settled for local implementation. Review on a real narrow viewport before release. External launch would require a separate owner decision on pricing, audience, an actual booking path and data retention. The two-price smoke test remains unrun.

## Follow-up after the first local render

The initial plan is preserved at `fd8a8d3`. This addendum records a later check. Both reviews adapted the gstack procedure under delegated authority. Interactive questions, independent challenge and formal exit gates remain incomplete. No owner approval is implied.

The first mobile prototype hid the section links. Keep them on a second row at 760px and below. Reading order is brand, demo action, then links on small screens. Preserve a logical keyboard path. Use ink #182033 on sky #dceaff, paper #fffefa for reading, accent #ff7441 for illustration and focus #304ac7. Pair Bricolage Grotesque with DM Sans. The 1140px content cap leaves room for the listener.

The simulation needs a day-four decision. In one history the buyer chose elsewhere on day two and reposted on day three. In the other the buyer confirmed volume and budget on day three. Both produce the same link on day four. Keep the frozen question under the original heading and label the updated next step separately.

## Implementation Tasks

Estimates only. Track execution in #31.

- [ ] **T1 (P1, human ~1h / CC ~15min)** Hierarchy · Build the illustrated entry and persistent navigation (Pass 1 and 4).
  - `landing/index.html`, `landing/style.css`, `landing/listener.svg`, `landing/ear.svg`. Inspect both header rows at 320px and the split at 1360px.
- [ ] **T2 (P1, human ~1h / CC ~15min)** Decision · Contrast the two histories of case 8 (Pass 2 and 3).
  - `landing/index.html`, `landing/demo.js`. Read both paths without script and toggle each twice with it.
- [ ] **T3 (P1, human ~1h / CC ~15min)** Access · Check focus, type and motion (Pass 5 and 6).
  - `landing/style.css`. Tab from the skip link and inspect reflow with fallback fonts.

### Original sequence

- Build semantic page and original art, then check its desktop and mobile balance.
- Implement the simulated update and verify both outcomes against the replay.
- Check keyboard order, zoom, reduced motion, script failure and offline assets.

## Design Review Completion Summary

Initial impression 4/10. Lowest dimension 2/10 before changes, 8/10 after changes. Scores express design judgment about the plan. No usability measurement. Seven passes completed with no remaining local design decision. Public launch, live feed and collection are outside scope.

## GSTACK REVIEW REPORT

Local gstack 1.110.3.0. Autonomous review of a specified target. Used the wireframe above because the local design binary was unavailable. No mockup approval, outside model review or interactive sign-off claimed. The repository report is the decision record. Verify the implementation separately.
