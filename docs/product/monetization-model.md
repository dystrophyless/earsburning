# earsburning · Free plan, trial or paid-only

19 December 2026 · [Issue #291](https://github.com/dystrophyless/earsburning/issues/291) · **Research recommendation, not a launched offer**

**Recommendation.** Do not offer a permanent free plan. Sell a monthly subscription. A new account gets one bounded free check of the last 30 days first. If that check finds requests, the account can then start a short trial with a payment method on file. If the check finds little, say so before asking for payment.

This builds on the [pricing strategy](pricing-strategy.md), the [pricing review](discovery-pricing-review.md) and [unit economics](unit-economics.md). It does not change prices, the pilot or the app.

## Current state in code

- Polar checkout exists in sandbox (`discover/billing.py`, [#238](https://github.com/dystrophyless/earsburning/issues/238)).
- `/api/billing` reports the newest paid plan. Nothing else reads it.
- Every signed-in account can use the feed, fit check, decisions and reply drafts without a plan. In practice the app is a free beta with an optional purchase that unlocks nothing.

## Why a permanent free plan does not fit

Each active product costs about **$5.77 a month** at 1K users, mostly Monid polling for Reddit, Threads and LinkedIn ([unit economics §3.1](unit-economics.md)). Freemium medians are 3–5% signup-to-paid ([Lenny/OpenView 2023](https://www.lennysnewsletter.com/p/what-is-a-good-free-to-paid-conversion), [ChartMogul 2026](https://chartmogul.com/reports/saas-conversion-report/)). At 3–5%, each $19 payer carries 20–30 free accounts, about $115–175 a month in data costs.

Freemium usually needs low marginal cost or a network effect. One model finds it is never optimal without network effects ([HKUST, 2021](https://bm.hkust.edu.hk/bizinsight/2021/12/when-and-how-offer-free-products)). Solo founders monitoring their own product create neither. ChartMogul 2026 and a [May 2026 Lenny's Newsletter guest post](https://www.lennysnewsletter.com/p/why-saas-freemium-playbooks-dont) warn that AI inference makes free users more expensive.

## Benchmarks

The numbers below come from self-selected surveys. Most respondents charge more than $50 a month, so read them as directional.

| Model | Visitor → signup | Signup → paid | Paying per 1,000 visitors | Source |
| --- | ---: | ---: | ---: | --- |
| Permanent free plan | 9% | 3–5% median | ≈5 | ChartMogul 2026, Lenny 2023 |
| Trial without a card | 4.5% | 4–6% median | ≈3.6 | ChartMogul 2026 |
| Trial with a card | 3.5% | 25–35% median | ≈10.5 | ChartMogul 2026 |
| Reverse trial | n/a | 4–6% (small sample) | n/a | ChartMogul 2026 |

- A field experiment found a 7-day trial beat 14- and 30-day trials on acquisition, retention and profit ([Yoganarasimhan et al., *Management Science* 2023](https://pubsonline.informs.org/doi/10.1287/mnsc.2022.4507)).
- Card-required conversion counts a single paid month as a conversion. Early churn and refunds must be measured separately.
- [First Page Sage 2025](https://firstpagesage.com/seo-blog/saas-free-trial-conversion-rate-benchmarks/) reports its own agency clients and shows higher trial figures. It is excluded from the calculation.

The table below is illustrative only. It applies the ChartMogul funnel and the $5.77 cost per active product to 1,000 visitors at $19.

| Model | Free accounts | Cost of free usage | Revenue per month |
| --- | ---: | --- | ---: |
| Permanent free plan | ≈85 | ≈$490 **every month** while they stay active | ≈$95 |
| 14-day trial without a card | ≈45 | ≈$120 once | ≈$68 |
| 7-day trial with a card | ≈35 | ≈$47 once | ≈$200 |
| One free 30-day check | ≈90 | ≈$9 once, at the $0.10 per check assumed in [unit economics §4](unit-economics.md) | depends on the next step |

## What competitors do

Pricing pages were checked on 19 December 2026.

| Product | Free access | Card | From per month |
| --- | --- | --- | ---: |
| [Bazzly](https://www.bazzly.ai/pricing) | 7-day trial | required | $199 |
| [Subreddit Signals](https://subredditsignals.com/pricing) | 14-day trial and a free analyzer | required for the trial | $79 |
| [Syften](https://syften.com/pricing/) | 14-day trial that shows the last 60 days at once | not required | $29.95 |
| [Octolens](https://octolens.com/pricing) | 7-day trial, 5,000 mentions | not required | $199 |
| [Brand24](https://brand24.com/prices/) | 14-day trial | not required | $249 |
| [Leadverse](https://leadverse.ai/pricing) | 7-day trial | unclear | $49 |
| [ReplyGuy](https://replyguy.com/pricing) | one free brand audit | not required for the audit | $49 |
| [Redreach](https://redreach.ai/#pricing) | $12 three-day pass, 48-hour refund | paid pass | $19 |
| [RedShip](https://redship.io/pricing) | $19 fifteen-day pass | paid pass | $29 |
| [F5Bot](https://f5bot.com/tiers) | permanent free alerts | none | $12.99 personal |
| [KWatch.io](https://kwatch.io/pricing) | permanent free plan, 2 Reddit and 2 HN keywords | none | $19 |
| [Leado](https://leado.co/pricing) | permanent free plan, 10 leads a month | none | $29.99 |

- Tools that find leads and draft replies are almost all paid-only. Permanent free plans belong to keyword alerts and to the cheapest offers.
- Several tools show value on past data right away: Syften's 60-day history, ReplyGuy's audit and the Subreddit Signals analyzer.
- GummySearch closed its Reddit product on 30 November 2025. Mention stopped standalone sales on 1 July 2026. Neither is a current benchmark.
- **Unverified:** ReplyGuy trial terms, the Leadverse card requirement, Awario trial length, Redreach prices (read from the site's script config, not the rendered page), Octolens' monthly price (read from page metadata) and the F5Bot free keyword cap.

## The risk specific to earsburning

A niche product can go a week without one eligible request. The [HN recurrence check](hn/README.md) failed for 30 of 30 products. A time-based trial would then show an empty feed and read as a broken product. No public benchmark measures this, and neither does the pilot. A free check on past posts answers the question before the trial starts: either "12 people asked for something like this in 30 days" or "this category is quiet".

## Recommended first run

1. Sign up and confirm the email code.
2. Run one free check without a payment method. It covers the last 30 days for one product, shows up to 20 cards with match percentages and allows three AI drafts. It does not start ongoing polling.
3. If the check finds eligible requests, offer Starter at $19 with a 7-day trial and a payment method on file. Send a reminder two days before the charge.
4. If the check finds few or none, say the category is quiet, show what was searched and do not push a trial.
5. Offer a first-month refund when no eligible request is found during that month. A refund costs less than repeated free months, which keep data costs running and can reward poor matches ([pricing review](discovery-pricing-review.md)).
6. Without a plan, freeze the feed. Keep saved decisions and stop polling for that account.

**Inference, not evidence:** a payment method at $19 may deter solo founders more than the benchmarks suggest. If many accounts leave between the check and the trial, test a 7-day trial without a card and with a hard usage cap.

## Measures

- Share of free checks with zero eligible requests.
- Time from signup to the first eligible request.
- Check → trial, trial → first payment and first-month refund rates, reported separately.
- Monid and OpenRouter cost per free check and per trial, from invoices rather than list prices.
- Renewal by day 35, as in the [pricing strategy](pricing-strategy.md).

## Owner decisions, 19 December 2026

- The trial requires a payment method.
- A first-month refund applies when no eligible request was found that month. It is given on the customer's request. The Product & Growth Lead checks the account's feed and issues the refund in Polar. No automatic refunds.
- The free check shows up to 20 posts from the last 30 days and allows three AI drafts. It does not start ongoing polling.
- Accounts created before payment is switched on follow the same path as new accounts. Their feed freezes until they start a trial or pay.

Implementation needs its own specification and Issue.
