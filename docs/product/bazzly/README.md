# What can we learn from Bazzly customers?

14 December 2026 · [Issue #19](https://github.com/dystrophyless/earsburning/issues/19) · [Track A selection](../competitive-analysis.md) · [Review ledger](trustpilot.csv)

**Five reports of problems during use, including one low-star review.** [The broader screen](#counting-complaints-by-experience) also records three prospective objections. The gaps to 100 are 95 and 99 respectively. The [TrustMRR product](https://trustmrr.com/startup/bazzly) sells Reddit acquisition services. We found problems with promotion delivery but no repeated complaint about finding relevant buyers.

## What the accounts actually say

- [Trustpilot, one star, 6 November](https://www.trustpilot.com/reviews/6aedef7862349356c528a8be). A reviewer reported that Reddit automatically removed submissions linking to their product and they could not resolve it. Count once. The report cannot establish a domain ban, who caused the removals or whether Bazzly recommended the posts.
- [Trustpilot, four stars, 6 November](https://www.trustpilot.com/reviews/6aedbcbcaa28a7454a2146ca). One reviewer found activation of the Claude connection slow and difficult. [Another reviewer](https://www.trustpilot.com/reviews/6aee38ddad4e35de56027bc1) described easy URL-based setup. These are different tasks. Neither review passes the rating cutoff.
- [Reddit, reported 30-day trial of the product](https://www.reddit.com/r/GrowthHacking/comments/1y7rh00/bazzly_ai_review_pros_cons_after_30_days/). The author liked the relevance of suggested threads but objected to cost, credit consumption and account quality. The update promotes another provider and the author repeated it in a comment. Treat as one unscored account with uncertain incentives.
- [Published credit rules](https://www.bazzly.ai/help/credits-plans-and-billing) describe 170 monthly credits and ten per comment through a supplied account. That allows 17 such comments before other spending, refunds or top-ups. It explains a possible constraint. It does not verify usage, the author's experience or the price someone would pay for search alone.

## Source coverage

This was a retrospective public-source audit. Count one distinct first-person problem per English 1–3 star review of bazzly.ai. Keep unscored experiences separate. Do not combine other vendors, translated listings or multiple issues from one account. The Hootsuite sample contributes zero rows.

| Source | Result and limit |
|---|---|
| [Trustpilot](https://www.trustpilot.com/review/bazzly.ai) | Read all 13 entries under All reviews in displayed order. Ten five-star, two four-star, one one-star. Stored the review title link targets. The individual pages were inaccessible through the reader. Use the listing to verify. |
| [G2 seller](https://www.g2.com/sellers/bazzly) | Zero reviews on the indexed seller profile. The product page was inaccessible. The seller snapshot was about four months old. |
| [Chrome Web Store](https://chromewebstore.google.com/detail/bazzly/bieangklfflppeihnbhoeclmlldnondb) and [AlternativeTo](https://alternativeto.net/software/bazzly/about/) | Extension listing showed 5.0 across four ratings. Review detail unavailable. AlternativeTo showed no user reviews. |
| [MRRLens](https://mrrlens.com/product/bazzly) | Its single complaint links to the same Trustpilot ID ending a8be. Excluded as a duplicate. |
| [Reddit](https://www.reddit.com/search/?q=bazzly) | Indexed relevance page was about two months old. A [tool list](https://www.reddit.com/r/b2bemailing/comments/1tq2jsb/46_places_to_get_leads_other_than_apollo/) is not customer testimony. One result and native comment search were inaccessible. Separate web search surfaced the account above. |
| [Hacker News](https://news.ycombinator.com/item?id=49877678) and [Telegram](https://t.me/s/it_business_idea?after=1647&q=%23SaaS) | Discussion of platform conduct and startup promotion did not establish a first-person customer complaint. No private channels searched. |
| Other indexed sources | No qualifying report surfaced from the App Store, 2GIS, Capterra, Product Hunt or AppSumo searches. Coverage is unknown. |

Repeat the following web queries and inspect the source pages above. Search indexes, rankings and reviews change. No customer identities, raw review text or private data are included.

```text
site:reddit.com "Bazzly" Reddit marketing "Bazzly" reviews credits accounts
site:reddit.com "bazzly.ai" banned OR expensive OR scam OR cancelled
"bazzly" "reddit" bad experience refund customer complaints reviews -site:bazzly.ai -site:trustpilot.com
"bazzly" site:t.me OR site:2gis.kz OR site:2gis.ru OR site:apps.apple.com
"Bazzly" reviews user complaints site:chromewebstore.google.com OR site:producthunt.com OR site:alternativeto.net OR site:trustmrr.com
"Баззли" OR "bazzly.ai" отзывы реддит проблемы блокировка
"Bazzly" "I tried" Reddit comments accounts site:x.com OR site:news.ycombinator.com OR site:indiehackers.com
"Bazzly" site:apps.apple.com OR site:2gis.kz OR site:2gis.ru
"Bazzly" reviews user complaints site:producthunt.com OR site:capterra.com OR site:getapp.com OR site:appsumo.com
"Bazzly" "my account" banned customer experience complaints posts deleted -site:bazzly.ai -site:trustpilot.com
```

Recount from this directory with Python 3. The review text was checked manually against the eligibility rule. The script verifies the saved decisions and link identities.

```python
import csv
from collections import Counter
with open("trustpilot.csv", encoding="utf8") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["url"] for r in rows}) == 13
assert Counter(r["stars"] for r in rows) == {"5":10, "4":2, "1":1}
kept = [r for r in rows if r["decision"] == "include"]
assert [r["url"].split("/")[-1] for r in kept] == ["6aedef7862349356c528a8be"]
assert all((int(r["stars"]) <= 3) == (r["decision"] == "include") for r in rows)
print(len(kept), 100 - len(kept))
```

## Additional public feedback checked on 14 December

The follow-up looked for reports missing from indexed review sites. The counts above still refer to Trustpilot. A new first-person account surfaced on YouTube. It has no star rating.

| Source | Finding | Treatment |
| --- | --- | --- |
| [Comment on the Starter Story interview](https://www.youtube.com/watch?v=Ce_wXQ1BJjE&lc=UgxkzwXSR-92Od5wONh4AaABAg) | A viewer reports trying Bazzly, liking it, rejecting the cost and building a substitute with Claude in about 20 minutes. | Unrated price objection. The viewer did not specify the functions reproduced, share the substitute or establish equivalent ongoing delivery. This directly challenges the value of a subscription. |
| [Comment on the founder demo](https://www.youtube.com/watch?v=yrZYlf1WX4g&lc=Ugwd5ikvY582rLzfjmJ4AaABAg) | A viewer asks about enforcement affecting related accounts. A response describes name-only recommendations. | Risk question, no demonstrated customer loss. |
| [Show HN launch discussion](https://news.ycombinator.com/item?id=44510355) | A visitor found the project allowance unclear and questioned the time advantage over daily manual search. The founder clarified that each project required a separate subscription. | The visitor explicitly had not tried Bazzly. Historical pricing feedback only. |
| [Reddit tool list](https://www.reddit.com/r/SaaS/comments/1qt9nfg/building_a_lead_gen_tool/) | Bazzly appears among bookmarks. The commenter identifies another service as their paid choice. | No claim of using Bazzly. |
| [SourceForge](https://sourceforge.net/software/product/Bazzly/) and [Slashdot](https://slashdot.org/software/p/Bazzly/) | Indexed copies invite the first review. Live readers returned access blocks. | Empty indexed listings cannot establish current totals. |

For the two YouTube videos, retrieve public comments including replies without login. The interview returned 45 entries and the product demo four. Screen wording for experience, cost, cancellation, credit use, bans and delivery problems. Inspect the linked comments in context. These are entries including replies, not 49 customers. A question, speculation, promotional reply or repetition is not another customer report. No names or comment bodies are retained.

The first-person Reddit and YouTube accounts both mention price. They may describe different feature needs. Neither establishes a price ceiling for discovery. Keep both outside the rated sample. The YouTube claim merits a direct comparison against an owner-built workflow before assuming that customers need a managed product.

## Browser follow-up · 14 December 2026

Browser Use opened the public pages in Microsoft Edge. On the [Chrome Web Store Reviews tab](https://chromewebstore.google.com/detail/bazzly/bieangklfflppeihnbhoeclmlldnondb/reviews?hl=en), select All reviews and switch Language from English to All languages. The page showed 386 users, four ratings averaging 5.0 and no written reviews. The earlier extension snapshot and this one refer to the same listing. The [G2 product page](https://www.g2.com/products/bazzly/reviews) loaded, but the captured text did not establish a current review count.

[Reddit comment search for Bazzly](https://www.reddit.com/search/?q=bazzly&type=comments) surfaced a [7 December reply](https://www.reddit.com/r/GrowthHacking/comments/1y7rh00/bazzly_ai_review_pros_cons_after_30_days/19trs24jm63wg/) in the existing 30-day review thread. The full discussion was also available in an indexed copy. This is a separate report from the original post and its repeated update.

The commenter reports paying $199 and finding nine of 17 comments still visible, with no replacements after the subscription ended. The commenter also discloses running a similar business and promotes a competing service. Neither the payment nor the placement history could be verified. Exclude the secondhand story about another customer. The [published policy](https://www.bazzly.ai/pricing) describes conditional credit returns for removals within 48 hours. The timing and community rules are unknown, so this report cannot establish a policy breach or a typical removal rate.

Another [Reddit commenter](https://www.reddit.com/r/SaaS/comments/1u5ivq4/looking_for_a_reddit_tool/orsm1mw/) described saving manual search time. That is a counterexample to assuming the search itself was the problem. Neither comment carries a star rating. The qualifying total stays at one. For a delivery comparison, record initial publication and continued visibility at a fixed follow-up separately.

## Further source checks · 14 December 2026

| Source | Observed | Eligible additions |
| --- | --- | ---: |
| [Buyersprove](https://buyersprove.com/review/bazzly.ai/) | One five-star rating in the histogram. The displayed 3.9 ProveScore is a site metric, not an individual rating. | 0 |
| [Uneed](https://www.uneed.best/tool/bazzly-ai) | One launch congratulations message. No problem described. | 0 |
| [SaaSHub](https://www.saashub.com/bazzly) | Indexed listing showed zero reviews. | 0 |

Search the public index for the exact product name and domain alongside refund, credits, cancelled, expensive, removed, tried, 1/5, 2/5 and 3/5. Repeat across X, Threads, Bluesky, LinkedIn, Telegram, Reddit and the Edge, Firefox, Google Play and Apple stores. No additional verifiable low-star experience surfaced in those searches. A [reply about possible downtime on an X mirror](https://teapawt.net/tibo_maker/status/2114707463471562763) has no rating or confirmed diagnosis. No alternate product name was verified. Reject similarly spelled products. Search indexing and sign-in requirements limit coverage.

### Native social search follow-up

Browser Use in Edge returned results on the next attempt. Run these three queries in [X Latest](https://x.com/search?q=bazzly&f=live).

```text
bazzly
bazzly (refund OR cancelled OR overpriced OR expensive OR disappointed OR waste OR scam)
bazzly (removed OR banned OR deleted OR credits OR failed OR tried) -from:bazzlyai -from:FilipPanoski -from:tibo_maker
```

Inspect up to 13 rendered views per query, stopping on no new links. Screen visible Bazzly text for price, use, failure, moderation and rating terms. Keep matching snippets and the first results for context. Normalize analytics links and repeat appearances to the same status ID. The [21 distinct surfaced posts](x-screen.csv) are a selected subset. Search order changes and collapsed posts can hide details. None of the visible excerpts documented a first-person 1–3 star complaint.

- [One prospect](https://x.com/sorower01/status/2131019574523097540) objected to the monthly cost for 17 comments. [Another](https://x.com/verbove/status/2124128894814970252) expected too little profit left over. Neither establishes purchase or willingness to pay for search alone.
- [A question about bans](https://x.com/mynameisaniket/status/2129885656755388857) does not establish a Bazzly incident. [A positive report](https://x.com/ArnaudBelingaCX/status/2089714182920774080) describes disappointment with other tools, illustrating why keyword hits need review.

[Threads](https://www.threads.com/search?q=bazzly) displayed no results with a sign-in prompt. [Bluesky](https://bsky.app/search?q=bazzly) offered sign-in with no readable match. [LinkedIn](https://www.linkedin.com/search/results/content/?keywords=bazzly) showed company and pricing snippets without extractable post links. [Reddit posts](https://www.reddit.com/search/?q=bazzly&sort=new) returned grouped results that could not reliably be attributed to individual posts. These checks neither establish absence nor add qualifying complaints. The earlier Reddit comment check is separate.

## Counting complaints by experience

A star filter misses real friction. This supplementary screen accepts an explicit adverse experience attributed to Bazzly in a public post, even within a favorable review. Preserve the platform rating when available. One account of use counts once, regardless of the number of problems mentioned. Collapse reposts, repeated updates and obvious copies. Keep prospects separate. The rows identify distinct reports, not verified identities or verified purchases.

[Evidence ledger](experience.csv) · Five experience reports, including the one-star review, the mixed four-star review and three unrated reports. Two Reddit accounts have visible competing interests. Removing both leaves three reports. There are also three prospective objections. The same X observations appear in the earlier search ledger and contribute only once here.

| Issue | Reports from use | What to take from it |
| --- | ---: | --- |
| Price | 2 | A Reddit reviewer and a YouTube viewer question the price. Two more prospects objected before purchase. A cheaper offer remains untested. |
| Delivery | 2 | Link removal and disappearing placements have different possible causes. Check survival separately from initial delivery. |
| Account quality | 2 | Both sources promote alternatives. This signal disappears if we remove those sources. |
| Setup, credit consumption, replacement | 1 each | Distinguish activation friction from operating expense and recourse after failure. |

The counts overlap. No source here demonstrates that founders would pay for a shortlist. Among the five reports the repeat objections concern the economics and delivery of promotion. The narrow course interpretation still yields one qualifying low-star report. Even the broader experience screen falls 95 short of 100.

### Follow-up X queries

Run in Latest order, inspect the visible post text and deduplicate by status ID against [the earlier screen](x-screen.csv). Collapsed text, search ranking and deleted posts limit recall. An empty result means no post was extracted in this pass.

```text
(@bazzlyai OR bazzly OR "bazzly.ai") ("I tried" OR "I paid" OR "I used" OR "I stopped" OR "I switched" OR "my subscription")
(bazzly OR @bazzlyai) (bug OR slow OR broken OR "not working" OR "doesn't work" OR "can't" OR error OR stuck OR down) -from:bazzlyai
(bazzly OR @bazzlyai) ("too much" OR "too expensive" OR costly OR pricey OR "can't afford" OR "price is" OR "not worth")
to:bazzlyai (support OR issue OR help OR account OR cancel OR problem OR "not" OR why)
```

The four queries returned 2, 5, 4 and 0 visible posts. Two price objections and one positive comparison had already been screened. A [spending breakdown](https://x.com/PeterSutarik/status/2105560695387329019) listed Bazzly as a cost. The refunds on a separate line could not be attributed to it. None added an experience report.

Recount from this directory with Python 3. The source classification remains an analyst judgment.

```python
import csv
from collections import Counter
with open("experience.csv", encoding="utf8") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["source"] for r in rows})
used = [r for r in rows if r["stage"] == "experience"]
print(Counter(r["stage"] for r in rows))
print(Counter(t for r in used for t in r["themes"].split("|")))
print("without disclosed interests", sum(r["commercial_interest"] != "yes" for r in used))
print("low-rated", sum(r["stars"] in {"1", "2", "3"} for r in used))
```

## Extended search on 14 December 2026

[Additional YouTube screen](video-screen.csv) · 16 candidate videos, 60 returned comments including replies, zero additional attributable complaints. This includes adjacent products and founder interviews. Only four entries came from videos with Bazzly in the displayed title. The earlier two videos are excluded.

Search YouTube for `Bazzly reddit`, `Bazzly review` and `Filip Panoski` with limits of 30, 20 and 15 results. Include titles mentioning the product, its founders, Reddit acquisition or related tools. Deduplicate by video ID. To repeat the comment extraction for each saved URL, run the command below and inspect the comments locally. Search rankings and comments can change.

```sh
yt-dlp --skip-download --no-playlist --write-comments --extractor-args "youtube:max_comments=200,200,100,10" -J "$url"
```

Screen comment excerpts for problems during use and check the product in context. The [refund request](https://www.youtube.com/watch?v=mRP4lzyv3Ds&lc=UgxTYuJDPltfufODg9x4AaABAg) concerned ReplyAgent. The [Tibo interview](https://www.youtube.com/watch?v=uTVyLYDOd1M) accounted for 45 entries. Discussion of churn and customer acquisition there did not identify a specific Bazzly failure. Excerpts may miss details in longer comments.

```python
import csv
with open("video-screen.csv", encoding="utf8") as f:
    videos = list(csv.DictReader(f))
ids = {v["url"].split("v=")[1] for v in videos}
assert len(ids) == len(videos) == 16
assert ids.isdisjoint({"Ce_wXQ1BJjE", "yrZYlf1WX4g"})
assert sum(int(v["entries"]) for v in videos) == 60
```

### Other leads and limits

- Indexed searches included English, Russian, French, German, Spanish, Portuguese and Chinese queries. Follow-ups paired the brand with first-person use, cancellation, credits, bans or expense on Reddit, LinkedIn, Threads and Indie Hackers. Index visibility varies. This does not establish coverage of signed-in discussions.
- [ReviewNexa](https://reviewnexa.com/bazzly-review/) and [EasyAI](https://easyai.indevs.in/bazzly/) describe the same two proposed pitches to people joking in a thread in nearly identical language. Both place use in December 2024, before the June 2025 founding date on [TrustMRR](https://trustmrr.com/startup/bazzly). ReviewNexa discloses affiliate links. Earlier access is possible but unverified. Keep sarcasm as a potential Discover test case and count zero independent reports from these pages.
- The [founder's account of cancellations](https://www.indiehackers.com/post/my-exact-distribution-strategy-i-used-to-go-from-0-to-600-mrr-eKNaVd8RJAsjxtXPSRmT) describes interviewing former customers and revising the offer. It provides no individually attributable complaints to add.
- Browser Use timed out connecting to Edge before a further 16 X searches could run. Six targeted brand replies, founder replies, price and access. Ten split brand mentions by date from May 2025 to December 2026. These remain untested. The four completed queries above retain their original counts.

## Product decision

Keep Discover under founder control. A relevant thread can still be unsuitable for a product link. The [interviews](../cusdev-synthesis.md) already identified restrictions on links and manual review. Test whether showing community rules and reasons to pass helps founders choose where to answer. The unscored account is a counterexample to assuming poor relevance.

No direct complaint here establishes a Monitor or Showcase gap. No observed demand for a paid EarsBurning subscription follows. For Part 1.4, leave the Bazzly method open and prioritize a five-founder concierge test and a priced test with real friction. Neither was run here.
