## Owner change 2026-12-18: Monid replaces both sources

After the plan below was built, the owner replaced the two-source chain with Monid only. Where this section and the text below disagree, this section wins.

- [x] The production chain holds one source, Monid. Community listings come from the AnyAPI listing endpoint (newest first, with text, cursor paging, price cap $0.00035 a call). Reddit-wide searches come from the Litescrape search endpoint ($0.00015 a call, titles only, one page of the newest matches of the last month).
- [x] The Arctic Shift transport, its fixtures and its tests are removed. Our page source stays in code, keeps its challenge rules and is not wired into the chain.
- [x] The key comes from `MONID_API_KEY` and is never logged. Without it Monid fails with reason `key` and sends nothing.
- [x] Monid spending is counted per UTC day in `collected_spend`. Above `MONID_DAILY_USD` (default $1) Monid fails with reason `budget` and sends nothing until the next day. An empty wallet (HTTP 402) also gives `budget`.
- [x] A run that completes with a provider error is a failure with its reason (`429`, `key`, `budget`, `timeout`, `connection` or `unreadable`). A run that stays queued past its wait times out.
- [x] Search channels are read at most once an hour per product; community channels every cycle.
- [x] The 12-hour re-read applies only to sources that declare they lag Reddit. Monid does not.
- [x] Posts outside a subreddit (user profile posts) are dropped before storage.
- [x] Recorded Monid responses cover listing, search, polling, timeouts, provider errors, the budget cap, failover and the scheduler's production shape. A laptop live-check and a real cycle passed (newest listing post about 20 minutes old; a 30-day backfill of r/selfhosted gave 698 posts for $0.00254).

## Goal

A founder who uses earsburning Discover needs a steady supply of fresh Reddit posts in which people ask for a product like theirs, so they can answer while the request is still open. Today Reddit collection is split across three overlapping paths. The one connected to the feed fails, because Reddit returns HTTP 403 to its public search. The wide collector built in #155 is not connected to the feed at all. This Issue finishes the existing collector and makes it the only way Reddit posts reach the feed.

The collector reads from exactly two sources, always tried in the same order:

1. Our own retrieval and parser of Reddit pages. Reddit often answers with a challenge page instead of posts. This source recognizes that page honestly and reports it as a failure. It does not try to get past it.
2. The Arctic Shift API, which supplies posts whenever the page source fails.

Both sources sit behind the existing swappable transport interface. When this works, every confirmed product gets Reddit posts from its communities that are no more than 12 hours behind Reddit. When both sources are down, the product keeps its last posts, and the outage is visible in the logs and through a status command. This applies to all users now and does not depend on an official Reddit API agreement.

## Acceptance criteria

