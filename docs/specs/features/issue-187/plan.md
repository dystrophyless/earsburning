UI: none

## Changes after the reviewer's first BLOCK

1. **Deletions.** Deletion markers are now carried from both sources, including the page parser. They are processed before the watermark filter, and a tombstone stops a lagging source from bringing a removed post back.
2. **Partial reads.** Posts fetched before a failure are kept. Unfinished ranges are tracked per channel and filled on later cycles. Ranges served by the lagging archive stay open for a 12-hour re-check.
3. **HTTP 429.** Arctic Shift uses its own small JSON getter, which never retries a 429. The first 429 reaches `Health`, and the one-hour back-off starts at once.
4. **Scheduling.** Collection moves out of the feed refresh into one scheduler thread. It ticks every minute, serves due products oldest-first, caps requests per product cycle and shares source pacing. The next due time counts from the start of a cycle.
5. **Old monitor tables.** They are left untouched. Nothing reads or writes them after retirement.

## Approach

`discover/reddit_collect.py` (#155) becomes the only path from Reddit into the feed:

- **Scheduler.** A Reddit scheduler thread, started by the server when `reddit` is in `--sources`, collects every confirmed product of every account on a 15-minute cadence.
- **Two transports.** It reads through a failover transport that wraps exactly two transports in a fixed order: a Reddit page transport (`reddit_fetch.Pages` + `reddit_html.parse_listing`), then an Arctic Shift transport.
- **Health table.** A new table, shared by all products, records source health and the back-off after HTTP 429.
- **Local matching.** Phrases and competitors are matched against collected posts. Reddit-wide search is best effort.
- **Feed source.** A per-account feed source only reads stored posts, so it is fast and never fails because of Reddit. After a cycle that changed a product's posts, the scheduler starts that account's feed refresh in a daemon thread, so new posts reach the feed within the same collection cycle.
- **Retired paths.** The old search.json feed source, the HTML feed source and the server monitor code are removed.
- **Commands.** The collector CLI gains a status command and a live-check command.

## Files and why

| File | Change |
|---|---|
| `discover/reddit_fetch.py` | `Unavailable(reason=...)`. `is_challenge(html)` added. `_get` raises reason `challenge` instead of returning a challenge page and gives reasons for every failure. HTTP 429 already raises at once without a retry, and that stays. Existing messages and behavior stay. |
| `discover/reddit_html.py` | `parse_listing(html, include_gone=False)`. With `include_gone=True` it also returns removed or deleted posts as `{"id": "reddit:<id>", "gone": True, "posted": <iso or None>}` instead of dropping them. The default output is unchanged. |
| `discover/fixtures/reddit_challenge.html` (new) | Reconstructed challenge markers, no posts and no copied script |
| `discover/fixtures/reddit_listing_gone.html` (new) | Listing page with one live and one removed `shreddit-post` |
| `discover/reddit_sources.py` (new) | `SourceFailure`, `JsonGetter`, `PageTransport`, `ArcticShiftTransport`, `Health`, `Failover`, logger `discover.reddit` |
| `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json` (new) | Recorded-shape Arctic Shift responses |
| `discover/reddit_collect.py` | Deletion before watermark, tombstones, open ranges, lag guard, per-cycle request budget, `Scheduler`, read-only `FeedSource`, CLI `status` and `live-check`. `ListingTransport` removed. |
| `discover/feed.py` | `Store.refresh` passes `account=` to sources with `per_account = True` |
| `discover/__main__.py` | `SOURCES["reddit"] = FeedSource(db)`. Starts `Scheduler` in a daemon thread when `reddit` is selected, with an `on_update` callback that refreshes that account's feed. |
| `discover/reddit.py` | Remove `search`, `collect`, `html_source` and `BASE`. `Client`, `Unavailable`, `excerpt` and `USER_AGENT` stay unchanged. |
| `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py` | Deleted. The monitor's tables in existing databases stay untouched. |
| Existing tests (old path only) | In `test_reddit.py`, remove the cases that call `search`, `collect` or `html_source`. In `test_reddit_html.py`, remove the `html_source` case. In `test_reddit_collect.py`, remove `ListingTransportTests`. The PR lists each removed case. |
| Docs | `docs/product/source-access/reddit-api.md`, `discover/README.md`, `discover/reddit_fetch.md`. The orchestrator updates `docs/HANDOFF.md` at delivery. |

## Shared interfaces

### Raw post contract

Transports return lists of dicts, newest first, in one of two forms:

- **Live post:** `id` (`[0-9a-z]{1,16}`), `title` (str), `selftext` (str), `subreddit` (`\w{1,32}`), `permalink` (starts with `/r/`), `created_utc` (float), `removed_by_category` (None).
- **Gone post:** `id`, `removed_by_category` (non-empty str), `created_utc` (float or None).

Rules:

- There is never an `author` key. A deleted author becomes a gone post.
- Any other shape makes the whole response `"unreadable"`.
- Paging token: `"before:<int epoch>"`.

### Failures

`REASONS = ("403", "429", "timeout", "connection", "unreadable", "challenge")`

`SourceFailure(reddit.Unavailable)` takes `(source, reason, message="")` and has the attributes `.source` and `.reason`. A non-challenge listing page that parses to zero items is `"unreadable"`.

### `reddit_fetch.is_challenge(html) -> bool`

True when the page has no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a form with an input named `solution`.

`Pages` makes GETs only, follows no redirects, executes no scripts, submits no forms and handles no cookies. It sends only `User-Agent` and `Accept`.

### `JsonGetter(opener=urlopen, sleep=time.sleep, clock=time.monotonic, min_delay=2.0, timeout=10)`

`get(url) -> object`.

- It keeps a minimum delay between requests and sends only `User-Agent: reddit.USER_AGENT` and `Accept: application/json`.
- An HTTP 429 or other 4xx raises `SourceFailure` at once, with no retry: reason `"429"` or `"403"`.
- A 5xx, a timeout or a connection error gets exactly one retry after `1 + jitter` seconds. If it fails again: `"connection"` or `"timeout"`.
- Bad JSON is `"unreadable"`.

### `PageTransport(pages=None, parser=reddit_html)`

- `name="pages"`, `supports_search=True`. Each call is one GET.
- It parses with `include_gone=True` and converts each item to a raw dict:
  - live items: strip the `reddit:` prefix, take `permalink` from the URL, `created_utc` from `posted`, and `selftext` from the excerpt;
  - gone items become gone raws.
- `community` returns `"before:<oldest live created>"` when the page had live posts, otherwise None. `search` always returns None.
- After a `"challenge"`, `"403"` or `"429"`, the instance raises the same failure for every later call without sending a request.

### `ArcticShiftTransport(getter=None)`

- `name="arctic_shift"`, `supports_search=True`.
- Base `https://arctic-shift.photon-reddit.com/api/posts/search`. Community: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`. Search: `query=<q>&limit=100&sort=desc[&before=<epoch>]`. Dev confirms the parameter names against the public API documentation.
- Reads `{"data": [...]}`. Returns `"before:<oldest>"` only when it got 100 posts.
- `removed_by_category`, or a title or body of `[removed]` or `[deleted]`, or an author of `[deleted]` produce a gone raw. Author values are never copied.

### `Health(db, clock=time.time)`

Table `collected_sources(source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER, reason TEXT, failures INTEGER, backoff_until INTEGER)`.

Methods: `setup()`, `blocked(source)`, `ok(source)`, `failed(source, reason)` and `rows()`. A failure with reason `"429"` sets `backoff_until = now + 3600`.

### `Failover(transports, health, clock=time.time)`

- `name="failover"`. `supports_search` is any of the transports'. It keeps `answered: set[str]`, `requests: int` and `last_source`.
- It tries the transports in order. It skips a source that is blocked, or that already failed in this instance with `"challenge"`, `"403"` or `"429"`.
- A `before:` token goes straight to `arctic_shift`.
- Each failure is logged:

  ```
  LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
  ```

  The log never includes community names, phrases, queries, post text or credentials.
- When nothing answers, it raises `SourceFailure("failover", last_reason)`.
- The scheduler creates one `Failover` per tick and shares it across all products in that tick. So pacing and the once-per-run stop are shared, and each source's back-off stays in `Health`.

### Collector storage

These schema changes are made in `setup`, additively. Monitor tables are not touched.

- `collected_channels` gains a column `open TEXT DEFAULT '[]'`: a JSON list of `[low, high, recheck_until]`. Each entry means "posts with low < created < high may be missing". `recheck_until` is 0 for a plain gap.
- New table `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`: tombstones. Entries are pruned when `created` falls below the 30-day floor, or after 30 days when `created` is unknown.
- `collected_status` gains a column `source TEXT`: the comma-joined sources that answered in the last successful cycle.

### Reading one channel: `read_channel(transport, kind, argument, state, now, budget) -> ChannelResult`

`ChannelResult` holds `rows`, `gone_ids`, `watermark`, `open`, `served_by` and `failed`.

**1. Gone posts first.** Every gone raw on any page is added to `gone_ids`, whatever its timestamp. This happens before the watermark filter (blocker 1). Live raws at or below the stop point are skipped without validation, as today.

**2. Head read.** The head read starts with no token and goes down to the stop point (`watermark`, or the 30-day floor on first collection). It ends in one of three ways:

| Head read ends | Result |
|---|---|
| Reaches the stop point, or a page returns no token | No gap |
| Fails after at least one page, or runs out of budget | All fetched posts are kept, `watermark = newest seen`, and the range `[stop, oldest fetched]` is added to `open` (blocker 2) |
| Fails on its first request | The channel fails, and its state is unchanged |

**3. Filling open ranges.** Open ranges are filled newest first with the token `before:<high>`, down to `low`, within the remaining budget. Progress lowers `high`. A range is closed when it reaches `low`, unless its `recheck_until` is still in the future. Ranges entirely below the floor are dropped.

**4. Lag guard** (`LAG_GUARD = 12 * 3600`). For every stretch of time served by `arctic_shift` whose newest post is newer than `now − LAG_GUARD`, an open range `[stretch low, stretch high, stretch high + LAG_GUARD]` is added. It is re-read on later cycles, so posts the archive ingests late are still collected. It closes once `recheck_until` has passed. Stretches served by `pages` are real-time and get no guard.

**Budget.** `REQUESTS_PER_CYCLE = 40` per product cycle, counted through `transport.requests` or local counting for plain test fakes. The head reads of all community channels go first, then the fill of open ranges, then search channels. A first backfill that needs more requests continues on the following cycles through its open ranges.

### `collect(db, account, profile, transport, clock)`

The signature is unchanged.

- **Community channels.** A source failure (`reddit.Unavailable`, `reddit_fetch.Unavailable` or `OSError`) fails only that channel. If every community channel fails without fetching any page, the cycle writes status `unavailable` and nothing else, and logs:

  ```
  LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
  ```

- **Search channels** run only when `getattr(transport, "supports_search", True)`. Their failures are logged and never fail the cycle.
- **Malformed posts.** A malformed live post above the stop point still fails the whole cycle with no writes (existing behavior).
- **Writes, in one transaction:**
  - delete `gone_ids` from `collected_posts` and record them in `collected_gone`;
  - skip any live post whose ID has a tombstone. Removal wins over a lagging copy;
  - merge live posts with their channels;
  - run local matching: case-insensitive literal matching with word boundaries for each phrase (`phrase:<text>`) and competitor name (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts. Matched channels are appended without duplicates;
  - update watermarks and open ranges, and prune by the floor.
- **Return value:** `"ready"` or `"unavailable"`, plus a changed flag through `collect.last_changed`. Alternatively the scheduler can compare post counts before and after.

### `Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, sleep=time.sleep, tick=60)`

- `run(stop: Event)` loops `tick_once()` and waits `tick` seconds between ticks.
- `tick_once()`:
  - lists the confirmed profiles of all accounts (`Store.setup_accounts(path)` + `ProfileStore.get`);
  - selects the products that are due (no status row, or `due <= now`) and orders them by `due` ascending;
  - builds one `transport_factory(db, clock)` for the tick;
  - runs `collect` for each due product with the shared transport;
  - calls `on_update(account, product)` when posts changed.
- **Cadence.** `due = start of that product's cycle + 900`, so the cadence does not drift by the cycle's duration.
- **Fairness.** Each product cycle is capped at 40 requests, at least 2 seconds apart per source. So one product holds the thread for at most about 80 seconds plus timeouts. A long backfill is spread across cycles and never delays other products by more than one capped cycle.
- **Capacity.** Overdue products are served first on the next tick. At about 20 requests per incremental cycle, one source serves about 22 products per 15 minutes. Beyond that, cycles run late in due order rather than skipping. This limit is recorded in ADR 0003.

