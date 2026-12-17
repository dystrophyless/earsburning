### page-markers
- **Goal:** Make the Reddit page layer report precise failures, detect Reddit's challenge page without ever passing it, and keep deletion markers.
  - **`discover/reddit_fetch.py`:**
    - `Unavailable(OSError)` gets a keyword argument `reason`, stored as `.reason`. Values: `"403"`, `"429"`, `"timeout"`, `"connection"`, `"unreadable"`, `"challenge"`.
    - Mapping in `Pages._get`:

      | Failure | Reason |
      |---|---|
      | HTTP 429 (sets `limited`; raises at once, no retry, as today) | `"429"` |
      | Other 4xx | `"403"`, with the code in the message |
      | 5xx after the attempts | `"connection"` |
      | `TimeoutError` or `socket.timeout` after the attempts | `"timeout"` |
      | Other `OSError` or `HTTPException` after the attempts | `"connection"` |
      | Non-200, wrong content type, oversized, empty or bad encoding | `"unreadable"` |
      | Already limited | `"429"` |

    - Add `is_challenge(html) -> bool`: true when the page has no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a `<form>` with an `<input>` named `solution`. `_get` raises `Unavailable(..., reason="challenge")` for a 200 challenge page and never returns it.
    - Keep: GET only, `NoRedirect`, only the `User-Agent` (honest `AGENT`) and `Accept` headers, no script execution, no form submission, no cookies. Existing messages and behavior stay, and `test_reddit_fetch.py` passes unchanged.
  - **`discover/reddit_html.py`:** `parse_listing(html, include_gone=False)`. With `include_gone=True`, a post with a valid ID that is skipped today only because of removal or deletion is returned as `{"id": "reddit:<id>", "gone": True, "posted": <iso or None>}`. Removal or deletion means a `GONE` title or body, a `[deleted]` author, or one of the `GONE_FLAGS`. The author is never output. The default output is unchanged.
  - **Fixtures:**
    - `discover/fixtures/reddit_challenge.html`: about 1–2 KB, with `js_challenge`, an inline `<script>` and a `<form method="post">` with a hidden `<input name="solution">`. No posts and no copied Reddit script.
    - `discover/fixtures/reddit_listing_gone.html`: one live and one removed `shreddit-post`.
- **Files:** `discover/reddit_fetch.py`, `discover/reddit_html.py`, `discover/fixtures/reddit_challenge.html`, `discover/fixtures/reddit_listing_gone.html`, `discover/test_reddit_page_markers.py`
- **Depends:** none
- **Criteria:** 6, 7, 15, 23
- **Tests:**
  - The challenge fixture as 200 `text/html` raises reason `challenge`. The opener saw exactly one GET, no POST, no body and no URL with `solution`.
  - `is_challenge` is false for `reddit_listing.html` and `reddit_search.html`.
  - Each mapped failure carries its reason: 403, 429 (one request only), timeout, connection, wrong content type.
  - No `Cookie` and no `Authorization` headers.
  - With `include_gone=True`, the gone fixture yields the live post plus a gone marker. The default call returns only the live post.

