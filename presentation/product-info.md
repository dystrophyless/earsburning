# earsburning · Product

Issue [#246](https://github.com/dystrophyless/earsburning/issues/246). Snapshot of 18 December 2026. Every number links to the document or run that recorded it. Counts are small samples and self-reports. They do not establish conversion, market size or willingness to pay.

## Origin

Small software teams find buyers in public threads where someone asks "what tool should I use for X?". The founder who answers personally can win a customer, but finding those threads and checking whether the product really fits takes manual work.

earsburning V1 **Discover** is a feed of public posts where people ask for a product like yours, with an opt-in fit check per eligible request and an AI reply draft that the founder edits and posts personally. earsburning never posts. ([PRD](../docs/specs/PRD.md), [#97](https://github.com/dystrophyless/earsburning/issues/97))

## Validation path

| Step | What we did | Result | Source |
| --- | --- | --- | --- |
| Office hours and HN frequency test | Narrowed three ideas to one track | Track A selected | [office hours](../docs/product/office-hours.md), #5 |
| Customer interviews | 15 core interviews (21 total) with service operators | 12/15 recalled a tool request; 9/12 replied personally; 2/9 linked a personal reply to a sale; 15/15 spend $0 on dedicated search | [CusDev synthesis](../docs/product/cusdev-synthesis.md), #7 |
| Discover vs ordinary search | Same Ask HN threads, same products | Ordinary search 8 eligible pairs in 2 threads; Discover ranking 1 pair in 1 thread | [comparison](../docs/product/discover/README.md), #9 |
| Kill the Prompt | Can a saved ChatGPT prompt replace the product? | A supplied-facts prompt reproduces many static decisions, so V1 must verify evidence per requirement | [kill-the-prompt](../docs/product/kill-the-prompt/README.md), #11 |
| Research synthesis | Recombined 11 studies | "Narrow, then propose one test": keep only Discover with a mandatory fit check | [synthesis](../docs/product/research-synthesis.md), #27 |
| CEO review | Scope decisions D2, D5–D11 | Stage Discover first; Monitor and Showcase keep separate demand tests | [CEO review](../docs/product/ceo-review.md) |

### Top three validated pains

1. **Filtering noisy alerts still takes manual work.** Paid alerts were cancelled because irrelevant hits still needed review.
2. **A relevant topic can hide a product mismatch.** A missing integration or a paid-only feature makes a reply pointless.
3. **Teams cannot connect a reply to a paying customer.**

### Assumptions the interviews invalidated

| Assumption | Change in V1 |
| --- | --- |
| A keyword alert is enough to justify a reply | Discover separates open requests from support questions, promotions and completed choices |
| Every request in the category fits the product | The fit check compares buyer requirements with dated, sourced product facts and caps a mandatory contradiction at 49% |
| Platform traffic proves a sale | Deferred: outcomes are not claimed in V1 |

## Pricing pilot results

Experiment `suite-v2` on [earsburning.app](https://earsburning.app): Starter $19/month, Pro $39/month, X add-on $29, extra product $15, with $0 due. Snapshot from `python pilot/ops.py report`, last event 17 Dec 2026 18:41 UTC+5. Window closes 31 Dec 2026. ([pilot results](../docs/product/pilot-results.md), #36, #183)

| Step | All | Hand-distributed links (20) | Founder emails (112) |
| --- | ---: | ---: | ---: |
| Qualified visitors | 8 | 6 | 2 |
| Saw pricing | 8 | 6 | 2 |
| Clicked a plan | 6 | 6 | 0 |
| Confirmed a displayed monthly total | 6 | 6 | 0 |

First confirmations: Starter 3, Pro 3; two with X, one with two extra products; prices $19 to $69 per month.

**Reading.** No verdict: the landing rules need at least 20 qualified visitors. All six confirmations came from hand-distributed links whose recipients are not yet in a cohort register, so they may include classmates or friends. The 112 cold emails gave 2 visits (1.8%) and no plan click in the first 0.5–2.8 hours. A confirmation is priced intent, not revenue.

## Product state on 18 December 2026

| Capability | State | Source |
| --- | --- | --- |
| Sign-up with email code, one product, search phrases, dated facts | Merged | #121, #128, #98 |
| URL-first onboarding: the model drafts the product profile from the website | Merged | #143, #218 |
| One feed from Hacker News, Stack Exchange and Lemmy, plus Reddit, X, Threads, LinkedIn and G2 through Monid | Merged; Monid sources pending the AWS key and apply | #155, #187, #230, #239 |
| Fit check: verified requirements, capped "N% match" badge with one reason | Merged behind `fit_check`, off in production | #224, #226, [ADR 0003](../docs/adr/0003-openrouter-fit-check.md) |
| AI reply draft, founder copies and posts | Merged | #218, #152 |
| Pass / watch / replied decisions kept across reloads | Merged | #99, #152 |
| Billing page with Polar checkout (sandbox) | Merged | #238 |
| Production app on earsburning.app | Code merged; only the landing is live | #189 |

## What remains unproven and next steps

- Frequency of fitting requests per product, incremental sales and the cost of reliable coverage.
- Record the cohort of each hand-distributed link and restate the funnel for founders only.
- Re-run the pilot report after 31 Dec 2026 and count email replies separately.
- Compare the decision model with rules on a larger labeled set before relying on it for ranking ([#165](https://github.com/dystrophyless/earsburning/issues/165)).
