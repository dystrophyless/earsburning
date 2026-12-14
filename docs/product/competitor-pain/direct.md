# Where do direct alternatives fail?

14 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [Decisions](direct.csv) · [Original study](README.md)

**A relevant mention can still be a poor lead.** An Octolens buyer reported finding complaints from people with no interest in a purchase. Another found leads outside the area they served. These are different failures from missing a post. Test the ability to reject a bad match without hiding a real request before investing in more sources.

## Scope and counts

Choose tools a founder could use to find conversations or track mentions. [ReddLeads](https://reddleads.com/) scores potential Reddit customers. [Syften](https://syften.com/) monitors communities. [F5Bot](https://f5bot.com/faq) delivers keyword alerts and offers AI filtering on some plans. [Octolens](https://octolens.com/) combines social listening and relevance filtering. These are advertised capabilities. This follow-up deliberately excludes general scheduling suites and the earlier Bazzly and Hootsuite samples.

| Product | Reports of problems | After exclusions below | Ratings of 1–3 out of 5 |
| --- | ---: | ---: | ---: |
| F5Bot | 11 | 5 | 0 |
| Octolens | 10 | 8 | 4 |
| Syften | 1 | 0 | 0 |
| ReddLeads | 0 | 0 | 0 |

The 22 product observations come from 21 distinct source entries. The [Clique builder](https://www.reddit.com/r/SaaS/comments/1t6gddc/what_are_you_using_to_monitor_reddit_mentions/okicyk7/) reported trying both F5Bot and Syften. That comment contributes once to each product and once to the source count. The 13 remaining observations exclude rival and service sellers, promotional comparisons, invitations and two search excerpts whose authors could not be checked in the thread. Unknown interests are still possible. The counts do not measure unique verified buyers, defect rates or market share.

Use one account of a concrete obstacle per product per source. Include mixed reviews and explicit missing capabilities tied to the reviewer's work. Exclude hypothetical criticism, vague dissatisfaction, secondhand reports, requests without a reported obstacle and other products' failures. Merge repeated stories and known repeat authors within a product. Do not add this sample to the earlier 102 complaints. No single product reaches 100. Even the largest broad count falls 89 short. The largest low-rated count falls 96 short. No payment for EarsBurning was tested.

## What the replies changed

Ten observations concern coverage, including missing channels and missed posts within a channel. Six concern limits. Three each concern noise, matching and workflow. Setup and geography appear twice each and sentiment once. Themes overlap. Different channels, plans and dates prevent a fair ranking of products.

| Evidence | Interpretation |
| --- | --- |
| [Octolens Tier 2](https://appsumo.com/products/octolens/reviews/it-is-essentially-unusable-due-to-these-327252/) reports 70% of credits consumed in four days. The team recommended narrower terms and exclusions. A [Tier 3 buyer](https://appsumo.com/products/octolens/reviews/good-tool-but-low-limits-327430/) had already reworked keywords with support and still found the allowance too small. | Better setup may help. It did not solve the problem for both customers. Show projected consumption and what stops at the cap. |
| [Regional mismatch](https://appsumo.com/products/octolens/reviews/i-really-love-the-potential-of-this-tool-326189/) and [location filter request](https://appsumo.com/products/octolens/reviews/its-ok-but-needs-improvements-327466/) describe a need to limit results by geography. The team acknowledged the gap at the time. [A third buyer](https://appsumo.com/products/octolens/reviews/it-is-alright-lots-of-platforms-missin-325215/) reported keyword matches without purchase interest. | Label service area and purchase intent separately. Allow unknown geography. Never infer it from language alone. |
| A [former F5Bot user](https://www.reddit.com/r/b2bmarketing/comments/1jaf7ik/what_keyword_monitoring_tool_are_you_using_for/mhphryu/) returned to Google site searches. [Another](https://www.reddit.com/r/BusinessReputation/comments/1yf78vb/the_complete_online_reputation_management/19ttfqh28ftdv/) found two critical threads using a misspelling in Google Alerts. | The latter was visible in Edge search only. We cannot tell whether the same spelling was monitored in both tools. This is a reason to test variants, not a recall measurement. |
| [A computing product name](https://news.ycombinator.com/item?id=31180162) collided with retro hardware. [A distinctive brand](https://news.ycombinator.com/item?id=42223240) reportedly had few false positives. | Common names and unique names need separate test sets. The [2017 launch discussion](https://news.ycombinator.com/item?id=13690063) documents a deliberate common-term restriction. Do not assume the same rule today. |
| An [automation seller](https://www.reddit.com/r/SmallBusinessUAE/comments/1tgs0ev/i_built_a_simple_online_lead_generation_funnel/) filtered F5Bot mail with n8n and sent the shortlist to Telegram. A [Cursor user](https://www.reddit.com/r/cursor/comments/1kkryr3/weekly_cursor_project_showcase_thread/mryt1n9/) described storing alerts, classifying relevance and drafting replies. | Credible substitutes for Discover. Neither example establishes setup time, accuracy or total cost. The [current F5Bot FAQ](https://f5bot.com/faq) already describes AI filtering and limits. |

**Counterevidence.** A [Syften user](https://www.reddit.com/r/SaaS/comments/1mn0eo9/bootstrapped_a_tiny_saas_and_finally_sold_feels/n81kqjs/) found the alerts useful without noise. An [F5Bot user](https://x.com/DanKWrites/status/2052472153392681410) attributed three testers to one Reddit comment. An [Octolens buyer](https://appsumo.com/products/octolens/reviews/awesome-tool-329780/) reported finding leads. The [ReddLeads launch question](https://www.reddit.com/r/SideProject/comments/1s40h9t/we_just_launched_on_producthunt_today_ai_that/ocktkuk/) about context is an objection before use. Sparse evidence for ReddLeads cannot establish reliability. No evidence here tests Showcase.

**Decision.** Keep Discover and Monitor separate in the next replay. For Discover, compare a complaint with no request to switch against an explicit request for an alternative. For Monitor, retain both critical mentions and requests while rejecting unrelated namesakes. Compare with F5Bot plus a manual or AI filter. Record both useful posts lost and irrelevant posts shown. These are proposed checks, not measured improvements.

## How to reproduce the screen

Public sources only. Initial web and Hacker News index searches supplied leads. The decision ledger uses pages or search excerpts displayed through Browser Use in Edge. Store source links, short paraphrases and decisions. No private messages, account creation or paid APIs. Search ordering changes. Results are bounded and some links require a signed-in browser.

- **Reddit.** Search Comments in relevance order. Quote each brand. For Syften and F5Bot also add noise, missed, expensive, stopped using and irrelevant separately. For Octolens add expensive and noise. Use the first visible cards, up to 2,500 characters each. The retained run has 92 comment hits and 83 distinct URLs. The query label records the first appearance. Initial unquoted reconnaissance is excluded. Open selected discussions to check context, competing interests and duplicate reports. The two BusinessReputation results could not be independently recovered on their detail pages. The same account that recommended Hazelbase [disclosed building it](https://www.reddit.com/r/digital_marketing/comments/1omad4f/how_do_you_monitor_what_people_are_saying_about/nmz2ls9/). The [n8n cross-post](https://www.reddit.com/r/n8n_ai_agents/comments/1tgqevd/i_built_a_simple_online_lead_generation_engine/) is excluded. Swedish uses of the word syften are unrelated.
- **X.** In Latest, append one of the first two expressions below to each brand. Then run the five extra queries in order, numbered from zero. Inspect up to nine views of text with timestamp links. Deduplicate by status ID. Only the visible excerpt is assessed. Some searches returned unrelated or truncated results. X supplied no additional qualifying report.
- **Hacker News.** Read the linked comments and launch discussions, including replies to the verification and keyword questions. The ledger records decision-bearing passages and comparison threads. It does not enumerate every reply. The 2017 observations are historical.
- **G2.** Use product, date and review source to locate rows. Read the dislike field alongside the benefits. [Octolens](https://www.g2.com/products/octolens/reviews) had eight readable five-star reviews and one four-star AI summary excluded from assessment. Four reported obstacles. A fifth described a potential constraint without a personal impact. The [Syften review](https://www.g2.com/products/syften/reviews) explicitly denied downsides while requesting Quora.
- **AppSumo.** [Octolens reviews](https://appsumo.com/products/octolens/reviews/) showed 36 ratings. The 20 distinct cards recovered include all four ratings at or below three, two fours and fourteen fives. All displayed verified purchaser labels. Read team replies on 19 cards. The second page repeated cards from the first. The remaining 16 are unassessed. These are historical deal terms, not current subscription entitlements. A VPN workaround resolved one access incident attributed to local restrictions.
- **Product Hunt.** Check founder reviews separately from empty general lists. Three F5Bot entries and one Octolens entry were visible. The [VocaScript reviewer](https://www.producthunt.com/products/f5bot/reviews) reported reliable early results but considered building a substitute because of limits. Empty pages are logged as exclusions. ReddLeads on Trustpilot returned no readable text in Edge. AppSumo pages for Syften and ReddLeads returned 404.

```text
(noisy OR noise OR irrelevant OR missed OR misses OR stopped OR delayed OR slow OR expensive OR pricey OR broken OR cancelled OR refund OR "too many")
("I tried" OR "I use" OR "I used" OR "I switched" OR "I stopped" OR "I paid")
"ReddLeads" -from:SohamXYZ -from:ReddLeads
to:ReddLeads
to:Octolens (missed OR broken OR problem OR "not working" OR expensive OR refund OR stopped OR cannot OR issue)
to:syften_com
"F5Bot" (inbox OR "too many emails" OR "switched from" OR "drowning")
```

Recount from this directory. Ratings refer to the captured G2 and AppSumo entries. A blank means no individual rating used. Team replies are coded for AppSumo only. A locator can be a search, date or review identifier.

```python
import csv
from collections import Counter

with open("direct.csv", encoding="utf8") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == 175
assert all(None not in r and r["reason"] and r["source"].startswith("https://") for r in rows)
assert len({(r["product"], r["source"], r["locator"]) for r in rows}) == len(rows)
assert {r["decision"] for r in rows} == {"report", "exclude"}
reports = [r for r in rows if r["decision"] == "report"]
assert len(reports) == 22
assert len({(r["source"], r["locator"]) for r in reports}) == 21
assert len({r["source"] for r in rows if r["platform"] == "X"}) == 42
assert sum(r["team_reply"] == "yes" for r in rows) == 19
for sample in (reports, [r for r in reports if r["context"] in {"unknown", "organic"}],
               [r for r in reports if r["stars"] in {"1", "2", "3"}]):
    print(Counter(r["product"] for r in sample))
print(Counter(t for r in reports for t in r["themes"].split("|")))
```
