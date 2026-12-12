# EarsBurning · Office Hours

12 December 2026 · [Issue #5](https://github.com/dystrophyless/earsburning/issues/5) · Track A · Discovery, pre-product

**Decision: stop testing a monthly plan based on Hacker News alone.** Zero of 30 products met the threshold of two useful questions in separate threads on different days. A paid seven-day watch also has weak evidence. The next question is whether founders lose track of promises they have already made to users.

The [approved gstack decision memo](../memos/earsburning.md) records the test agreed before data collection. Approval covers that investigation only. This report records its outcome. No product launch, pricing, customer demand or final V1 scope has been approved.

| Evidence | Where to inspect it |
|---|---|
| Original research and scores A–J | [Archived report before approval](https://github.com/dystrophyless/earsburning/blob/0bda155093b8215985d0d91e9c5877cd852c84a8/docs/product/office-hours.md) |
| Track A, revenue, customer complaints and alternatives | [Competitive analysis](competitive-analysis.md) |
| Cohort and decision rule before retrieval | [Frozen commit](https://github.com/dystrophyless/earsburning/commit/2a76a87eb7991c2660e5f3b5499b0ec1d89e8b6a) |
| Frequency test, classification decisions and launch fallback | [Experiment report](hn/README.md) · [30 rows](hn/results.csv) · [Item-level evidence](hn/screen.csv) |
| Independent follow-up review | [Variant K, scores, objections and exact brief](review-k.md) |
| Shared hypothesis for sections 1.3 and 1.4 | [Product brief, interview prompts and experiment choices](product-brief.md) |

## Original idea and initial assumptions

A global web app would monitor mentions of startups, brands and products on X, Threads, Reddit and other sources. Founders could receive Telegram and WhatsApp alerts, collect feedback and embed praise in a credited testimonial wall or logo strip. RSSHub was the initial cost-saving preference. The intended customer was a small team unable to afford a full social listening suite.

Three assumptions drove discovery. A founder whose product is already discussed has reason to pay. Timely questions and complaints create more value than an unfiltered feed. An end-to-end path from detection to human response matters more than supporting every network at launch. Actual time spent, current spend and purchasing authority are unknown.

## Track A selection

**[Bazzly](https://trustmrr.com/startup/bazzly)** is the primary commercial reference. At the research snapshot it reported $48,940 MRR across 245 subscriptions. It connects [URL-based onboarding](https://www.bazzly.ai/help/setting-up-your-first-project) to [brand monitoring and buyer discovery](https://www.bazzly.ai/help/how-bazzly-works). Its $199 plan includes promotion services. This does not establish a price for alerts alone.

[Xquik](https://trustmrr.com/startup/xquik) informs delivery and [StoryProof](https://trustmrr.com/startup/storyproof) informs consented publishing. [EmbedSocial](https://embedsocial.com/social-listening/lead-generation/) is the direct suite to beat. We could not establish its TrustMRR revenue. The proposed vertical is founder-led developer SaaS, focusing on unanswered issues and accountable follow-up rather than managed promotion.

## What we cut or changed based on pushback

| Original premise or option | Challenge and evidence | Disposition |
|---|---|---|
| Serve everyone who has a brand | A quiet brand can get an empty feed. [Review A](#independent-assessments) scored 40/34. | **Narrowed the research audience** to founders who personally answer public product questions. Their willingness to pay remains open. |
| Bundle Monitor, Discover and Showcase as equal reasons to subscribe | H scored 59/50. The three jobs occur at different rates and EmbedSocial already combines them. | **Changed the priority** to identifying one actionable conversation. Defer widget variety and automatic publishing. |
| Tie a switching alert to a matching testimonial | I scored 71/57. Both reviewers found the question useful even without evidence. In the 90-day screen only two explicit switching questions met the strict definition. | **Removed the testimonial requirement** from alert eligibility. A quote is optional and revocable. |
| Look mainly for competitor switches | [Bazzly’s study](https://www.bazzly.ai/case-studies/reddit-buying-intent-study) found 78% problem descriptions and 13.6% direct tool requests in 16,331 Reddit posts preselected by its own model. | **Tested problem phrases separately.** They added 51 HN items but no qualifying threads. The study measured a different population. |
| Default to free collection through RSSHub and launch all networks together | Platform approval, costs and coverage remain uncertain. | **Changed the sourcing assumption.** Use only permitted feeds, check access per platform and show gaps. No production provider is selected. |
| Charge monthly on the strength of a few hits | [0/30 passed](hn/README.md), even though 20 products had raw candidates across threads and dates. | **Rejected HN-only recurring coverage** under this method. Results do not cover other networks. |
| Charge $12 for seven days after the first useful result | Only 1/6 early-positive launches had a later candidate. [K scored 56/42](review-k.md). | **Withheld the paid-week recommendation.** Investigate follow-up on existing promises before committing to a build. |

These are documented research choices. There was no application code to remove. CEO, design and engineering reviews have not run.

## Evidence behind the decision

| Check | Observed result | Interpretation |
|---|---|---|
| [48 active Show HN launches](hn/launch-recheck.csv), first seven days | 941 external top-level comments → 283 with a question mark → 84 without direct replies → 16 plausible obstacles in 10 launches. Nine appeared after day one in five launches. | Late questions exist, but only one launch had candidates on both sides of the first day. Missing replies do not prove founder neglect. |
| [20 product names on HN](hn/switching-90d.csv), 90 days ending 11 Dec | 3,747 name/comment pairs → 354 distinct comparison candidates → 154 without direct replies → two clear switching constraints, [Slack](https://news.ycombinator.com/item?id=50555019) and [Vercel](https://news.ycombinator.com/item?id=50286090). | Neither repeated on a second day. Counts by name overlap, giving 364 and 161 before deduplication. The Slack question does not establish demand for Zulip. |
| [30 additional developer-tool terms](github-8weeks.csv) in GitHub Issues, four 14-day windows starting 17 Oct | Nine had at least two raw results per window. Zero retained two different repository owners per window after an English problem filter. | Title-only monitoring misses too much or yields too little to support a recurring integration alert. |
| [30-product HN experiment](hn/README.md), 12 Nov–11 Dec | 309 candidates across 199 threads. One qualifying question. Zero products passed against a minimum of ten. Including all uncertain cases yields 1/30. | Stop the HN-only subscription test. The sample uses specialist products as a proxy for small SaaS. Team size was not verified. |

Sources include [HN Search](https://hn.algolia.com/api), the [official HN API](https://github.com/HackerNews/API) and [GitHub search](https://docs.github.com/en/rest/search/search). The samples are purposive and English-heavy. The windows overlap. No paid demand or market share can be inferred. The independent reviews evaluate ideas on shared evidence. They are not independent dataset annotations.

## Independent assessments

| Variant | GPT-6.3-Astra High | Opus 5.5 High |
|---|---:|---:|
| A · Brand monitoring and a wall of testimonials | 40 | 34 |
| B · $19/month request inbox | 66 | 58 |
| C · $12 for seven days of launch monitoring | 77 | 64 |
| D · $12 for 30 days of follow-up on detected issues | 69 | 54 |
| E · $49 for three client launches | 64 | 50 |
| F · $29/month integration monitoring | 70 | 62 |
| G · $79 for 90 days of migration support | 74 | 58 |
| H · Monitor, Discover and Showcase subscription | 59 | 50 |
| I · Switching question plus relevant approved evidence | 71 | 57 |
| J · Public and inbound questions feeding maintained website answers | 66 | 57 |
| K · Seven-day launch follow-up after a free audit | 56 | 42 |

The internal threshold is 70/100 from **each** reviewer for the same concept. None passed. Each pair received the same brief without the target or the other response. Problem and differentiation each carried 20 points. First use, economics, feasibility and acquisition with repeat use each carried 15. No points were added or removed for being pre-product. Deadline feasibility was separate. Different briefs and evidence across rounds prevent interpreting score changes as measured progress.

## Current product hypothesis

A small developer SaaS founder wants to see which customer is still waiting after a launch or release. Today the likely substitutes are native notifications, saved searches and a manual list. Their actual use has yet to be observed.

1. Paste an authorized thread link or import feedback. Show coverage, timestamps and source links.
2. Identify a concrete obstacle. Recheck existing answers, group repeats and explain why a human response may help.
3. Keep the owner in control of the reply. If the owner promises a fix, preserve the original thread, owner and follow-up state.
4. When the fix ships, resurface the conversation for a human follow-up. A customer-approved quote may be reused separately and withdrawn later.

The distinction to test is whether connecting a promise to its eventual resolution saves work that keyword alerts leave behind. The workflow is proposed for interviews. A free audit, optional credited embed and templates are possible distribution paths. Global language coverage and time-zone handling have not been validated.

## Pricing and feasibility

H considered $9/$19/$39 per month. For I, $19 for one brand included a hypothetical 600 billable X reads, 30 user reads and 30 count requests. At the [X rates used in the study](https://docs.x.com/x-api/getting-started/pricing), that is $3.45. Adding $4.55 for processing, payments and delivery leaves $11 before free usage. At 20 free checks costing $0.03 each and ten free cards costing $0.05 each, $9.90 remains. At 200 checks and 100 cards the remainder is zero. K's [one-off economics](competitive-analysis.md) are also hypothetical. No plan has measured conversion or margin.

The [RSSHub X route](https://github.com/DIYgod/RSSHub/blob/master/lib/routes/twitter/keyword.ts) needs access configuration. [Reddit commercial terms](https://redditinc.com/policies/data-api-terms) and [Threads search permissions](https://developers.facebook.com/docs/threads/keyword-search/) must be verified for the application. Public availability does not establish permission to republish. Check platform terms, author consent and removal before embedding content. No production access or end-to-end delivery has been demonstrated.

By **17 December 2026, 23:59 UTC+5**, a narrow demonstration on one permitted feed may be feasible. Full international coverage, billing, two messengers, publishing and a complete seven-day observation are not established. No release commitment follows from this report.

## Validation gaps and next decision

- Start the required 15 genuine target-user interviews by asking about the last specific public promise, how it was tracked, what happened and what the team spent. Reconsider this direction if interviewees already close the loop reliably or cannot recall consequences. The team has not completed any interviews.
- Three separate demand and payment experiments remain due. The frequency study, three competitor comparisons and expert scores cannot substitute for them. The review examples do not constitute a 100-complaint dataset.
- Map any proposed V1 feature to interview evidence. Run CEO, design and engineering reviews before writing application code. Keep the original memo and review history intact even when a premise fails.
