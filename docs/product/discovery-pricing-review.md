# EarsBurning · Independent product and pricing review

13 December 2026 · [Issue #9](https://github.com/dystrophyless/earsburning/issues/9) · Pre-product

The most promising reason to subscribe is finding a buyer who is actively choosing a tool. The strongest objection is that the founder might get the same opportunities from a saved search and a prompt. No sales, customer outreach, live posting or implementation took place in this review.

## Proposed offer

One international small SaaS, one permitted source, web and optional Telegram alerts. Three jobs only.

1. **Discover.** Identify an explicit request for a recommendation, check must-have constraints against product facts, explain exclusions and draft a reply where allowed. The founder decides whether to post, disclosing their affiliation.
2. **Monitor.** Group matching brand and domain mentions into a single alert per conversation.
3. **Showcase.** Collect text testimonials by link or permission request, display a simple widget and allow withdrawal. Website permission alone does not authorize quoting the author in a reply. Attribution is optional.

The proposed offer was a bounded free check followed by $19 per product per month, compared with $15 for identical coverage. Both reviewers were asked to challenge $39 and $79 extensions, independently of the proposed entry price.

## Independent verdicts

The reviewers independently considered the same proposal and a 42-company market snapshot. Opus also saw earlier discovery notes and the [HN results](hn/README.md). Both could check public sources.

- **Astra** favored a constrained $19 offer. The product should surface additional suitable conversations per ten cards reviewed. An automatically inserted testimonial could make a useful answer look promotional.
- **Opus** preferred $19 over $15 at equal coverage and suggested $29 with a free month if fewer than three opportunities appear. A quiet category can stay quiet. Repeated free months would preserve costs and could reward poor matches. Defer any guarantee until eligible demand, disputes and cost are measured.
Showing a price without charging can test intent. It cannot establish renewal.

## Market check

The purposive sample had 42 named projects, 20 with numeric MRR and eight above $1,000. It mixes software, services and data tools. The four examples below show why the product mix matters. TrustMRR subscription figures cover each business. The portion earned by a particular feature is unknown.

| Company | MRR, snapshot 12–13 Dec 2026 | What the buyer gets |
|---|---:|---|
| [Bazzly](https://trustmrr.com/startup/bazzly) | $49,537 | [Brand monitoring and reply automation](https://www.bazzly.ai/help/how-bazzly-works) in a [$199 bundle](https://www.bazzly.ai/pricing). Its revenue cannot price a draft alone. |
| [StoryProof](https://trustmrr.com/startup/storyproof) | $5,379 | [Forms, video and widgets from $29](https://storyproof.io/pricing). [Senja](https://senja.io/pricing) includes 15 testimonials free. |
| [RedShip](https://trustmrr.com/startup/redship) | $675 | [A $29 entry plan](https://redship.io/pricing) for finding prospects on Reddit. |
| [Mention Drop](https://trustmrr.com/startup/mention-drop) | $121 | [Monitoring and reply drafts from $29](https://www.mentiondrop.com/pricing). |

[Testimonial.to](https://testimonial.to/pricing) already combines monitoring and testimonials for an annual $600 per space. [Reppit AI](https://reppit.ai/) lists $25 monthly. The useful distinction to test is whether checking hard constraints prevents bad recommendations and finds replies the founder would otherwise miss.

## What the prior search actually tells us

The [old protocol](hn/protocol.md) included competitor switching terms (B) and descriptions of the task (C). The latter added 51 candidate items and zero qualifying threads. It would be inaccurate to characterize that experiment as brand-only. It required an unanswered help request at retrospective review time. An earlier response opportunity can disappear under that rule.

We tested sensitivity using the existing [screen](hn/screen.csv). Select rows whose routes include B or C, keep the listed dispositions, count distinct item and root URLs, then keep the earliest date per product and root. Count a repeat only across separate roots on separate UTC dates.

| Included dispositions | Items | Threads | Products represented | Products with repeats out of 30 |
|---|---:|---:|---:|---:|
| Qualifies | 0 | 0 | 0 | 0 |
| Also answered | 7 | 5 | 8 | 0 |
| Also uncertain | 10 | 7 | 8 | 2 |

Only Zulip and Instapaper repeat under the most permissive recount. Migadu has two dates within one thread. A single request can match several products. This is a sensitivity check on an old English-language screen, with no new classifications. It does not count all purchase requests, determine when a reply would have helped or generalize to other networks.

## Access and scope

- [Reddit](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Developer-Platform-Accessing-Reddit-Data) requires permission for commercial use of developer services. [API access requires approval](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy). No project-specific approval or quote is established. No speculative minimum contract is included.
- [X](https://help.x.com/en/rules-and-policies/x-automation) prohibits automated replies from keyword searches alone and requires written approval for AI reply bots. A private draft for human review is a different action. Keep publication manual and respect the destination's rules.
- [Hacker News](https://news.ycombinator.com/newsguidelines.html) prohibits posting generated or AI-edited text. Exclude generated replies there. RSSHub alone settles neither commercial rights nor posting rules.

## Price sensitivity

Astra modeled $4.696 in base variable costs including ten $0.10 free checks per payer, leaving $9.854 at $19. Opus modeled $6.60 including $4 for checks allocated per month, leaving $7.95. Those are about 52% and 42%. Their data sources, workloads and acquisition allocations differ. Neither result is an invoice.

For a consistent comparison, charge all diagnostic costs in the acquisition month. Model the [Lemon Squeezy base fee](https://www.lemonsqueezy.com/pricing) of 5% + $0.50 and $3 per product for hosting, support and delivery. Use [X's published post-read price](https://docs.x.com/x-api/getting-started/pricing) as a sensitivity input. Bill only chargeable resources after deduplication. Additional reads include extra context or independently billable fetches. Retrying the same resource need not cause another charge.

| Assumption | Low | Base | Stress |
|---|---:|---:|---:|
| Search post reads | 200 | 600 | 3,000 |
| Additional chargeable reads | 0% | 10% | 20% |
| Classifications at $0.0025 | 100 | 200 | 1,000 |
| Drafts at $0.02 | 5 | 20 | 60 |
| Cost of one diagnostic | $0.03 | $0.10 | $0.30 |
| Assumed check-to-paid conversion | 10% | 5% | 2% |
| Checks allocated per new payer, USD | $0.30 | $2.00 | $15.00 |
| Recurring processing, USD | $1.35 | $4.20 | $21.70 |

Monthly contribution = 0.95 × price − $0.50 − $3 − $0.005 × billable post reads − classification and draft costs − diagnostic cost / conversion in month one. Omit the final term for a renewal without a new scan. Other acquisition, provider minimums, taxes, chargebacks, international surcharges and fixed development costs remain outside the model.

| Monthly price, same workload | Low first month | Base first month | Stress first month | Base renewal |
|---|---:|---:|---:|---:|
| $15 | $9.10 | $4.55 | −$25.95 | $6.55 |
| $19 | $12.90 | $8.35 | −$22.15 | $10.35 |
| $29 | $22.40 | $17.85 | −$12.65 | $19.85 |
| $39 | $31.90 | $27.35 | −$3.15 | $29.35 |
| $79 | $69.90 | $65.35 | $34.85 | $67.35 |

**At $19 the modeled first month contributes 44%, renewal 54%.** A provisional 50% target leaves $5.05 for processing and diagnostics. With $4.20 spent on processing, a $0.10 check needs at least 11.77% conversion to reach that target in month one. Alternatively at 5% conversion the check can cost at most $0.0425. These are decision boundaries, not observed conversion rates.

Retain $19 as a comparison point. Bound the diagnostic by work performed and show coverage gaps. Avoid paid acquisition on an unmeasured free scan. Hold $39 for observed demand for more coverage and $79 for genuinely separate products. The table holds workload fixed to isolate price. A multi-product tier would need its own load model. Keep consent withdrawal available after cancellation. See the [previous pricing decision](pricing-strategy.md) for the separate $12 publishing hypothesis.

## What remains open

The [prior memo](../memos/earsburning.md) addressed a support opportunity. A purchase request changes who acts, why they pay and how success is measured. The earlier approval stays attached to that investigation.

The owner selected Discover as the primary reason to pay, with Monitor and Showcase supporting it. On 13 December the owner approved a [comparison with ordinary category search](../memos/discover-search.md) by **15 December 2026**. This approval covers the search comparison.

### Selected search comparison

**Completed on 13 December.** [Study results and decisions](discover/README.md). On Ask HN alone, Discover returned one eligible pair in 100 cards and ordinary search returned eight. Adding GitHub Discussions, Software Recommendations and DEV yielded no new eligible threads in the displayed sample. With ten shared slots per product the methods returned one and zero pairs respectively. The extra feeds displaced the useful ordinary results. Retire this ranking for these samples. The original criteria follow.

- Freeze ten SaaS across two categories, one permitted archive and 30 complete days in advance. Compare against configured category searches at ten cards per product. Blind the assessor to the method. Deduplicate threads and exclude forbidden promotion, closed decisions and mismatched requirements.
- Require five products with three applicable threads on different days and at least 70% precision among displayed cards. Also require 30% more eligible threads than the baseline at equal attention. If the baseline is zero, report the absolute difference and leave relative lift inconclusive.

### Deferred proposals

The original **17 December 2026, 23:59 UTC+5** product deadline still applies. The following proposals are outside the selected comparison. No evidence yet supports a release commitment.

- Where drafts are allowed, compare 20 pairs against a simple prompt given the same product facts. Require 14 preferences, zero unsupported claims and a separate count of cases helped by an authorized quote. Missing pairs mean insufficient evidence.
- Establish commercial access and measure actual cost before promising coverage. Stop a source if permission is missing. Defer a monthly offer for quiet categories. No launch, new source access or customer action is authorized by this report.

These checks could justify further investigation. They cannot establish willingness to pay.
