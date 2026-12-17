UI: none

## Changes after the reviewer's second BLOCK

1. **Lag guard.** It now protects the interval that was requested from Arctic Shift, not the timestamps that came back. A mixed page-then-archive read whose archive page returns only older posts, or nothing, still leaves the gap open for a 12-hour re-check.
2. **Scheduling.** Each product cycle is bounded by both time (45 seconds) and requests (40). A product that hits either bound saves a channel cursor and goes back into the queue behind the other due products, so products interleave. Its 15-minute cadence counts from the start of the full cycle.
3. **Concurrent feed refreshes.** `Store.refresh` is serialized per account and product with an in-process lock. A delayed refresh can no longer overwrite a newer snapshot.
4. **Source attribution.** `collect` records the sources that answered within that product's own cycle. The shared `Failover` keeps only pacing, per-tick stops and health.

## Approach

`discover/reddit_collect.py` (#155) becomes the only path from Reddit into the feed:

- **Scheduler.** A scheduler thread, started by the server when `reddit` is in `--sources`, collects every confirmed product of every account on a 15-minute cadence. It interleaves products in bounded slices.
- **Two transports.** It reads through a failover transport with exactly two transports in a fixed order: the Reddit page transport (`reddit_fetch.Pages` + `reddit_html.parse_listing`), then the Arctic Shift transport.
- **Health table.** A shared table holds source health and the one-hour back-off after the first HTTP 429.
- **Feed source.** A per-account feed source only reads stored posts. After a cycle changes a product's posts, the scheduler starts a feed refresh for that account. Refreshes are serialized per account and product.
- **Retired paths.** The old search.json feed source, the HTML feed source and the monitor code are removed. The monitor's tables are left untouched.

## Files and why

| File | Change |
|---|---|
| `discover/reddit_fetch.py` | `Unavailable(reason=...)`. `is_challenge(html)` added. A challenge page raises reason `challenge` and is never returned. Every failure gets a reason. HTTP 429 still raises at once. |
| `discover/reddit_html.py` | `parse_listing(html, include_gone=False)`. With `include_gone=True`, removed or deleted posts come back as `{"id", "gone": True, "posted"}`. The default output is unchanged. |
| `discover/fixtures/reddit_challenge.html`, `discover/fixtures/reddit_listing_gone.html` (new) | Challenge markers; a listing page with one live and one removed post |
| `discover/reddit_sources.py` (new) | `SourceFailure`, `JsonGetter`, `PageTransport`, `ArcticShiftTransport`, `Health`, `Failover` |
| `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json` (new) | Recorded-shape Arctic Shift responses |
| `discover/reddit_collect.py` | Deletion before watermark, tombstones, open ranges with an interval-based lag guard, time and request bounds with a channel cursor, per-cycle source attribution, `Scheduler`, read-only `FeedSource`, CLI `status` and `live-check`. `ListingTransport` removed. |
| `discover/feed.py` | Account hook for `per_account` sources. Per-account-and-product refresh lock. |
| `discover/__main__.py` | Wires `FeedSource`. Starts `Scheduler` when `reddit` is selected, with an `on_update` callback that refreshes that account's feed. |
| `discover/reddit.py` | Remove `search`, `collect`, `html_source` and `BASE`. `Client`, `Unavailable`, `excerpt` and `USER_AGENT` stay unchanged. |
| `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py` | Deleted. The monitor's tables are left untouched. |
| Existing tests (old path only) | In `test_reddit.py`, remove the `search`, `collect` and `html_source` cases. In `test_reddit_html.py`, remove the `html_source` case. In `test_reddit_collect.py`, remove `ListingTransportTests`. The PR lists them. |
| Docs | `docs/product/source-access/reddit-api.md`, `discover/README.md`, `discover/reddit_fetch.md`. The orchestrator updates the HANDOFF row. |

## Shared interfaces

### Raw post contract

Transports return lists of dicts, newest first, in one of two forms:

- **Live:** `id` (`[0-9a-z]{1,16}`), `title`, `selftext`, `subreddit` (`\w{1,32}`), `permalink` (starts with `/r/`), `created_utc` (float), `removed_by_category` (None).
- **Gone:** `id`, `removed_by_category` (non-empty str), `created_utc` (float or None).

There is never an `author` key. Any other shape is `"unreadable"`. Paging token: `"before:<int epoch>"`.

### Failures

`REASONS = ("403", "429", "timeout", "connection", "unreadable", "challenge")`

`SourceFailure(reddit.Unavailable)` takes `(source, reason, message="")`. A non-challenge listing page with zero items is `"unreadable"`.

### `reddit_fetch.is_challenge(html)`

True when the page has no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a form with an input named `solution`.

`Pages` makes GETs only, follows no redirects, runs no scripts, submits no forms and handles no cookies. It sends only `User-Agent` and `Accept`.

### `JsonGetter(opener=urlopen, sleep, clock=time.monotonic, min_delay=2.0, timeout=10, jitter)`

- Minimum delay between requests. Only `User-Agent: reddit.USER_AGENT` and `Accept: application/json` are sent.
- HTTP 429 raises `"429"` at once, with no retry. Other 4xx raise `"403"` at once.
- 5xx, a timeout or a connection error gets one retry after `1 + jitter`, then `"connection"` or `"timeout"`.
- Bad JSON is `"unreadable"`.

### `PageTransport(pages=None, parser=reddit_html)`

- `name="pages"`, `supports_search=True`. One GET per call. It parses with `include_gone=True` and returns live and gone raws.
- `community` returns `"before:<oldest live created>"`, or None when there are no live posts. `search` always returns None.
- After `challenge`, `403` or `429`, the instance fails every later call without sending a request.

### `ArcticShiftTransport(getter=None)`

- `name="arctic_shift"`, `supports_search=True`.
- Base `https://arctic-shift.photon-reddit.com/api/posts/search`. Community: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`. Search: `query=<q>&limit=100&sort=desc[&before=<epoch>]`. Dev confirms the parameter names against the public API documentation.
- Returns `"before:<oldest>"` only when it got 100 posts.
- Gone detection: `removed_by_category`, a `[removed]` or `[deleted]` title or body, or a `[deleted]` author. Author values are never copied.

### `Health(db, clock)`

Table `collected_sources(source PRIMARY KEY, state, success, failure, reason, failures, backoff_until)`.

Methods: `setup`, `blocked`, `ok`, `failed` and `rows`. A `"429"` sets `backoff_until = now + 3600`.

### `Failover(transports, health, clock)`

- `name="failover"`. `supports_search` is any of the transports'. It keeps `requests` (requests actually sent) and `last_source` (the source of the last successful call).
- It tries the transports in order. It skips one that is blocked or already stopped in this instance (`challenge`, `403` or `429`). A `before:` token goes straight to `arctic_shift`.
- On failure it calls `health.failed` and logs:

  ```
  LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
  ```

  The log has no community names, phrases, queries, post text or credentials.
- When nothing answers, it raises `SourceFailure("failover", reason)`.
- It holds no per-product state. One instance per scheduler tick shares pacing and stops across products.

### Collector storage

All changes are additive in `setup`. Monitor tables are not touched.

- `collected_channels.open TEXT DEFAULT '[]'`: a JSON list of `[low, high, recheck_until]`.
- `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`: tombstones, pruned at the 30-day floor (after 30 days when `created` is unknown).
- `collected_status` gains `source TEXT`, `cursor INTEGER DEFAULT 0` and `started INTEGER`.

### Reading one channel: `read_channel(transport, kind, argument, state, now, budget)`

It returns rows, gone IDs, the new watermark, open ranges, the set of sources that served it, and a failed flag.

**1. Gone raws first.** Every gone raw on any page goes to the gone IDs, whatever its timestamp, before the watermark filter. Live raws at or below the stop point are skipped without validation.

**2. Head read**, down to the stop point (`watermark`, or the 30-day floor on first collection):

| Head read ends | Result |
|---|---|
| Reaches the stop point, or a page returns no token | Complete |
| Fails after at least one page, or the budget runs out | Fetched posts are kept, watermark = newest seen, and `[stop, oldest fetched, 0]` is added to open |
| Fails on the first request | The channel fails, and its state is unchanged |

**3. Fill open ranges** newest first with `before:<high>` down to `low`, within the budget. Progress lowers `high`. A range closes when it reaches `low` and `recheck_until <= now`. Ranges below the floor are dropped.

**4. Lag guard on requested intervals** (`LAG_GUARD = 12 h`). After every request that `transport.last_source` reports as `arctic_shift`, the interval it was asked to cover is defined as follows:

- **Top:** the request's `before` value, or `now` for a request without a token.
- **Bottom:** the oldest post returned when the page was full and is continued. Otherwise (the page was short or empty, or this was the last page read) it is the read's stop point or the range's `low`.

If the top is newer than `now − LAG_GUARD`, `[bottom, top, top + LAG_GUARD]` is added to open, or merged with an overlapping range. This depends only on the requested bounds, so an archive page that returns only older posts, or nothing, still leaves the gap open.

For plain test fakes without `last_source`, no guard is added.

**5. Source attribution.** After each successful call, `getattr(transport, "last_source", getattr(transport, "name", "custom"))` is added to the channel's served set.

### `collect(db, account, profile, transport, clock, max_requests=40, max_seconds=45)`

The signature is backward compatible.

- **Channel order.** Channels are processed in `channels(profile)` order, starting at `collected_status.cursor`. Search channels run only when `getattr(transport, "supports_search", True)`.
- **Bounds.** Before each request, check `transport.requests` (or counted calls) against `max_requests`, and `clock() − slice_start` against `max_seconds`. When either bound is reached, the slice ends with `capped`. The cursor is saved at the first unprocessed channel and the pass continues in the next slice. Open ranges are filled after all channels of a pass are processed, within the remaining bounds.
- **Failures.**
  - A source failure fails only that channel.
  - If every community channel processed in the slice fails without a page, the slice writes status `unavailable` only and logs:

    ```
    LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
    ```

  - Search failures are logged and skipped.
  - A malformed live post above the stop point fails the slice with no writes (existing test).
- **One transaction per slice:**
  - delete the gone IDs and upsert their tombstones;
  - skip live posts that have a tombstone;
  - merge live posts with their channels;
  - local matching: case-insensitive `(?<!\w)…(?!\w)` for phrases (`phrase:<text>`) and competitor names (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; matched channels are appended without duplicates;
  - update watermarks and open ranges, and prune by the floor;
  - set `collected_status.source` to the comma-joined union of this slice's served sets.
- **Due time.**
  - `started` is set when a pass begins at cursor 0.
  - A completed pass sets `cursor = 0` and `due = started + 900`.
  - A capped slice sets `due = now`, which puts it behind products that were due earlier.
- **Return.** `"ready"`, `"unavailable"` or `"partial"` (capped). `collect.last_changed` is set for the scheduler.

**Existing tests.** They call `collect` with a constant clock and few calls, so they never hit a bound and keep their behavior.

### `Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, tick=60, tick_seconds=50)`

- `run(stop)` loops `tick_once()` and `stop.wait(tick)`.
- `tick_once()`:
  - builds one transport for the tick;
  - repeatedly picks the confirmed product with the smallest `due <= now` (no status row means due 0);
  - runs one bounded `collect` slice for it;
  - stops picking when `clock() − tick_start >= tick_seconds` or nothing is due;
  - calls `on_update(account, product)` when posts changed.
- **Interleaving.** A slice lasts at most 45 seconds plus one request timeout, and a capped product is re-queued behind earlier-due products. So a due product waits at most one slice per product ahead of it.

**Capacity.** With incremental passes of about 20 requests at 2 seconds each, one source serves about 20 products per 15 minutes. Beyond that, starts are late in due order but never skipped. This limit is in ADR 0003.

### `feed.Store.refresh` changes

1. **Account hook.** It calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)`. Other sources are called as `source(product, terms)`.
2. **Lock.** The whole refresh, from reading terms through writing the snapshot and running the scorer, runs under a module-level `threading.Lock` per `(resolved db path, account, product)`, kept in a dict guarded by a lock. A refresh that starts later always reads its sources after the earlier one has written, so no older snapshot overwrites a newer one. The server is a single process. Multi-process deployment is out of scope and is noted in ADR 0003.