### `FeedSource(path)`

- `per_account = True`. `__call__(product, terms, account)`.
- It returns `[]` without a confirmed profile for that product.
- Otherwise it reads `posts()` (no network) and returns items with:
  - `platform="Reddit"`;
  - a reddit.com `url`;
  - `intent=feed.classify(title + " " + excerpt)`;
  - `matched_terms` from the phrase and competitor channels;
  - `channels`, `productId`, `community`, `posted`, `excerpt`;
  - IDs `reddit:<id>`, unchanged, so existing decisions keep matching.
- It never raises for source failures.

### Wiring (`discover/__main__.py`)

- `SOURCES["reddit"] = reddit_collect.FeedSource(args.db)`.
- When `"reddit"` is in `names`, it starts `Thread(target=Scheduler(args.db, on_update=refresh_one).run, args=(stop,), daemon=True)`. `refresh_one(account, product)` starts `Thread(target=Store(args.db, account=account).refresh, args=(product,), kwargs=options, daemon=True)`.
- The `--sources` default stays `hn`. The operator enables Reddit server-wide, with no per-product opt-in.

### CLI (`python -m discover.reddit_collect`)

- `status --db PATH` prints JSON:

  ```
  {"sources": Health.rows(),
   "products": [{"account", "product", "state", "checked", "success", "source",
                 "watermarks", "open", "ranking"}]}
  ```

  `ranking` comes from `ranking(db, account, profile, clock, days=7)`: matched posts per profile community, zeros included, sorted by matches descending, then by name.
