# ADR 0003. Collect Reddit through a fixed two-source chain: own pages, then Arctic Shift

Status: Proposed. Issue #187.

## Context

Discover V1 needs fresh Reddit posts in which people ask for a product. Reddit had three overlapping code paths: a public search.json feed source, the #155 wide collector (not wired), and a server HTML monitor with its own tables. A laptop probe on 2026-12-18 found the following:

- Reddit returns 403 to `.json` and RSS.
- Reddit returns a JavaScript challenge page to HTML listing and search requests.
- The free Arctic Shift archive answers subreddit listings with about 8 hours of lag, but its keyword search timed out.

Reddit's Data API terms require a written agreement for commercial use. The owner decided to collect for all users without one, the way comparable products do. The owner also decided not to bypass bot protection and not to use logged-in user cookies.

## Decision

- The #155 collector is the only path from Reddit into the feed. A per-account feed source reads its stored posts and never raises on a Reddit outage. The search.json feed source, the HTML feed source and the server monitor are removed, and the monitor's tables are dropped.
- The collector reads through one transport interface: community listing plus optional search, paged newest first, raising reasoned failures. One factory builds the chain in a fixed order: our page retrieval and parser first, then the Arctic Shift API. Failover happens per request. Older-page tokens go to Arctic Shift.
- The page source sends ordinary unauthenticated GETs only. It detects a challenge page and reports it as failure reason `challenge`. It never runs scripts, submits forms or follows redirects.
- Phrases and competitors are matched locally against collected posts. Reddit-wide search is best effort.
- Source health (state, failures, back-off after 429) is stored per source and shared across products. It is visible through a status command. A live-check command probes each source on its own.

## Alternatives

- **Official Reddit API first.** This needs a commercial agreement the owner has not pursued. The owner excluded an API slot from this Issue.
- **Arctic Shift alone.** Simpler, but posts would always be about 8 hours behind. The owner chose to try fresh pages first.
- **Passing Reddit's challenge** with a script runner or a headless browser. Rejected because it circumvents an access-control measure, and Reddit litigates against this.
- **Keeping the monitor as a separate worker.** Two stores and two rule sets would keep drifting. The feed would also not see its matches.
- **Running collection in a separate worker thread** instead of inside the feed refresh. This would decouple timing but add a second scheduler. Posts would then reach the feed one refresh later. It can be revisited if refresh latency becomes a problem.

## Consequences

- One store, one rule set and one place to debug Reddit. Replacing a source is a new transport class plus a one-line change in the factory.
- Freshness: about 15 minutes when Reddit pages answer, about 8 hours through Arctic Shift.
- New dependency on a free third-party service with no SLA. Profile phrases reach Arctic Shift through search.
- Terms-of-service risk is accepted by owner decision and recorded in the source-access note.
- A Reddit outage no longer stales the whole feed. Alerting is still missing until the AI On-Call Responder exists.
- First backfills slow down that account's feed refresh.