### `FeedSource(path)`

- `per_account = True`. It returns `[]` without a confirmed profile for that product.
- Otherwise it reads `posts()` with no network and returns items with:
  - `platform="Reddit"`;
  - a reddit.com `url`;
  - `intent=feed.classify(title + " " + excerpt)`;
  - `matched_terms` from the phrase and competitor channels;
  - `channels`, `productId`, `community`, `posted`, `excerpt`;
  - IDs `reddit:<id>`.
- It never raises for source failures.

### Wiring (`discover/__main__.py`)

- `SOURCES["reddit"] = FeedSource(args.db)`.
- When `reddit` is selected, it starts a daemon thread for `Scheduler(args.db, on_update=refresh_one).run(stop)`. `refresh_one` starts a daemon thread for `Store(args.db, account=a).refresh(p, **options)`.
- The `--sources` default stays `hn`.

### CLI (`python -m discover.reddit_collect`)

- `status --db PATH` prints `{"sources": Health.rows(), "products": [{account, product, state, checked, success, source, cursor, watermarks, open, ranking}]}`. `ranking` lists matched posts per profile community over 7 days, zeros included, sorted by matches descending, then by name.
- `live-check --community NAME --query TEXT` builds each transport on its own, with no database. It prints four JSON lines `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}` and always exits 0.
- `once`, `show` and `counts` stay. `once` uses `default_transport`.

