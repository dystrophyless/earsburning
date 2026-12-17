### page-markers
- **Goal:** Make the Reddit page layer report precise failures, detect Reddit's challenge page without ever passing it, and keep deletion markers.
  - **`discover/reddit_fetch.py`:**
    - `Unavailable(OSError)` gets a keyword argument `reason`, stored as `.reason`. Allowed values: `"403"`, `"429"`, `"timeout"`, `"connection"`, `"unreadable"`, `"challenge"`.
    - Mapping in `Pages._get`:

      | Failure | Reason |
      |---|---|
      | HTTP 429 (sets `limited`; raises at once, no retry, as today) | `"429"` |
      | Other 4xx | `"403"`, with the actual code in the message |
      | 5xx after the attempts | `"connection"` |
      | `TimeoutError` or `socket.timeout` after the attempts | `"timeout"` |
      | Other `OSError` or `HTTPException` after the attempts | `"connection"` |
      | Non-200, wrong content type, oversized, empty or bad encoding | `"unreadable"` |
      | Already limited | `"429"` |

    - Add `is_challenge(html) -> bool`: true when the page has no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a `<form>` with an `<input>` named `solution`. `_get` raises `Unavailable(..., reason="challenge")` for a 200 challenge page and never returns it.
    - Keep: GET only, `NoRedirect`, only the `User-Agent` (honest `AGENT`) and `Accept` headers, no script execution, no form submission, no cookies. Every existing message and behavior stays, so `test_reddit_fetch.py` passes unchanged.
  - **`discover/reddit_html.py`:** `parse_listing(html, include_gone=False)`. With `include_gone=True`, a post that is skipped today only because of removal or deletion is returned as `{"id": "reddit:<id>", "gone": True, "posted": <iso or None>}`. Removal or deletion means:
    - a `GONE` title or body;
    - a `[deleted]` author;
    - one of the `GONE_FLAGS`.

    Such a post needs a valid ID. Its author is never read into the output. The default output is byte-identical to today.
  - **Fixtures:**
    - `discover/fixtures/reddit_challenge.html`: about 1–2 KB, with the text `js_challenge`, an inline `<script>` and a `<form method="post">` with a hidden `<input name="solution">`. No posts and no copied Reddit script.
    - `discover/fixtures/reddit_listing_gone.html`: one live and one removed `shreddit-post`.
- **Files:** `discover/reddit_fetch.py`, `discover/reddit_html.py`, `discover/fixtures/reddit_challenge.html`, `discover/fixtures/reddit_listing_gone.html`, `discover/test_reddit_page_markers.py`
- **Depends:** none
- **Criteria:** 6, 7, 15, 23
- **Tests:**
  - The challenge fixture served as 200 `text/html` raises `Unavailable` with reason `challenge`. The fake opener saw exactly one GET, no POST, no body and no URL with `solution`.
  - `is_challenge` is false for `reddit_listing.html` and `reddit_search.html`.
  - Each mapped failure carries its reason: 403, 429 (one request only), timeout, connection, wrong content type.
  - The request headers contain no `Cookie` and no `Authorization`.
  - `parse_listing(gone fixture, include_gone=True)` returns the live post and a gone marker for the removed one. The default call returns only the live post.