### feed-refresh-guard
- **Goal:** In `discover/feed.py`:
  1. **Account hook.** `Store.refresh` calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)` is true, otherwise `source(product, terms)`.
  2. **Ordered snapshots.** The whole body of `Store.refresh`, from reading terms through writing the snapshot and running the scorer, runs under a `threading.Lock` keyed by `(str(Path(self.path).resolve()), self.account, product)`. The locks live in a module-level dict guarded by its own lock. A refresh that starts later reads its sources only after the earlier one has written, so an older snapshot never overwrites a newer one. Error handling, sorting and scoring are otherwise unchanged. Single process only; the docstring says so.
- **Files:** `discover/feed.py`, `discover/test_feed_refresh_guard.py`
- **Depends:** none
- **Criteria:** 3, 15, 18
- **Tests:**
  - A callable with `per_account = True` receives `account="ann"`, and a plain two-argument lambda still works.
  - Deterministic overlap: refresh 1's source returns snapshot v1 and blocks on an `Event`. Refresh 2 starts in a second thread with a source returning v2. Release refresh 1. The stored items end as v2, and refresh 2's source call starts only after refresh 1 wrote (recorded order).
  - Refreshes of different products or accounts do not block each other.

### source-docs
- **Goal:** Record the owner's Reddit decisions and the new path in docs. Use role names only, never account names. The orchestrator updates `docs/HANDOFF.md` and attaches the live-check output at delivery.
  - **`docs/product/source-access/reddit-api.md`:** add a section, "Owner decision 2026-12-18 (#187)". It records:
    - collection for all users without an official agreement, by owner decision, the way comparable products do;
    - the source order: our Reddit page retrieval and parser, then the Arctic Shift API (free, no key, about 8 hours of lag, search best effort, archive intervals re-read for 12 hours);
    - no bypass, solving or evasion of bot protection, with challenge pages reported as reason `challenge`;
    - user cookies or sessions are never used;
    - profile phrases may reach Arctic Shift search;
    - removed posts are deleted and kept as ID-only tombstones for 30 days;
    - the retired monitor's tables stay unused in existing databases until an owner-approved purge;
    - single-process scheduler capacity is about 20 products per 15 minutes;
    - the terms-of-service risk is accepted by the owner.

    Keep the earlier analysis. Point the top recommendation line at this decision.
  - **`discover/README.md`, "Reddit source" section:** replace the search.json, `reddit.collect` and `html_source` text. Describe:
    - `--sources hn,reddit` starts the Reddit scheduler for every confirmed product of every user (15-minute cadence, slices of at most 45 seconds and 40 requests per product);
    - local phrase and competitor matching;
    - `python -m discover.reddit_collect status --db PATH`;
    - `python -m discover.reddit_collect live-check --community NAME --query TEXT`;
    - the retired monitor;
    - one server process per database.
  - **`discover/reddit_fetch.md`:** drop the monitor reference. Say that `Pages` serves the collector's page source and that challenge pages raise reason `challenge`.
- **Files:** `docs/product/source-access/reddit-api.md`, `discover/README.md`, `discover/reddit_fetch.md`
- **Depends:** none
- **Criteria:** 27
- **Tests:** none (documentation; checked in review)

### reddit-sources
- **Goal:** Create `discover/reddit_sources.py`. Logger: `LOG = logging.getLogger("discover.reddit")`.
  - **Raw post contract.** Lists come newest first, in two forms:
    - **Live:** `id` (`[0-9a-z]{1,16}`), `title` (str), `selftext` (str), `subreddit` (`\w{1,32}`), `permalink` (starts with `/r/`), `created_utc` (float), `removed_by_category` (None).
    - **Gone:** `id`, `removed_by_category` (non-empty str), `created_utc` (float or None).

    There is never an `author` key. Any other shape is `"unreadable"`. Token: `"before:<int epoch>"`.
  - **`REASONS`** = `("403", "429", "timeout", "connection", "unreadable", "challenge")`. `SourceFailure(reddit.Unavailable)` takes `(source, reason, message="")` and has `.source` and `.reason`.
  - **`JsonGetter(opener=urlopen, sleep=time.sleep, clock=time.monotonic, min_delay=2.0, timeout=10, jitter=random.uniform)`:** `get(url)`.
    - Minimum delay between requests. Only `User-Agent: reddit.USER_AGENT` and `Accept: application/json`.
    - HTTP 429 raises `"429"` at once, with no retry. Other 4xx raise `"403"` at once.
    - 5xx, a timeout or a connection error gets one retry after `1 + jitter(0, 1)`, then `"connection"` or `"timeout"`.
    - Bad JSON is `"unreadable"`.
  - **`PageTransport(pages=None, parser=reddit_html)`:**
    - `name="pages"`, `supports_search=True`. One GET per call through `reddit_fetch.Pages.listings`.
    - `reddit_fetch.Unavailable` becomes `SourceFailure("pages", e.reason)`.
    - It parses with `include_gone=True`. Live items become live raws: strip `reddit:`, take `permalink` from the URL, `created_utc` from `posted`, `selftext` from the excerpt. Gone markers become gone raws with `removed_by_category="deleted"`.
    - Zero items on a non-challenge page is `"unreadable"`.
    - `community` returns `"before:<oldest live created>"`, or None when there are no live posts. `search` always returns None.
    - After `challenge`, `403` or `429`, the instance fails every later call without sending a request.
  - **`ArcticShiftTransport(getter=None)`:**
    - `name="arctic_shift"`, `supports_search=True`.
    - Base `https://arctic-shift.photon-reddit.com/api/posts/search`. Community: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`. Search: `query=<q>&limit=100&sort=desc[&before=<epoch>]`. Confirm the parameter names against the public API documentation.
    - Reads `{"data": [...]}`. Returns `"before:<oldest>"` only when it got 100 posts.
    - `removed_by_category`, a `[removed]` or `[deleted]` title or body, or a `[deleted]` author produce a gone raw. Author values are never copied.
  - **`Health(db, clock=time.time)`:**
    - `setup()` creates `collected_sources(source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER, reason TEXT, failures INTEGER, backoff_until INTEGER)`.
    - `blocked(source)`: true while `clock() < backoff_until`.
    - `ok(source)`: `ready`, success time, `failures=0`.
    - `failed(source, reason)`: `failing`, failure time and reason, `failures+1`. `"429"` sets `backoff_until = now + 3600`.
    - `rows()`.
  - **`Failover(transports, health, clock=time.time)`:**
    - `name="failover"`. `supports_search` is any of the transports'. `requests: int` counts requests actually sent. `last_source: str | None` is the source of the last successful call.
    - It holds no per-product state.
    - It tries the transports in order, skipping one that is blocked or already stopped in this instance (`challenge`, `403` or `429`). A `before:` token goes straight to `arctic_shift`.
    - On failure it calls `health.failed` and logs:

      ```
      LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
      ```

      Never log community names, phrases, queries, post text or credentials.
    - On success it calls `health.ok` and sets `last_source`.
    - When nothing answers, it raises `SourceFailure("failover", last_reason)`.
  - **Fixtures:** `discover/fixtures/arctic_shift_listing.json` and `discover/fixtures/arctic_shift_search.json`. Fixed timestamps; they include posts with `author`, with a `[deleted]` author and with `removed_by_category`.
