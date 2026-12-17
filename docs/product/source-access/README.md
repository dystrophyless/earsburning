# Can we sell dependable conversation alerts for $19?

14 December 2026 · [Issue #23](https://github.com/dystrophyless/earsburning/issues/23) · [Pricing assumptions](../pricing-strategy.md)

**Hold the subscription.** Reddit has the strongest evidence of relevant requests in our sample, but we have no commercial agreement or price. X has a public unit price and no measured yield for these customers. Neither supports a promise of recurring coverage today.

[SubSignal's shutdown notice](https://www.subsignal.ai/shutdown) attributes its shutdown to loss of Reddit API access. That is one supplier failure reported by one operator. The notice does not establish the reason, probability of another shutdown or terms Reddit would offer us.

See the [reply and display check](replies.md) for the separate limits on showing a post, drafting and publishing from a paid product.

The [Reddit API access review](reddit-api.md) (Issue #154) covers terms, permitted collection channels, monthly cost and the access recommendation for V1.

## What would disappear if Reddit went away?

The [problem search](../problem-search/README.md) found 136 unique requests on Reddit. All 22 publishing requests used for the [two product screens](../publishing-alerts/README.md) came from that source. Losing it removes the evidence behind both shortlists (6 for Post Bridge and 3 for Repurpose.io, with one overlap). We have zero founder ratings and no measured replacement rate elsewhere. The 15 spending signals concerned the authors' own problems.

[HN alone](../hn/README.md) failed the recurrence test for 30 out of 30 products. [Discover](../discover/README.md) has yet to beat ordinary search. Neither comparison tested delivery of brand mentions for Monitor. An accessible index cannot settle whether a timely alert changes a decision.

## Source decisions

Primary references reviewed on 14 December 2026 local time. These are product constraints. No commercial clearance was obtained. An unknown fee stays out of the calculation and remains a launch blocker.

| Source | What we could retrieve | Cost and constraints | Decision for a paid service |
| --- | --- | --- | --- |
| Reddit | OAuth [post search](https://www.reddit.com/dev/api/#GET_search) by query and subreddit. No general comment search demonstrated. | [100 queries/min per OAuth client](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki) averaged over ten minutes for eligible free use. Commercial quota and price unknown. | [Prior permission](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Developer-Platform-Accessing-Reddit-Data) and a [separate agreement](https://redditinc.com/policies/data-api-terms) required. Exclude until rights, price, deletion and termination terms are known. |
| X | Authenticated [recent search](https://docs.x.com/x-api/posts/search/introduction) covers seven days. [450 requests per app or 300 per user per 15 minutes](https://docs.x.com/x-api/fundamentals/rate-limits), up to 100 results per call. | [Post reads cost $0.005 each](https://docs.x.com/x-api/getting-started/pricing), users $0.010 separately. Pay per use caps Post reads at 3 million per billing cycle. | [Policy](https://docs.x.com/developer-terms/policy) limits the scope of pay per use to cases including commercial prototypes and limited audiences. Disclose the use case, check display and redistribution under the [agreement](https://docs.x.com/developer-terms/agreement), price Enterprise before scaling beyond scope. |
| Threads | [Keyword and tag search](https://developers.facebook.com/documentation/threads/keyword-search) requires a token, threads_basic and threads_keyword_search. Until approval only the authenticated user's own posts are searched. | 2,200 counted queries per user across apps in rolling 24 hours. Repeats count, empty results do not. Sensitive terms can return an empty array. No unit price verified. | App review is a gate for both products. Confirm [platform terms](https://developers.facebook.com/terms/) for paid alerts, storage and processing before relying on results. Commercial rights unresolved. |
| Hacker News | [Official Firebase feed](https://github.com/HackerNews/API) exposes story and comment IDs and items without a key or stated rate limit. [Algolia](https://hn.algolia.com/api) adds text and date search at 10,000 requests per IP per hour. | Neither probe required payment. No production price or uptime guarantee established. Index freshness depends on Algolia. Direct ingestion would require our own filtering and updates. | [YC terms](https://www.ycombinator.com/legal) restrict commercial exploitation and copying without authorization. Resolve scope for paid reuse before ingestion. Keep as a manual reference given the recurrence result. |
| Bluesky | [Post search](https://github.com/bluesky-social/atproto/blob/main/packages/bsky/src/api/app/bsky/feed/searchPosts.ts) via the public AppView. Our request failed. | [Public AppView limits](https://github.com/bluesky-social/bsky-docs/blob/main/docs/advanced-guides/rate-limits.md) have no fixed figure in the guide. No unit price verified. | Check access and [content rights](https://support.bsky.social/about/support/tos) separately. Public visibility does not establish a license for paid redistribution. Exclude from promised coverage. |
| Stack Exchange | [Advanced search](https://api.stackexchange.com/docs/advanced-search) returns questions per site. An anonymous count worked. It misses mentions confined to comments or answers. | [Throttle rules](https://api.stackexchange.com/docs/throttle) describe shared IP quotas without a token, 10,000 daily by default for keyed access and mandatory backoff. No paid tier assumed. | [API attribution](https://stackoverflow.com/legal/api-terms-of-use) and applicable [CC BY-SA versions](https://stackoverflow.com/help/licensing) matter for commercial reuse. Check display, attribution and share-alike obligations before copying text. Consider only for niche questions. |

## What $19 buys on X

Monthly renewal per product over 30 days. Assume 5% plus $0.50 payment costs, $3 service and $0.002 per candidate with one candidate per three billed Post reads. This reuses the pricing model. The volumes below are scenarios. No X calls or invoices were involved.

| Billed Posts/day | Monthly reads | X charge | Classification | Renewal contribution |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 600 | $3.00 | $0.40 | $11.15 |
| 50 | 1,500 | $7.50 | $1.00 | $6.05 |
| 100 | 3,000 | $15.00 | $2.00 | −$2.45 |

Contribution = 19 × 0.95 − 0.50 − 3 − reads × (0.005 + 0.002 / 3). Break-even is about 2,568 reads. At 1,500 reads, another $6.05 per customer in supplier costs would consume the entire remainder. This excludes acquisition, free scans, user lookups, other sources, taxes and fixed costs. Same-resource deduplication resets at midnight UTC and is a soft guarantee. Filtering after retrieval cannot undo a billable read.

Four separate queries hourly require 96 calls per day, or 384 every 15 minutes, before pagination or retries. At that faster cadence six such products under one Threads user would need 2,304 counted queries if all return results. That exceeds the user's allowance even before other apps. On X a single product at that cadence has 11,520 calls per month. Staying within 1,500 reads requires at most 0.13 billed Posts per call on average (rounded). Measure actual billed volume and missed events before choosing a cadence.

## Reproduce the access check

At 2026-12-13 23:41:18 UTC (14 December locally), one anonymous GET per endpoint, no retries or redirects. Run the following with Python 3 and requests installed. Only status and response shape or counts are printed. Counts and access can change.

```python
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import requests
urls = [
    "https://hacker-news.firebaseio.com/v0/maxitem.json",
    "https://hn.algolia.com/api/v1/search_by_date?query=scheduling&hitsPerPage=1",
    "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=scheduling&limit=1",
    "https://api.stackexchange.com/2.3/search/advanced?site=softwarerecs&q=scheduling&pagesize=1&filter=total",
]
def check(url):
    try:
        r = requests.get(url, timeout=15, allow_redirects=False)
        result = r.status_code
        if result == 200:
            data = r.json()
            if isinstance(data, int):
                result = (result, "integer")
            else:
                result = (result, {k: len(data[k]) if isinstance(data[k], list) else data[k]
                                   for k in ("hits", "posts", "total", "backoff") if k in data})
        return url, result
    except (requests.RequestException, ValueError) as error:
        return url, type(error).__name__
print(datetime.now(timezone.utc).isoformat())
with ThreadPoolExecutor(max_workers=4) as pool:
    for row in pool.map(check, urls):
        print(*row)
```

| Endpoint | Observed | What remains unknown |
| --- | --- | --- |
| HN maxitem | HTTP 200, integer | Item completeness and latency |
| Algolia search_by_date | HTTP 200, one hit requested and returned | Recall, relevance and index delay |
| Bluesky searchPosts | HTTP 403, stopped | Cause and availability from other environments |
| Stack Exchange Software Recommendations | HTTP 200, total 447 | Historical matches for a broad word, no time window or intent check |

Reddit, X and Threads were documentation checks only. No credentials, registrations, paid requests, outreach or public replies. No post bodies saved. These checks cannot measure alert quality.

## Next decision

1. **Discover.** Before buying access, use the existing 22 examples for a blind owner review against ordinary search. Record useful, already known, irrelevant and too late separately. If owners see no incremental opportunity, stop there.
2. **Monitor.** Test only a cleared source. Compare timestamped alerts with native notifications and the customer's current saved searches for the same brands. Track missed events, delivery delay, duplicates, decisions and cost per action. Keep a minimal decision log subject to deletion rules. Do not promise cross-platform coverage.
3. **On access loss.** Pause the affected source, surface its last successful check and gap, stop billing for unavailable coverage and apply retention obligations. Offer customer-supplied links for manual review where permitted. This cannot recover unseen events. Avoid scraping or routing around a denial.
4. **Showcase.** Customer-supplied testimonials with explicit publication and withdrawal permission can be tested separately. This avoids a monitoring dependency but leaves demand unproven.

Reconsider a subscription only with documented commercial rights and costs, repeat useful actions beyond the baseline and evidence of payment and renewal. None of those gates was cleared here.
