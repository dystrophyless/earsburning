# What can we learn from Bazzly customers?

14 December 2026 · [Issue #19](https://github.com/dystrophyless/earsburning/issues/19) · [Track A selection](../competitive-analysis.md) · [Review ledger](trustpilot.csv)

**Eight reports of problems during use, including one low-star review.** The shortfall is 92 by experience or 99 under the low-star rule. [Three prospective objections](#counting-complaints-by-experience) are separate. Two users of this [TrustMRR product](https://trustmrr.com/startup/bazzly) independently described irrelevant matches, one for suggested posts and one for competitor mentions.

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

[Evidence ledger](experience.csv) · Eight experience reports, including the one-star review, the mixed four-star review and six unrated reports. Two Reddit accounts have visible competing interests. Removing both leaves six reports. There are also three prospective objections. Repeated X observations contribute only once.

| Issue | Reports from use | What to take from it |
| --- | ---: | --- |
| Price | 2 | A Reddit reviewer and a YouTube viewer question the price. Two more prospects objected before purchase. A cheaper offer remains untested. |
| Delivery | 2 | Link removal and disappearing placements have different possible causes. Check survival separately from initial delivery. |
| Account quality | 2 | Both sources promote alternatives. This signal disappears if we remove those sources. |
| Setup, credit consumption, replacement | 1 each | Distinguish activation friction from operating expense and recourse after failure. |
| Recommendation relevance, monitoring, suspension | 1 each | Separate product fit, ambiguous names and account risk. |

The counts overlap. No source here demonstrates that founders would pay for a shortlist. Price and delivery recur. The two matching problems concern different workflows and do not establish a failure rate for either.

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

### X Latest retry in Edge

After a connection timeout, Browser Use completed [16 searches](x-latest.csv) on 14 December. Six targeted replies, mentions, price and access. Ten used date ranges. Paste each query into X Latest, wait five seconds and inspect up to 14 views, scrolling about 1.65 viewport heights each time. Stop after three or more views when no new status appears. Count visible posts with text and a timestamp link once per query. The 140 hits reduced to 115 status IDs. These include unrelated matches, promotion and repeat authors. Search ranking, collapsed text and limited scrolling constrain coverage.

- [Discover](https://x.com/YassineZaanouni/status/2132473031557886455). A user found recommendations poorly matched to the product and suspected keyword matching. [Another user](https://x.com/charleswaswung/status/1977721928782668267) reported time savings and better targeting. Neither establishes how ranking works.
- [Monitor](https://x.com/bduffez/status/2093332167288136187). A competitor name was also an ordinary word. Unrelated matches made the user distrust the alerts. This is evidence about competitor tracking. Transfer to own-brand monitoring is a hypothesis.
- [Account risk](https://x.com/xdylan/status/2102427977770471786). A user attributed a Reddit suspension within a week to Bazzly. The cause is unverified. A [question about pre-existing bans](https://x.com/AshBrownEmpiraa/status/2083318014074851457) does not describe the same experience and is excluded.

Opened seven status pages directly, including the three reports above. The [earlier truncated positive review](https://x.com/ayushtweetshere/status/2079816750645063811) actually describes a deleted comment and a credit refund. The author welcomed the remedy and expressed no dissatisfaction. Track this as a resolved incident outside the eight complaints. Including resolved incidents gives nine accounts of problems and three delivery incidents. [Learning difficulties](https://x.com/ThePresellsGuy/status/2108622808540668272) concerned Squad. The same author [recommended Bazzly](https://x.com/ThePresellsGuy/status/2093405954859761989). [Unspecified private criticism](https://x.com/pawelkarniej/status/2082772167066808816) provided no identifiable product failure.

```python
import csv
with open("x-latest.csv", encoding="utf8") as f:
    searches = list(csv.DictReader(f))
hits = [s for row in searches for s in row["status_ids"].split("|")]
assert len({r["query"] for r in searches}) == 16
assert all(s.isdigit() for s in hits)
assert (len(hits), len(set(hits))) == (140, 115)
with open("experience.csv", encoding="utf8") as f:
    reports = [r for r in csv.DictReader(f) if r["stage"] == "experience"]
assert len(reports) == 8
assert sum(r["source"].split("/")[-1] in set(hits) for r in reports) == 3
targeted, dated = (
    {s for row in group for s in row["status_ids"].split("|")}
    for group in (searches[:6], searches[6:])
)
with open("x-screen.csv", encoding="utf8") as f:
    earlier = {r["url"].split("/")[-1] for r in csv.DictReader(f)}
assert (len(targeted), len(dated), len(targeted & dated)) == (52, 82, 19)
assert (len(earlier), len(earlier & set(hits)), len(earlier & dated)) == (21, 13, 6)
```

### Coverage audit on 14 December

The 16 searches recovered 13 of the 21 previously selected X posts. Date searches alone recovered six. Some authors were deliberately excluded by the filters. Only seven of 115 posts were checked directly, and one revealed a resolved incident hidden by truncation. These checks show incomplete coverage. They cannot estimate the share of all public complaints found. The extra Edge session timed out before testing shorter date ranges.

The [Indie Hackers product feed](https://www.indiehackers.com/product/bazzly) showed 28 posts in its header. The indexed snapshot exposed ten discussions with 70, 34, 45, 51, 62, 25, 72, 46, 76 and 36 comments including replies. Count numbered comment blocks, including nested entries. All 72 opening lines from the separate [Product Hunt discussion](https://www.indiehackers.com/post/why-i-still-havent-launched-on-product-hunt-at-1k-mrr-Y6F471gvNv7n6rPzznSj) matched entries in that feed after stripping link IDs. Add only the 17 entries from the [first customer discussion](https://www.indiehackers.com/post/just-got-my-first-paying-customer-today-heres-how-i-did-it-xysvCk7HuFWzv6e1THdZ). This gives 534 comment blocks across 11 discussions.

Screen indexed text for Bazzly, trial and payment language, cancellation, credits, deletion, suspension and bans. Inspect candidate passages for a problem personally experienced with this product. A general shadowban warning and a question about reproducing the workflow manually did not meet that test. No additional qualifying report surfaced. This was keyword screening, not manual review of every reply. Unnamed references and older discussions could be missing.

For the next pass, prioritize full X posts and replies, replies to the founders without the brand keyword, older Indie Hackers threads and Reddit comments linking to the domain. Require contextual attribution before counting an unnamed product. Keep competitors separate.

## Product decision

Keep Discover under founder control. A relevant thread can still be unsuitable for a product link. The [interviews](../cusdev-synthesis.md) already identified restrictions on links and manual review. Test whether showing community rules and reasons to pass helps founders choose where to answer. The unscored account is a counterexample to assuming poor relevance.

For Discover, compare posts sharing a keyword but requiring different products. For Monitor, compare mentions of a company with ordinary uses of its name. Check whether filtering removes false positives while retaining real opportunities. Neither test has run. No direct complaint here establishes a Showcase gap or demand for a paid EarsBurning subscription. Leave the Part 1.4 complaint target open.
