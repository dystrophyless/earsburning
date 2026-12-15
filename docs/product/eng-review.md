# Engineering review · Local Discover example

15 December 2026 · [Issue #30](https://github.com/dystrophyless/earsburning/issues/30) · Part 1.2 · `/plan-eng-review`

## Scope challenge

The [design plan](design-review.md) asks whether a visitor understands a decision. The [CEO review](https://github.com/dystrophyless/earsburning/blob/bf9d04dc79b2b14c57b9073d9bc1407a8ac5cd17/docs/product/ceo-review.md) and [source study](https://github.com/dystrophyless/earsburning/blob/faece25407b3aecc440b855019244875862674f1/docs/product/source-access/README.md) do not establish production access. A live search box creates a promise the current evidence cannot support. A fixed video would prevent trying both outcomes independently. Ship a local, deterministic comparison with real references. Keep the larger research replay separate.

PLAN_REALITY · The base contains static research, one independent [review form](publishing-alerts/review.html), no application, no runtime dependency manifest and a Node workflow test. The [screen](publishing-alerts/screen.csv) provides keyed decisions. The form hides the key for grading. Reusing its submission path would conflate demonstration and research. No existing component requires migration.

## 1. Architecture

```
screen.csv row 8 + replay → reviewed local summaries → static document
visitor picks simulated branch → show matching section → update one outcome
source link → explicit external navigation, never prefetch a discussion
restart or refresh → original view, no retained identifier
```

**A1. Data boundary.** Do not interpolate URLs, import third-party HTML, run a search or expose API keys. Keep the UI, styles, art and fonts in a self-contained landing directory. Use plain text and allow only reviewed HTTPS source links. A new window gets opener and referrer protection. Make every control local except declared links. No tracking, logins, server state, charges, email or outreach.

**A2. Distribution.** Serve the directory on loopback only and support opening the HTML locally. No bundler, service worker, remote fonts or build-time secret. The workflow check verifies repository policy only. A deployed offer, scheduling, consent, traffic attribution and bot exclusion require a separate release. Nobody can book through this preview.

| Failure | Safe behavior | Verification |
|---|---|---|
| Source disappears or is restricted | Local summary, date and caveat remain | Block outbound traffic |
| Script fails | Default example and native navigation remain | Disable JavaScript |
| Script partially initialized | Reveal controls only after valid bindings | Inspect default view and console |
| No font or decorative asset | Usable fallback text and stable layout | Block fonts, verify overflow |
| Selection changes repeatedly | Preserve the historical card | Exercise every pair twice |
| Archived price changes | Date the evidence and keep current claims out | Check copy against the ledger |

## 2. Code quality

**Q1. Avoid two versions of the match rules.** Store each editorial decision once, keyed by simulated outcome. Use the same rendering path for pointer and keyboard changes. Keep source metadata with the case. Present the state in text, including an explicit reason for skipping. No scores or randomized timelines. A missing combination must never fall back to a recommendation for another product.

**Q2. Scope the reusable parts.** Use semantic elements, a token layer and shared focus and control treatments. Neither a design-system package nor a general-purpose ranking engine has a second consumer today. Keep fixtures separate from action handlers. Use a test to catch a mismatch between the public example and the stored screen. No runtime CSV parser.

## 3. Test review

**T1. Use the [replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md) for synthetic outcomes. The workflow tests cover none of the new user journeys.** Add a repeatable local check for the evidence mapping and assets. Exercise the following browser paths before release. A passing script cannot establish founder preference.

| Path | Expected result |
|---|---|
| Open from disk and HTTP | Same working example and local assets |
| Case 8, budget confirmed | Resurface for manual review. Historical plan and synthetic update are distinct. |
| Buyer chose elsewhere | Close without notifying. Only the selected explanation is visible. |
| Back to budget confirmed | No stale conclusion. Changing selection never changes the original evidence. |
| Pilot disclosure | States that nothing is sent or stored. Works without script. |
| Navigate by keyboard | Skip link, navigation, example controls and disclosures reachable. Focus visible. |
| Small screen, text zoom and reduced motion | No page-level horizontal scroll. No critical information depends on animation. |
| Refresh or deny network access | No personal data or history stored. The demo works without platform APIs. |

Tests to retire · none. Existing research checks remain separate. Future code must establish source permission, refresh cost, moderation and attribution before replacing any fixture with live input.

## 4. Performance

**P1. Avoid rendering delays from remote assets.** No backend queries or unbounded data. Two outcomes per redraw. Prefer SVG for original art, small local Latin fonts with swap and explicit illustration dimensions. Target under 500 KiB of uncompressed page assets including fonts. No third-party runtime requests or polling. Recheck first paint on narrow screens if art or typography changes.

## Follow-up after the first local render

The initial plan is preserved at `fd8a8d3`. This addendum records a later check. Both reviews adapted the gstack procedure under delegated authority. Interactive questions, independent challenge and formal exit gates remain incomplete. No owner approval is implied.

The prototype exposed a timing ambiguity. Hold the URL constant and compare the day-four decision after each day-three event. A repeat alone must never qualify a thread.

```
waiting ┬─ chosen → repost → same link → suppress
        └─ open   → fits   → same link → review
invalid panel mapping → keep both histories readable, controls hidden
```

Keep one branch for #31. The HTML owns the panel IDs used by both script and tests, so splitting that contract across worktrees adds merge risk. Build in order. Roll back a failing enhancement by removing the script reference. The static comparison remains usable. No storage migration or cleanup job is required.

## Implementation Tasks

Estimates only. Track execution in #31.

- [ ] **T1 (P1, human ~1h / CC ~15min)** Evidence · Bind the historical card to case 8 (A1 and Q1).
  - `landing/index.html`. Compare the URL, plan, date and question with the source row.
- [ ] **T2 (P1, human ~1h / CC ~15min)** Rendering · Gate controls on two distinct panels (A2 and Q2).
  - `landing/demo.js`, `landing/style.css`. Disable scripting and confirm native navigation and two explanations.
- [ ] **T3 (P1, human ~1h / CC ~15min)** Regression · Exercise disk and loopback paths (T1 and P1).
  - `scripts/check-landing.cjs`, `landing/README.md`. Run node scripts/check-landing.cjs from the repository root.

### Original sequence

1. Build the document with an ordinary link to the example and a source-backed default view.
2. Add progressive controls and the shared visual system. Test against the two-branch matrix above.
3. Verify keyboard behavior, visual layout, no automatic sends, asset size and limitations. Document local startup and the boundary between a demo and a smoke test.

## Completion summary

Scope reduced. One architecture for one page. Two architecture findings, two quality findings, one test gap and one performance finding map to the tasks. No unresolved implementation decisions or unmitigated critical failures for this local scope. Principal risk after implementation remains user value. An attractive example cannot show that recurring alerts save time.

## GSTACK REVIEW REPORT

Local gstack 1.110.3.0, autonomous review under delegated scope. Reviewed the design plan and research evidence without an external model challenge, interactive owner sign-off or a production benchmark. The reviewer selected the conservative local path. Application work and execution of the test plan follow this review.