### feed-account-hook
- **Goal:** Let a feed source receive the account without changing other sources.
  - In `discover/feed.py`, `Store.refresh` calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)` is true. It calls `source(product, terms)` otherwise.
  - Nothing else in `refresh` changes.
- **Files:** `discover/feed.py`, `discover/test_feed_account_hook.py`
- **Depends:** none
- **Criteria:** 3
- **Tests:**
  - A callable with `per_account = True` receives `account="ann"`.
  - A plain two-argument lambda source still works.

### source-docs
- **Goal:** Record the owner's Reddit decisions and the new path in docs. Use role names only, never account names. The orchestrator updates `docs/HANDOFF.md` and attaches the live-check output at delivery.
  - **`docs/product/source-access/reddit-api.md`:** add a section, "Owner decision 2026-12-18 (#187)". It records:
    - collection runs for all users without an official agreement, by owner decision, the way comparable products do;
    - the source order: our Reddit page retrieval and parser first, then the Arctic Shift API (free, no key, about 8 hours of lag, search best effort, archive ranges re-read for 12 hours);
    - the page source does not bypass, solve or evade bot protection, and reports challenge pages as reason `challenge`;
    - user cookies or sessions are never used;
    - profile phrases may reach Arctic Shift search;
    - removed posts are deleted and kept as ID-only tombstones for 30 days;
    - the retired monitor's tables remain unused in existing databases until an owner-approved purge;
    - the terms-of-service risk is accepted by the owner.

    Keep the earlier analysis. Point the top recommendation line at this decision.
  - **`discover/README.md`, "Reddit source" section:** replace the search.json, `reddit.collect` and `html_source` text. Describe:
    - `--sources hn,reddit` starts the Reddit scheduler for every confirmed product of every user (15-minute cadence, up to 40 requests per product cycle);
    - local phrase and competitor matching;
    - `python -m discover.reddit_collect status --db PATH`;
    - `python -m discover.reddit_collect live-check --community NAME --query TEXT`;
    - that the monitor is retired.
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

    There is never an `author` key. Any other shape makes the response `"unreadable"`. Paging token: `"before:<int epoch>"`.
  - **`REASONS`**: `"403"`, `"429"`, `"timeout"`, `"connection"`, `"unreadable"`, `"challenge"`. `class SourceFailure(reddit.Unavailable)` takes `(source, reason, message="")` and has `.source` and `.reason`.
  - **`JsonGetter(opener=urlopen, sleep=time.sleep, clock=time.monotonic, min_delay=2.0, timeout=10, jitter=random.uniform)`:** `get(url)`.
    - Minimum delay between requests. Headers are only `User-Agent: reddit.USER_AGENT` and `Accept: application/json`.
    - HTTP 429 raises `SourceFailure` with reason `"429"` at once, with no retry. Other 4xx raise `"403"` at once.
    - 5xx, a timeout or a connection error gets exactly one retry after `1 + jitter(0, 1)` seconds, then `"connection"` or `"timeout"`.
    - Bad JSON is `"unreadable"`.
  - **`PageTransport(pages=None, parser=reddit_html)`:**
    - `name="pages"`, `supports_search=True`. One GET per call through `reddit_fetch.Pages.listings`.
    - `reddit_fetch.Unavailable` becomes `SourceFailure("pages", e.reason)`.
    - It parses with `include_gone=True`. Live items become live raws: strip the `reddit:` prefix, take `permalink` from the URL, `created_utc` from `posted`, and `selftext` from the excerpt. Gone markers become gone raws with `removed_by_category="deleted"`.
    - Zero items on a non-challenge page is `"unreadable"`.
    - `community` returns `"before:<oldest live created>"` when the page had live posts, otherwise None. `search` always returns None.
    - After a `"challenge"`, `"403"` or `"429"`, the instance raises the same failure for every later call without a request.
  - **`ArcticShiftTransport(getter=None)`:**
    - `name="arctic_shift"`, `supports_search=True`.
    - Base `https://arctic-shift.photon-reddit.com/api/posts/search`. Community: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`. Search: `query=<q>&limit=100&sort=desc[&before=<epoch>]`. Confirm the parameter names against the public API documentation.
    - Reads `{"data": [...]}`. Returns `"before:<oldest>"` only when it got 100 posts.
    - `removed_by_category`, a `[removed]` or `[deleted]` title or body, or a `[deleted]` author produce a gone raw. Author values are never copied.
  - **`Health(db, clock=time.time)`:**
    - `setup()` creates `collected_sources(source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER, reason TEXT, failures INTEGER, backoff_until INTEGER)`.
    - `blocked(source)`: true while `clock() < backoff_until`.
    - `ok(source)`: `ready`, success time, `failures=0`.
    - `failed(source, reason)`: `failing`, failure time and reason, `failures+1`. A `"429"` sets `backoff_until = now + 3600`.
    - `rows()`.
  - **`Failover(transports, health, clock=time.time)`:**
    - `name="failover"`. `supports_search` is any of the transports'. It keeps `answered: set`, `requests: int` (requests actually sent) and `last_source`.
    - It tries the transports in order, skipping one that is blocked or already failed in this instance with `challenge`, `403` or `429`. A `before:` token goes straight to `arctic_shift`.
    - On failure, it calls `health.failed` and logs:

      ```
      LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
      ```

      Never log community names, phrases, queries, post text or credentials.
    - On success, it calls `health.ok` and updates `answered` and `last_source`.
    - When nothing answers, it raises `SourceFailure("failover", last_reason)`.
  - **Fixtures:** `discover/fixtures/arctic_shift_listing.json` and `discover/fixtures/arctic_shift_search.json`. Fixed timestamps; they include posts with `author`, with `[deleted]` as author and with `removed_by_category`.
