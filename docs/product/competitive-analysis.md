# Track A · Competitive analysis

12 December 2026 · [Issue #5](https://github.com/dystrophyless/earsburning/issues/5) · [Decision trail](office-hours.md)

**Selected reference: [Bazzly](https://trustmrr.com/startup/bazzly).** Its founder-facing Reddit workflow starts with a product URL and separates buyer opportunities from brand mentions. That is the closest starting point with verified recurring revenue in this search. EarsBurning targets a narrower job for small SaaS teams that answer in their own name. Determine whether a customer still needs help, show the relevant conversation and track any promise made in the reply. This is an unvalidated positioning choice.

## Three products, three jobs

| Public snapshot | Bazzly · find | Xquik · notify | StoryProof · publish |
|---|---|---|---|
| TrustMRR, Stripe, 12 Dec | [08:44 AM](https://trustmrr.com/startup/bazzly) | [09:53 AM](https://trustmrr.com/startup/xquik) | [06:51 AM](https://trustmrr.com/startup/storyproof) |
| MRR / active subscriptions | $48,940 / 245 | $3,007 / 87 | $5,080 / 43 |
| Last 30 days | $61,996 | $6,432 | $6,560 |
| MRR per active subscription | $199.76 | $34.56 | $118.14 |
| Monthly list price | [$199 per project](https://www.bazzly.ai/pricing) | [From $20, then $99 and $199](https://xquik.com/en/pricing) | [$29, $49 or $149](https://storyproof.io/pricing) |
| First value | [Review a ranked Reddit discussion](https://www.bazzly.ai/help/finding-and-acting-on-opportunities) | [Inspect up to 100 X posts per run for relevance, sentiment and author role](https://xquik.com/en/twitter-monitoring-tool) | [Preview a wall before embedding it](https://storyproof.io/widgets/testimonial-wall) |
| Onboarding friction | [Confirm extracted product, competitors and communities](https://www.bazzly.ai/help/setting-up-your-first-project). Seven-day trial requires a payment method. Some posting features require activation. | [Choose terms, handle or hashtag](https://xquik.com/en/twitter-hashtag-tracker). A report alone does not configure an ongoing alert. The owner must choose a delivery destination and understand credit usage. | Seven-day trial without a card. The owner still needs existing reviews or customers to request them from, permission and access to the destination website. |
| Reason to return, inferred | [New opportunities, 30-day brand history, replies to previous comments](https://www.bazzly.ai/help/how-bazzly-works) | [New matches arrive in Telegram or by webhook](https://xquik.com/en/twitter-hashtag-tracker). Unused monthly credits carry forward. | [Optional daily imports](https://storyproof.io/) refresh existing widgets. Trial widgets keep serving after collection pauses. |
| Unit bound at full allowance | 170 credits → at most 17 ten-credit comments. $11.71 per comment if all spend is allocated there. No implied price per mention. | $20 / 140,000 credits → $0.143 per 1,000 single-credit reads. Other operations consume different amounts. | Starter includes 100 new reviews and five widgets → $0.29 per new review at full use, or $2.90 if only ten arrive. |

The normalized figures divide MRR by subscriptions or list price by capacity. They cannot reveal actual usage, vendor costs, gross margin, customer acquisition cost, churn or revenue from one feature. [TrustMRR](https://trustmrr.com/faq) reconstructs metrics from transactions and describes potential discrepancies of up to 30%. The earlier Xquik snapshot at 03:52 AM recorded $3,027 and 88 subscriptions. Using the later reading avoids mixing denominators. Times shown as published. Pages, screenshots and documentation were reviewed without testing paid accounts.

## Customer pushback and missing workflows

| Evidence | Limit of the evidence | Design consequence |
|---|---|---|
| [One-star Trustpilot review, 6 Nov](https://www.trustpilot.com/reviews/6aedef7862349356c528a8be), also on the [company page](https://www.trustpilot.com/review/bazzly.ai). A reviewer reports automatic removal of links to their domain. | Self-report. No proof Bazzly caused the removals. The public Trustpilot snapshot had only 13 reviews. | Keep outreach under the founder's control. Link to the thread and do not post, vote or send unsolicited messages for the user. |
| [30-day account on Reddit](https://www.reddit.com/r/GrowthHacking/comments/1y7rh00/bazzly_ai_review_pros_cons_after_30_days/) praises discovery but reports rapid credit use and account-quality concerns. | An update promotes another service, so incentives are uncertain. [Published credit rules](https://www.bazzly.ai/pricing) corroborate the spending mechanism only. | Show limits and remaining coverage before activation. Stop at the cap and expose missed coverage. |
| [Trustpilot, four stars, 6 Nov](https://www.trustpilot.com/review/bazzly.ai) describes slow, complicated activation for a Reddit integration. | One friction report. No measured onboarding time. | Show one useful thread and the reason for selection before asking for integrations. |
| [G2 review of EmbedSocial](https://www.g2.com/products/embedsocial/pricing) describes a team returning to manual uploads because review volume was too low. | Direct evidence of a substitute in a different product. No estimate of its prevalence. | Keep manual curation viable. Test recurring activity before recommending a subscription. |

These are illustrative observations for Track A. They do not satisfy the separate 100-complaint experiment or customer interview requirement. Comparable independent complaints about Xquik and StoryProof were not established in this review.

### Where a competitor can still win

- **Bazzly** already explains matches, surfaces stale discussions and distinguishes its own comments. Its [documented skip flow](https://www.bazzly.ai/help/finding-and-acting-on-opportunities) removes a single opportunity without undo. Test whether a reversible “waiting for fix” state and a link back after a release matter more to founders than another relevance score. Public materials reviewed did not establish that full workflow.
- **Xquik** already delivers Telegram alerts. If users can act from a keyword notification, adding a dashboard creates friction. The proposed extra step must screen out answered requests and collapse repeated reports.
- **StoryProof** already imports from 24 platforms and offers [19 layouts](https://storyproof.io/widgets). Defer a widget library. A single consented card after a resolved issue is enough to test reuse.
- **[EmbedSocial](https://embedsocial.com/social-listening/lead-generation/)** is the closest direct suite. [Premium](https://embedsocial.com/pricing/) advertises X keyword monitoring, rights management, 15 sources and 100,000 monthly views for $80/month billed annually. Its overlap undermines a claim that bundling three modules is unique. No qualifying TrustMRR profile was verified for it.
- [SnitchFeed](https://snitchfeed.com/use-cases/launch-monitoring) already advertises launch alerts across networks. [F5Bot](https://f5bot.com/) and a manual list are low-cost substitutes. The next interview should reconstruct the last missed follow-up, its consequence and the workaround actually used.

## Decision for EarsBurning

The [frequency test](hn/README.md) rejects a recurring HN-only plan. For a hypothetical $12 launch pass, $1.50 in other variable costs and 20 free checks at $0.08 leave **$8.90** before acquisition, labor, taxes and fixed costs. At 130 checks only **$0.10** remains. Even a positive contribution per purchase does not fix sparse repeat usage. No observed conversion or delivered cost is available. These estimates do not substitute for measured unit economics at scale.