- `live-check --community NAME --query TEXT` builds each transport on its own, with no database. For each of `pages` and `arctic_shift`, and for each of `community` and `search`, it prints one JSON line `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}`. It always exits 0.
- `once`, `show` and `counts` keep requiring `--account`. `once` uses `default_transport`.

## Risks and edge cases

- **Arctic Shift is a third party.** Its shape and limits are unverified beyond one probe, and it has no SLA. Its search may time out, which is tolerated. The lag guard costs extra requests for 12 hours on busy communities, within the 40-request budget.
- **Phrases reach a third party.** Arctic Shift search receives profile phrases. The source-access note records this.
- **The page source mostly fails with `challenge`.** The once-per-tick stop keeps request volume low.
- **Thin page-source text.** Page-source posts carry only an excerpt, so local matching on them sees less text.
- **Tombstones are kept for 30 days** and hold only an ID and a timestamp. A post wrongly reported as gone stays hidden for that period. This is acceptable: removal wins.
- **Single scheduler thread.** Capacity is about 22 products per 15 minutes per source. Beyond that, cycles run late in due order. Bigger scale needs a worker pool, outside V1.
- **Overlapping feed refreshes.** A feed refresh triggered by `on_update` can overlap with `poll`. Both write the same snapshot idempotently.
- **Old monitor tables stay in existing databases, unused.** They hold Reddit-derived rows. A purge would need an owner decision, outside this Issue.
- **Terms of service.** By owner decision, collection runs without Reddit's agreement (ADR 0003, source-access note).

