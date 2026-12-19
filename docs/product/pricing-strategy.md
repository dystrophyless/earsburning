# earsburning · Pricing and Social Proof decision brief

13 December 2026 · [Issue #5](https://github.com/dystrophyless/earsburning/issues/5) · [PR #6](https://github.com/dystrophyless/earsburning/pull/6) · **Pricing hypotheses**

**The owner selected Starter at $19 per product per month as the first pricing hypothesis after a limited free check.** Keep $15 as a comparison at identical coverage. The choice settles which price to lead with if traffic supports only one offer. It leaves the usage allowance and actual selling price open.

The longer-term strategy retains Pro at $39, Business at $79, Agency from $149 and optional paid expansions. Each needs the purchase trigger described below. Keep one permissioned card included when available and evaluate a separate $12 monthly Social Proof offer for teams with their own customer evidence. Attribution remains optional and off by default. They do not authorize publication of prices, experiments, implementation or a five-tier launch.

The [acquisition model comparison](monetization-model.md) (19 December 2026) recommends paid-only access with one free 30-day check instead of a permanent free plan.

The critical purchase is a chance to help a customer while a reply can still change the outcome. The renewal question is whether it happens often enough. A team with no recurring need should see that in its diagnostic before subscribing. The [HN-only test](hn/README.md) failed for all 30 products under its predeclared recurrence criterion. It cannot settle demand on other sources.

## Independent recommendations

Two independent reviews compared the same offers and cost ranges. Their recommendations differ in how much coverage the subscription includes.

| Decision | GPT-6.3-Astra High | Opus 5.5 High |
|---|---|---|
| First subscription | $15 with 600 paid reads and 200 candidates | $19 with 1,500 reads and 500 candidates |
| Free check | 20 reads and six classifications | 20 displayed items, modeled as 80 reads and 27 classifications |
| Next purchase | $9 temporary capacity pack or $9 publishing upgrade, when supported | $10 for another product with a smaller allowance |
| Higher plans | Retain future hypotheses for coordination, portfolios and client administration | Defer Team and reject initial flat Business and Agency offers |
| Publishing | Test standalone $12 with customer-supplied outcomes | Reject a $9 three-card offer. Consider $5 for another site later. |
| First renewal | Observe monthly renewal before offering annual billing | Consider $190 per year and seasonal pausing |

These offers vary both price and coverage. Their conversion assumptions also differ. Astra allocates $1.35 of free scans to a new payer. Opus allocates $12.19. That **$10.84 difference exceeds the $3.80 left by a $4 price increase after the percentage fee**. Instrument every billed resource used to find and verify results, including searches that return no eligible question.

## Commercial evidence

The following [TrustMRR](https://trustmrr.com/faq) profiles identify Stripe verification. Snapshots retrieved on 13 December show the following update times on 12 December 2026, as displayed by the site. The figures cover entire products. Plan mix, margins, retention and widget revenue are unknown.

| Product | Updated | MRR | 30-day revenue | Active subscriptions | Commercial lesson |
|---|---|---:|---:|---:|---|
| [Bazzly](https://trustmrr.com/startup/bazzly) | 2:42 PM | $49,139 | $62,311 | 246 | [Additional projects](https://www.bazzly.ai/pricing) are priced separately. The $199 promotion bundle serves a different buyer. |
| [StoryProof](https://trustmrr.com/startup/storyproof) | 12:51 PM | $5,080 | $6,548 | 43 | [One, three and fifteen spaces](https://storyproof.io/pricing) sell at $29, $49 and $149/month alongside collection and automation. |
| [Xquik](https://trustmrr.com/startup/xquik) | 3:52 PM | $3,007 | $6,462 | 87 | [Credit packs](https://xquik.com/en/pricing) offer a route for occasional bursts. Supplier credits and paid customer outcomes have different units. |
| [Mention Drop](https://trustmrr.com/startup/mention-drop) | 3:50 AM | $121 | $58 | 4 | [A $29 entry price](https://www.mentiondrop.com/pricing) alone says little about traction. |

Opus observed $5,379 and 44 subscriptions for StoryProof. The repeat check matched Astra's $5,080 and 43 at the displayed timestamp. The discrepancy remains unexplained. The earlier [comparison](competitive-analysis.md) also recorded Bazzly at a different time. Avoid inferring changes in sales from these snapshots.

Two direct substitutes set a higher standard than a keyword alert. [Testimonial Ultimate](https://testimonial.to/pricing) already bundles monitoring with testimonials for $600 per space per year. [EmbedSocial](https://embedsocial.com/social-listening/lead-generation/) connects listening, permissions and reuse. The differentiator to test is whether showing previous attempts, a verified answer and an explicit return after a fix improves the team's response. Compare with its actual tools, including permitted saved searches. [F5Bot](https://f5bot.com/tiers) markets Gold to small businesses at $49.99/month. [Syften](https://syften.com/pricing/) offers Entry at $29.95/month. These prices leave room to test a narrower offer but cannot establish willingness to pay.

## Common economics

The [editable calculator](pricing-model.xlsx) holds the cost assumptions constant across offers. These are selected workloads for comparison, independent of both reviewers' forecasts. A budget is an internal cost constraint. Customer-facing coverage must specify sources, freshness, gaps and behavior at exhaustion.

- Use $0.005 per billable read, $0.002 incremental classification per candidate and one candidate per three reads. [X pricing](https://docs.x.com/x-api/getting-started/pricing) lists $0.005 per post returned, $0.010 per user read and separate request-based operations. Check actual invoices, caching, repeat billing, empty requests and access rights. Applying the post price to every network or polling request would distort the estimate.
- Use [5% plus $0.50](https://www.paddle.com/pricing) per checkout as a benchmark. Assume $3, $5, $10 and $20 for support, hosting and delivery by ascending tier. Charge $0.12 per free scan and assume one in twenty pays, or $2.40 per new payer. Vary both separately. These are planning inputs.
- Renewal contribution = 0.95 × price − $0.50 − service cost − total reads × (read cost + classification cost / 3). The first month deducts the free checks as well. The stress column changes only the two unit costs to $0.010 and $0.005. All figures exclude other acquisition, fixed costs, supplier minimums, taxes, refunds and FX losses.

| Price | Products × reads each | Renewal | Margin | First month | Stress renewal |
|---|---:|---:|---:|---:|---:|
| $15 | 1 × 600 | $7.35 | 49.0% | $4.95 | $3.75 |
| $19 | 1 × 600 | $11.15 | 58.7% | $8.75 | $7.55 |
| $15 | 1 × 1,500 | $2.25 | 15.0% | −$0.15 | −$6.75 |
| $19 | 1 × 1,500 | $6.05 | 31.8% | $3.65 | −$2.95 |
| $39 | 1 × 1,800 | $21.35 | 54.7% | $18.95 | $10.55 |
| $79 | 3 × 1,200 | $44.15 | 55.9% | $41.75 | $22.55 |
| $149 | 5 × 1,200 | $87.05 | 58.4% | $84.65 | $51.05 |
| $149 | 10 × 1,500 | $36.05 | 24.2% | $33.65 | −$53.95 |

The workbook shows seven editable offers. To compare prices alone, set both Starter columns to the same reads per product. For the last row set Agency to ten products and 1,500 reads each. Holding service overhead flat in that row favors Agency. No price supports unlimited use.

**Check the service promise first.** At 600 reads, the $15 plan retains 49% on renewal. A hypothetical 50% contribution target would allow about 573 total reads at $15 or 891 at $19. If each hourly poll costs one read, even 720 monthly polls before replies exceed 600. If charging is per returned item, measure the item mix instead. Reserve capacity for reply checks, corrections and promises. Warn before exhaustion, display any gap, and keep consent withdrawal available. Stop offering a configuration that cannot cover the useful response window.

## Expansion triggers

| Offer | What the buyer could pay for | Reason to delay or reject |
|---|---|---|
| Free check | One verified domain and one bounded historical check. Show one real exclusion if possible. | Avoid an ongoing free monitor. Track work performed, abuse and repeated submissions separately. |
| Starter | One product, three aliases, one permitted source and one destination. Human reply, verified prior context and follow-up when available. | If no action occurs, investigate source or customer fit before changing the price. |
| Pro / Team $39 | Shared responsibility and routing when missed handoffs persist or a second product is needed. | Two $15 accounts cost less. Price the coordination benefit only after it is observed. |
| Business $79 | Cross-product reporting under one owner, with separate rules and coverage. | Three basic subscriptions are cheaper. Require repeat use of consolidated work before building this. |
| Agency $149+ | Isolated client approval, client reporting, portability and delegated access. | Five clients cost $29.80 each. Ten high-volume clients can erase contribution. Test a base plus a client fee only after paid demand. |
| Additional product $10 | One more brand, 750 reads, on the same invoice. | Under stress $9.50 net minus $8.75 of usage and $0.50 support leaves $0.25. Limit the trial or reprice. |
| Burst $9 | 300 reads and 100 candidates, manual purchase on an existing invoice. | Stress leaves $5.05 before support. Correct a noisy alias or internal retry issue for free. Avoid forcing upgrades for service failures. |
| Seasonal or annual | Pause between launches. Consider two months off for annual prepayment only after renewals. | A short pass may exhaust its value in the free check. Annual prepayment can obscure early churn. |

For international self-service, show the total charge in the supported currency before commitment. At $15, a founder valuing time at $10/hour needs 90 minutes saved monthly to justify the fee through time alone. At $30/hour the same fee requires 30 minutes. Segment results by region, language and payment availability before offering discounts.

## A separate buyer for Social Proof

A team with occasional support praise can use **one included, approved card**. An agency or marketer with existing customer evidence may pay to maintain placements even if monitored conversations are rare. The latter is a separate market test. [Senja](https://senja.io/pricing) already offers a free testimonial allowance. A buyer with one static quote can also maintain it directly.

| Model | Candidate offer | Test |
|---|---|---|
| Included | One card, one approved domain, publication preview | How many teams obtain permission and keep it live? |
| Bundle | More layouts and site controls in Pro | Do teams choose or renew Pro because of publishing, with the same monitoring terms? |
| Upgrade | $9/month on the existing invoice for multiple placements and permissions | Compare actual upgrades with use of the included card. |
| Standalone | $12/month for up to 20 approved outcomes, three widgets and two domains, with evidence supplied by the customer | Recruit self-service publishers independently of monitoring, then measure approval, second publication, payment and renewal. |
| Extra site | $5/month for another authorized placement domain | Defer until managing distinct sites creates repeat demand. |

For comparability the workbook uses 10,000 monthly views for either paid proof option, $0.05 per thousand views, and service costs of $1.50 for the upgrade or $2.50 standalone. This leaves $6.55 and $7.90 respectively on renewal. At 50,000 views standalone leaves $5.90. A $5 support incident would leave $0.90. These examples exclude marketing acquisition and any monitoring. The $12 price must cover moderation, permissions and withdrawal operations even for former customers. Do not imply that traffic alone creates demand.

Never charge for correction, export of permission records, withdrawal or hiding the optional credit. Require author approval of the exact quote, byline and placement, separate approval for attribution, and explicit publication by the team. Revoke across controlled embeds and caches. Disclose the limit on third-party copies. Measure referred teams reaching timely substantive replies and paying, including publishers who never enabled credit in the denominator. Assume zero referral revenue initially.

## How to test the offer

1. Verify an accessible source, an independent sample of recurring questions, metered cost and achievable freshness. Keep configured ordinary notifications as the comparison. Do not transfer the HN cutoff to a different source without a rationale.
2. If feasible, test a bounded check and one visible monthly offer per qualified team. With limited traffic, start at $19 and leave price sensitivity unresolved. With enough traffic, randomly assign comparable teams by verified product to $15 or $19 with identical coverage. Preserve the displayed price and avoid duplicate assignments. Predeclare a minimum detectable difference, sample size, windows and stop rules before exposure.
3. Measure payment within 14 days, activation within 30 days, renewal by day 35, gaps and **contribution per qualified diagnostic** including nonbuyers. Activation requires a timely human reply that advances the user's question. Track confirmed resolution separately. At 600 reads and equal scan cost the $19 offer needs about 66% of the $15 conversion rate to match first-month contribution per diagnostic, assuming identical usage. At 5% conversion for $15, that is about 3.30% for $19. Require comparable retention and service quality before choosing. A checkout click only shows intent.
4. Investigate poor source coverage before changing price. If buyers repeatedly hit real capacity limits, test a scoped expansion. If publishers with their own evidence pay and publish repeatedly, revisit standalone proof even if monitoring is weak. Reject any publication path that cannot enforce withdrawals.

These are proposals for research. The December 17 deadline cannot contain a new 35-day renewal cohort. No tests, sales, contacts or product work were initiated. The remaining course interviews and validation methods are still outstanding.
