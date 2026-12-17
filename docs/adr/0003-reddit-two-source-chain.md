# ADR 0003. Collect Reddit through a fixed two-source chain: own pages, then Arctic Shift

Status: Proposed. Issue #187.

## Context

Discover V1 needs fresh Reddit posts in which people ask for a product. Reddit had three overlapping code paths: a public search.json feed source, the #155 wide collector (not wired), and a server HTML monitor with its own tables. A laptop probe on 2026-12-18 found the following:

- Reddit returns 403 to `.json` and RSS.
- Reddit returns a JavaScript challenge page to HTML listing and search requests.
- The free Arctic Shift archive answers subreddit listings with about 8 hours of lag, but its keyword search timed out.

Reddit's Data API terms require a written agreement for commercial use. The owner decided to collect for all users without one. The owner also decided not to bypass bot protection and not to use logged-in user cookies.

## Decision

- **Single path.** The #155 collector is the only path from Reddit into the feed. A per-account feed source reads stored posts only. The search.json feed source, the HTML feed source and the monitor code are removed. The monitor's tables are left untouched and unused.
- **One transport interface.** Community listing plus optional search, paged newest first, raising reasoned failures. One factory builds the chain in a fixed order: our page retrieval and parser, then the Arctic Shift API. Failover happens per request. Older-page tokens go to Arctic Shift.
- **No challenge bypass.** The page source sends ordinary unauthenticated GETs only. It reports a challenge page as reason `challenge`. It never runs scripts, submits forms or follows redirects.
- **No silent gaps.** Fetched posts are kept when a later page fails. Unfinished ranges are stored per channel and filled on later cycles. Ranges served by the archive are re-read for 12 hours to absorb its lag.
- **Removal wins.** Deletion markers from either source are applied before watermark filtering. Tombstones keep a lagging source from restoring a removed post.
- **Scheduling.** One scheduler thread collects all confirmed products. It serves due products oldest-first, caps each product cycle at 40 requests, shares source pacing within a tick, and counts the 15-minute cadence from cycle start. Source health and the one-hour back-off after the first HTTP 429 live in a shared table.
- **Matching and visibility.** Phrases and competitors are matched locally. Reddit-wide search is best effort. A status command and a live-check command make the collector observable.

## Alternatives

- **Official Reddit API.** This needs a commercial agreement. The owner excluded it from this Issue.
- **Arctic Shift alone.** Simpler, but posts would always be about 8 hours behind.
- **Passing Reddit's challenge** with a script runner or a headless browser. Rejected because it circumvents an access-control measure.
- **Keeping the monitor as a separate worker.** Two stores and two rule sets.
- **Collecting inside the feed refresh.** Sequential accounts and a poll that waits after finishing let one long backfill delay everyone.
- **A worker pool per account.** It breaks shared pacing toward each source. It can be added after V1.
- **Dropping the monitor tables.** That would destroy configured community selections without an owner decision.

## Consequences

- One store, one rule set and one place to debug Reddit. Replacing a source is a new transport plus a one-line change in the factory.
- Freshness: about 15 minutes when Reddit pages answer, about 8 hours through Arctic Shift. Archive stretches are re-read for 12 hours.
- New dependency on a free third-party service with no SLA. Profile phrases reach Arctic Shift through search.
- Single-thread capacity is about 22 products per 15 minutes per source. Beyond that, cycles run late in due order and a worker pool becomes necessary.
- Terms-of-service risk is accepted by owner decision and recorded in the source-access note.
- A Reddit outage no longer stales the whole feed. Alerting waits for the AI On-Call Responder.
- Unused monitor tables remain in existing databases until an owner-approved purge.
