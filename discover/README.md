# Discover search demo

Run from the repository root with Python 3.11+ and no extra packages.

    python -m discover scheduler "social media scheduling" "content calendar"

Open http://127.0.0.1:8767/api/discover. The local server refreshes on launch
and 15 minutes after each completed search. Stop with Ctrl+C. Restart with
`python -m discover scheduler` to reuse settings or pass replacement phrases.
For a single JSON snapshot use `python -m discover scheduler --once`.
Keep terms public. Queries go to the HN Algolia index.

## Feed contract

One process serves one product for one account. The local SQLite file under
.runs stores per-product settings and the latest complete snapshot. There is
no sign-in yet. Keep it on loopback.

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

## Screen

Open http://127.0.0.1:8767/ for the feed page. It is plain HTML, CSS and
JavaScript from `discover/web` with no build step and no external assets.
The page calls `/api/auth/me`: on 401 it shows sign-in and sign-up, otherwise
the feed with a sign-out button. If the server has no sign-in routes, the feed
opens directly. Cards show the title as plain text, platform, community,
posted time, an "Open original" link and Pass, Watch and Ready buttons that
call the decision API. Loading, pending, empty, stale (last success shown,
actions disabled), unavailable and session-ended states have distinct
messages. Only `/`, `/web/index.html`, `/web/app.js` and `/web/app.css` are
served, with `X-Content-Type-Options: nosniff` and a `default-src 'self'`
Content-Security-Policy; any other `/web/` path returns 404.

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

## Accounts

Every product, item and decision belongs to exactly one account. The account
is fixed per process: `--account <name>` or the `DISCOVER_ACCOUNT`
environment variable, the flag winning if both are set, and `owner` when
neither is set. `Store(path)` also acts as `owner`. A name must match
`[a-z0-9][a-z0-9_-]{0,63}`, otherwise the command exits with an argument
error before anything is written.

    python -m discover scheduler --account fixture-second

The server never reads an account from the request body, query string or
headers. Two accounts can use the same product name in one file without
affecting each other. Another account's product or item looks the same as a
missing one: 404 over HTTP and KeyError from the Store, and history is empty.

Opening a database created before accounts existed assigns all existing
products, snapshots and decisions to `owner` in one transaction. Reopening it
changes nothing.

## Verification

Run offline tests from the repository root:

    python -B -m unittest discover.test_feed discover.test_decisions discover.test_decisions_http discover.test_accounts discover.test_accounts_http discover.test_web

On 17 Dec 2026 at 12:22 UTC, `python -B -m discover smoke67 CRM "project management" --once`
returned 12 distinct threads. The classifier marked [one request candidate](https://news.ycombinator.com/item?id=50930585),
two promotions and nine uncertain results. This snapshot demonstrates retrieval.
It does not establish recurring demand or willingness to pay.

## Product facts

Use `FactStore(path)` from `discover.facts` with the same SQLite path as the
Discover feed store. Call `save(product, facts)` with a non-empty list of
dictionaries containing `kind`, `name`, `value`, `source`, and `dated`. The
supported kinds are `audience`, `task`, `capability`, and `limit`. Capability
values are `supported` and `unsupported`.

Product and fact names must contain text and have at most 80 characters after
trimming whitespace. Values must contain text and have at most 500 characters.
Each fact needs a source reference containing text and at most 500 characters
after trimming, and a calendar date in `YYYY-MM-DD` format no later than today
in UTC. The store preserves strings verbatim and treats sources as references
for the reader. Each batch may contain a kind and name pair only once. A bad
batch raises `ValueError` and leaves existing facts intact.

`save` appends an entire batch in one transaction and returns the product's
current facts. After reopening the database, `facts(product)` returns the same
current facts in save order. Resaving a kind and name moves it to its latest
position. `history(product, kind, name)` returns all saved entries for that
fact in order, with a UTC `saved` timestamp for each. When evidence is absent,
`capability(product, name)` returns `unknown` with `None` for `source` and
`dated`.

Run the offline regression tests with `python -B -m unittest discover.test_facts`.