- [ ] Reddit posts reach the Discover feed only through the wide collector from #155. The old Reddit-wide search source no longer adds items to the feed.
- [ ] The server Reddit monitor from #125 is retired as a separate path. It no longer writes Reddit matches to a separate store that the feed or the collector does not read.
- [ ] Collection runs continuously for every confirmed product of every user, without a per-product opt-in. Each product is collected again no sooner than 15 minutes after its previous cycle started. A cycle that takes longer simply delays the next one, and the status command shows each product's last cycle start and duration.
- [ ] The collector reads through exactly two sources behind the existing transport interface, in this fixed order: first the Reddit page source (page retrieval plus the existing HTML parser), then the Arctic Shift API. No other source and no official API slot exist.
- [ ] If the page source fails a request, the same request goes to Arctic Shift in the same cycle. A failure is HTTP 403, HTTP 429, a timeout, a connection error, an unreadable response or a challenge page.
- [ ] The page source detects Reddit's challenge page and never parses it as an empty listing. A challenge page counts as a failed request with reason "challenge".
- [ ] The page source never tries to pass a challenge. It does not run the challenge script, does not compute or submit its solution field, and does not resubmit the challenge form.
- [ ] Replacing either source requires only a new transport that follows the interface, with no changes to the collector, the storage or the feed.
- [ ] After HTTP 429, a source is not asked again before its back-off period ends. Requests to each source keep the existing pacing and identify the client with an honest User-Agent.
- [ ] New posts from each profile community are the primary channel. On the first collection, a product with no stored posts gets up to the last 30 days of posts. Later cycles fetch only posts newer than the stored watermark, whichever source supplies them.
- [ ] Request phrases and competitor names are matched locally against collected posts. This is the primary path for these channels. A match records the phrase or competitor channel without any Reddit-wide search.
- [ ] Reddit-wide search for phrases and competitors runs only when a source supports it and answers. When search fails, times out or returns a challenge page, the cycle still succeeds with community posts and local matches.
- [ ] Each product's communities are ranked by how many collected posts actually matched its phrases or competitors over a recent window, and the ranking is visible in the status command output.
- [ ] A post found through several channels or both sources appears once in the feed, with every channel recorded.
- [ ] Removed and deleted posts are not stored. A stored post that is later seen as removed or deleted leaves the feed.
- [ ] No author name is stored.
- [ ] In tests with recorded source data, a post whose source timestamp is up to 12 hours old shows up in the product's feed in the next collection cycle, provided at least one source answers.
- [ ] When both sources fail for a whole cycle, the feed keeps the last collected Reddit posts.
- [ ] Each failed request and each failed cycle is logged with the source name, the reason (403, 429, timeout, connection error, unreadable response, challenge) and the time. Post text and credentials are never logged.
- [ ] A status command shows, for each source: state, last success time, last failure time and reason, and consecutive failure count. For each product it also shows the watermark, the source that supplied the last successful update, and the community ranking.
- [ ] A live-check command fetches one community listing and one search page through each source. For each source and page type it prints whether real posts were obtained (post count above zero), the failure reason if any (including "challenge"), the number of posts, and the lag of the newest post behind the current time. It makes no writes to the feed.
- [ ] Automated tests on recorded source responses cover success for each source, HTTP 403, HTTP 429 with back-off, timeout, an unreadable response, a recorded challenge page, failover from the page source to Arctic Shift, and both sources failing.
- [ ] No source uses a logged-in user's cookies or session. A test confirms that requests carry no Cookie or Authorization header.
- [ ] Each Reddit item in the feed is labeled "Reddit" in plain text and links back to the original post on reddit.com. It does not use the Reddit logo.
- [ ] Existing feed decisions (saved, passed, replied) on Reddit items are kept when the collection path changes.
- [ ] The PR includes the output of one live-check run from the owner's laptop.
- [ ] The handoff document and the Reddit source-access note record three things. First, by owner decision, Reddit collection runs for all users without an official agreement. Second, the sources are the Reddit page source first and the Arctic Shift API second. Third, the page source does not bypass Reddit's bot protection and reports challenge pages as failures.

## Out of scope

- Passing, solving or evading Reddit's challenge page or any other bot protection: running challenge scripts, CAPTCHA solving, browser fingerprint spoofing, headless browsers used to pass challenges, or proxy rotation to avoid blocks.
- Using logged-in user cookies or sessions in any form.
- Any feed UI change, including a Reddit last-update line or an outage notice.
- Alerting anyone (email, Telegram, paging) about collection failures. This is deferred to the future AI On-Call Responder.
- Sources beyond the two named, and an official Reddit API source or configuration slot.
- Applying for or signing an official Reddit API agreement.
- Live checks from a production server. They belong to the deployment task.
- Server deployment, scheduling infrastructure and observability stacks.
- Changes to fit scoring thresholds (#181) and to scoring logic (#145).
- Reading Reddit comments or full threads beyond what a source returns with the post.
- Sources other than Reddit (Hacker News, Lemmy, Stack Exchange and others).

## Constraints

- Owner decision: Reddit collection runs for all users without an official Reddit agreement, the way comparable products do.
- Source order is fixed: first the Reddit page source, then the Arctic Shift API. Failover happens per request within a cycle.
- The page source fetches only what Reddit serves to an ordinary unauthenticated request. It does not bypass, solve or evade bot protection. It does not spoof its User-Agent and does not use user cookies, sessions or credentials. In the 2026-12-18 laptop probe, Reddit answered page requests with a challenge page, so this source is expected to fail often. That is acceptable.
- Arctic Shift is free and needs no key. It is used at a polite rate, with pacing and back-off. In the laptop probe its listings lagged Reddit by about 8 hours, and its keyword search timed out.
- Freshness target: no more than 12 hours behind Reddit while at least one source answers. When the page source answers, posts should normally appear within one collection cycle (a 15-minute target, not a guarantee). When only Arctic Shift answers, about 8 hours is expected.
- Keep the existing collector transport interface (community listing and optional search, both paged newest first) so each source can be replaced by a code change. Recorded fixtures replace live network in tests.
- Third-party code and ideas: MIT-licensed code may be adapted with attribution. AGPL and unlicensed projects (reddit-leads, rred) are used for ideas only, with no copied code.
- Store only what the feed and fit check need. Keep a deletion path per post, so that all Reddit-derived rows can be purged.
- Logs and committed files contain no credentials, post bodies or private user data.
- Runner and code conventions from AGENTS.md apply: Python 3.11+, Ruff clean and unit tests pass. Existing tests change only where the old Reddit path is removed, and the PR lists those changes.