## Verification by criterion

All automated checks use fake openers, fake clocks and recorded fixtures, with no network.

| # | Check |
|---|---|
| 1 | `SOURCES["reddit"]` is a `FeedSource`. `reddit` has no `search`, `collect` or `html_source`. Feed refresh items come only from stored collector posts. |
| 2 | The monitor files are gone and `discover.reddit_monitor` cannot be imported. A pre-existing `reddit_products` row is unchanged after `setup` and scheduler ticks. |
| 3 | Scheduler test: two accounts are collected in one tick, a tick within 900 seconds makes no requests, and `due` counts from cycle start. Slow-request test: account A in backfill (fake requests taking 30 seconds) uses at most 40 requests, then B is collected in the same tick; A continues next cycle through its open ranges. |
| 4, 8 | `default_transport` names are exactly `["pages", "arctic_shift"]`. A stub transport plugged into `collect` and `Scheduler` works unchanged. |
| 5 | For each of 403, 429, timeout, connection, unreadable and challenge on the page source, Arctic Shift answers the same request in the same call. |
| 6, 7 | The challenge fixture raises `challenge`. The opener sees one GET, no POST, no body and no `solution` request. `is_challenge` is false for the real listing fixtures. |
| 9 | The first Arctic Shift 429 counts as exactly one opener request, no retry. The next scheduler tick within the hour makes zero Arctic Shift requests. After the hour it makes requests again. Pacing sleeps are recorded for both sources. |
| 10 | A first backfill limited by the budget reaches the 30-day floor over later cycles through open ranges. Existing watermark tests stay green. |
| 11, 12 | A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`. A search timeout still gives `ready`. |
| 13, 20 | `ranking` counts with zeros. The `status` JSON has every field for sources and products. |
| 14 | The same ID from both sources and two channels is stored once, with all channels. |
| 15 | (a) A stored post re-served as gone with an unchanged timestamp at or below the watermark is deleted. (b) The page fixture with a removed post deletes the stored copy. (c) The page source reports gone, then a later Arctic Shift live copy of the same ID is not re-inserted. (d) The next feed refresh no longer shows it. |
| 16 | An Arctic Shift fixture with `author` stores no author. A deleted author becomes gone. |
| 17 | A post at now − 11 hours appears in `FeedSource` output after one cycle, and `on_update` is called. Continuation case: the page head succeeds, the Arctic Shift continuation fails, the page posts are stored and an open range is recorded; the next cycle fills it. Lag case: Arctic Shift serves the head with 8-hour lag; a post created inside the guard window but added to the archive one cycle later is collected on a later cycle; the range closes after `recheck_until`. |
| 18 | When both sources fail, the stored posts remain, `FeedSource` returns them, and an HN stub refresh leaves the feed `ready`. |
| 19 | `assertLogs("discover.reddit")` shows the source, reason and `at=` for request and cycle failures, with no community name, phrase, query or post text. |
| 21 | `live-check` with fake openers prints four lines with `real_posts` and reasons including `challenge`, and creates no database file. |
| 22 | The new test files cover each listed case. |
| 23 | The recorded headers of `Pages` and `JsonGetter` contain no `Cookie` and no `Authorization`. |
| 24 | Feed items have `platform == "Reddit"` and URLs starting `https://www.reddit.com/r/`. No UI files change. |
| 25 | A decision on `reddit:a1` made before the switch remains after a refresh through `FeedSource`. |
| 26 | The orchestrator attaches the laptop `live-check` output to the PR. |
| 27 | Review of the source-access note and README text. The orchestrator writes the HANDOFF row. |
| All | `ruff check` and the full unittest run green. The PR lists the removed old-path test cases. |
