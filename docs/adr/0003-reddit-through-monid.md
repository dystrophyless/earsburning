# ADR 0003. Collect Reddit through Monid

Status: Proposed. Issue #187.

## Context

Discover V1 needs fresh Reddit posts in which people ask for a product. Reddit had three overlapping code paths: a public search.json feed source, the #155 wide collector (not wired), and a server HTML monitor with its own tables. A laptop probe on 2026-12-18 found the following:

- Reddit returns 403 to `.json` and RSS.
- Reddit returns a JavaScript challenge page to HTML listing and search requests.
- The free Arctic Shift archive answers subreddit listings with 8 to 16 hours of lag, and its keyword search returned 4xx.
- Monid, a paid data marketplace with per-call prices, returned a subreddit's newest posts with their text about 20 minutes after posting, and Reddit-wide keyword search.

The first version of this decision chained our page retrieval and Arctic Shift. On 2026-12-18 the owner replaced both with Monid only.

Reddit's Data API terms require a written agreement for commercial use. The owner decided to collect for all users without one. The owner also decided not to bypass bot protection and not to use logged-in user cookies. The owner chose a simple sequential scheduler: 15 minutes is a target, not a guarantee.

## Decision

- **Single path.** The #155 collector is the only path from Reddit into the feed. A per-account feed source reads stored posts only. The old feed sources and the monitor code are removed. The monitor's tables are left untouched and unused.
- **One transport interface** with reasoned failures. One factory builds the production chain, which holds Monid only:
  - subreddit listings through the AnyAPI listing endpoint (newest first, with text, cursor paging, price cap $0.00035 a call);
  - Reddit-wide search through the Litescrape search endpoint ($0.00015 a call, titles only, one page of the newest matches of the last month).
- **Spending cap.** Monid spending is counted per UTC day in a shared table. Above `MONID_DAILY_USD` (default $1) Monid is skipped until the next day. Searches run at most once an hour per channel; listings every cycle.
- **Our page source stays in code, unwired.** It sends ordinary unauthenticated GETs only, reports challenge pages as reason `challenge` and never runs scripts, submits forms or follows redirects. It can rejoin the chain with a one-line change.
- **No silent gaps.**
  - Reads have no page cap and continue while tokens move strictly to older posts.
  - Fetched posts are kept when a later page fails or a token stops progressing.
  - Unfinished intervals are stored per channel with their original bounds and separate progress, and are filled first in every cycle.
  - A source may declare that it lags Reddit. Every interval read from such a source within the last 12 hours is re-read in full on each cycle until it expires. Monid does not lag, so this applies to no production source today.
- **Removal wins.** Deletion markers apply before watermark filtering. Tombstones block re-insertion.
- **Simple scheduling.** One loop collects due products one after another, oldest due first. Every cycle, successful or failed, makes the product due 15 minutes after that cycle started. Long cycles delay the next. Status shows each product's last start and duration. Source health and the one-hour back-off after the first HTTP 429 live in a shared table. Attribution covers each whole cycle.
- **Ordered snapshots.** Feed refreshes are serialized per account and product with an in-process lock.
- **Matching and visibility.** Local matching of phrases and competitors. Best-effort Reddit-wide search. A status command and a live-check command.

## Alternatives

- **Official Reddit API.** This needs a commercial agreement and was excluded by the owner.
- **Arctic Shift (alone or after our pages).** Posts were 8 to 16 hours behind and search failed. Replaced by Monid on 2026-12-18.
- **Our pages first, then Monid.** Our pages returned only challenge pages, so they added delay and complexity without posts.
- **AnyAPI search.** Its cheap routes refused sort-by-new searches; only a $0.0008 route served them.
- **Passing Reddit's challenge.** This circumvents an access-control measure.
- **Keeping the monitor as a separate worker.** Two stores and two rule sets.
- **A bounded, interleaved scheduler** with caps, cursors and per-slice state. It would guarantee the cadence, but each fix added new edge cases, so the owner chose simplicity.
- **A fixed page cap per read.** It would cut off legitimate 30-day backfills. A progress check prevents loops instead.
- **A worker pool.** It breaks shared pacing toward each source. It can be added when the product count needs it.
- **Dropping the monitor tables.** That would destroy configured community selections without an owner decision.

## Consequences

- One store, one rule set and one place to debug Reddit. Replacing a source is a new transport plus a one-line change in the factory.
- Freshness: about 15 minutes per product for listings and about an hour for search when the queue is short.
- Cost: about $0.00032 per listing page and $0.00015 per search. Five communities and eight searches cost about $6 a month per product; a 30-day first backfill of a busy community costs a few tenths of a cent.
- Large first backfills and many products start later cycles later than 15 minutes. The delay shows in the status output. Scaling needs a later change.
- New dependency on a paid third-party service; its key lives in `MONID_API_KEY`. Profile phrases and community names reach Monid. Search posts carry no body text.
- The refresh lock assumes a single server process per database.
- Terms-of-service risk is accepted by owner decision and recorded in the source-access note.
- A Reddit outage no longer stales the whole feed. Alerting waits for the AI On-Call Responder.
- Unused monitor tables remain until an owner-approved purge.