## Risks and edge cases

- **Arctic Shift is a third party** with no SLA and an unverified shape. Its search may time out, which is tolerated. Guarded ranges cost re-reads for 12 hours on busy communities, within the bounds.
- **Phrases reach a third party.** Arctic Shift search receives profile phrases. The source-access note records this.
- **The page source mostly fails with `challenge`.** The once-per-tick stop limits requests.
- **Tombstones hide a post for 30 days.** Removal wins.
- **Single scheduler thread.** About 20 products per 15 minutes. Beyond that, starts are late but never skipped.
- **The refresh lock is per process.** Running several server processes on one database would need a database-level guard (out of V1).
- **Old monitor tables** stay unused until an owner-approved purge.
- **Terms of service.** By owner decision, collection runs without Reddit's agreement (ADR 0003, source-access note).

## Verification by criterion

All automated checks use fake openers, fake clocks and recorded fixtures, with no network.

| # | Check |
|---|---|
| 1 | `SOURCES["reddit"]` is a `FeedSource`. The old functions are gone. Feed items come only from stored collector posts. |
| 2 | The monitor files are gone and `discover.reddit_monitor` cannot be imported. A pre-existing `reddit_products` row is unchanged after `setup` and scheduler ticks. |
| 3 | Scheduler tests with a fake clock where each request takes 30 seconds. A (backfill) and B (incremental) are both due at t=0. Recorded collection start times: A's slice starts at 0 and ends by 45 seconds plus one request. B starts before t=90. A resumes after B. Over ticks spanning 2,000 seconds, B's starts are at most 900 seconds plus one tick plus one slice apart. A capped product never delays another by more than one slice. A tick within B's due time makes no B requests. |
| 4, 8 | `default_transport` names are exactly `["pages", "arctic_shift"]`. A stub transport works with `collect` and `Scheduler`. |
| 5 | Each of 403, 429, timeout, connection, unreadable and challenge on pages fails over to Arctic Shift in the same call. |
| 6, 7 | The challenge fixture raises `challenge`: one GET, no POST, no body, no `solution` request. `is_challenge` is false for the real listing fixtures. |
| 9 | The first Arctic Shift 429 counts as exactly one opener request. The next tick within the hour sends zero Arctic Shift requests. After the hour it sends again. Pacing sleeps are recorded. |
| 10 | A first backfill hit by the bounds reaches the floor over later slices through the cursor and open ranges. Existing watermark tests stay green. |
| 11, 12 | A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`. A search timeout still gives `ready`. |
| 13, 20 | `ranking` counts with zeros. The `status` JSON has every field. |
| 14 | The same ID from both sources and two channels is stored once. |
| 15 | (a) A gone post with an unchanged timestamp at or below the watermark is deleted. (b) The page fixture with a removed post deletes the stored copy. (c) Page source gone, then a later live Arctic Shift copy, is not re-inserted. (d) The next feed refresh drops it. |
| 16 | No author is stored from Arctic Shift. A deleted author becomes gone. |
| 17 | (a) A post at now − 11 hours appears after one pass, and `on_update` fires. (b) The page head succeeds, the Arctic Shift continuation fails, page posts are kept and a range is opened, and it is filled next cycle. (c) Mixed case: the page head's oldest post is now − 2 hours, and the Arctic Shift continuation returns only posts older than 13 hours, or an empty page. The range `[stop, now − 2 h, …]` stays open. A post at now − 5 hours that enters the archive one cycle later is collected. The range closes after `recheck_until`. (d) Archive-only head with 8-hour lag: a late-ingested post is collected. |
| 18 | When both sources fail, stored posts remain, `FeedSource` returns them, and an HN stub refresh stays `ready`. |
| 19 | `assertLogs("discover.reddit")`: source, reason and `at=` are present; no community, phrase, query or post text. |
| 21 | `live-check` with fake openers prints four lines (including `challenge`) and creates no database. |
| 22 | The new test files cover each listed case. |
| 23 | No `Cookie` and no `Authorization` headers from `Pages` or `JsonGetter`. |
| 24 | `platform == "Reddit"`. URLs start `https://www.reddit.com/r/`. No UI files change. |
| 25 | A decision on `reddit:a1` survives a refresh through `FeedSource`. |
| 26 | The orchestrator attaches the laptop `live-check` output. |
| 27 | Review of the source-access note and README. The orchestrator writes the HANDOFF row. |
| Snapshot ordering (blocker 3) | Deterministic overlap test. Refresh 1's source returns snapshot v1 and blocks on an `Event`. Refresh 2 starts in another thread with a source returning v2. Refresh 1 is then released. The final stored items are v2, and refresh 2's source call started only after refresh 1 wrote. |
| Attribution (blocker 4) | In one tick, account A is served by pages. Account B's page request is challenged, which stops pages for the tick, and Arctic Shift serves B. Status `source` is `pages` for A and `arctic_shift` for B. |
| All | `ruff check` and the full unittest run green. The PR lists the removed old-path test cases. |
