### page-challenge
- **Goal:** Make `discover/reddit_fetch.Pages` report precise failure reasons and detect Reddit's challenge page without ever trying to pass it.
  - `Unavailable(OSError)` gets a keyword argument `reason`, stored as the attribute `.reason`. Allowed values: `"403"`, `"429"`, `"timeout"`, `"connection"`, `"unreadable"`, `"challenge"`. Keep every existing message text and the existing behavior, so `test_reddit_fetch.py` passes unchanged.
  - Mapping in `Pages._get`:

    | Failure | Reason |
    |---|---|
    | HTTP 429 (also sets `limited`, as today) | `"429"` |
    | Any other 4xx | `"403"`, with the actual code kept in the message |
    | 5xx after the three attempts | `"connection"` |
    | `TimeoutError` or `socket.timeout` after the attempts | `"timeout"` |
    | Other `OSError` or `HTTPException` after the attempts | `"connection"` |
    | Status other than 200, wrong content type, oversized, empty or invalid encoding | `"unreadable"` |
    | Already limited in this run | `"429"` |

  - Add `is_challenge(html: str) -> bool`. It returns True when the page contains no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a `<form>` with an `<input>` named `solution`.
  - `_get` calls `is_challenge` after reading a 200 `text/html` body. On a challenge page it raises `Unavailable("Reddit returned a challenge page", reason="challenge")`, so a challenge page is never returned to a parser.
  - `Pages` keeps:
    - GET only, with the existing `NoRedirect`;
    - only the `User-Agent` (existing honest `AGENT`) and `Accept` headers;
    - no script execution, no form submission, no second request to the same URL after a challenge, and no cookie handling.
  - Add `discover/fixtures/reddit_challenge.html`. It is a small reconstructed page (about 1–2 KB) with the markers seen in the 2026-12-18 probe: the text `js_challenge`, an inline `<script>`, and a `<form method="post">` with a hidden `<input name="solution">`. It has no post markup and copies no Reddit script.
- **Files:** `discover/reddit_fetch.py`, `discover/fixtures/reddit_challenge.html`, `discover/test_reddit_challenge.py`
- **Depends:** none
- **Criteria:** 6, 7, 23
- **Tests:**
  - The challenge fixture served as 200 `text/html` raises `Unavailable` with reason `"challenge"`. The fake opener saw exactly one GET request, no POST, no request body and no URL containing `solution`.
  - `is_challenge` is false for the existing `reddit_listing.html` and `reddit_search.html` fixtures.
  - Each mapped failure (403, 429, timeout, connection error, wrong content type) carries its reason.
  - The recorded request headers contain no `Cookie` and no `Authorization`.

### feed-account-hook
- **Goal:** Let a feed source receive the account without changing any existing source.
  - In `discover/feed.py`, `Store.refresh` calls `source(product, terms, account=self.account)` when `getattr(source, "per_account", False)` is true. It calls `source(product, terms)` otherwise, exactly as today.
  - Nothing else in `refresh` changes: error handling, sorting and scorer.
- **Files:** `discover/feed.py`, `discover/test_feed_account_hook.py`
- **Depends:** none
- **Criteria:** 3
- **Tests:**
  - A callable object with `per_account = True` receives `account="ann"` from `Store(path, account="ann").refresh(...)`.
  - A plain two-argument lambda source still works unchanged.

### source-docs
- **Goal:** Record the owner's Reddit decisions and the new collection path in project docs. Use role names only, never account names. The orchestrator updates the `docs/HANDOFF.md` row and attaches the live-check output at delivery.
  - **`docs/product/source-access/reddit-api.md`:** add a dated section, "Owner decision 2026-12-18 (#187)". It records that:
    - Reddit collection runs for all users without an official agreement, by owner decision, the way comparable products do;
    - the sources are, in fixed order, our Reddit page retrieval and parser first, then the Arctic Shift API (free, no key, listings about 8 hours behind, keyword search best effort);
    - the page source does not bypass, solve or evade Reddit's bot protection, and reports challenge pages as failures with reason `challenge`;
    - logged-in user cookies or sessions are never used;
    - profile phrases may be sent to Arctic Shift search;
    - the terms-of-service risk is accepted by the owner.

    Keep the earlier analysis. Change the top recommendation line so it points to this decision.
  - **`discover/README.md`, "Reddit source" section:** replace the search.json, `reddit.collect` and `html_source` text. Describe:
    - `--sources hn,reddit` enables the collector-backed source for every confirmed product of every user;
    - the 15-minute cadence;
    - local phrase and competitor matching;
    - `python -m discover.reddit_collect status --db PATH`;
    - `python -m discover.reddit_collect live-check --community NAME --query TEXT`;
    - that the server monitor is retired.
  - **`discover/reddit_fetch.md`:** remove the reference to the monitor. State that `Pages` is used by the collector's page source, and that a challenge page raises reason `challenge`.
