UI: none

## Changes after the third review (owner decision: simplify)

- **Spec criterion 3 now reads:** "Collection runs continuously for every confirmed product of every user, without a per-product opt-in. Each product is collected again no sooner than 15 minutes after its previous cycle started. A cycle that takes longer simply delays the next one, and the status command shows each product's last cycle start and duration." 15 minutes is a target. The 12-hour freshness target is unchanged.
- **Scheduler.** One simple loop serves due products one after another, oldest due first. There are no time slices, request or time caps, channel cursors or interleaving.
- **Open ranges** (gaps and archive re-checks) are filled at the start of each product cycle, before the head reads, so they are never postponed. A first 30-day backfill finishes in its first cycle.
- **Source attribution** covers the whole cycle. One cycle is one `collect` call, so there is no cross-slice state.
- **Removed:** the bounds, the channel cursor, `partial` slices, tick budgets and the budget-passing that the bounded scheduler needed.

## Approach

`discover/reddit_collect.py` (#155) becomes the only path from Reddit into the feed:

- **Scheduler.** A scheduler thread, started by the server when `reddit` is in `--sources`, runs continuously. It always collects the confirmed product whose due time is oldest, waits 2 seconds, and repeats. A product is due 15 minutes after its previous cycle started.
- **Two transports.** Each cycle reads through a failover transport with exactly two transports in a fixed order: the Reddit page transport (`reddit_fetch.Pages` + `reddit_html.parse_listing`), then the Arctic Shift transport.
- **Health table.** A shared table holds source health and the one-hour back-off after the first HTTP 429.
- **Feed source.** A per-account feed source only reads stored posts. After a cycle changes posts, the scheduler starts a feed refresh for that account. Refreshes are serialized per account and product.
- **Retired paths.** The old search.json feed source, the HTML feed source and the monitor code are removed. The monitor's tables stay untouched.

## Files and why

| File | Change |
|---|---|
| `discover/reddit_fetch.py` | `Unavailable(reason=...)`. `is_challenge(html)` added. A challenge page raises reason `challenge` and is never returned. Every failure gets a reason. HTTP 429 still raises at once. |
| `discover/reddit_html.py` | `parse_listing(html, include_gone=False)`. With `include_gone=True`, removed or deleted posts come back as `{"id", "gone": True, "posted"}`. The default output is unchanged. |
| `discover/fixtures/reddit_challenge.html`, `discover/fixtures/reddit_listing_gone.html` (new) | Challenge markers; a listing page with one live and one removed post |
| `discover/reddit_sources.py` (new) | `SourceFailure`, `JsonGetter`, `PageTransport`, `ArcticShiftTransport`, `Health`, `Failover` |
| `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json` (new) | Recorded-shape Arctic Shift responses |
| `discover/reddit_collect.py` | Open ranges filled first, deletion before watermark, tombstones, interval-based lag guard, whole-cycle source attribution, cycle start and duration, the simple `Scheduler`, read-only `FeedSource`, CLI `status` and `live-check`. `ListingTransport` removed. |
| `discover/feed.py` | Account hook for `per_account` sources. Per-account-and-product refresh lock. |
| `discover/__main__.py` | Wires `FeedSource`. Starts `Scheduler` when `reddit` is selected, with an `on_update` callback that refreshes that account's feed. |
| `discover/reddit.py` | Remove `search`, `collect`, `html_source` and `BASE`. `Client`, `Unavailable`, `excerpt` and `USER_AGENT` stay unchanged. |
| `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py` | Deleted. The monitor's tables stay untouched. |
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

`Pages` makes GETs only, follows no redirects, runs no scripts, submits no forms and handles no cookies. It sends only `User-Agent` and `Accept`. Its existing retries (three attempts for 5xx and connection errors, none for 4xx) and its 2-second pacing stay.

### `JsonGetter(opener=urlopen, sleep, clock=time.monotonic, min_delay=2.0, timeout=10, jitter)`

- Minimum delay between requests. Only `User-Agent: reddit.USER_AGENT` and `Accept: application/json` are sent.
- HTTP 429 raises `"429"` at once, with no retry. Other 4xx raise `"403"` at once.
- 5xx, a timeout or a connection error gets one retry after `1 + jitter`, then `"connection"` or `"timeout"`.
- Bad JSON is `"unreadable"`.

### `PageTransport(pages=None, parser=reddit_html)`

- `name="pages"`, `supports_search=True`. One `Pages` fetch per call. It parses with `include_gone=True` and returns live and gone raws.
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

- `name="failover"`. `supports_search` is any of the transports'. `last_source` is the source of the last successful call.
- It tries the transports in order, skipping one that is blocked or already stopped in this instance (`challenge`, `403` or `429`). A `before:` token goes straight to `arctic_shift`.
- On failure it calls `health.failed` and logs:

  ```
  LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
  ```

  The log has no community names, phrases, queries, post text or credentials.
- When nothing answers, it raises `SourceFailure("failover", reason)`.

`default_transport(db, clock=time.time)` returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain. The scheduler builds a fresh one for every product cycle, so per-instance stops last one cycle. The one-hour 429 back-off persists in `Health`.

### Collector storage

All changes are additive in `setup`. Monitor tables are not touched.

- `collected_channels.open TEXT DEFAULT '[]'`: a JSON list of `[low, high, recheck_until]`.
- `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`: tombstones, pruned at the 30-day floor (after 30 days when `created` is unknown).
- `collected_status` gains `source TEXT`, `started INTEGER` and `duration REAL`.

### Reading one channel: `read_channel(transport, kind, argument, state, now)`

It returns rows, gone IDs, the new watermark, open ranges, the served set and a failed flag.

**1. Fill open ranges first,** newest first, with `before:<high>` down to `low`. Progress lowers `high`. A range closes when it reaches `low` and `recheck_until <= now`. Ranges below the floor are dropped. A failure leaves the range as it is.

**2. Head read,** from no token down to the stop point (`watermark`, or the 30-day floor on first collection). It reads until it reaches the stop point or gets no token. The old 15-page and 3-page limits are replaced by a safety cap of 50 pages per read, which guards against a looping token.

| Head read ends | Result |
|---|---|
| Fails after at least one page, or hits the safety cap | Fetched posts are kept, watermark = newest seen, and `[stop, oldest fetched, 0]` is added to open |
| Fails on its first request | The channel fails, and its state is unchanged |

**3. Gone raws** on any page go to the gone IDs, whatever their timestamp, before the watermark filter. Live raws at or below the stop point are skipped without validation.

**4. Lag guard on requested intervals** (`LAG_GUARD = 12 h`). After each successful request that `transport.last_source` reports as `arctic_shift`:

- **Top:** the request's `before` value, or `now` without a token.
- **Bottom:** the oldest post returned when the page was full and is continued; otherwise the read's stop point or the range's `low`.
- If the top is newer than `now − LAG_GUARD`, add or merge `[bottom, top, top + LAG_GUARD]`.

This is independent of what the archive returned. No guard is added for fakes without `last_source`.

**5. Attribution.** After each successful call, add `getattr(transport, "last_source", None) or getattr(transport, "name", "custom")` to the served set.

### `collect(db, account, profile, transport, clock=time.time)`

The signature is unchanged. One call is one whole cycle.

- **Channels** are processed in `channels(profile)` order. For each channel, open ranges are filled first, then the head read runs. Search channels run only when `getattr(transport, "supports_search", True)`.
- **Failures.**
  - A source failure fails only that channel.
  - If every community channel fails without a page, the cycle writes only status (`unavailable`, `started`, `duration`) and logs:

    ```
    LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
    ```

  - Search failures are logged and skipped.
  - A malformed live post above the stop point fails the cycle with no post writes (existing test).
- **One transaction:**
  - delete the gone IDs and upsert their tombstones;
  - skip tombstoned live posts;
  - merge live posts with their channels;
  - local matching: case-insensitive `(?<!\w)…(?!\w)` for phrases (`phrase:<text>`) and competitor names (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; matched channels are appended without duplicates;
  - update watermarks and open ranges, and prune posts and tombstones by the floor;
  - status `ready`, with `source` set to the comma-joined union of the cycle's served sets, `started` = cycle start, `duration` = `clock()` at the end minus start, and `due = started + 900`.
- **Return.** `"ready"` or `"unavailable"`. `collect.last_changed` is set.

`cycle()` keeps its due gate (`clock() < due` means the stored state is returned).

**Existing tests** call `collect` with a constant clock and stay valid.

### `Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, wait=None, idle=60, gap=2.0)`

`run(stop)` loops:

1. List the confirmed profiles for `feed.Store.setup_accounts(path)` through `ProfileStore(path, account).get()`.
2. Pick the product with the smallest due time that is not in the future. A product with no status row counts as due at 0.
3. If there is none, `stop.wait(min(idle, seconds until the next due))` and go back to step 1.
4. Otherwise run `collect(db, account, profile, transport_factory(db, clock), clock)`, call `on_update(account, product)` when posts changed, `stop.wait(gap)`, and go back to step 1.

`step()` runs one iteration, for tests.

A long cycle simply delays the next products. Each product is collected again no sooner than 15 minutes after its previous start. The 2-second gap keeps per-source pacing across consecutive cycles.

### `feed.Store.refresh` changes

1. **Account hook.** It calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)`, otherwise `source(product, terms)`.
2. **Lock.** The whole refresh runs under a module-level `threading.Lock` per `(resolved db path, account, product)`, kept in a dict guarded by a lock. A later refresh reads its sources only after the earlier one has written. This covers a single process only, as noted in ADR 0003.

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

- `status --db PATH` prints `{"sources": Health.rows(), "products": [{account, product, state, started, duration, checked, success, due, source, watermarks, open, ranking}]}`. `ranking` lists matched posts per profile community over 7 days, zeros included, sorted by matches descending, then by name.
- `live-check --community NAME --query TEXT` builds each transport on its own, with no database. It prints four JSON lines `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}` and always exits 0.
- `once`, `show` and `counts` stay. `once` uses `default_transport`.

## Risks and edge cases

- **Arctic Shift is a third party** with no SLA and an unverified shape. Its search may time out, which is tolerated. Guarded intervals are re-read for 12 hours.
- **Phrases reach a third party.** Arctic Shift search receives profile phrases. The source-access note records this.
- **The page source mostly fails with `challenge`.** The per-cycle stop limits it to one challenged request per cycle.
- **Long first backfills or many products delay other products' cycles.** By owner decision, the status command shows each product's start and duration, so this is visible. A worker pool is outside V1.
- **Tombstones hide a post for 30 days.** Removal wins.
- **The refresh lock is per process.** One server process per database.
- **Old monitor tables** stay unused until an owner-approved purge.
- **Terms of service.** By owner decision, collection runs without Reddit's agreement (ADR 0003, source-access note).

## Verification by criterion

All automated checks use fake openers, fake clocks and recorded fixtures, with no network.

| # | Check |
|---|---|
| 1 | `SOURCES["reddit"]` is a `FeedSource`. The old functions are gone. Feed items come only from stored collector posts. |
| 2 | The monitor files are gone and `discover.reddit_monitor` cannot be imported. A pre-existing `reddit_products` row is unchanged after `setup` and scheduler steps. |
| 3 | Scheduler tests with a fake clock. Two accounts are both due: `step()` collects the older due first, then the other, with no opt-in. A product is not collected again before `started + 900`. A cycle made slow by fake request time delays the next product's start; that product is still collected afterwards, and its next start is at least 900 seconds after its previous one. `status` shows `started` and `duration` per product. |
| 4, 8 | `default_transport` names are exactly `["pages", "arctic_shift"]`. A stub transport works with `collect` and `Scheduler`. |
| 5 | Each of 403, 429, timeout, connection, unreadable and challenge on pages fails over to Arctic Shift in the same call. |
| 6, 7 | The challenge fixture raises `challenge`: one GET, no POST, no body, no `solution` request. `is_challenge` is false for the real listing fixtures. |
| 9 | The first Arctic Shift 429 is exactly one opener request. The next product cycle within the hour sends zero Arctic Shift requests. After the hour it sends again. Pacing sleeps are recorded. |
| 10 | The first cycle backfills to the 30-day floor. Existing watermark tests stay green. A failed continuation opens a range, which the next cycle fills first. |
| 11, 12 | A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`. A search timeout still gives `ready`. |
| 13, 20 | `ranking` counts with zeros. The `status` JSON has every field. |
| 14 | The same ID from both sources and two channels is stored once. |
| 15 | (a) A gone post with an unchanged timestamp at or below the watermark is deleted. (b) The page fixture with a removed post deletes the stored copy. (c) Page source gone, then a later live Arctic Shift copy, is not re-inserted. (d) The next feed refresh drops it. |
| 16 | No author is stored from Arctic Shift. A deleted author becomes gone. |
| 17 | (a) A post at now − 11 hours appears after one cycle, and `on_update` fires. (b) Mixed lag case: the page head's oldest post is now − 2 hours, and the Arctic Shift continuation returns only posts older than 13 hours (or an empty page). The range `[stop, now − 2 h, …]` stays open. A post at now − 5 hours added to the archive later is collected at the start of the next cycle. The range closes after `recheck_until`. (c) An archive-only head with 8-hour lag collects a late-ingested post. |
| 18 | When both sources fail, stored posts remain, `FeedSource` returns them, and an HN stub refresh stays `ready`. |
| 19 | `assertLogs("discover.reddit")`: source, reason and `at=` are present; no community, phrase, query or post text. |
| 21 | `live-check` with fake openers prints four lines (including `challenge`) and creates no database. |
| 22 | The new test files cover each listed case. |
| 23 | No `Cookie` and no `Authorization` headers from `Pages` or `JsonGetter`. |
| 24 | `platform == "Reddit"`. URLs start `https://www.reddit.com/r/`. No UI files change. |
| 25 | A decision on `reddit:a1` survives a refresh through `FeedSource`. |
| 26 | The orchestrator attaches the laptop `live-check` output. |
| 27 | Review of the source-access note and README. The orchestrator writes the HANDOFF row. |
| Snapshot ordering | Deterministic overlap test. Refresh 1's source returns v1 and blocks on an `Event`. Refresh 2 runs in another thread with v2. Release refresh 1. The final items are v2, and refresh 2's source started after refresh 1 wrote. |
| Attribution | In one `collect` call, pages answer the first community, then a challenge stops pages and Arctic Shift answers the rest: status `source` is `pages,arctic_shift`. A second product, collected next with a fresh transport where only Arctic Shift answers, has `source` = `arctic_shift`. |
| All | `ruff check` and the full unittest run green. The PR lists the removed old-path test cases. |