- **Files:** `discover/reddit_sources.py`, `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json`, `discover/test_reddit_sources.py`
- **Depends:** page-markers
- **Criteria:** 4, 5, 7, 8, 9, 15, 16, 19, 23
- **Tests:**
  - For each of 403, 429, timeout, connection, unreadable and challenge on the page source, the same community call is answered by Arctic Shift, and both health rows are updated.
  - The first Arctic Shift 429 counts as exactly one opener request. A `Failover` built within the hour sends zero Arctic Shift requests; after the hour it sends again.
  - After a challenge, a second `PageTransport` call sends no request.
  - A `before:` token goes straight to Arctic Shift.
  - Both sources failing raises `SourceFailure`.
  - Gone markers from the page fixture and from Arctic Shift become gone raws. No raw ever has `author`.
  - `assertLogs("discover.reddit")` shows source, reason and `at=`, and no query, community or post text.
  - The headers of `JsonGetter` and `PageTransport` requests have no `Cookie` and no `Authorization`, and carry the honest User-Agent.
  - Pacing sleeps are recorded.

### collector
- **Goal:** Finish `discover/reddit_collect.py` as the single collector, with a bounded scheduler. Keep the signatures of `collect(db, account, profile, transport, clock)`, `cycle`, `posts`, `channels` and `community_counts`. Remove `ListingTransport` and the `BASE` import. Never touch the monitor tables `reddit_products`, `reddit_matches`, `reddit_posts` and `reddit_status`.
  - **`setup(db)` (additive only):**
    - `collected_channels` gains `open TEXT DEFAULT '[]'`, a JSON list of `[low, high, recheck_until]`;
    - new table `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`;
    - `collected_status` gains `source TEXT`;
    - `reddit_sources.Health(db).setup()`.
  - **`default_transport(db, clock=time.time)`** returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain.
  - **Constants:** `REQUESTS_PER_CYCLE = 40`, `LAG_GUARD = 12 * 3600`.
  - **`read_channel(transport, kind, argument, state, now, budget)`** returns rows, gone IDs, watermark, open ranges, the sources that served it, and a failed flag:
    1. **Gone raws first.** Every gone raw on any page is added to the gone IDs, whatever its timestamp, before the watermark filter. Live raws at or below the stop point are skipped without validation.
    2. **Head read.** It starts with no token and goes down to the stop point (watermark, or the 30-day floor on first collection):

       | Head read ends | Result |
       |---|---|
       | Reaches the stop point, or a page returns no token | Complete |
       | Fails after at least one page, or runs out of budget | Fetched posts are kept, watermark = newest seen, and `[stop, oldest fetched, 0]` is added to open |
       | Fails on the first request | The channel fails, and its state is unchanged |

    3. **Fill open ranges** newest first with `before:<high>` down to `low`, within the remaining budget. Progress lowers `high`. A range closes when it reaches `low`, unless `recheck_until > now`. Ranges below the floor are dropped.
    4. **Lag guard.** For each stretch served by `arctic_shift` (from `transport.last_source`) whose newest post is newer than `now − LAG_GUARD`, add `[low, high, high + LAG_GUARD]`.

    The budget is counted through `transport.requests` when present, otherwise as calls. Order: the head reads of community channels, then the fill of open ranges, then search channels.
  - **`collect`:**
    - A source failure (`reddit.Unavailable`, `reddit_fetch.Unavailable` or `OSError`) fails only that channel. If every community channel fails without any page, the cycle sets status `unavailable` only and logs:

      ```
      LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
      ```

    - Search channels run only when `getattr(transport, "supports_search", True)`. Their failures are logged and skipped.
    - A malformed live post above the stop point fails the cycle with no writes (existing test).
    - **One transaction:**
      - delete the gone IDs from `collected_posts` and upsert them into `collected_gone`;
      - skip live posts that have a tombstone;
      - merge live posts with their channels;
      - local matching: case-insensitive `(?<!\w)…(?!\w)` for each profile phrase (`phrase:<text>`) and competitor name (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; append matched channels without duplicates;
      - update watermarks and open ranges;
      - prune posts and tombstones by the floor (tombstones with unknown `created` after 30 days);
      - store `collected_status.source` as the comma-joined `transport.answered`, or `getattr(transport, "name", "custom")`.
    - Set `collect.last_changed` (a bool) for the scheduler.
  - **`ranking(db, account, profile, clock=time.time, days=7)`** returns `[{"community": "r/x", "matches": n}]`: posts with a phrase or competitor channel in the window, per profile community. Zeros are included. Sorted by matches descending, then by name.
  - **`Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, tick=60)`:**
    - `run(stop: threading.Event)` loops `tick_once()` and `stop.wait(tick)`.
    - `tick_once()`:
      - lists confirmed profiles for `feed.Store.setup_accounts(path)` through `ProfileStore(path, account).get()`;
      - selects the due products (no status row, or `due <= now`), ordered by `due` ascending;
      - builds one transport per tick;
      - runs `collect` per product;
      - calls `on_update(account, product)` when `last_changed`.
    - `due` = that product's cycle start + 900.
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
    - `status --db PATH` prints `{"sources": Health.rows(), "products": [{account, product, state, checked, success, source, watermarks, open, ranking}]}`.
    - `live-check --community NAME --query TEXT` builds each transport on its own, with no database. For each source and each of `community` and `search`, it prints one JSON line `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}`. It always exits 0.
    - `once`, `show` and `counts` keep requiring `--account`. `once` uses `default_transport`.
  - **Existing tests:** in `discover/test_reddit_collect.py`, remove only `ListingTransportTests`. Every other existing case must pass unchanged.
- **Files:** `discover/reddit_collect.py`, `discover/test_reddit_collect.py`, `discover/test_reddit_chain.py`, `discover/test_reddit_scheduler.py`
- **Depends:** reddit-sources, feed-account-hook
- **Criteria:** 2, 3, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 26
- **Tests:**
  - **`test_reddit_chain.py`:**
    - A stored post re-served as gone with an unchanged timestamp at or below the watermark is deleted.
    - Page source gone, then a later live Arctic Shift copy, is not re-inserted.
    - The page head succeeds and the Arctic Shift continuation fails: page posts are stored and an open range is recorded; the next cycle fills it.
    - With 8-hour archive lag, a post created inside the guard window and added to the archive one cycle later is collected later; the range closes after `recheck_until`.
    - A first backfill limited by the budget reaches the floor over later cycles.
    - A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`.
    - A search timeout still gives `ready`.
    - The same ID from both sources and two channels is stored once.
    - A post at now − 11 hours appears in `FeedSource` after one cycle.
    - When both sources fail, `FeedSource` returns the previous posts, and `Store.refresh` with an HN stub stays `ready`.
    - `ranking` counts with zeros, and `status` prints every field.
    - `live-check` with fake openers prints four lines (including `challenge`) and creates no database.
    - A pre-existing `reddit_products` row is unchanged after `setup`.
    - The cycle failure log has reason and `at=`, and no post text.
  - **`test_reddit_scheduler.py`:**
    - Two accounts are collected in one tick, and a tick within 900 seconds makes no requests.
    - `due` counts from cycle start.
    - With slow fake requests, account A in backfill stops at 40 requests and account B is collected in the same tick; A continues through its open ranges next cycle.
    - `on_update` is called only when posts changed.
    - After an Arctic Shift 429, the next tick within the hour makes zero Arctic Shift opener requests.

### retire-old-path
- **Goal:** Wire the collector into the server and remove the old Reddit paths.
  - **`discover/__main__.py`:**
    - set `SOURCES["reddit"] = reddit_collect.FeedSource(args.db)` in `main()`, and keep a module-level `"reddit"` key (`FeedSource(Path(".runs/discover.sqlite3"))`) for validation;
    - when `"reddit"` is in `names`, start `Thread(target=reddit_collect.Scheduler(args.db, on_update=refresh_one).run, args=(stop,), daemon=True)`;
    - `refresh_one(account, product)` starts `Thread(target=Store(args.db, account=account).refresh, args=(product,), kwargs=options, daemon=True)`;
    - the `--sources` default stays `hn`.
  - **`discover/reddit.py`:** remove `search`, `collect`, `html_source` and `BASE`, and the unused imports. Keep `Unavailable`, `Client`, `excerpt`, `EXCERPT` and `USER_AGENT` unchanged. Update the docstring: shared HTTP client and helpers, not a feed source.
  - **Delete** `discover/reddit_monitor.py`, `discover/reddit_monitor.md` and `discover/test_reddit_monitor.py`.
  - **Existing tests:** in `discover/test_reddit.py`, remove only the cases that call `reddit.search`, `reddit.collect` or `reddit.html_source` (keep `test_cli_rejects_unknown_source`), plus helpers that become unused. In `discover/test_reddit_html.py`, remove only the `html_source` case. List every removed case for the PR.
- **Files:** `discover/__main__.py`, `discover/reddit.py`, `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py`, `discover/test_reddit.py`, `discover/test_reddit_html.py`, `discover/test_reddit_feed_source.py`
- **Depends:** collector
- **Criteria:** 1, 2, 3, 24, 25
- **Tests** (new file `test_reddit_feed_source.py`):
  - `SOURCES["reddit"]` is a `FeedSource` with `per_account`.
  - `discover.reddit` has no `search`, `collect` or `html_source`, and `discover.reddit_monitor` cannot be imported.
  - With `reddit` selected, the server wiring starts a `Scheduler` thread (patched), and `refresh_one` refreshes only that account.
  - Feed items have `platform == "Reddit"` and URLs starting `https://www.reddit.com/r/`.
  - A decision saved on `reddit:a1` before the switch is still returned after a refresh through `FeedSource`.

**Waves** (at most three tasks at once):
1. page-markers, feed-account-hook and source-docs, in parallel.
2. reddit-sources.
3. collector.
4. retire-old-path.

**Criterion owners:**

| Criterion | Task |
|---|---|
| 1 | retire-old-path |
| 2 | collector, retire-old-path |
| 3 | feed-account-hook, collector, retire-old-path |
| 4, 5 | reddit-sources |
| 6 | page-markers |
| 7 | page-markers, reddit-sources |
| 8, 9 | reddit-sources (9 also in the scheduler test) |
| 10–14 | collector |
| 15 | page-markers, reddit-sources, collector |
| 16 | reddit-sources |
| 17, 18 | collector |
| 19 | reddit-sources, collector |
| 20–22 | collector |
| 23 | page-markers, reddit-sources |
| 24, 25 | retire-old-path |
| 26 | collector (command); the orchestrator attaches the output |
| 27 | source-docs; the orchestrator writes the HANDOFF row |

**Change from the saved plan:** `reddit.Unavailable` stays without a `reason` attribute. Arctic Shift uses its own `JsonGetter` with reasoned failures.
