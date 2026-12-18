# X, Threads, LinkedIn and G2 through Monid

Issue #239. These sources read through [Monid](https://monid.ai), the paid data marketplace that
also serves Reddit (#187). The official X and Threads APIs are no longer used: Threads keyword
search needs Meta App Review, and X search needs a funded developer account.

| Source | Monid route | What it reads | Price per call (December 2026) |
| --- | --- | --- | --- |
| `x` | Free `sft /free/x/search`, then `scrapecreators /twitter/search-posts` when the free route fails | Newest posts per phrase | $0, then $0.0019 |
| `threads` | `anyapi /threads.search` | Posts per phrase | about $0.0012 |
| `linkedin` | `anyapi /linkedin.search_posts`, last week | Posts per phrase | about $0.0018 |
| `g2` | `anyapi /g2.reviews`, 50 newest | Reviews of each profile competitor rated 3 or lower | about $0.0027 |

Not available: Monid has no Bluesky keyword search (only one account's posts), and the Capterra
reviews endpoint failed upstream during the December 2026 check.

Supply the key through MONID_API_KEY, or on AWS through MONID_SECRET_ID naming the Secrets Manager
secret. Never put it in the command, database or repository. A missing key logs
`source_secret_missing` and `monid_key_rejected`. Other sources continue to refresh.

    python -m discover crm "CRM software" --sources threads,x,linkedin --once
    python -m discover crm "Pipedrive" --sources g2 --once     # local G2 runs take competitor names

On the long-running service (no --once) these sources run on a schedule instead of on every
refresh. Phrases of every saved product (for G2: competitors of every confirmed profile) form
one round-robin queue per platform, least recently queried first, shared by all instances
through the database. Each phrase is queried at most every 3 hours on X, 6 on Threads, 12 on
LinkedIn and 24 on G2 (`EB_<SOURCE>_INTERVAL_SECONDS`), with a call cap per UTC day
(`EB_<SOURCE>_DAILY_CAP`: 300, 300, 300, 100). Feed refreshes read the stored results.

Before each request, including `--once`, collection reserves the route's maximum cost in the
Monid daily budget shared with Reddit (`MONID_DAILY_USD`, default $2). The reservation is then
settled to the reported cost. If a request may have been billed and the cost is unknown, its full
reservation counts for that day. Free routes stop at the cap too. The database records
`monid_daily_budget_reached` at most once per UTC day across collectors and the cap resets at
00:00 UTC. A rejected key logs `monid_key_rejected`. A failing source keeps its previous posts
while the other sources update.

Only posts whose text literally contains the phrase are kept. G2 reviews are kept by rating,
since they belong to the competitor. Feeds hold matching posts, not comment trees, and nothing
is ever posted. Offline checks: `python -B -m unittest discover.test_social discover.test_social_schedule discover.test_monid_budget`.
