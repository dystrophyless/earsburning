# earsburning V1 · Discover

18 December 2026 · [Issue #97](https://github.com/dystrophyless/earsburning/issues/97) revises the [Issue #58](https://github.com/dystrophyless/earsburning/issues/58) proposal

**A feed of public posts where people ask for a product like yours, with an opt-in fit check for eligible requests.**
A founder signs up, describes one product and its search phrases, and gets
one feed from several public sources. Each card shows a match percentage
with one main reason in the tooltip, or a neutral state when a percentage
is unavailable. The founder opens the original post and decides whether
to pass, watch or reply personally.

The owner set this scope on 18 December 2026. It replaces the earlier
decision-assistant proposal, which also reopened watched threads after a
change and tracked reply outcomes. Those parts are deferred, not rejected.
Replies stay personal: earsburning drafts one on request and the founder
posts it on the platform. The domain is **earsburning.app**, agreed with the
instructor. The deadline does not imply that the service is available or
that a longitudinal test has run.

## Why this workflow

The first user already searches for requests and answers personally. Their
alternative is ordinary search, a saved prompt and a spreadsheet. The bet is
that one feed across sources plus a visible fit check saves review time or
reveals useful requests they would otherwise miss.

| Evidence | Consequence for V1 |
| --- | --- |
| [CusDev](../product/cusdev-synthesis.md) and [interview log](../product/cusdev-log.md) · 12/15 core operators recalled a request, 9/12 replied personally and 2/9 attributed a sale of their own software to a manual reply. All 15 reported zero current dedicated search spend. | Start with active responders. The founder writes and sends replies personally. Neither sale validates our service. |
| [Research synthesis](../product/research-synthesis.md) and [search comparison](../product/discover/README.md) · ordinary Ask HN search found eight eligible pairs in two threads versus one pair in one thread for Discover. | Keep ordinary search as a control. Count distinct threads per product. No claim of better ranking or dependable volume. |
| [Prompt test](../product/kill-the-prompt/README.md) · a supplied-facts prompt can reproduce many static decisions. | The fit check verifies the evidence for each requirement. The card tooltip shows one main reason and the confirmed count. |
| [CEO decisions D2, D5–D11](../product/ceo-review.md) and [engineering review E5](../product/eng-review.md) | Stage Discover first. Monitor and Showcase keep separate demand tests. |

These are small, selected samples and self-reports. Frequency, incremental
sales, willingness to pay and the cost of reliable coverage remain unknown.

## What V1 includes

| ID | Behavior | Acceptance case | State on 18 Dec 2026 |
| --- | --- | --- | --- |
| V1-1 Account and product | Sign up with email, password and a one-time email code. Save one product per account with a name, up to ten search phrases and dated product facts: audience, task, supported and unsupported capabilities, limits, each with a source. | A second account cannot read or edit the product, facts, feed or decisions. A capability without a saved fact stays unknown. | Sign-up, email code, product and phrases work in the page. Facts are stored per product (`discover.facts`) but have no page form yet. |
| V1-2 Feed | Search every enabled source for the phrases and show one feed. Each card shows title as plain text, source, community, posted time, matched phrases and a link to the original. Refresh in the background every 15 minutes. | The same thread found by two phrases yields one card. Newest posts come first. | Implemented for Hacker News, Stack Exchange, Lemmy, Reddit, Threads and X. Threads and X need operator tokens; Reddit may refuse anonymous requests. |
| V1-3 Request or not | Label each card as a request, promotion, support question, completed choice or uncertain. Keep non-requests out of the main list with a visible reason. | A thank-you naming the brand is never a request. A resolved request shows the reason. | Keyword labels for request, promotion and uncertain exist. Remaining labels and reasons: [#100](https://github.com/dystrophyless/earsburning/issues/100). |
| V1-4 Fit check | For eligible requests, the model identifies buyer requirements and matches them against the account's confirmed product facts. The check drops requirements without a verbatim post quote and treats verdicts without a verified fact quote as unknown. The match percentage is the share of retained requirements that are confirmed, rounded to the nearest whole percent with halves rounded up. Unknowns count toward the total. A verified mandatory contradiction caps the percentage at 49% (Weak). An optional contradiction lowers the share. The badge shows the final percentage. Its tooltip shows the band, one main reason and the confirmed count. Unnumbered cards show No requirements or Not checked yet. | A generic scheduling claim leaves free-plan LinkedIn support unknown. A paid-only LinkedIn fact contradicts the mandatory free-plan requirement. With four other requirements confirmed, the badge reads 49% match and the tooltip explains the paid-plan restriction and shows 4 of 5 requirements confirmed. The default 70% minimum hides that card. Cards without a percentage pass every minimum, and Most relevant uses the same capped percentage. | Implemented behind server opt-in in [#224](https://github.com/dystrophyless/earsburning/issues/224). |
| V1-5 Decisions | Save pass, watch or ready per card and keep them across refreshes and reloads. | Reload preserves the decision. Another account cannot see it. | Done. |
| V1-6 Honest source state | Distinguish waiting, empty, stale, unavailable and removed sources. A failed refresh keeps the last result, shows its time and never reads as "no new posts". Removed posts disappear. | A failed refresh after a success shows stale results with the last success time and keeps decisions. | Stale and unavailable states exist in the feed. Remaining: [#103](https://github.com/dystrophyless/earsburning/issues/103). |
| V1-7 Reply | Under each request a plain comment field, like a comment box on the platform, with Draft with AI. The model drafts from the post and the saved product facts; the founder edits it. Copy & open post copies the text and opens the original; the founder posts it there and presses Replied, which moves the card to Done. The draft is kept per post until the founder replies or clears it. earsburning never posts. | Draft with AI fills an empty field; with text already typed it asks before replacing it. Copy & open post opens the original and the card waits for Replied. Zero posts are sent by earsburning. | Designed in the [design system](../../DESIGN.md) ([#56](https://github.com/dystrophyless/earsburning/issues/56)); app: [#152](https://github.com/dystrophyless/earsburning/issues/152); keeping drafts: [#105](https://github.com/dystrophyless/earsburning/issues/105). |

Drafting runs only when the founder asks and follows the same model,
data and cost rules as the fit check. The design's sidebar has a product
switcher; with one product per account in V1 it shows that product, and
Add product appears only when extra products are offered.

**End-to-end demonstration** ([#107](https://github.com/dystrophyless/earsburning/issues/107), expectations to be updated to this scope).
Sign up and confirm the email code. Save the scheduler product with its
facts and phrases. The feed shows one card per thread from at least two
sources. With the fit check enabled, lower the minimum to 49% or less to
see the LinkedIn card from V1-4. Open its tooltip to see the Weak band,
the paid-plan restriction and 4 of 5 requirements confirmed.
Mark it watch, reload and see the decision kept. Draft a reply with AI,
copy and open the post, then press Replied. Repeat with a failed refresh
to exercise V1-6. Label simulated inputs. Zero posts are sent by earsburning.

## Sources

All sources in the code are enabled in V1. Each one is opt-in per server
through `--sources`; HN is the default.

| Source | How V1 reads it | Open risk |
| --- | --- | --- |
| Hacker News | Public Algolia search of Ask HN. | [Recurrence check](../product/hn/README.md) failed for 30/30 products. Volume is not dependable. |
| Stack Exchange | Public API, Software Recommendations by default. | Attribution rules apply to displayed content. |
| Lemmy | Public API of one instance. | Small volume. |
| Reddit | Public search listing and page parser; an optional server monitor. | Research found 136 distinct requests, but commercial access, price, display, processing and deletion rules are unresolved. Reddit may refuse anonymous automated access. |
| Threads, X | Official keyword search with operator tokens. | Threads needs app approval. X reads are paid per request. |

Before treating any source as a paid commitment, document allowed operations,
removal rules, quota and cost, as set out in the
[access study](../product/source-access/README.md) and
[reply review](../product/source-access/replies.md).
No scraping behind sign-in, private group import or posting from earsburning.

## Deferred after V1

| Deferred | Why | Backlog |
| --- | --- | --- |
| Reopen a watched thread once after a material change | Adds value only after the feed and fit check prove useful. | [#102](https://github.com/dystrophyless/earsburning/issues/102) |
| A Post reply action or any posting from earsburning | The founder posts personally on the platform. Posting needs per-platform rights. | none |
| Reply outcome tracking (reply, signup, payment) | Measured manually in the pilot first. | [#106](https://github.com/dystrophyless/earsburning/issues/106) |
| Per-user source grants and revocation | V1 uses operator credentials only. Needed before users connect their own accounts. | [#104](https://github.com/dystrophyless/earsburning/issues/104) |
| Monitor, Showcase, team access, multi-product reporting, billing, email or chat alerts | Separate demand tests (D11). | none |

## What the public experiments measure

The [Starter/Pro pilot](../../pilot/index.html) offers a monthly preview at
$19/$39, optional X at $29 and extra products at $15 each. It shows $0 due.
The [operations record](../infra/pilot.md) documents a successful QA flow and
zero qualified participants **at that check**. This is a dated observation.
There is no conversion estimate from an empty cohort. The [first results](../product/pilot-results.md)
record 8 qualified visitors and 6 confirmations on 17 December 2026, all from
hand-distributed links. That is too few for a verdict.

The earlier [Discover landing](../../landing/src/pages/Landing.tsx) has a
[different offer](../../landing/src/tiers.json) at $19/$39/$79 including
Business. Keep experiment IDs, participants and denominators separate.
Neither a plan selection nor a confirmation establishes payment, signup,
delivery of useful conversations or repeat use.

| Landing promise | V1 interpretation |
| --- | --- |
| Find people asking for what you sell | One feed of requests from the enabled sources. No all-network guarantee. |
| See why it fits and prepare a reply | The match badge shows the percentage and its tooltip gives one main reason. The founder writes or drafts the reply with AI in the app, then posts it personally on the platform (V1-7). |
| Know when to return | Deferred. V1 refreshes every 15 minutes and shows new posts; it does not reopen watched threads. |
| Competitor tracking | Brand Signals (#219, #54): Hacker News mention counts, share of mentions, mood (positive, neutral, negative) and change against the previous 30 days for the product and its competitors, plus a feed of matching mentions including the founder's own product. Competitors come from the onboarding profile and the founder edits them. Other sources and history beyond the previous 30 days are outside V1. |
| One inbox, testimonials, team access and plan limits | Hypotheses outside V1. |

## Measurement and decisions

**Primary outcome** is the number of distinct, timely threads per founder
that the founder would personally answer while the choice is open. Record
already known, irrelevant and too late separately. A would-answer label is
an intention. Report actual replies and linked outcomes independently.

| Measure | Calculation |
| --- | --- |
| Pilot intent | Unique qualified invitees confirming the displayed total divided by qualified visitors in that experiment. Report plan views and selections separately. Exclude QA and retries. |
| Acquisition and activation | Track campaign → unique landing visitor → signup → first saved would-answer decision on a real eligible thread within seven days. Report unique users at each stage and conversion from the prior stage. |
| Day-7 retention | Activated founders reviewing another real card or material update on day 7 after activation divided by activated founders with a full observation window. Report users with no new supply separately. |
| Quality and effort | Irrelevant cards divided by labeled cards, unsupported claims counted individually, review minutes per timely would-answer thread and operator cost per paying founder-month. |

Use pseudonymous IDs, experiment, timestamp, input mode and decision reason.
Keep raw conversations, invitation tokens and personal details out of analytics.
Show counts and denominators. Report missing instrumentation and zero
denominators as unavailable. Keep fixtures outside all customer measures.

### Proposed comparison before a paid rollout

Follow the [research protocol](../product/research-synthesis.md) as amended
by D11. This is a separate 14-day concierge experiment requiring approval,
consent and a permitted source shared by both arms.

1. Recruit five active manual responders within seven days. If recruitment
   falls short, report that outcome alone. Freeze the free alternative,
   costs, permissions and labeling rules before starting.
2. Compare independent concierge and free-search workflows at five cards per
   arm per day. Pool cards blind. Credit first timely delivery, both arms on
   the same UTC day. Count the same request by the same author once.
3. At day 7, zero useful cards across active founders under a valid protocol
   triggers Discover revision. Report lost source days separately. Withdrawal
   or under 80% labeled counts as a failed founder without replacement.
4. At day 14 require at least 30% more timely would-answer threads or at
   least 50% less review time per such thread without losing any control-only
   opportunity. With zero control yield require at least two useful threads.
   Both zero, a tie without time savings or any unsupported claim fails.
5. Test $19 per product only through separately authorized, delivered
   continuation. Require the same three or more of five to pass value and pay.
   Deposits, letters and pilot confirmations stay separate. If operator cost
   exceeds the [modeled $10.35 contribution](../product/discovery-pricing-review.md),
   hold expansion and reassess costs. Five founders cannot establish market demand.

Weak value or payment evidence triggers a review of Discover's functionality,
positioning and price. D11 leaves the other modules' tests independent.

## Decisions still needed

- **Owner and engineering** choose the monthly cost ceiling for paid sources such as X.
- **Owner and engineering** define retention and deletion for stored posts and an acceptable refresh delay per source.
- **Owner and product** freeze the comparison, recruitment window, price after failure and revision time limit before inviting anyone.
- **Product** decide which pilot promises to keep after measuring coverage. Test Monitor with its own audience and Showcase with destination-specific consent and withdrawal before expanding scope.
