UI: none

## Approach

`discover/reddit_collect.py` (#155) becomes the only path from Reddit into the feed:

- **Feed source.** A new feed source reads the collector's stored posts, so the feed never calls Reddit directly.
- **Two transports.** The collector reads through a new failover transport that wraps exactly two transports in a fixed order: a Reddit page transport (built on `reddit_fetch.Pages` and `reddit_html.parse_listing`), then an Arctic Shift transport.
- **Health table.** A new table, shared by all products, records each source's health and its back-off after HTTP 429.
- **Local matching.** Phrases and competitors are matched against posts already collected. Reddit-wide search runs only when a transport supports it and answers.
- **Retired paths.** The old search.json feed source, the HTML feed source and the server monitor are removed.
- **Commands.** A status command and a live-check command are added to the collector CLI.

Two existing details shape the design:

- **Partial failures must not stale the feed.** `feed.Store.refresh` fails as a whole: one source raising puts the entire feed into the `stale` state. So the Reddit feed source never raises because of a Reddit outage. It runs the due-gated collector cycle and then returns whatever is stored. If both sources are down, the last posts stay in the feed (criterion 18), and the HN and other sources are unaffected.
- **The feed source needs the account.** Feed sources are called as `source(product, terms)` without the account. `Store.refresh` gets a small, backward-compatible hook to pass it.

## Files and why

| File | Change |
|---|---|
| `discover/reddit_sources.py` (new) | `SourceFailure`, `PageTransport`, `ArcticShiftTransport`, `Health`, `Failover`, logger `discover.reddit` |
| `discover/reddit_fetch.py` | `Unavailable` carries a `reason`. `is_challenge(html)` added. `Pages._get` raises reason `challenge` instead of returning a challenge page, and gives reasons for 403, 429, timeout, connection and unreadable failures. The existing messages and behavior stay. |
| `discover/reddit.py` | `Unavailable` carries a `reason`. `Client.get` sets it. `search`, `collect`, `html_source` and `BASE` are removed (the old path). `Client`, `excerpt` and `USER_AGENT` stay; `live.py` uses them. |
| `discover/reddit_collect.py` | Per-channel failure handling, local matching, ranking, status columns, `FeedSource`, default transport = `Failover`, CLI `status` and `live-check`. `ListingTransport` is removed (public .json path). `collect`, `cycle`, `posts`, `channels` and `community_counts` keep their signatures. |
| `discover/feed.py` | `Store.refresh` passes `account=self.account` to sources that have `per_account = True`. Other sources are called exactly as today. |
| `discover/__main__.py` | `SOURCES["reddit"]` becomes `reddit_collect.FeedSource(db_path)`, set in `main()` after `--db` is resolved. Module-level key kept so name validation works. |
| `discover/reddit_monitor.py`, `discover/reddit_monitor.md`, `discover/test_reddit_monitor.py` | Deleted (criterion 2) |
| `discover/fixtures/reddit_challenge.html` (new) | Small reconstructed challenge page with the markers seen in the probe: `js_challenge`, a form with a hidden `solution` input, an inline script, no posts. It does not copy Reddit's script. |
| `discover/fixtures/arctic_shift_listing.json`, `discover/fixtures/arctic_shift_search.json` (new) | Recorded-shape Arctic Shift responses with fixed timestamps |
| Existing tests (old path only) | In `test_reddit.py`, remove the cases that call `search`, `collect` or `html_source` (7 cases; the CLI unknown-source case stays). In `test_reddit_html.py`, remove the one `html_source` case. In `test_reddit_collect.py`, remove `ListingTransportTests` (3 cases). The PR lists every removed case. |
| New tests | `discover/test_reddit_sources.py`, `discover/test_reddit_chain.py`, `discover/test_reddit_feed_source.py` |
| Docs | `docs/HANDOFF.md`, `docs/product/source-access/reddit-api.md`, `discover/README.md` (Reddit section), `discover/reddit_fetch.md` (drop the monitor reference) |

## Shared interfaces

### Transport contract (existing, made explicit)

```python
class Transport:
    name: str                      # "pages" | "arctic_shift"
    supports_search: bool
    def community(self, name: str, after: str | None = None) -> tuple[list[dict], str | None]: ...
    def search(self, query: str, after: str | None = None) -> tuple[list[dict], str | None]: ...
```

- Raw post dicts follow the Reddit listing shape the collector already normalizes:
  - required keys: `id` (`[0-9a-z]{1,16}`), `title` (str), `selftext` (str), `subreddit` (`\w{1,32}`), `permalink` (starts with `/r/`), `created_utc` (float);
  - optional key: `removed_by_category` (str or None).
- Transports never return an `author` key. A deleted author is mapped to `removed_by_category="deleted"`.
- Posts come newest first. The collector reads `name` and `supports_search` with `getattr` defaults (`"custom"`, `True`), so the existing test fakes keep working.
- **Paging tokens:**
  - `"before:<int epoch>"` means "posts older than this".
  - `PageTransport` returns no token for search. For a community it returns `"before:<oldest created_utc>"` when its single page had posts.
  - `Failover` sends every `before:` token to Arctic Shift. So a page-source backfill or gap continues through Arctic Shift for older pages, and a first collection still reaches 30 days (criterion 10).

### Failures

```python
REASONS = ("403", "429", "timeout", "connection", "unreadable", "challenge")

class SourceFailure(reddit.Unavailable):
    def __init__(self, source: str, reason: str, message: str = ""): ...
    # .source, .reason
```

Both transports convert every failure into `SourceFailure`:

| Failure | Reason |
|---|---|
| HTTP 403 and other 4xx | `"403"` (4xx keeps its code in the message) |
| HTTP 429 | `"429"` |
| 5xx after retries, or connection errors | `"connection"` |
| Socket timeout or `TimeoutError` | `"timeout"` |
| Wrong content type, bad JSON, wrong shape, or any raw post failing validation | `"unreadable"` |
| Challenge page | `"challenge"` |

A listing page that parses to zero posts and is not a challenge page is `"unreadable"`, never an empty listing (criterion 6).

### `reddit_fetch.is_challenge(html: str) -> bool`

Returns True when the page has no `shreddit-post` and no `search-post-unit`, and either contains `js_challenge` or has a form with an input named `solution`. `Pages._get` runs this check after reading a 200 `text/html` body and raises `Unavailable(reason="challenge")`.

`Pages` never executes scripts, never sends POST, never submits forms and never follows redirects (the existing `NoRedirect` stays). It sends only `User-Agent` and `Accept`.

### `PageTransport(pages=None, parser=reddit_html)`

- `community(name)` fetches `https://www.reddit.com/r/<name>/new/`. `search(query)` fetches `/search/?q=…&sort=new&type=posts`.
- Each call makes exactly one GET through `Pages` (existing 2-second pacing and honest `AGENT`).
- Parsed items are converted to raw dicts: `id` without the `reddit:` prefix, `permalink` from the URL, `created_utc` from `posted`, and `selftext` from the excerpt. That is the only body the page offers.
- After a `challenge`, `403` or `429` in a run, the instance raises the same `SourceFailure` for the rest of that run without sending more requests. This keeps one challenged run from hammering Reddit.

### `ArcticShiftTransport(client=None)`

- Base `https://arctic-shift.photon-reddit.com/api/posts/search`.
- `community`: `subreddit=<name>&limit=100&sort=desc[&before=<epoch>]`.
- `search`: `query=<q>&limit=100&sort=desc[&before=<epoch>]`, with a timeout of 10 seconds.
- Reads `{"data": [...]}` through `reddit.Client` (User-Agent, 2-second minimum delay, retries with back-off).
- Returns `"before:<oldest>"` when it gets a full page of 100, otherwise None.
- Dev confirms the parameter names against Arctic Shift's public API documentation and the live-check before recording fixtures. Any shape mismatch is `"unreadable"`.

### `Health(db, clock=time.time)`

Table `collected_sources(source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER, reason TEXT, failures INTEGER, backoff_until INTEGER)`.

- `blocked(source) -> bool`: true while `clock() < backoff_until`.
- `ok(source)`: sets state `ready`, success time, failures = 0.
- `failed(source, reason)`: sets state `failing`, failure time and reason, and increments `failures`. When the reason is `"429"` it sets `backoff_until = now + 3600` (criterion 9).
- `rows() -> list[dict]`.

### `Failover(transports, health, clock=time.time)`

- Constructed only with `[PageTransport(), ArcticShiftTransport()]` in `reddit_collect.default_transport(db)`, which is the only place that builds the chain (criteria 4 and 8).
- For each call it tries the transports in order. It skips a transport that is `blocked`, or that already failed with a run-stopping reason in this run. A `before:` token goes straight to `arctic_shift`.
- Each failed request is logged:

  ```
  LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s", ...)
  ```

  `kind` is `community` or `search`. The log never includes post text, phrases, query strings or credentials (criterion 19).
- When no transport answers, it raises `SourceFailure("failover", <last reason>)`.
- It records `answered: set[str]` for the run. `supports_search` is true if any transport supports search.

### Collector changes (`reddit_collect.collect(db, account, profile, transport, clock)`)

- **Community channels** are read per channel. A `reddit.Unavailable` (which includes `SourceFailure` and `reddit_fetch.Unavailable`) or `OSError` fails only that channel, and its watermark stays. If every community channel fails, the cycle is `unavailable`, and nothing is written except status (criterion 18; the existing snapshot tests stay green).
- **Search channels** run only if `getattr(transport, "supports_search", True)`. Their failures are logged and never fail the cycle (criterion 12).
- **Malformed posts.** A post that fails `normalize` validation still fails the whole cycle with no writes. This is existing behavior, and the existing test keeps it.
- **Local matching** (criterion 11). For each collected or stored post of the product, case-insensitive literal matching with word boundaries runs:
  - phrase text, against the title plus the full `selftext` for new posts, and title plus stored excerpt for stored posts;
  - competitor names, against the same text.

  Matches add channels `phrase:<text>` and `competitor:<name>` (the existing channel names), appended in the existing merge order without duplicates.
- **Removals.** A post later returned as removed or deleted is deleted. This is existing code (criterion 15). The page parser drops removed posts silently, so removal is detected through Arctic Shift, or when a post falls out of the 30-day window.
- **Status.** `collected_status` gets the column `source TEXT`, added by `ALTER TABLE` in `setup` when missing. It holds the comma-joined `answered` sources of the last successful cycle.
- **Old monitor tables.** `setup` drops the old monitor tables (`reddit_products`, `reddit_matches`, `reddit_posts`, `reddit_status`) if they exist. They hold only derived Reddit data, consistent with the "store only what's needed" constraint. The orchestrator should confirm this irreversible purge with the owner.
- **Ranking** (criterion 13): `ranking(db, account, profile, clock, days=7) -> list[{"community": "r/x", "matches": n}]` counts posts with a phrase or competitor channel per profile community over the last 7 days. Zeros are included. It sorts by matches descending, then by name.

### `FeedSource(path, transport_factory=default_transport, clock=time.time)`

- `per_account = True`. Called as `source(product, terms, account=...)`.
- It loads `ProfileStore(path, account).get()`. If there is no profile, the profile is not confirmed, or `profile["product"] != product`, it returns `[]`.
- Otherwise it opens SQLite, runs `setup`, runs `cycle(...)` (gated to 15 minutes) and returns feed items from `posts()`, with:
  - `platform="Reddit"` (criterion 24; the UI badge prints this text unchanged);
  - `url` set to the reddit.com permalink;
  - `intent=feed.classify(title + " " + excerpt)`;
  - `matched_terms` taken from the phrase and competitor channels;
  - `channels`, `productId`, `excerpt`, `posted` and `community`.
- It never raises for source failures. SQLite errors propagate and get the feed's existing `stale` handling.
- Item IDs stay `reddit:<id>`, the same as the old path, so existing decisions keep matching (criterion 25).

### Wiring

- `poll` in `__main__` already calls `refresh_all` every 900 seconds for every account that saved a product through setup. `put_profile` triggers a refresh on confirmation. So every confirmed product of every user is collected every 15 minutes with no per-product opt-in (criterion 3).
- Reddit is enabled server-wide by the operator's existing `--sources hn,reddit` flag, which the README documents. The default stays `hn`, so offline local runs never touch the network.

### CLI (`python -m discover.reddit_collect`)

- `status --db PATH` (no `--account`) prints JSON (criterion 20):

  ```
  {"sources": Health.rows(),
   "products": [{"account", "product", "state", "checked", "success", "source",
                 "watermarks": {channel: epoch}, "ranking": [...]}]}
  ```

- `live-check --community NAME --query TEXT` builds each transport on its own, without `Failover` or a database. For each of `pages` and `arctic_shift`, and for each of `community` and `search`, it prints one JSON line (criterion 21):

  ```
  {"source", "page", "real_posts": posts > 0, "posts", "reason", "newest_lag_hours"}
  ```

  It exits 0 even when sources fail, because the output is the evidence.
- `once`, `show` and `counts` stay. `once` uses `default_transport(db)`.

## Risks and edge cases

- **Arctic Shift is a third party.** Its API shape, rate limits and uptime are unverified beyond one probe. Keyword search timed out, so search is best effort. Lag is about 8 hours, inside the 12-hour target. Its data may not reflect later deletions.
- **Profile phrases go to a third party.** Arctic Shift search sends profile phrases to Arctic Shift. Today they go to Reddit. The source-access note will state this.
- **The page source will mostly fail with `challenge`.** The once-per-run stop keeps request volume low. Failover then sends everything to Arctic Shift.
- **First collections are slow.** Collection runs inline in feed refresh. A first backfill (up to 15 communities × 15 pages at 2 seconds each) can take minutes. It blocks only that account's refresh, in a daemon thread. Later cycles take at most 3 pages per channel.
- **Overlapping refreshes.** A profile confirmation and a poll tick can run concurrently for the same product. Writes are transactional and idempotent (`INSERT OR REPLACE`), so the worst case is one duplicate cycle.
- **Thin page-source text.** Page-source posts have only an excerpt as their body, so local matching on them sees less text than on Arctic Shift posts.
- **Stale channels after profile edits.** Local channels on stored posts are add-only. A removed phrase leaves old channels until the post ages out of the 30-day window. This is acceptable for V1.
- **Irreversible purge.** Dropping the monitor tables cannot be undone. They hold no user decisions, which live in `decisions`.
- **Terms of service.** By owner decision, collection runs without Reddit's agreement (recorded in ADR 0003 and the source-access note).

## Verification by criterion

All automated checks use fake openers and recorded fixtures, with no network.

| # | Check |
|---|---|
| 1 | Test: `__main__.SOURCES["reddit"]` is a `FeedSource`. `reddit` has no `collect`, `search` or `html_source`. A refresh with the Reddit source returns only collector posts. |
| 2 | `reddit_monitor*` files are gone. Test: `setup` drops the legacy tables, and nothing creates them. |
| 3 | Test: two accounts with confirmed profiles both collect through `refresh_all`. A second call inside 900 seconds makes no requests. |
| 4, 8 | Test: `default_transport` returns `Failover` with transport names `["pages", "arctic_shift"]` exactly. Test: a stub transport with the same interface plugged into `collect` works unchanged. |
| 5 | Test: the page source fails with 403, 429, timeout, connection, unreadable and challenge (one test each). Arctic Shift receives the same community request in the same call, and its posts are stored. |
| 6, 7 | Test: the challenge fixture raises reason `challenge` and never produces a listing. The recorded opener sees exactly one GET, no POST, no second request to that URL, and no request containing `solution`. |
| 9 | Test: 429 sets `backoff_until`. A later cycle within the hour sends no request to that source. The pacing sleeps are recorded. Both transports send their honest User-Agent. |
| 10 | Existing backfill and watermark tests, plus a test that a page-source first page continues to Arctic Shift through `before:` until the 30-day floor. |
| 11 | Test: a community post whose text contains "Calendly" gets `competitor:Calendly` with no search call. Test: `supports_search=False` still yields phrase channels. |
| 12 | Test: search raises a timeout or challenge, and the cycle is `ready` with community posts. |
| 13 | Test: the ranking counts matched posts per community over 7 days, with zeros, and appears in the `status` output. |
| 14 | Test: the same ID from both sources and several channels is stored once, with all channels. |
| 15 | Existing test, plus: an Arctic Shift post with `removed_by_category` deletes the stored post, and the next feed refresh drops it. |
| 16 | Existing test, plus: an Arctic Shift fixture with `author` stores no author anywhere. |
| 17 | Test: a fixture post timestamped now − 11 hours appears in `FeedSource` output after one cycle. |
| 18 | Test: both transports fail. `FeedSource` returns the previous posts, the feed state is not `stale` because of Reddit, and the HN items refresh. |
| 19 | Test with `assertLogs("discover.reddit")`: source, reason and `at=` are present. Post text, phrases and the query are absent. |
| 20 | Test: the `status` JSON has all listed fields per source and per product. |
| 21 | Test: `live-check` with fake openers prints four lines with `real_posts` true or false and reasons, including `challenge`. The database file is not created. |
| 22 | The new test files cover each listed case. |
| 23 | Test: the recorded `Request` headers for both transports contain no `Cookie` and no `Authorization`. |
| 24 | Test: feed items have `platform == "Reddit"` and a URL starting `https://www.reddit.com/r/`. No UI files change. |
| 25 | Test: a decision on `reddit:a1` made before switching remains after a refresh through `FeedSource`. |
| 26 | The orchestrator attaches the laptop `live-check` output to the PR. |
| 27 | Review: the `docs/HANDOFF.md` and `reddit-api.md` text. |
| All | `ruff check` and the full `python -B -m unittest discover -s discover -t .` run green. The PR lists the removed old-path test cases. |
