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
    - Keep: GET only, `NoRedirect`, only the `User-Agent` (honest `AGENT`) and `Accept` headers, no script execution, no form submission, no cookies. Existing retries, pacing and messages stay, and `test_reddit_fetch.py` passes unchanged.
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
  2. **Ordered snapshots.** The whole body of `Store.refresh`, from reading terms through writing the snapshot and running the scorer, runs under a `threading.Lock` keyed by `(str(Path(self.path).resolve()), self.account, product)`. The locks live in a module-level dict guarded by its own lock. A later refresh reads its sources only after the earlier one has written. Error handling, sorting and scoring are otherwise unchanged. The docstring notes that this covers a single process only.
- **Files:** `discover/feed.py`, `discover/test_feed_refresh_guard.py`
- **Depends:** none
- **Criteria:** 3, 15, 18
- **Tests:**
  - A callable with `per_account = True` receives `account="ann"`, and a plain two-argument lambda still works.
  - Deterministic overlap: refresh 1's source returns v1 and blocks on an `Event`. Refresh 2 starts in a second thread with a source returning v2. Release refresh 1. The stored items end as v2, and refresh 2's source call started only after refresh 1 wrote (recorded order).
  - Refreshes of different products or accounts do not block each other.

### source-docs
- **Goal:** Record the owner's Reddit decisions and the new path in docs. Use role names only, never account names. The orchestrator updates `docs/HANDOFF.md` and attaches the live-check output at delivery.
  - **`docs/product/source-access/reddit-api.md`:** add a section, "Owner decision 2026-12-18 (#187)". It records:
    - collection for all users without an official agreement, by owner decision, the way comparable products do;
    - the source order: our Reddit page retrieval and parser, then the Arctic Shift API (free, no key, about 8 hours of lag, search best effort, archive intervals fully re-read for 12 hours);
    - no bypass, solving or evasion of bot protection, with challenge pages reported as reason `challenge`;
    - user cookies or sessions are never used;
    - profile phrases may reach Arctic Shift search;
    - removed posts are deleted and kept as ID-only tombstones for 30 days;
    - the retired monitor's tables stay unused in existing databases until an owner-approved purge;
    - 15 minutes is a target, not a guarantee: one sequential scheduler, long cycles delay the next, visible in the status command;
    - the terms-of-service risk is accepted by the owner.

    Keep the earlier analysis. Point the top recommendation line at this decision.
  - **`discover/README.md`, "Reddit source" section:** replace the search.json, `reddit.collect` and `html_source` text. Describe:
    - `--sources hn,reddit` starts the Reddit scheduler for every confirmed product of every user (collected again no sooner than 15 minutes after the previous cycle started, including after a failed cycle; long cycles delay the next);
    - local phrase and competitor matching;
    - `python -m discover.reddit_collect status --db PATH` (including last cycle start and duration);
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
    - `name="pages"`, `supports_search=True`. One `Pages` fetch per call through `reddit_fetch.Pages.listings`.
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
    - `name="failover"`. `supports_search` is any of the transports'. `last_source: str | None` is the source of the last successful call.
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
- **Goal:** Finish `discover/reddit_collect.py` as the single collector, with a simple sequential scheduler.
  - Keep the signatures of `collect(db, account, profile, transport, clock)`, `cycle`, `posts`, `channels` and `community_counts`. One `collect` call is one whole product cycle.
  - Remove `ListingTransport`, the `BASE` import and the `BACKFILL_PAGES` and `NEW_PAGES` caps.
  - Never touch the monitor tables `reddit_products`, `reddit_matches`, `reddit_posts` and `reddit_status`.
  - **`setup(db)` (additive only):**
    - `collected_channels` gains `open TEXT DEFAULT '[]'`, a JSON list of `{"low": float, "high": float, "until": float, "next": float | null}`. `low` and `high` are original bounds that only merging widens. `until` is 0 for a plain gap, otherwise the expiry. `next` is pass progress; null means start at `high`;
    - new table `collected_gone(account, product, id, created REAL, PRIMARY KEY(account, product, id))`;
    - `collected_status` gains `source TEXT`, `started INTEGER` and `duration REAL`;
    - `reddit_sources.Health(db).setup()`.
  - **`default_transport(db, clock=time.time)`** returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain.
  - **Constant:** `LAG_GUARD = 12 * 3600`.
  - **Paging rule** (head reads and range passes), with no page cap:
    - Continue while the last page returned a token.
    - Before following a token, require that its epoch is strictly older than the previous token's epoch (or than the top bound, for the first page), and that it has not appeared before in this read.
    - Otherwise stop: this counts as a failure after pages.
  - **`read_channel(transport, kind, argument, state, now)`** returns rows, gone IDs, watermark, open ranges, the served set and a failed flag:
    1. **Range passes first,** newest first, from `before:<next or high>` down to `low`:

       | Pass outcome | Plain gap (`until = 0`) | Guarded range (`until > 0`) |
       |---|---|---|
       | Reaches `low` | Closed | `next` reset to null; kept with original bounds until `until <= now` |
       | Fails after pages, or the token stops progressing | `next` = oldest epoch fetched | Same |
       | Fails on its first request | Unchanged | Unchanged |

       Drop ranges with `high` below the 30-day floor. Drop guarded ranges once `until <= now` and `next` is null.
    2. **Head read,** from no token down to the stop point (watermark, or the 30-day floor on first collection):

       | Head read ends | Result |
       |---|---|
       | Reaches the stop point, or gets no token | Complete |
       | Fails after pages, or the token stops progressing | Posts are kept, watermark = newest seen, and the gap `{low: stop, high: oldest fetched, until: 0, next: null}` is added |
       | Fails on the first request | The channel fails, and its state is unchanged |

    3. **Gone raws** on any page go to the gone IDs, whatever their timestamp, before the watermark filter. Live raws at or below the stop point (or below `low` in a pass) are skipped without validation.
    4. **Lag guard** in head reads and plain-gap passes only. After each successful request with `transport.last_source == "arctic_shift"`:
       - **Top:** the request's `before` value, or `now` without a token.
       - **Bottom:** the oldest post if the page was full and is continued; otherwise the stop point or the range's `low`.
       - If the top is newer than `now − LAG_GUARD`, add `{low: bottom, high: top, until: top + LAG_GUARD, next: null}`.

       Merge overlapping or touching ranges: minimum `low`, maximum `high`, maximum `until`, `next` null. Nothing is added when `last_source` is absent.
    5. **Attribution.** After each successful call, add `getattr(transport, "last_source", None) or getattr(transport, "name", "custom")` to the served set.
  - **`collect`:**
    - Channels are processed in `channels(profile)` order: range passes first, then the head read. Search channels run only when `getattr(transport, "supports_search", True)`.
    - **Failures.** A source failure fails only that channel. If every community channel fails without a page, or a malformed live post is found, write no posts and no channels. Write only status: `unavailable`, `checked`, `started`, `duration` and `due = started + 900`. Log:

      ```
      LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
      ```

      Search failures are logged and skipped.
    - **One transaction on success:**
      - delete the gone IDs and upsert their tombstones;
      - skip tombstoned live posts;
      - merge live posts with their channels;
      - local matching: case-insensitive `(?<!\w)…(?!\w)` for phrases (`phrase:<text>`) and competitor names (`competitor:<name>`), against title + `selftext` for new posts and title + excerpt for stored posts; append matched channels without duplicates;
      - update watermarks and open ranges, and prune posts and tombstones by the floor;
      - status `ready`, with `source` set to the comma-joined union of this cycle's served sets, `started`, `duration`, and `due = started + 900`.
    - **Return** `"ready"` or `"unavailable"`, and set `collect.last_changed`.
  - **`ranking(db, account, profile, clock=time.time, days=7)`** returns `[{"community": "r/x", "matches": n}]`: posts with a phrase or competitor channel in the window, per profile community. Zeros are included. Sorted by matches descending, then by name.
  - **`Scheduler(path, transport_factory=default_transport, on_update=None, clock=time.time, idle=60, gap=2.0)`:**
    - `step()` lists the confirmed profiles for `feed.Store.setup_accounts(path)` through `ProfileStore(path, account).get()` and picks the product with the smallest due time that is not in the future (no status row means 0).
    - If one is found, it runs `collect(db, account, profile, transport_factory(db, clock), clock)`, calls `on_update(account, product)` when posts changed, and returns `gap`.
    - Otherwise it returns `min(idle, seconds until the next due)`.
    - `run(stop)` loops `stop.wait(step())`.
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
    - `status --db PATH` prints `{"sources": Health.rows(), "products": [{account, product, state, started, duration, checked, success, due, source, watermarks, open, ranking}]}`.
    - `live-check --community NAME --query TEXT` builds each transport on its own, with no database, prints four JSON lines `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}` and always exits 0.
    - `once`, `show` and `counts` keep requiring `--account`. `once` uses `default_transport`.
  - **Existing tests:** in `discover/test_reddit_collect.py`, remove only `ListingTransportTests`. Every other existing case passes unchanged.
