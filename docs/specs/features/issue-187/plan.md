UI: none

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

## Changes after the fourth review (owner: apply the fixes, then go to Dev)

1. **No page cap.** A read continues while pagination makes progress. A token that repeats, or that does not move strictly to older posts, stops the read. That counts as a failure after pages: posts are kept and a gap opens. A backfill of more than 50 pages completes in its first cycle.
2. **Open ranges keep their original bounds.** Pagination progress is stored separately (`next`). A guarded range is re-read in full from `high` to `low` on every cycle until it expires, so a late post anywhere in it is still found after earlier successful re-checks.
3. **Failed cycles still schedule the next one.** An `unavailable` cycle also sets `due = started + 900`, so a failing product cannot repeat at once or starve others.

## Approach

`discover/reddit_collect.py` (#155) becomes the only path from Reddit into the feed:

- **Scheduler.** A scheduler thread, started by the server when `reddit` is in `--sources`, runs continuously. It always collects the confirmed product whose due time is oldest, waits 2 seconds, and repeats. A product is due 15 minutes after its previous cycle started, whether that cycle succeeded or failed.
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
| `discover/reddit_collect.py` | Open ranges filled first (original bounds plus progress), progress-checked paging with no page cap, deletion before watermark, tombstones, interval-based lag guard, whole-cycle source attribution, cycle start, duration and due time on every cycle, the simple `Scheduler`, read-only `FeedSource`, CLI `status` and `live-check`. `ListingTransport` removed. |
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

`Pages` makes GETs only, follows no redirects, runs no scripts, submits no forms and handles no cookies. It sends only `User-Agent` and `Accept`. Its existing retries and its 2-second pacing stay.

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

`default_transport(db, clock=time.time)` returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain. The scheduler builds a fresh one for every product cycle, so per-instance stops last one cycle. The 429 back-off persists in `Health`.

### Collector storage

All changes are additive in `setup`. Monitor tables are not touched.

- `collected_channels.open TEXT DEFAULT '[]'`: a JSON list of range objects `{"low": float, "high": float, "until": float, "next": float | null}`:
  - `low` and `high` are the original bounds and are never changed by progress. Only merging can widen them.
  - `until` is 0 for a plain gap and the expiry time for a guarded range.
  - `next` is pagination progress: the `before` value at which the current pass resumes. Null means start at `high`.
- `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`: tombstones, pruned at the 30-day floor (after 30 days when `created` is unknown).
- `collected_status` gains `source TEXT`, `started INTEGER` and `duration REAL`.

### Paging rule, shared by head reads and range passes

A read continues while the last page returned a token. Before following a token, it checks progress: the token's epoch must be strictly older than the previous token's epoch (or than the top bound, for the first page), and no token may repeat within the read. A token that fails this check stops the read and counts as a failure after pages: fetched posts are kept and the unread part becomes a gap.

There is no page cap. A backfill with any number of pages completes in one cycle as long as tokens keep moving to older posts.

### Reading one channel: `read_channel(transport, kind, argument, state, now)`

It returns rows, gone IDs, the new watermark, open ranges, the served set and a failed flag.

**1. Range passes first.** For each open range, newest first, a pass reads with `before:<next or high>` down to `low`:

| Pass outcome | Plain gap (`until = 0`) | Guarded range (`until > 0`) |
|---|---|---|
| Reaches `low` | Closed | `next` is reset to null, and the range stays with its original bounds until `until <= now` |
| Fails after pages, or the token stops progressing | `next` = oldest epoch fetched; resumes there next cycle | Same: `next` = oldest epoch fetched |
| Fails on its first request | Unchanged | Unchanged |

So every guarded range is re-read in full on each cycle until it expires. A late post anywhere between `low` and `high` is found even after earlier successful passes.

Ranges with `high` below the 30-day floor are dropped. A guarded range is dropped once `until <= now` and no pass is in progress (`next` is null).

**2. Head read,** from no token down to the stop point (`watermark`, or the 30-day floor on first collection), under the paging rule:

| Head read ends | Result |
|---|---|
| Reaches the stop point, or gets no token | Complete |
| Fails after at least one page, or the token stops progressing | Fetched posts are kept, watermark = newest seen, and a gap `{low: stop, high: oldest fetched, until: 0, next: null}` is added |
| Fails on its first request | The channel fails, and its state is unchanged |

**3. Gone raws** on any page go to the gone IDs, whatever their timestamp, before the watermark filter. Live raws at or below the stop point (or below `low` in a range pass) are skipped without validation.

**4. Lag guard on requested intervals** (`LAG_GUARD = 12 h`). After each successful request that `transport.last_source` reports as `arctic_shift`, in head reads and in plain-gap passes:

- **Top:** the request's `before` value, or `now` without a token.
- **Bottom:** the oldest post returned when the page was full and is continued; otherwise the read's stop point or the range's `low`.
- If the top is newer than `now − LAG_GUARD`, add `{low: bottom, high: top, until: top + LAG_GUARD, next: null}`.

Overlapping or touching ranges merge: minimum `low`, maximum `high`, maximum `until`, `next` = null. Guarded-range passes do not create new guards, because the existing range already covers its interval until expiry.

This is independent of what the archive returned. No guard is added when `last_source` is absent.

**5. Attribution.** After each successful call, add `getattr(transport, "last_source", None) or getattr(transport, "name", "custom")` to the served set.

### `collect(db, account, profile, transport, clock=time.time)`

The signature is unchanged. One call is one whole cycle.

- **Channels** are processed in `channels(profile)` order. For each channel, range passes run first, then the head read. Search channels run only when `getattr(transport, "supports_search", True)`.
- **Failures.**
  - A source failure fails only that channel.
  - If every community channel fails without a page, the cycle writes only status (`unavailable`, `checked`, `started`, `duration` and `due = started + 900`) and logs:

    ```
    LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
    ```

  - Search failures are logged and skipped.
  - A malformed live post fails the cycle with no post writes, but still writes the same `unavailable` status with `due = started + 900` (the existing test still sees no posts and no channels).
- **One transaction on success:**
  - delete the gone IDs and upsert their tombstones;
  - skip tombstoned live posts;
  - merge live posts with their channels;
  - local matching: case-insensitive `(?<!\w)…(?!\w)` for phrases (`phrase:<text>`) and competitor names (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; matched channels are appended without duplicates;
  - update watermarks and open ranges, and prune posts and tombstones by the floor;
  - status `ready`, with `source` set to the comma-joined union of the cycle's served sets, `started` = cycle start, `duration` = end minus start, and `due = started + 900`.
- **Return** `"ready"` or `"unavailable"`. `collect.last_changed` is set.

`cycle()` keeps its due gate.

### `Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, idle=60, gap=2.0)`

`step()`:

1. List the confirmed profiles for `feed.Store.setup_accounts(path)` through `ProfileStore(path, account).get()`.
2. Pick the product with the smallest due time that is not in the future. A product with no status row counts as due at 0.
3. If one is found, run `collect(db, account, profile, transport_factory(db, clock), clock)`, call `on_update(account, product)` when posts changed, and return `gap`.
4. Otherwise return `min(idle, seconds until the next due)`.

`run(stop)` loops `stop.wait(step())`.

Every cycle, successful or failed, sets `due = started + 900`, so no product repeats immediately and no failing product starves others. A long cycle delays the next products.

### `feed.Store.refresh` changes

1. **Account hook.** It calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)`, otherwise `source(product, terms)`.
2. **Lock.** The whole refresh runs under a module-level `threading.Lock` per `(resolved db path, account, product)`, kept in a dict guarded by a lock. A later refresh reads its sources only after the earlier one has written. Single process only.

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

- **Arctic Shift is a third party** with no SLA and an unverified shape. Its search may time out, which is tolerated. Guarded intervals are re-read in full on each cycle for 12 hours. This costs extra requests on busy communities.
- **First backfills of very busy communities** can take many pages in one cycle. That delays other products, which is visible in status by owner decision. A token that stops progressing stops the read, so a broken source cannot cause an endless loop.
- **Phrases reach a third party.** Arctic Shift search receives profile phrases. The source-access note records this.
- **The page source mostly fails with `challenge`.** The per-cycle stop limits it to one challenged request per cycle.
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
| 3 | Scheduler tests with a fake clock. Two accounts are both due: `step()` collects the older due first, then the other, with no opt-in. A product is not collected again before `started + 900`. A slow cycle delays the next product, which is still collected. Each product's consecutive starts are at least 900 seconds apart. `status` shows `started` and `duration`. Failed product: A's cycle is `unavailable`, its `due` becomes `started + 900`, the next `step()` collects B rather than A, and A is not picked again before its due time. |
| 4, 8 | `default_transport` names are exactly `["pages", "arctic_shift"]`. A stub transport works with `collect` and `Scheduler`. |
| 5 | Each of 403, 429, timeout, connection, unreadable and challenge on pages fails over to Arctic Shift in the same call. |
| 6, 7 | The challenge fixture raises `challenge`: one GET, no POST, no body, no `solution` request. `is_challenge` is false for the real listing fixtures. |
| 9 | The first Arctic Shift 429 is exactly one opener request. The next product cycle within the hour sends zero Arctic Shift requests. After the hour it sends again. Pacing sleeps are recorded. |
| 10 | (a) A first backfill over a stub with 60 full pages within 30 days completes in one cycle, reaches the floor, and leaves no open gap. (b) A repeated token, or one that is not older, stops the read: posts are kept and a gap opens. (c) A failed continuation opens a gap that the next cycle fills first. Existing watermark tests stay green. |
| 11, 12 | A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`. A search timeout still gives `ready`. |
| 13, 20 | `ranking` counts with zeros. The `status` JSON has every field. |
| 14 | The same ID from both sources and two channels is stored once. |
| 15 | (a) A gone post with an unchanged timestamp at or below the watermark is deleted. (b) The page fixture with a removed post deletes the stored copy. (c) Page source gone, then a later live Arctic Shift copy, is not re-inserted. (d) The next feed refresh drops it. |
| 16 | No author is stored from Arctic Shift. A deleted author becomes gone. |
| 17 | (a) A post at now − 11 hours appears after one cycle, and `on_update` fires. (b) Mixed lag case: the page head's oldest post is now − 2 hours, and the Arctic Shift continuation returns only posts older than 13 hours (or an empty page). A guarded range with `high = now − 2 h` is kept. A post at now − 5 hours added to the archive later is collected at the start of a later cycle. (c) Late arrival after a successful re-check: cycle 2 re-checks the guarded range successfully and finds nothing new. In cycle 3, a post near the range's `high` appears in the archive and is collected; the range kept its original bounds. The range is dropped only after `until`. (d) An archive-only head with 8-hour lag collects a late-ingested post. |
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
| Attribution | In one `collect` call, pages answer the first community, then a challenge stops pages and Arctic Shift answers the rest: `source` is `pages,arctic_shift`. A second product with a fresh transport answered only by Arctic Shift has `source` = `arctic_shift`. |
| All | `ruff check` and the full unittest run green. The PR lists the removed old-path test cases. |