- **Files:** `discover/reddit_sources.py`, `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json`, `discover/test_reddit_sources.py`
- **Depends:** page-markers
- **Criteria:** 4, 5, 7, 8, 9, 15, 16, 19, 23
- **Tests:**
  - For each of 403, 429, timeout, connection, unreadable and challenge on pages, Arctic Shift answers the same community call; both health rows are updated, and `last_source == "arctic_shift"`.
  - The first Arctic Shift 429 is exactly one opener request. A new `Failover` within the hour sends zero Arctic Shift requests; after the hour it sends again.
  - After a challenge, a second `PageTransport` call sends no request.
  - A `before:` token goes straight to Arctic Shift.
  - Both sources failing raises `SourceFailure`.
  - Gone markers from both sources become gone raws. No raw ever has `author`.
  - `assertLogs("discover.reddit")` shows source, reason and `at=`, and no query, community or post text.
  - No `Cookie` and no `Authorization` headers on either transport, and the honest User-Agent is present.
  - Pacing sleeps are recorded.

### collector
- **Goal:** Finish `discover/reddit_collect.py` as the single collector, with bounded, interleaved scheduling.
  - Keep `cycle`, `posts`, `channels` and `community_counts`. Keep `collect(db, account, profile, transport, clock)` working, with new optional arguments `max_requests=40` and `max_seconds=45`.
  - Remove `ListingTransport` and the `BASE` import.
  - Never touch the monitor tables `reddit_products`, `reddit_matches`, `reddit_posts` and `reddit_status`.
  - **`setup(db)` (additive only):**
    - `collected_channels` gains `open TEXT DEFAULT '[]'`, a JSON list of `[low, high, recheck_until]`;
    - new table `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`;
    - `collected_status` gains `source TEXT`, `cursor INTEGER DEFAULT 0` and `started INTEGER`;
    - `reddit_sources.Health(db).setup()`.
  - **`default_transport(db, clock=time.time)`** returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain.
  - **`LAG_GUARD = 12 * 3600`.**
  - **`read_channel(...)`** returns rows, gone IDs, watermark, open ranges, the served set and a failed flag:
    1. **Gone raws first.** Every gone raw on any page goes to the gone IDs, whatever its timestamp, before the watermark filter. Live raws at or below the stop point are skipped without validation.
    2. **Head read**, from no token down to the stop point (watermark, or the 30-day floor on first collection):

       | Head read ends | Result |
       |---|---|
       | Reaches the stop point, or no token is returned | Complete |
       | Fails after at least one page, or bounds are reached | Fetched posts are kept, watermark = newest seen, and `[stop, oldest fetched, 0]` is added to open |
       | Fails on the first request | The channel fails, and its state is unchanged |

    3. **Fill open ranges** newest first with `before:<high>` down to `low`. Progress lowers `high`. A range closes when it reaches `low` and `recheck_until <= now`. Ranges below the floor are dropped.
    4. **Lag guard on requested intervals.** After each successful request whose `transport.last_source == "arctic_shift"`:
       - **Top:** the request's `before` value, or `now` without a token.
       - **Bottom:** the oldest returned post if the page was full and is continued; otherwise the read's stop point or the range's `low`.
       - If the top is newer than `now − LAG_GUARD`, add or merge `[bottom, top, top + LAG_GUARD]`.

       No guard is added when `last_source` is absent (plain fakes).
    5. **Attribution.** After each successful call, add `getattr(transport, "last_source", None) or getattr(transport, "name", "custom")` to the served set.
  - **`collect`, one bounded slice:**
    - Process channels in `channels(profile)` order, starting at `collected_status.cursor`. Search channels run only when `getattr(transport, "supports_search", True)`.
    - Before each request, check the requests sent in this slice (the `transport.requests` delta, or counted calls) against `max_requests`, and `clock() − slice_start` against `max_seconds`. When either bound is reached, the slice is capped: save the cursor at the first unprocessed channel.
    - Fill open ranges only after a full pass of channels, within the remaining bounds.
    - **Failures.** A source failure fails only that channel. If every community channel in the slice failed without a page, write status `unavailable` only and log:

      ```
      LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
      ```

      Search failures are logged and skipped. A malformed live post above the stop point fails the slice with no writes (existing test).
    - **One transaction:**
      - delete the gone IDs and upsert their tombstones;
      - skip tombstoned live posts;
      - merge live posts with their channels;
      - local matching: case-insensitive `(?<!\w)…(?!\w)` for phrases (`phrase:<text>`) and competitor names (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; append matched channels without duplicates;
      - update watermarks and open ranges, and prune posts and tombstones by the floor;
      - set `collected_status.source` to the comma-joined union of this slice's served sets only.
    - **Due time.** `started` is set when a pass begins at cursor 0. A completed pass sets `cursor = 0` and `due = started + 900`. A capped slice sets `due = now`.
    - **Return** `"ready"`, `"partial"` or `"unavailable"`, and set `collect.last_changed`.
  - **`ranking(db, account, profile, clock=time.time, days=7)`** returns `[{"community": "r/x", "matches": n}]`: posts with a phrase or competitor channel in the window, per profile community. Zeros are included. Sorted by matches descending, then by name.
  - **`Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, tick=60, tick_seconds=50)`:**
    - `run(stop)` loops `tick_once()` and `stop.wait(tick)`.
    - `tick_once()`:
      - builds one transport per tick;
      - lists the confirmed profiles for `feed.Store.setup_accounts(path)` through `ProfileStore(path, account).get()`;
      - repeatedly picks the product with the smallest `due <= now` (no status row means 0);
      - runs one `collect` slice;
      - calls `on_update(account, product)` when posts changed;
      - stops picking when `clock() − tick_start >= tick_seconds` or nothing is due.
  - **`FeedSource(path)`:** `per_account = True`, `__call__(product, terms, account)`.
    - It returns `[]` without a confirmed profile for that product.
    - Otherwise it reads `posts()` with no network, after `setup`, and returns items with:
      - `platform="Reddit"`;
      - a reddit.com `url`;
      - `intent=feed.classify(title + " " + excerpt)`;
      - `matched_terms` from the phrase and competitor channels;
      - `channels`, `productId`, `community`, `posted`, `excerpt`;
      - IDs `reddit:<id>`.
    - It never raises for source failures.
  - **CLI:**
    - `status --db PATH` prints `{"sources": Health.rows(), "products": [{account, product, state, checked, success, source, cursor, watermarks, open, ranking}]}`.
    - `live-check --community NAME --query TEXT` builds each transport on its own, with no database, prints four JSON lines `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}` and always exits 0.
    - `once`, `show` and `counts` keep requiring `--account`. `once` uses `default_transport`.
  - **Existing tests:** in `discover/test_reddit_collect.py`, remove only `ListingTransportTests`. Every other existing case passes unchanged.
- **Files:** `discover/reddit_collect.py`, `discover/test_reddit_collect.py`, `discover/test_reddit_chain.py`, `discover/test_reddit_scheduler.py`
- **Depends:** reddit-sources, feed-refresh-guard
- **Criteria:** 2, 3, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 26
- **Tests:**
  - **`test_reddit_chain.py`:**
    - A gone post with an unchanged timestamp at or below the watermark is deleted.
    - Page source gone, then a later live Arctic Shift copy, is not re-inserted.
    - The page head succeeds and the Arctic Shift continuation fails: page posts are kept, a range is opened, and it is filled next cycle.
    - **Mixed lag case:** the page head's oldest post is now − 2 hours, and the Arctic Shift continuation returns only posts older than 13 hours (one variant) or an empty page (another). The range `[stop, now − 2 h, …]` stays open. A post at now − 5 hours added to the archive one cycle later is collected. The range closes after `recheck_until`.
    - An archive-only head with 8-hour lag collects a late-ingested post.
    - A bounded first backfill reaches the floor through the cursor and open ranges.
    - A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`.
    - A search timeout still gives `ready`.
    - The same ID from both sources and two channels is stored once.
    - A post at now − 11 hours appears in `FeedSource` after one pass.
    - When both sources fail, `FeedSource` returns the previous posts, and an HN stub refresh stays `ready`.
    - `ranking` counts with zeros, and `status` prints every field.
    - `live-check` prints four lines (including `challenge`) and creates no database.
    - A pre-existing `reddit_products` row is unchanged after `setup`.
    - The cycle failure log has reason and `at=`, and no post text.
  - **`test_reddit_scheduler.py`** (fake clock; each fake request advances it 30 seconds):
    - A (backfill) and B (incremental) are both due at t=0. Recorded collection start times: A's slice ends by 45 seconds plus one request, B starts before t=90, and A resumes after B.
    - Over ticks spanning 2,000 seconds, B's pass starts are at most 900 seconds plus one tick plus one slice apart.
    - A tick before B's due time makes no B requests.
    - `on_update` fires only on change.
    - After an Arctic Shift 429, the next tick within the hour makes zero Arctic Shift opener requests.
    - **Attribution:** in one tick, A is served by pages; B's page request is challenged (pages stop for the tick) and Arctic Shift serves B. Status `source` is `pages` for A and `arctic_shift` for B.

### retire-old-path
- **Goal:** Wire the collector into the server and remove the old Reddit paths.
  - **`discover/__main__.py`:**
    - set `SOURCES["reddit"] = reddit_collect.FeedSource(args.db)` in `main()`, and keep a module-level `"reddit"` key (`FeedSource(Path(".runs/discover.sqlite3"))`) for validation;
    - when `"reddit"` is in `names`, start `Thread(target=reddit_collect.Scheduler(args.db, on_update=refresh_one).run, args=(stop,), daemon=True)`;
    - `refresh_one(account, product)` starts `Thread(target=Store(args.db, account=account).refresh, args=(product,), kwargs=options, daemon=True)`;
    - the `--sources` default stays `hn`.
  - **`discover/reddit.py`:** remove `search`, `collect`, `html_source`, `BASE` and the unused imports. Keep `Unavailable`, `Client`, `excerpt`, `EXCERPT` and `USER_AGENT` unchanged. Update the docstring: shared HTTP client and helpers, not a feed source.
  - **Delete** `discover/reddit_monitor.py`, `discover/reddit_monitor.md` and `discover/test_reddit_monitor.py`.
  - **Existing tests:** in `discover/test_reddit.py`, remove only the cases that call `reddit.search`, `reddit.collect` or `reddit.html_source` (keep `test_cli_rejects_unknown_source`), plus helpers that become unused. In `discover/test_reddit_html.py`, remove only the `html_source` case. List every removed case for the PR.
- **Files:** `discover/__main__.py`, `discover/reddit.py`, `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py`, `discover/test_reddit.py`, `discover/test_reddit_html.py`, `discover/test_reddit_feed_source.py`
- **Depends:** collector
- **Criteria:** 1, 2, 3, 24, 25
- **Tests** (new file `test_reddit_feed_source.py`):
  - `SOURCES["reddit"]` is a `FeedSource` with `per_account`.
  - `discover.reddit` has no `search`, `collect` or `html_source`, and `discover.reddit_monitor` cannot be imported.
  - With `reddit` selected, the wiring starts a `Scheduler` thread (patched), and `refresh_one` refreshes only that account.
  - Feed items have `platform == "Reddit"` and URLs starting `https://www.reddit.com/r/`.
  - A decision saved on `reddit:a1` before the switch is still returned after a refresh through `FeedSource`.

**Waves** (at most three tasks at once):
1. page-markers, feed-refresh-guard and source-docs, in parallel.
2. reddit-sources.
3. collector.
4. retire-old-path.

**Criterion owners:**

| Criterion | Task |
|---|---|
| 1 | retire-old-path |
| 2 | collector, retire-old-path |
| 3 | feed-refresh-guard, collector, retire-old-path |
| 4, 5 | reddit-sources |
| 6 | page-markers |
| 7 | page-markers, reddit-sources |
| 8 | reddit-sources |
| 9 | reddit-sources, collector |
| 10–14 | collector |
| 15 | page-markers, feed-refresh-guard, reddit-sources, collector |
| 16 | reddit-sources |
| 17 | collector |
| 18 | feed-refresh-guard, collector |
| 19 | reddit-sources, collector |
| 20–22 | collector |
| 23 | page-markers, reddit-sources |
| 24, 25 | retire-old-path |
| 26 | collector (command); the orchestrator attaches the output |
| 27 | source-docs; the orchestrator writes the HANDOFF row |

**Change from the saved plan:** `reddit.Unavailable` stays without a `reason` attribute. Arctic Shift uses its own `JsonGetter` with reasoned failures.