- **Files:** `docs/product/source-access/reddit-api.md`, `discover/README.md`, `discover/reddit_fetch.md`
- **Depends:** none
- **Criteria:** 27
- **Tests:** none (documentation; checked in review)

### reddit-sources
- **Goal:** Create `discover/reddit_sources.py` with the two transports, source health and the failover wrapper. Logger: `LOG = logging.getLogger("discover.reddit")`.
  - **Contracts:**
    - Every transport has `name: str`, `supports_search: bool`, and two methods, `community(name, after=None) -> (list[dict], str | None)` and `search(query, after=None) -> (list[dict], str | None)`.
    - Posts come newest first. Raw dict keys: `id` (`[0-9a-z]{1,16}`), `title` (str), `selftext` (str), `subreddit` (`\w{1,32}`), `permalink` (starts with `/r/`), `created_utc` (float), `removed_by_category` (str or None).
    - There is never an `author` key. A deleted author maps to `removed_by_category="deleted"`.
    - Any raw post that fails validation makes the whole response `"unreadable"`.
    - Paging token: `"before:<int epoch>"`.
  - **`REASONS`** is a tuple: `"403"`, `"429"`, `"timeout"`, `"connection"`, `"unreadable"`, `"challenge"`.
  - **`class SourceFailure(reddit.Unavailable)`:** `__init__(self, source, reason, message="")`, with attributes `.source` and `.reason`.
  - **`PageTransport(pages=None, parser=reddit_html)`:**
    - `name="pages"`, `supports_search=True`.
    - `community(name)` gets `/r/<name>/new/`; `search(query)` gets `/search/?…`. Both go through `reddit_fetch.Pages.listings` as one GET per call.
    - It converts `reddit_fetch.Unavailable` to `SourceFailure("pages", e.reason)`.
    - Zero parsed posts on a non-challenge page is `"unreadable"`.
    - It converts parsed items to raw dicts: strip the `reddit:` prefix, take `permalink` from the URL, `created_utc` from `posted`, and `selftext` from the excerpt.
    - `community` returns `"before:<oldest>"` when it found posts, otherwise None. `search` always returns None.
    - After a `"challenge"`, `"403"` or `"429"` failure, the instance raises the same `SourceFailure` for every later call without sending a request.
  - **`ArcticShiftTransport(client=None)`:**
    - `name="arctic_shift"`, `supports_search=True`.
    - Uses `reddit.Client(min_delay=2.0)` with the existing honest User-Agent.
    - Base `https://arctic-shift.photon-reddit.com/api/posts/search`. Community: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`. Search: `query=<q>&limit=100&sort=desc[&before=<epoch>]`. Confirm the parameter names against Arctic Shift's public API documentation.
    - Reads `{"data": [...]}`. Returns `"before:<oldest>"` only when it got 100 posts.
    - `reddit.Unavailable` does not carry a reason, so derive it from `error.__cause__`: `HTTPError` 429 is `"429"`, other 4xx is `"403"`, 5xx is `"connection"`, `TimeoutError` or `socket.timeout` (also inside `URLError.reason`) is `"timeout"`, any other `URLError` or `OSError` is `"connection"`.
    - Bad JSON, a bad shape or an invalid post is `"unreadable"`.
  - **`Health(db, clock=time.time)`:**
    - `setup()` creates `collected_sources(source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER, reason TEXT, failures INTEGER, backoff_until INTEGER)`.
    - `blocked(source)`: true while `clock() < backoff_until`.
    - `ok(source)`: state `ready`, success time, `failures=0`.
    - `failed(source, reason)`: state `failing`, failure time and reason, `failures+1`. When the reason is `"429"`, `backoff_until = now + 3600`.
    - `rows() -> list[dict]`.
  - **`Failover(transports, health, clock=time.time)`:**
    - `name="failover"`. `supports_search` is any of the transports'. `answered: set[str]`.
    - For each call, try the transports in order. Skip one that is `blocked`, or that already failed in this run with `"challenge"`, `"403"` or `"429"`.
    - Send a `"before:"` token directly to the transport named `arctic_shift`.
    - On each failure, call `health.failed` and log:

      ```
      LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", name, kind, reason, iso_utc)
      ```

      `kind` is `community` or `search`. Never log the community name, phrases, query, post text or credentials.
    - On success, call `health.ok` and add the source to `answered`.
    - When nothing answers, raise `SourceFailure("failover", last_reason)`.
  - **Fixtures:** add `discover/fixtures/arctic_shift_listing.json` and `discover/fixtures/arctic_shift_search.json`. They have the recorded Arctic Shift shape and fixed timestamps, include one post with an `author` field, one with `[deleted]` as author and one with `removed_by_category` set.
- **Files:** `discover/reddit_sources.py`, `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json`, `discover/test_reddit_sources.py`
- **Depends:** page-challenge
- **Criteria:** 4, 5, 7, 8, 9, 16, 19, 23
- **Tests:**
  - For each of 403, 429, timeout, connection, unreadable and challenge on the page source, the same community call is answered by Arctic Shift, and both health rows are updated.
  - A 429 sets `backoff_until`, and a call within the hour sends no request to that source.
  - After a challenge, a second `PageTransport` call sends no request.
  - A `before:` token goes straight to Arctic Shift.
  - Both sources failing raises `SourceFailure`.
  - Arctic Shift raw dicts never contain `author`, and a deleted author maps to `removed_by_category`.
  - `assertLogs("discover.reddit")` shows source, reason and `at=`, and no query or post text.
  - The recorded `Request` headers of both transports carry only the honest User-Agent: no `Cookie`, no `Authorization`.
  - `Client` pacing sleeps are recorded.

### collector
- **Goal:** Finish `discover/reddit_collect.py` as the single Reddit collector. Keep the signatures of `collect(db, account, profile, transport, clock)`, `cycle`, `posts`, `channels` and `community_counts`. Remove `ListingTransport` and its `BASE` import.
  - **`setup(db)`:**
    - adds the column `source TEXT` to `collected_status` with `ALTER TABLE` when it is missing;
    - calls `reddit_sources.Health(db).setup()`;
    - runs `DROP TABLE IF EXISTS` for `reddit_products`, `reddit_matches`, `reddit_posts` and `reddit_status` (the retired monitor tables).
  - **`default_transport(db, clock=time.time)`** returns `Failover([PageTransport(), ArcticShiftTransport()], Health(db, clock), clock)`. It is the only place that builds the chain.
  - **`collect` changes:**
    - **Community channels.** A `reddit.Unavailable`, `reddit_fetch.Unavailable` or `OSError` fails only that channel; its watermark stays. If every community channel fails, the cycle writes status `unavailable` and nothing else, keeps posts and watermarks, and logs:

      ```
      LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", ...)
      ```

    - **Search channels** run only when `getattr(transport, "supports_search", True)`. Their failures are logged and skipped and never fail the cycle.
    - **Malformed posts.** A `ValueError` from `normalize` still fails the whole cycle with no writes (existing test).
    - **Local matching.** For every new post (title + full `selftext`) and every stored post of the product (title + excerpt), run a case-insensitive literal match with `(?<!\w)…(?!\w)` for each profile phrase (channel `phrase:<text>`) and each competitor name (channel `competitor:<name>`). Append matched channels in order, without duplicates.
    - **Status.** On success, store the comma-joined `transport.answered` (or `getattr(transport, "name", "custom")`) in `collected_status.source`.
  - **`ranking(db, account, profile, clock=time.time, days=7)`** returns `[{"community": "r/x", "matches": n}]`. It counts posts with any phrase or competitor channel created in the window, per profile community. Zeros are included. It sorts by matches descending, then by name.
  - **`FeedSource(path, transport_factory=default_transport, clock=time.time)`:**
    - `per_account = True`. `__call__(product, terms, account)`.
    - It returns `[]` when there is no profile, the profile is not confirmed, or `profile["product"] != product`.
    - Otherwise it connects, runs `setup` and `cycle(db, account, profile, transport_factory(db, clock), clock)`, then returns items from `posts()` with:
      - `platform="Reddit"`;
      - the reddit.com `url`;
      - `intent=feed.classify(title + " " + excerpt)`;
      - `matched_terms` from the phrase and competitor channels (text only);
      - `channels`, `productId`, `community`, `posted`, `excerpt`;
      - IDs `reddit:<id>`.
    - It never raises for source failures. SQLite errors propagate.
  - **CLI:**
    - `--account` becomes required only for `once`, `show` and `counts`. `once` uses `default_transport(db)`.
    - `status --db PATH` prints JSON: `{"sources": Health.rows(), "products": [{account, product, state, checked, success, source, watermarks, ranking}]}`. This needs no profile lookup beyond what `ranking` requires.
    - `live-check --community NAME --query TEXT` builds `PageTransport` and `ArcticShiftTransport` on their own, with no database. For each source and each of `community` and `search`, it prints one JSON line: `{"source", "page", "real_posts", "posts", "reason", "newest_lag_hours"}`. It always exits 0.
  - **Existing tests:** in `discover/test_reddit_collect.py`, remove only the class `ListingTransportTests` (3 cases). Every other existing test must pass unchanged.
- **Files:** `discover/reddit_collect.py`, `discover/test_reddit_collect.py`, `discover/test_reddit_chain.py`
- **Depends:** reddit-sources, feed-account-hook
- **Criteria:** 2, 3, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 26
- **Tests** (new file `test_reddit_chain.py`, with stub transports and fixtures):
  - On a first run, a page-source page followed by Arctic Shift through `before:` reaches the 30-day floor.
  - A community post containing "Calendly" gets `competitor:Calendly` with `supports_search=False`.
  - A search timeout still gives `ready` with community posts.
  - The same ID from both sources and from two channels is stored once, with both channels.
  - An Arctic Shift post with `removed_by_category` deletes the stored post.
  - A post at now − 11 hours appears in `FeedSource` output after one cycle.
  - When both sources fail, `FeedSource` returns the previous posts, and `Store.refresh` with an HN stub leaves the feed `ready`.
  - Two accounts with confirmed profiles both collect, and a second call within 900 seconds sends no request.
  - `ranking` counts with zeros, and `status` prints every field.
  - `live-check` with fake openers prints four lines with `real_posts` and `reason` (including `challenge`), and creates no database file.
  - `setup` drops a pre-created `reddit_matches` table.
  - The cycle failure log has reason and `at=`.

### retire-old-path
- **Goal:** Wire the collector into the server and remove the old Reddit paths.
  - **`discover/__main__.py`:** set `SOURCES["reddit"] = reddit_collect.FeedSource(args.db)` in `main()` after `--db` is resolved. At module level keep a `"reddit"` key, set to `reddit_collect.FeedSource(Path(".runs/discover.sqlite3"))`, so the names list and validation still work. Keep the `--sources` default `hn`.
  - **`discover/reddit.py`:**
    - remove `search`, `collect`, `html_source` and `BASE`;
    - keep `Unavailable`, `Client`, `excerpt`, `USER_AGENT` and `EXCERPT`;
    - update the module docstring: shared HTTP client and helpers, not a feed source;
    - drop the now-unused imports.
  - **Delete** `discover/reddit_monitor.py`, `discover/reddit_monitor.md` and `discover/test_reddit_monitor.py`.
  - **Existing tests:**
    - in `discover/test_reddit.py`, delete only the cases that call `reddit.search`, `reddit.collect` or `reddit.html_source` (all except `test_cli_rejects_unknown_source`), plus helpers and fixtures that become unused;
    - in `discover/test_reddit_html.py`, delete only the case that calls `reddit.html_source`.

    List every removed case for the PR.
- **Files:** `discover/__main__.py`, `discover/reddit.py`, `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py`, `discover/test_reddit.py`, `discover/test_reddit_html.py`, `discover/test_reddit_feed_source.py`
- **Depends:** collector
- **Criteria:** 1, 2, 3, 24, 25
- **Tests** (new file `test_reddit_feed_source.py`):
  - After `main`-style wiring, `SOURCES["reddit"]` is a `reddit_collect.FeedSource` with `per_account`.
  - `discover.reddit` has no `search`, `collect` or `html_source`, and `discover.reddit_monitor` cannot be imported.
  - A refresh through `refresh_all` with the Reddit source returns items with `platform == "Reddit"` and URLs starting `https://www.reddit.com/r/`.
  - A decision saved on `reddit:a1` before the switch is still returned after a refresh through `FeedSource`.

**Waves** (at most three tasks at once):
1. page-challenge, feed-account-hook and source-docs, in parallel.
2. reddit-sources.
3. collector.
4. retire-old-path.

**Changes from the saved plan:**
- `reddit.Unavailable` gets no `reason` attribute. `reddit.py` belongs only to the final task, so the Arctic Shift transport derives reasons from `__cause__` instead.
- The orchestrator delivers criterion 26 (attach the laptop live-check output to the PR) and the `docs/HANDOFF.md` row.
