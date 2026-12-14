# EarsBurning · Product research synthesis

15 December 2026 · [Issue #27](https://github.com/dystrophyless/earsburning/issues/27) · Pre-product · Desk synthesis of existing studies

**Narrow, then propose one test. Stop the $19 bundle of Discover, Monitor and Showcase.** Eleven studies found real and recurring friction in how small teams find buyers. Paid monitoring exists at small scale. RedShip showed $675 MRR and Mention Drop $121 MRR with four subscriptions on TrustMRR. Among interviewees, all 15 core participants reported zero current dedicated search spend, and the one past subscription was cancelled. Both self-reported sales came from requests the founders found by hand. On Ask HN, ordinary search found 8 eligible pairs in 2 threads and the Discover ranking found 1 pair in 1 thread. The four-platform feed gave 0 and 1. An exposed walkthrough suggests a prompt with supplied facts can make most static fit decisions. Bazzly, the product with the strongest revenue here, sells discovery together with delegated posting. Its revenue by feature is unknown.

One hypothesis survives. Founders who already answer tool requests by hand may value a queue that checks mandatory product fit and notices when a thread changes. The proposed five-founder concierge pilot could test it. If it fails the proposed stopping rule, stop EarsBurning as a paid discovery product.

This document adds no new data. It recombines published counts and keeps their units and overlaps visible. No study, outreach, sale or application work took place for this synthesis.

## Sources

Studies on `main` use relative links. Studies still on their issue branches are pinned to full commit IDs, so their text can change before merge.

| Study | Issue | Where to read it |
|---|---|---|
| Office hours, Track A selection and HN frequency test | #5 | [Office hours](office-hours.md) · [Competitive analysis](competitive-analysis.md) · [HN report](hn/README.md) · [Pricing brief](pricing-strategy.md) · [Decision memo](../memos/earsburning.md) |
| Customer interviews | #7 | [Synthesis](cusdev-synthesis.md) · [Log](cusdev-log.md) · [Guide](cusdev-script.md) |
| Discover against ordinary search, pricing review | #9 | [Search comparison](discover/README.md) · [Pricing review](discovery-pricing-review.md) · [Decision memo](../memos/discover-search.md) |
| Problem searches on Reddit | #12 | [Report](problem-search/README.md) · [Requests](problem-search/requests.csv) |
| Publishing request screen | #14 | [Report](publishing-alerts/README.md) · [Decisions](publishing-alerts/screen.csv) |
| Kill the Prompt | #11 | [README](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/README.md) · [Part 1.4 register](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/part-1-4.md) · [ChatGPT runs](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/chatgpt.md) · [Repeat searches](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/repeat.md) · [Queue and drafts](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/queue.md) · [Replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md) |
| Hootsuite complaints | #17 | [README](https://github.com/dystrophyless/earsburning/blob/700e00e920ca0c76406a5ccfc3f8cb733cbc01a7/docs/product/market-pain/README.md) |
| Bazzly complaints | #19 | [README](https://github.com/dystrophyless/earsburning/blob/ec0317b87789af4de096a344db418c4ca2498fbd/docs/product/bazzly/README.md) · [Comment audit](https://github.com/dystrophyless/earsburning/blob/ec0317b87789af4de096a344db418c4ca2498fbd/docs/product/bazzly/comments.md) |
| Cross-vendor and Sprout Social complaints | #21 | [README](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/README.md) · [Sprout Social](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/sprout.md) · [Direct competitors](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/direct.md) · [Combined screen](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/synthesis.md) · [Thirteen alternatives](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/expanded.md) · [Follow-up coverage](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/coverage.md) · [Product list](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/competitors.md) · [Access check](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/access.md) |
| Source access and cost | #23 | [README](https://github.com/dystrophyless/earsburning/blob/faece25407b3aecc440b855019244875862674f1/docs/product/source-access/README.md) |
| Bazzly workflow and revenue | #25 | [README](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/README.md) · [Workflow](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/workflow.md) |

## Recurring pains

A pain counts as recurring here when at least two independent source types report it. Counts keep their original units. The [overlap section](#overlapping-denominators) lists which counts share records.

| Pain | Where it recurs | What limits it |
|---|---|---|
| **Noise that still needs manual review** | 3/15 core interviewees describe it (S5J cancelled paid alerts, V6C disabled free alerts, G9U saw mostly promotion) in the [interviews](cusdev-synthesis.md#top-three-validated-pains). Of 309 HN screen IDs, 285 showed no apparent need in the [frequency test](hn/README.md). All 63 newly displayed discussions failed in the [four-platform comparison](discover/README.md). Four vendors drew noise complaints in the [cross-vendor sample](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/README.md), only one dated 2026. Two Bazzly users reported irrelevant matches in the [experience ledger](https://github.com/dystrophyless/earsburning/blob/ec0317b87789af4de096a344db418c4ca2498fbd/docs/product/bazzly/README.md#counting-complaints-by-experience). An Octolens buyer found complaints from people with no purchase interest in the [direct screen](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/direct.md). | This is the strongest cross-source pain. Active founders already handle it with free alerts and their own judgment. No source attaches a price to fixing it. |
| **A relevant topic hides a product mismatch** | 5/15 core interviewees (C7V, M5F, D7G, D7M, J3N) skipped or lost a buyer over a missing capability or wrong buyer role. A VPS request filled every hosting product's top five in the [Ask HN comparison](discover/README.md#why-the-filter-lost). The native upload request split Post Bridge and Repurpose.io in the [publishing screen](publishing-alerts/README.md). Two Octolens buyers reported regional mismatch. | An exposed walkthrough using the same product facts agreed with the reference on 19/22 and 21/22 requests in the [Kill the Prompt walkthrough](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/README.md). The assessor had seen the reference. This suggests the fit check is feasible without EarsBurning. It does not measure independent model performance. |
| **Threads change after the first look** | C7V notices requests late. D7M found the buyer had already chosen. In 48 Show HN launches, 9 of 16 possible obstacles appeared after hour 24 and only 1/6 launches with a first-day candidate had a later one in the [launch recheck](hn/README.md#fallback-check--seven-days-after-a-launch). An Octolens buyer lost about eight bookmarked conversations after changing a keyword in the [follow-up](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/coverage.md). | The synthetic [six-branch replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md) is a specification check. A single day-one answer cannot cover both later branches. In the same specification, a sheet or scheduled assistant given the full history reaches the same actions. No live parity, delivery or timeliness was tested. |
| **Cost, credits and contract terms** | 66/100 Hootsuite complaints concern billing or cancellation (49/100 under regrouping) in the [Hootsuite study](https://github.com/dystrophyless/earsburning/blob/700e00e920ca0c76406a5ccfc3f8cb733cbc01a7/docs/product/market-pain/README.md). 51/102 cross-vendor complaints concern terms (27) or billing (24). Two Bazzly users and two prospects on X objected to price. One Octolens buyer reported using 70% of credits in four days and another found the allowance too small after reworking keywords. | These describe how a subscription should behave. They give no reason to buy one. |
| **Replies cannot be tied to payment** | 3/15 core interviewees (F7X, N7G, P3N) could not link a reply to a payment. Bazzly's dashboard reach is an estimate of search traffic in the [workflow study](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/workflow.md). | A discovery tool cannot see the founder's payments. Treat it as a measurement limit for any test. |
| **Coverage gaps and lost access** | Four vendors drew missed-coverage complaints. SubSignal shut down after losing Reddit API access, per its own notice in the [access check](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/access.md). Reddit commercial terms, Threads app review and Bluesky access remain unresolved in the [source review](https://github.com/dystrophyless/earsburning/blob/faece25407b3aecc440b855019244875862674f1/docs/product/source-access/README.md). | This is a supply risk for EarsBurning itself as much as a customer pain. |
| **Testimonial consent and display** | 3/15 core interviewees (B4X, S5J, J3N) hold destination-specific permission. Three Testimonial.to reviewers wanted more display control, all G2 invitations. Two five-star EmbedSocial reviews mention removal after deletion. | Only 4/15 core interviewees described a quote on their own site. Demand for a paid widget is unsupported. |

## Evidence against the product

1. **No current spend among interviewees.** 15/15 core and 19/21 total interviewees reported zero dedicated search spend. S5J had paid for a monitoring tool and cancelled it, citing noise and posting restrictions. This describes the interview sample only.
2. **Manual discovery already works for the founders it suits.** Both self-reported reply-linked sales (S5J, J3N) came from manual search. H4P (adjacent) runs a custom bot that is sufficient. M7S and V6C get enough customers from referrals and directories.
3. **Low recurrence on tested public sources.** HN passed 0/30 products. The paid week after a launch had support from 1/6 launches.
4. **The ranking lost on Ask HN.** Per 100 cards, ordinary search found 8 eligible pairs in 2 threads and Discover found 1 pair in 1 thread. This is a separate result from the four-platform feed.
5. **Extra platforms added nothing.** In the fixed-budget four-platform feed, Discover found 1 eligible pair and ordinary search found 0. That pair is the Cursor request both methods had found on Ask HN. GitHub Discussions, Stack Exchange and DEV contributed no eligible thread.
6. **A prompt can plausibly do the static work.** A signed-out ChatGPT session found real requests from a product URL alone in 21–38 seconds of displayed processing in the [ChatGPT runs](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/chatgpt.md). The two runs that captured links resurfaced none of the three reference reviews from the overlapping dates. Taking the reference screen as the service, Post Bridge has 6 immediate reviews against 8 in the exposed walkthrough, and 12 cards against 13 once checks are added. Repurpose.io has 3 immediate reviews against 2, and 15 cards against 15 with checks. The 30-day replay is a simulation with fixed decisions. Under it, a sheet, a scheduled assistant and the proposed service would each suppress the same 106 repeats among 128 appearances.
7. **Competitor complaints do not point at these jobs.** Hootsuite showed Discover 0/100, Monitor 0/100 and Showcase 0/100. The cross-vendor sample had no report of a missed buyer request or of failing to publish approved praise.
8. **The largest revenue comes bundled with execution.** Bazzly customers can skip discovery with a pasted URL. Of its 7,521 live comments, 61.8% went through provider accounts in the [workflow study](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/README.md). These are shares of comments. Plan mix and revenue by feature are unknown. A YouTube viewer reported rebuilding the Bazzly search with Claude in about 20 minutes after rejecting its price, recorded in the [Bazzly study](https://github.com/dystrophyless/earsburning/blob/ec0317b87789af4de096a344db418c4ca2498fbd/docs/product/bazzly/README.md). The viewer's claim is unverified.
9. **The interviewees' channels are often out of reach.** Interviewees mostly found requests in groups and messaging channels. B4X received a request from a group they did not belong to. H6A's lead came from a closed community. X8B saw a forwarded screenshot. The guide and quotes are in Russian. Every public-source study used English queries on open forums.
10. **Source economics are fragile.** At $19 on X, renewal contribution turns negative at about 2,568 billed reads per month. Reddit commercial access has no agreement or price.

Counterexamples exist. A Syften user found its alerts useful without noise. An Octolens buyer reported a lead and another valued relevance explanations. A Reddit commenter said Bazzly saved manual search time. None of them states a price for search alone.

## Commercial signals and what people actually paid for

| Signal | Payment or offer | What it shows | What it cannot show |
|---|---|---|---|
| Bazzly customers | Published price $199 per project per month with 170 monthly credits. [TrustMRR](https://trustmrr.com/startup/bazzly) showed $49,537 MRR and 247 active subscriptions on 14 December, or $200.55 MRR per subscription. | Buyers pay for a Reddit acquisition bundle that includes execution. The founder reports reaching $3,000 MRR within two months after adding delegated posting. | Plan mix, revenue by feature, margin, cohort retention and whether subscriptions map to distinct companies. |
| Octolens buyers | A 2024 AppSumo deal. All 20 recovered cards carried verified purchaser labels. | One buyer stated willingness to pay monthly for more keywords. | A current subscription price or any purchase of that add-on. |
| Testimonial and widget buyers | StoryProof $5,080 MRR and 43 subscriptions on 12 December. A paying Senja customer cancelled after unanswered support. A Testimonial.to buyer sought an $80 refund. | Publishing proof is a paid category. | Demand among founders who rarely publish quotes. |
| Suite buyers | Hootsuite and Sprout Social contracts. Sprout lists listening as an add-on to $199 per seat. | Large budgets exist for scheduling suites with listening attached. | Anything about solo founders. Complaints there are mostly about contracts, billing and publishing. |
| Small monitoring and prospecting tools | Xquik $3,007 MRR and 87 subscriptions, list price from $20. RedShip $675 MRR, entry price $29. Mention Drop $121 MRR and 4 subscriptions, entry price $29. ReddLeads $42 lifetime with an expired feed. SubSignal closed. | Some buyers pay recurring fees for monitoring or prospecting at $20–$29 entry prices. | Who the buyers are, which plans they hold and whether they resemble the interview segment. |
| Interviewees | No current dedicated spend reported by 15/15 core. S5J paid for a monitoring tool and cancelled it. | This sample does not pay for discovery tools today. | Whether a better result would change that, or how other founders behave. |
| Reddit requesters | 15/136 requests showed openness to paying, 5 of them in the 22 Post Bridge requests, per the [problem search](problem-search/README.md). | Some end buyers of the founders' products have budgets. | Any demand for EarsBurning. |

Paid monitoring and prospecting exist, mostly at small scale outside Bazzly and the suites. Their buyers and plan mix are unknown. Within the interviews, the only past payment for alerts was cancelled. No study found a commitment to pay EarsBurning.

## Free substitutes

| Substitute | What it already does | Evidence status |
|---|---|---|
| Manual search and a reply log | Finds requests by task, screens buyer role, tracks links on request. Both reported sales came from it. | Observed in S5J and J3N accounts |
| One-off ChatGPT from a URL | Returns real discussions with fit notes and exclusions | 5 signed-out runs. 14 of 15 captured links readable. Recall unknown. |
| Supplied-facts prompt | Classifies requests against product evidence | 19/22 and 21/22 agreement with one reference assessor in an exposed walkthrough. Feasibility only. |
| Scheduled assistant with a ledger | Re-runs the search, suppresses repeats and reopens on change | Documented by [OpenAI Tasks](https://help.openai.com/en/articles/10291617-tasks-in-chatgpt). Free-tier availability conflicts between OpenAI pages. Untested. |
| F5Bot free tier plus a sheet | Keyword alerts for Reddit and HN | 5 keywords, 10 daily hits per keyword, up to two hours of delay. Untested. |
| F5Bot filtered by n8n into Telegram | Reported AI shortlist pipeline | One self-report. Setup time and accuracy unknown. |
| Cursor or Codex skill scanning subreddits | Reported classification and drafting | One self-report each. Cost and recall unknown. |
| Bazzly free research connection | Read-only Reddit research in ChatGPT or Claude, 30 calls per day | Documented. Not connected. |
| Google Alerts | Web mentions at a chosen frequency | Documented. One user found two critical threads through a misspelling. |
| Senja free tier, a static quote or manual upload | Collects and places approved testimonials | An EmbedSocial reviewer switched to manual uploads because volume was low. |

The exposed walkthrough suggests a prompt can make most static fit decisions. The synthetic replay shows that a scheduled assistant with a ledger could follow the same reopening rules, given the same source access. Neither was tested live. EarsBurning would need measured gains, meaning more answerable threads or less review time at equal attention. No study has measured either against these substitutes.

## Who has the problem

Segments A–D use the 21 accounts in the [log](cusdev-log.md). They overlap. G9U sits in B and C. Segments E–G come from outside the interviews. Recall counts are self-reported estimates for the previous 30 days (guide Q8).

| Segment | Members and evidence | Fit for a test |
|---|---|---|
| **A. Active manual responders** | 9/15 core answered a request personally (C7V, D7G, F7X, J3N, M5F, N7G, P3N, S5J, X4F). Five recalled five or more discussions (S5J about 15, N7G 7–8, X4F 6–7, F7X about 6, J3N 5). Both self-reported sales sit here. All report zero dedicated spend. | **Primary.** They have the volume and the noise and mismatch pains. They also have a working free method. |
| B. Channel abandoned or declined | V6C stopped alerts for directories. D7M passed on a request. G9U found mostly promotion (also in C). | Counterevidence. Exclude. |
| C. Referral and direct outreach | B4X, G9U (also in B), H6A and M7S get customers without public threads. M7S is at capacity. | Exclude. |
| D. Adjacent and unclear products | H4P, J9G and M2U (mobile and extension) plus E8H, U8T and X8B. H4P's custom bot already suffices. | Exclude. |
| E. Teams buying delegated distribution, outside interviews | Bazzly customers paying about $200 per project | They pay for execution that EarsBurning excludes. Out of scope. |
| F. Suite buyers, outside interviews | Hootsuite and Sprout reviewers | Different jobs and budgets. Exclude. |
| G. Publishers with their own evidence, outside interviews | Agencies or marketers maintaining testimonial placements, as proposed in the [pricing brief](pricing-strategy.md#a-separate-buyer-for-social-proof) | Untested separate market. Defer. |

Category also matters. Of 22 scheduling and cross-posting requests on Reddit, 21 asked for a tool. Of 36 client-finding requests, 26 asked for advice. Pick pilot products whose buyers ask for tools.

## Competition

| Job | Closest products | Public price | What the evidence says |
|---|---|---|---|
| Find buyers on Reddit and act | Bazzly | $199 per project | Strong revenue, 1 low-star review among 13 on Trustpilot, 8 experience reports. Its ranked queue, stale-post warnings and per-author lead history already cover much of the proposed Discover. |
| Intent-scored leads | ReddLeads, Redreach, RedShip, Reppit AI | About $19–$29 | ReddLeads returned no result list in four attempts. RedShip shows $675 MRR. ReddLeads revenue evidence has expired. |
| Keyword alerts | F5Bot, Syften, Google Alerts | Free to $49.99 | Free tiers and AI filtering on F5Bot set the floor for Monitor. |
| Monitoring with relevance filtering | Octolens, Awario, Mention, Brand24 | $29 to $599 | Complaints concern credits, coverage, geography and missing purchase intent. |
| Listening inside suites | Hootsuite, Sprout Social, Agorapulse | $79 to $199 per seat and up | Complaints concern contracts, billing and publishing. Listening appears in 7 of 121 Sprout records. |
| Monitoring plus testimonials | EmbedSocial, Testimonial.to | $80 per month annual, $600 per year | They already bundle the three jobs. EmbedSocial drew 40 broad use reports with 2 rated 1–3. |
| Testimonials | Senja, StoryProof | Free tier, $29 and up | Free allowances cover occasional quotes. |

Bazzly remains the strongest direct competitor. Any EarsBurning claim has to rest on what it refuses to do (posting, voting, direct messages) and on stateful fit for founders who reply in their own name. No evidence yet shows founders will pay for that distinction.

## Priorities for Discover, Monitor and Showcase

| Job | Priority | Keep | Drop or defer | Basis |
|---|---|---|---|---|
| **Discover** | 1 | An owner-reviewed queue per product and canonical thread. Each card shows the open choice, mandatory-capability fit, missing information, one clarifying question and change since the last decision. | Generic relevance scores, mixed-source feeds, a paid static list, automatic drafts, posting and messaging | Mismatch and noise recur. Ordinary search beat the ranking on Ask HN. In the draft comparison, nine owner cues totalling 64 words carried the key fact and question. The nine full drafts used 226 words. |
| **Monitor** | 2 | A label on the same record when a thread names the brand, plus a visible last successful check and coverage gap | A standalone mention feed, sentiment scoring, cross-platform promises | 5/15 core interviewees described an online mention. Hootsuite complaints showed 0/100 Monitor problems. Free alerts already cover mentions. |
| **Showcase** | 3 | A consent record per quote, byline and destination with withdrawal, used only if a quote enters a reply | Widgets, walls and a standalone $12 offer | 13/15 core interviewees handled testimonials and 4/15 published on their own site. Senja is free at low volume. |

## Decision and minimum scope

| Option | Verdict | Reason |
|---|---|---|
| Keep the $19 three-module subscription | **Stop** | No interviewee spend, no commitment to pay, strong free substitutes, failed recurrence and ranking tests |
| Narrow to a manual Discover pilot for segment A | **Propose, time-boxed** | The only hypothesis with unrefuted pains and an identifiable segment |
| Pivot to delegated distribution | **Reject** | The largest revenue in this market sits here. The offer relies on provider accounts and votes. [Reddit](https://support.reddithelp.com/hc/en-us/articles/360043066412-Disrupting-Communities) prohibits vote manipulation and [X](https://help.x.com/en/rules-and-policies/x-automation) restricts automated replies. It also breaks the human-control rule set in [office hours](office-hours.md). |
| Pivot to standalone Showcase | **Defer** | A separate buyer is plausible and untested. Interviews give no demand. |
| Stop EarsBurning | **If the test fails** | See the stopping rule |

**Minimum scope for the pilot.** One product per founder. Sources are those the founder can already access and whose rules permit review, plus links the founder supplies from private groups where group rules allow. Cards and the ledger live in a shared sheet. A person applies the Discover rules and records operator minutes. Excluded are application code, scrapers, paid APIs, posting, voting, direct messages, widgets, messenger delivery and billing infrastructure. A payment link is enough for an optional continuation.

## Proposed falsifiable test and stopping rule

**Status.** This is a proposal. It authorizes no invitations, outreach or payments. The owner approves recruitment, consent wording and any charge before anything starts. Every threshold below is a proposal. The 30% and 50% thresholds reuse those frozen in #9 and #11. All other numbers are new.

**Hypothesis.** For founders who already answer tool requests by hand, a stateful, fit-checked concierge queue yields more timely threads the founder would answer, or the same threads with much less review, compared with the strongest free substitute. At least three of five such founders will choose to pay $19 for a delivered further month.

**Eligibility.** A founder or cofounder of a small online software product who personally answered a public tool-choice request in the last 30 days and recalls five or more such discussions. The product's buyers ask for tools, and the relevant sources permit review. No recruitment list is named here. Earlier interview consent does not carry over to the pilot.

**Consent and data.**

- Each founder gives separate, informed opt-in to the pilot. It states what is collected, who sees it, that any payment is optional, and how to withdraw.
- Collect only thread links, dates, labels, review timings and the product facts the founder approves. Store no private messages, group member identities or customer data. Take private group content only as links the founder supplies where group rules allow.
- Report founders by pseudonymous code. A founder can withdraw at any time. Their pilot data are then deleted within seven days, except an anonymous count of withdrawals.

**Arms.** Each founder runs for 14 days on the same sources.

1. **Founder log, descriptive only.** The founder notes threads found by their usual method and minutes spent. This arm stays outside the blind comparison.
2. **Strongest free substitute (S).** Prespecify an ordered list per founder before day one. The proposed order is a scheduled assistant with prompt C and a ledger from the [Kill the Prompt protocol](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/protocol.md), then F5Bot plus a sheet, then the Bazzly free research connection plus a sheet. Use the first option that passes an uncounted one-day dry run on that founder's sources. Record setup minutes. If no option passes, the founder is ineligible.
3. **Concierge queue (C).** An operator applies the Discover rules and the minimum scope above.

**Isolation.** The C operator never sees S output, the founder log or founder labels before the pilot ends. A different person or account runs S without access to C. The founder sees only pooled cards with the arm hidden.

**Cap and time.** The proposed cap is five cards per arm per day. Record founder seconds per card, C operator minutes per day and S setup and maintenance minutes. Report cost per would-answer thread including operator time.

**Deduplication and attribution.** One record per product and canonical thread. Merge cross-posts with the same author and request. The founder labels each card would answer, already known, irrelevant or too late. A thread counts for the arm that first delivered it during the open choice. Both arms get credit when they deliver it on the same UTC day. A later delivery of the same thread earns nothing.

**Value pass, per founder.** C must meet one of these.

- At least 30% more timely would-answer threads than S at the same cap.
- At least 50% fewer founder review minutes per would-answer thread, with no would-answer thread credited only to S.

If S has zero would-answer threads, C passes only with at least two, reported as a zero-baseline result. If both have zero, the founder fails. Ties fail. A single unsupported product claim on any C card fails that founder.

**Optional payment.** After day 14, a founder who passed value may be offered a further month of real concierge delivery at $19. Charge only for a month that is actually delivered, and refund any undelivered part. Nothing is charged for the pilot itself. Record deposits and letters of intent separately. Neither counts as payment in this rule.

**Stopping rule.** Fix all branches before day one.

| Outcome | Decision |
|---|---|
| The same three or more of five founders pass value **and** pay, and economics pass | Build the minimum scope |
| The same founders pass and pay, and operator cost per paying founder-month exceeds the $10.35 base renewal contribution at $19 from the [pricing review](discovery-pricing-review.md#price-sensitivity), at an hourly rate fixed before day one | Hold the build and estimate automation first |
| Three or more pass value, fewer than three of them pay | Stop the subscription. Publish the queue rules as a free template. |
| Two or fewer pass value | Stop paid Discover. Monitor and Showcase are already deferred, so this ends the paid direction. |
| Day 7, C has zero timely would-answer threads across all active founders | Stop early. Treat as a value failure. |
| A founder withdraws or labels fewer than 80% of delivered cards | That founder counts as a failure on value and payment. No replacement after day one. |
| Fewer than five founders opt in within seven days of the owner's start | Report the recruitment failure. Claim no pilot result and do not extend the window. Any retry needs a new frozen protocol. |
| A source becomes unavailable mid-pilot | Lost days count as zero for both arms on that source |

This test cannot fit before the 17 December deadline set in [office hours](office-hours.md#pricing-and-feasibility). Five founders can detect only a large effect.

## Part 1.4 status

The course brief requires at least three distinct methods. The [Part 1.4 register](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/part-1-4.md#course-evidence-register) lists six. This synthesis assumes no acceptance by the course assessor.

| Method | Status |
|---|---|
| Kill the Prompt | Documented for the recurring job in #11, per the register |
| Market pain mining | Conditional on which competitor counts, see below. Counts at most once. |
| Priced smoke test | Open. A two-price booking page is specified in the register. |
| Concierge pilot | Open. The proposed test could add it only if it runs with five real users and records feedback on value and failures. |
| Distribution | Open |
| Payment proof | Open. The register needs three qualifying letters of intent, deposits or active weekly design partnerships. The proposed test records these separately. They may not occur. |

**Which competitor counts is ambiguous.** Market pain mining needs 100 complaints about one chosen competitor.

| Candidate | Role in the research | Count | Reaches 100? |
|---|---|---|---|
| Bazzly | Selected Track A reference in [competitive analysis](competitive-analysis.md) | 1 low-star review, 8 experience reports | No. Short by 99, or 92 by experience. |
| EmbedSocial | Called the direct suite to beat in [office hours](office-hours.md#track-a-selection) | 40 broad use reports, 2 rated 1–3, at most 57 if every unseen G2 card qualified | No |
| Hootsuite | Separate large comparator in #17 | 100 distinct 1–3 star reports in 147 positions | Yes, if a separate comparator is accepted |
| Sprout Social | Adjacent suite with a listening add-on in #21 | 121 records across three sources, 64 after removing known invitations | Yes on 121, no on 64. Also conditional. |
| 11 vendors pooled | #21 cross-vendor sample | 102 | No. Pooling cannot satisfy a single-competitor rule. |

The register was written before the Sprout follow-up. Sprout adds a second candidate for the same method. With Hootsuite or Sprout accepted, Part 1.4 has two methods. Otherwise it has one.

If the proposed pilot runs as specified, it could add the concierge method independently of the comparator ruling. A third method then depends on either the comparator ruling or qualifying payment proof, and neither is assured. The register's priced smoke test is the remaining fallback. Whether any method counts, including one with a negative result, is for the assessor to decide.

## Overlapping denominators

| Count | Unit | Overlaps with | Rule for this document |
|---|---|---|---|
| 15 core, 21 total interviews | Participants | Core is a subset of total. Segments B and C share G9U. The 3/15 noise, 5/15 mismatch and 3/15 attribution lists share participants. | Quote core first. Never add segments or pain lists. |
| 136 Reddit requests | Unique requests in 489 in-window posts | The 22 Post Bridge requests are a subset. They are reused by #14, by #11 (walkthrough, replay, ChatGPT check) and by #23. | Treat the 22 as one sample, however many studies use it. |
| 9 review decisions in #14 | Product–request decisions | 8 distinct posts. One post is a review for both products. Checks add 6 cards for Post Bridge and 12 for Repurpose.io. | Report posts, immediate reviews and checks separately |
| HN 30-product test, 90-day screen, Ask HN comparison | Products, names, threads | Overlapping date windows from 12 November to 12 December | No pooling across HN studies |
| 8/100 and 1/100 on Ask HN, 0/100 and 1/100 across four platforms | Product–thread pairs per cards shown | 8 pairs came from 2 threads. The four-platform pair is the Ask HN Cursor thread. | Report the two comparisons and their threads separately |
| 102 cross-vendor complaints | Distinct Trustpilot reviews | 39 are Sprout Social. The Sprout study reuses its Trustpilot rows. | Never add 102 and 121 |
| 121 Sprout records | Review records | 55 Trustpilot (partly shared with the 102), 65 G2, 1 Capterra | Show 64 without invitations next to 121 |
| 84 direct-competitor observations | Product observations | EmbedSocial 40 included. 63 after flagged sources, unrelated to the 63 in the cross-vendor sensitivity check. | Keep separate from 102 |
| 100 Hootsuite and 8 Bazzly reports | Reviews and experience reports | Separate samples | Never add to other complaint totals |
| Bazzly MRR | TrustMRR snapshots | $48,940 and 245 subscriptions, $49,139 and 246, $49,537 and 247 at different times | Use one dated snapshot. Infer no growth. |
| Bazzly delivery data | Matches, comments, projects | 227,592 matches, 7,521 live comments, 1,235 projects, 247 subscriptions describe different populations | Never divide one by another across populations |
| 15 paid signals | Reddit requests | Concern the requesters' own tasks | Never read as demand for EarsBurning |

## Limitations

- Most coding came from one assessor, often an AI, with no independent second pass. Several walkthroughs saw the reference labels in advance.
- No founder has rated any EarsBurning output. The #14 reference decisions are one person's predictions.
- Interview counts are self-reports from a purposive sample recruited through founder and student networks. Recall estimates cover 30 days from memory. Time spent was never quantified.
- Public samples are English, purposive and snapshot-based. Indexes, rankings and reviews change. Invitations shape review samples.
- Commercial figures come from TrustMRR and vendor pages. They cannot separate revenue by feature and can differ by up to 30% according to TrustMRR.
- Six of the eleven studies are unmerged. Links point to pinned commits, and later revisions may change their counts.
- Test thresholds are proposals. The 30% and 50% thresholds reuse #9 and #11. The cap, the 3-of-5 rule, the 80% labeling rule, the day-7 stop and the economics branch are new. Five founders can detect a large effect only.
- Small-vendor revenue comes from TrustMRR snapshots on 12–13 December. Their customers may differ from the interview segment.

## Review notes

Revised on 15 December 2026 after an audit request from the parent thread. No new data or sources were added.

- Scoped zero spend to interviewees. Added RedShip and Mention Drop revenue as evidence that paid monitoring exists at small scale. Removed the claim about what every payment buys and any inferred plan mix.
- Split the Ask HN result (8 vs 1 pairs, 2 vs 1 threads) from the four-platform result (0 vs 1).
- Recast the exposed walkthrough as feasibility evidence and the replay as a specification check. Gave immediate reviews and checks separately.
- Corrected the Bazzly price objections to two users and two prospects, and the Octolens credit reports to what the buyers stated.
- Labeled segment overlap.
- Rewrote the test as an unauthorized proposal with separate opt-in, data minimization, withdrawal and deletion, and optional payment only for delivered continuation. The founder log is descriptive. The blind comparison covers the concierge queue and a prespecified, dry-run-verified free substitute. The section adds operator isolation, cap and time accounting, deduplication, first timely attribution, zero and tie rules, a same-founder 3-of-5 rule with deposits kept separate, and branches for attrition, early stop, recruitment failure and economics.
- Corrected Part 1.4 so no method is promised.