- **Files:** `discover/reddit_collect.py`, `discover/test_reddit_collect.py`, `discover/test_reddit_chain.py`, `discover/test_reddit_scheduler.py`
- **Depends:** reddit-sources, feed-refresh-guard
- **Criteria:** 2, 3, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 26
- **Tests:**
  - **`test_reddit_chain.py`:**
    - A first backfill over a stub with 60 full pages within 30 days completes in one cycle, reaches the floor, and leaves no open gap.
    - A repeated token stops the read: posts are kept and a gap opens. The same holds for a token that is not older.
    - A gone post with an unchanged timestamp at or below the watermark is deleted.
    - Page source gone, then a later live Arctic Shift copy, is not re-inserted.
    - The page head succeeds and the Arctic Shift continuation fails: page posts are kept, a gap opens, and it is filled first in the next cycle.
    - **Mixed lag case:** the page head's oldest post is now − 2 hours, and the Arctic Shift continuation returns only posts older than 13 hours (one variant) or an empty page (another). A guarded range with `high = now − 2 h` is kept. A post at now − 5 hours added to the archive later is collected at the start of a later cycle.
    - **Late arrival after a successful re-check:** cycle 2 re-checks the guarded range fully and finds nothing. In cycle 3, a post near the range's `high` appears in the archive and is collected. The range kept its original `low` and `high`, and it is dropped only after `until`.
    - An archive-only head with 8-hour lag collects a late-ingested post.
    - A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`.
    - A search timeout still gives `ready`.
    - The same ID from both sources and two channels is stored once.
    - A post at now − 11 hours appears in `FeedSource` after one cycle.
    - When both sources fail, `FeedSource` returns the previous posts, and an HN stub refresh stays `ready`.
    - **Attribution:** in one `collect`, pages answer the first community, then a challenge stops pages and Arctic Shift answers the rest, so `source` is `pages,arctic_shift`.
    - `ranking` counts with zeros, and `status` prints every field.
    - `live-check` prints four lines (including `challenge`) and creates no database.
    - A pre-existing `reddit_products` row is unchanged after `setup`.
    - The cycle failure log has reason and `at=`, and no post text.
  - **`test_reddit_scheduler.py`** (fake clock):
    - Two accounts are both due: `step()` collects the older due first, then the other, with no opt-in.
    - A product is not collected again before `started + 900`.
    - A slow cycle delays the next product's start; that product is still collected afterwards, and each product's consecutive starts are at least 900 seconds apart.
    - **Failed product:** A's cycle is `unavailable`, and its `due` equals `started + 900`. The next `step()` collects B, not A, and A is not picked again before its due time.
    - `status` shows `started` and `duration`.
    - `on_update` fires only when posts changed.
    - After an Arctic Shift 429 in one cycle, the next product's cycle within the hour makes zero Arctic Shift opener requests.
    - A second product whose fresh transport is answered only by Arctic Shift has `source == "arctic_shift"`.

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
