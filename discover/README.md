# Discover search demo

Run from the repository root with Python 3.11+ and no extra packages.

    python -m discover scheduler "social media scheduling" "content calendar"

Open http://127.0.0.1:8767/api/discover. The local server refreshes on launch
and 15 minutes after each completed search. Stop with Ctrl+C. Restart with
`python -m discover scheduler` to reuse settings or pass replacement phrases.
For a single JSON snapshot use `python -m discover scheduler --once`.
Keep terms public. Queries go to the HN Algolia index.

## Feed contract

One process serves one product. The local SQLite file under .runs stores
per-product settings and the latest complete snapshot. This is a single-user
development service without account authentication. Keep it on loopback.

- `checked` records the last attempt and `last_success` the last complete
  refresh in UTC. A successful search replaces the snapshot, including when
  the result is empty. A failed phrase discards the whole partial batch.
- `state` is pending before search, ready or empty on success, unavailable
  on initial failure and stale with previous data after a later failure.
  In the UI show uncertainty for stale results and disable reply actions.
- Key each card by productId and id. Render title as plain text. Show the
  original URL, platform, community, posted time and matched_terms.
  Prioritize request candidates. Keep uncertain, closed and promotion separate.
  These English heuristics cannot verify buyer intent or the current status
  of a conversation. No generation, automatic posting or fit score is enabled.

The adapter searches up to eight phrases, takes the latest 50 Ask HN hits per
phrase and checks literal matches locally. It stores no post body. Older hits
can fall out of the window. The demo does not track replies.

## Reddit source

    python -m discover scheduler "scheduling tool" --sources hn,reddit

`--sources` takes a comma-separated subset of `hn` and `reddit`; the default
is `hn`. `discover/reddit.py` reads the public `search.json` listing without
OAuth (latest 25 link posts per phrase from the past month) and returns items
with platform `reddit`, community `r/<subreddit>`, the canonical post link and
an `excerpt` of up to 280 characters with `u/` mentions masked. Author names
are not stored. Removed or deleted posts are skipped; a post matched by several
phrases appears once. Requests send a descriptive User-Agent, a 10 s timeout,
at least 2 s between requests and up to 3 retries with exponential backoff and
jitter on 429, 5xx or network errors. Any other error, or exhausted retries,
fails the refresh, so the feed becomes unavailable or stale and keeps the last
snapshot. Any callable `source(product, terms) -> items` can replace it via
`Store.refresh(product, sources=[...])`. Offline tests: `discover/test_reddit.py`.

`discover/reddit_html.py` parses Reddit page HTML that the caller supplies and
never fetches. `parse_listing(html)` reads feed and search pages
(`shreddit-post` and search post units) into the same item shape, skipping
removed posts and duplicates. `parse_thread(chunks)` returns comments with id,
parent, depth, text and posted time, building the tree from each comment's
explicit `parentid` so chunk order does not matter; the latest copy of an
edited comment wins and deleted comments keep their place with no text.
`reddit.html_source(provider)` turns `provider(phrases) -> [html, ...]` into a
source; defaults are unchanged. Offline tests: `discover/test_reddit_html.py`.

## Stack Exchange and Lemmy sources

    python -m discover scheduler "scheduling tool" --sources hn,stackexchange,lemmy

`--sources` also accepts `stackexchange` and `lemmy`. `discover/stackexchange.py`
searches the newest 25 questions per phrase through the keyless
`/2.3/search/advanced` API on each site in `--se-sites` (comma-separated, default
`softwarerecs`); items use platform `stackexchange`, the site as community, the
question link, the HTML-unescaped title and a plain-text body excerpt.
`discover/lemmy.py` searches the newest 25 posts per phrase through
`/api/v3/search` on `--lemmy-instance` (default `lemmy.world`) without login;
items use platform `lemmy`, the community name and the post's canonical link.
Neither stores author names; `@user` mentions in excerpts are masked. Removed or
deleted Lemmy posts are skipped, phrases are matched literally and an item
matched by several phrases appears once. `discover/live.py` sends a 10 s
timeout, waits at least 1 s between requests and retries 429, 5xx and network
errors up to 3 times with exponential backoff and jitter; gzip responses are
decompressed. The Stack Exchange client waits out the API `backoff` field and
stops once `quota_remaining` reaches 0. Any failure fails the refresh, so the
feed turns unavailable or stale and keeps the last snapshot. Offline tests:
`discover/test_stackexchange.py` and `discover/test_lemmy.py`.

## Decisions

Each item carries `decision` (`pass`, `watch`, `ready` or null) and `decided`
(UTC time of the latest decision or null). Save one with:

    POST /api/discover/decisions
    Content-Type: application/json

    {"item": "hn:123", "decision": "watch"}

The response is 200 with the updated item. Status codes: 400 for a missing
or non-JSON content type, a missing or invalid Content-Length, a body over
4096 bytes, malformed JSON, a non-object body, missing or non-string fields or
an unknown decision value; 403 for a wrong Host header; 404 for another path
or an item not in the current feed. Rejected requests store nothing.

Every saved decision is kept as ordered history in SQLite. Decisions and
history survive refreshes, items that leave and return to the feed, and
restarts. History is not returned over HTTP.

## Verification

Run `python -B -m unittest discover.test_feed` for offline tests.
On 17 Dec 2026 at 12:22 UTC, `python -B -m discover smoke67 CRM "project management" --once`
returned 12 distinct threads. The classifier marked [one request candidate](https://news.ycombinator.com/item?id=50930585),
two promotions and nine uncertain results. This snapshot demonstrates retrieval.
It does not establish recurring demand or willingness to pay.
