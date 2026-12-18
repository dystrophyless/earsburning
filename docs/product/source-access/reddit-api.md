# Reddit API access for V1 post collection

18 December 2026 · [Issue #154](https://github.com/dystrophyless/earsburning/issues/154) · Part of the [source access review](README.md)

**Superseded for collection by the [owner decision of 18 December 2026](#owner-decision-2026-12-18-187): Reddit is collected for all users without an official agreement.** The earlier recommendation follows: apply for commercial access and keep Reddit off in V1 until a written agreement exists. The terms need a separate agreement for commercial use. No price is published. The collection Issue (#155) runs on fixtures until then. **Owner decision needed:** approve the application and set the price ceiling at which Reddit is still worth keeping (see [cost](#monthly-cost)).

## Owner decision 2026-12-18 (#187)

The owner decided to collect Reddit posts for all users without an official agreement, the way comparable products do. The earlier analysis below is kept for reference. The decision:

- **Source:** Monid only (changed the same day; the first version chained our own page retrieval and the Arctic Shift API). Community listings come from the AnyAPI listing endpoint and searches from the Litescrape search endpoint. Our page retrieval stays in code but is not wired because Reddit answered it only with challenge pages. Arctic Shift was removed: 8 to 16 hours of lag and failing search.
- **Spending:** about $0.00032 per listing page and $0.00015 per search, about $6 a month per product with five communities. A daily cap (`MONID_DAILY_USD`, default $1) stops Monid until the next UTC day.
- **No bypass:** the collector never bypasses, solves or evades bot protection. Challenge pages are reported as reason `challenge`.
- **No user sessions:** user cookies or sessions are never used.
- **Profile phrases:** profile phrases, competitor names and community names reach Monid.
- **Removed posts:** removed posts are deleted and kept as ID-only tombstones for 30 days.
- **Retired monitor:** the retired monitor's tables stay unused in existing databases until an owner-approved purge.
- **Cadence:** 15 minutes is a target, not a guarantee. There is one sequential scheduler, long cycles delay the next one, and this is visible in the status command.
- **Risk:** the owner accepts the terms-of-service risk.

## What was verified

| Source | Status on 18 December 2026 |
| --- | --- |
| [Data API Terms](https://redditinc.com/policies/data-api-terms), last revised 20 July 2026 | Read in full. Quoted below. |
| [Reddit Data API Wiki](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki), [Accessing Reddit Data](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Developer-Platform-Accessing-Reddit-Data) and [Responsible Builder Policy](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy) | **Not read.** The help center returned HTTP 403 to automated requests. Rate limit, approval and pricing statements about these pages come from the [earlier review](README.md) (read 14 December 2026) or from third-party reports and are marked as such. |
| [Archived API wiki](https://github.com/reddit-archive/reddit/wiki/API) | Read. Historical, so only the User-Agent and rate-limit header rules are used. |

A person with a browser should re-read the three help pages and confirm the figures marked **unverified** before the application is sent. Reddit may change any of this at any time ([section 5.2](https://redditinc.com/policies/data-api-terms)).

## Terms that apply to a commercial product

Section numbers refer to the [Data API Terms](https://redditinc.com/policies/data-api-terms).

| Topic | Rule | Effect on earsburning |
| --- | --- | --- |
| Commercial use and price | 3.1: for "commercial purposes, research in excess of rate limits, or any use that is not expressly permitted" a separate agreement is needed. Reddit may set fees at its sole discretion. 3.2: no deriving revenue from the Data APIs without express written approval. | A paid feed of Reddit posts is commercial. No access without a signed agreement. No price is published. |
| Authentication | 2.8: use only the issued Access Info (for example the OAuth token). Do not misrepresent or mask the user agent or OAuth identity. | Collection uses one registered OAuth app and an honest, unique User-Agent. Anonymous scraping or spoofed clients are out. |
| Rate limits | 2.9: Reddit sets and enforces limits at its discretion. 3.2: no circumventing or exceeding them. Reported limit: 100 queries per minute per OAuth client ID, averaged over 10 minutes, for eligible free use (see the [earlier review](README.md)). **Unverified** for a commercial agreement. | The 15-minute cadence stays far below 100 per minute (see cost). Read the `X-Ratelimit-*` headers and back off. |
| User-Agent | [Archived wiki](https://github.com/reddit-archive/reddit/wiki/API): `<platform>:<app ID>:<version> (by /u/<username>)`. Never spoof. | Use the format. The contact username must be an operator account, not a personal one. |
| Display | 2.4: copy and display User Content only "as necessary to develop, deploy, distribute, and run your App to your App Users". No modification except formatting. Respect owners' notices and licenses. | Show title, community, time and a link to the original. Do not republish bodies beyond what the card needs. Confirm in the agreement how much text a card may show. |
| Attribution | 4.2: show the attribution Reddit's documentation requires. The "Reddit" wordmark may be used only as "[name] for Reddit". 4.1 and 4.3: no Reddit marks in the product name, no suggestion of partnership. | Label cards "Reddit" in plain text with a link back. Do not use the logo or imply endorsement. |
| Storage and deletion | 3.2: do not use or retain data "beyond your approved use case"; delete data not required for it. 2.5: escalate removal requests to Reddit. 6: on termination delete all cached or stored User Content and Materials, including derived data or models. | Store only what the feed and fit check need. Keep a deletion path per post and per source. Plan for purging every Reddit-derived row and score on termination. The last-good snapshot rule in #155 conflicts with this on termination, so the purge wins. |
| Machine learning | 2.4 and 3.2: no training a machine learning or AI model on User Content without rightsholder permission. | Scoring posts per customer with a model is classification of content for display. Whether Reddit reads that as "use" must be asked in the application. Never train or fine-tune on Reddit text. |
| Privacy | 2.6: publish a privacy policy covering what is collected. | The public product needs one before launch. Author names stay unstored, as #155 requires. |
| Termination | 6: Reddit may revoke access for any reason, without notice. | Reddit is a revocable dependency. Pause it per the [access-loss plan](README.md#next-decision). |

## Collection channels from Issue #155

| Channel | Permitted? | Credentials |
| --- | --- | --- |
| Newest posts of a named community (`/r/<name>/new`) | Yes, through the Data API once a commercial agreement exists. | OAuth app token held by the operator (application-only grant is enough for public reads). |
| Search across Reddit for phrases and "alternative to <competitor>" | Yes under the same agreement. The [earlier review](README.md) confirmed only post search by query and subreddit. | Same token. |
| Anonymous requests to public pages or listings, HTML parsing | **No for production.** 2.8 requires the issued Access Info. The PRD notes Reddit may refuse anonymous automated access. | None, so not permitted. |
| Comment search | Not demonstrated. Out of scope for V1. | Not applicable. |
| Customer's own Reddit login | Not needed for reading. Do not collect it. | Not applicable. |

Until an agreement exists, #155 runs on fixtures and manual checks by a person, as its Constraints section already says.

## Monthly cost

Prices are **unknown**. Reddit publishes no commercial rate card and negotiates it. The only figure found is **$0.24 per 1,000 calls**, repeated by third-party blogs such as [Octolens](https://octolens.com/blog/reddit-api-pricing) and not confirmed by Reddit. It is used here only as a scenario. Do not quote it to anyone as Reddit's price.

Assumptions per product, 30 days, one request per call with 100 posts per page and no pagination or retries:

- One `new` listing call per community every 15 minutes: 96 calls per day, 2,880 per community per month.
- Search: 10 queries per product (about 6 request phrases and 4 competitor queries) every 15 minutes: 28,800 per month.
- Backfill of 30 days, once per product: roughly 10 pages per community, so 50 to 150 calls. Negligible.

| Communities | Listing calls | Search calls | Calls per month | Cost at $0.24 per 1,000 | Share of a $19 renewal |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 14,400 | 28,800 | 43,200 | $10.37 | 55% |
| 10 | 28,800 | 28,800 | 57,600 | $13.82 | 73% |
| 15 | 43,200 | 28,800 | 72,000 | $17.28 | 91% |

Load is 15 to 25 calls per 15 minutes, about 1 or 2 per minute. Rate limits are not the constraint. Price is. At the scenario rate the [pricing model](../pricing-strategy.md) renewal contribution is about $0.73 with 10 communities and negative (−$2.73) with 15, since payment costs and service cost already take about $4.45 of $19, leaving $14.55 before Reddit. Cheaper designs to test with the agreement in hand:

- Search every 60 minutes and keep 15 minutes for listings only: search calls fall to 7,200, so 5 to 15 communities cost $5.18 to $12.10.
- Share one fetch between products that follow the same community. Listing cost then scales with distinct communities, not products. This needs the agreement to allow shared storage.
- If Reddit prices per month instead of per call, the table is irrelevant. Compare the quote against the contribution formula in the [pricing model](README.md#what-19-buys-on-x).

## Recommendation

| Option | Verdict |
| --- | --- |
| Apply for commercial access | **Recommended.** Reddit carries the strongest demand evidence ([136 requests](../problem-search/README.md)). Apply now because the answer is slow and unpredictable. |
| Use a permitted alternative | Keep as the fallback. Hacker News, Stack Exchange, Lemmy, Threads and X are already in the feed. None replaces the Reddit evidence base. |
| Keep Reddit off in V1 | **Default until an agreement is signed.** The feed ships without Reddit. Show no empty Reddit promise in the product. |

Application content, sent from an operator mailbox and kept out of the repository:

1. Company, contact and the product: a feed of public posts where people ask for a product like the customer's, with a fit check.
2. Use case: read-only, no posting, voting or commenting. Show title, community, time and a link. No author names stored.
3. Volume: the table above, with the cadence and the per-product community count.
4. Storage: retention period, deletion on removal and on termination, no model training.
5. Questions to ask Reddit: price and billing unit, how long a card may show text, whether shared fetching across customers is allowed, whether per-customer classification counts as "use", the removal-notice feed, and the review time.

Do not commit the application, replies, tokens or Reddit's correspondence. Record only the decision and date here.

## Open points

- Price and billing unit: unknown until Reddit answers.
- Help center pages not read this session (HTTP 403). Confirm the 100 per minute limit and the approval path.
- Whether a free, non-commercial tier could cover an unpaid early pilot. The terms say commercial use needs an agreement, so assume no.
