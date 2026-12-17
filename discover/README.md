# Discover search demo

Run from the repository root with Python 3.11+ and no extra packages.

## Getting started

    python -m discover --auth --sources hn,stackexchange,lemmy

Open http://127.0.0.1:8767/, create an account, enter a product name and up to
ten search phrases, and the feed fills in as the sources answer. Use "Edit
search" to change the phrases later. Data lives in `.runs/discover.sqlite3`;
pass `--db` for another file and `--port` for another port. With `--auth` the
positional product is optional; without it a product is still required, as in
the examples below.

## Product setup

With `--auth` every route below needs a session cookie and returns 401
without one. Each account has one product, stored in the account-scoped Store.

- `GET /api/discover/product` returns 200 with `{"product", "phrases",
  "sources"}` or 404 `{"error"}` when the account has not set one up.
- `PUT /api/discover/product` with JSON `{"product": "Planner", "phrases":
  ["scheduling", "content calendar"]}` saves it and starts a background
  refresh with the server's `--sources`. The product name needs 1 to 80
  characters and there must be 1 to 10 phrases of 1 to 100 characters each
  after trimming. Invalid input returns 400 with `{"error"}` and stores
  nothing. Changing the phrases resets the feed to `pending`.
- `GET /api/discover` and decisions use the signed-in account's product.
  The 15-minute refresh covers every account that has a product.

Offline tests: `discover/test_product_setup.py`.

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
  of a conversation. No reply generation or automatic posting is enabled; the
  optional fit check below adds a score to request cards.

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

## Sign-in

`--auth` turns on email and password sign-in; without it the server behaves
as described above. With `--auth` every `/api/discover` route needs a valid
session and uses that session's account. Without one it returns 401 and
changes nothing. The account still never comes from the body, query string
or headers. Add `--secure-cookies` when the server sits behind HTTPS.

    python -m discover scheduler --auth --secure-cookies

| Route | Request | Success | Errors |
| --- | --- | --- | --- |
| `POST /api/auth/signup` | JSON `{email, password}` | 201 `{"email"}`, sets cookie | 400 invalid email or password under 8 characters, 409 email taken |
| `POST /api/auth/login` | JSON `{email, password}` | 200 `{"email"}`, sets cookie | 401 bad credentials, 429 locked |
| `POST /api/auth/logout` | none | 204, clears cookie and session | none |
| `GET /api/auth/me` | none | 200 `{"email"}` | 401 |

The cookie is `eb_session=<token>; HttpOnly; SameSite=Strict; Path=/`, plus
`Secure` with `--secure-cookies`. Sessions last 7 days. Error bodies are JSON
`{"error": "..."}`; unknown email and wrong password give the same 401.
After 5 failed logins for one email within 15 minutes, logins for that email
return 429 until the window passes.

Emails are stored in lowercase. Each user gets an opaque account name such as
`u0123456789abcdef`. Passwords are stored as PBKDF2-SHA256 with a random
16-byte salt and 200,000 iterations; session tokens are stored as SHA-256
hashes. Users, sessions and failed logins live in the same SQLite file. A new
user has no products: configure one with `--account <their account name>`,
which `Auth(db).account(email)` returns. The background refresh covers only
the process `--account`.

## Email verification

`--verify-email` (requires `--auth`) makes new accounts prove they own their
address. The server sends a one-time code through the
[Resend](https://resend.com) API from a sender on the project domain. It reads
two environment variables and refuses to start if either is missing:

| Variable | Meaning |
| --- | --- |
| `RESEND_API_KEY` | Resend API key with permission to send email |
| `EB_MAIL_FROM` | Sender, for example `earsburning <noreply@earsburning.app>` |

    RESEND_API_KEY=... EB_MAIL_FROM="earsburning <noreply@earsburning.app>" \
      python -m discover --auth --verify-email --secure-cookies

Keep the key in the environment or a secret store, never in the repository.
It is sent only in the `Authorization` header to Resend and never appears in
logs or responses.

Sign-up then returns 201 `{"email", "verified": false}` and emails a 6-digit
code. Until the code is entered, every `/api/discover` route returns
403 `{"error": "verify"}` and `GET /api/auth/me` returns
`{"email", "verified": false}`. Signing in again does not skip the step.

| Route | Request | Success | Errors |
| --- | --- | --- | --- |
| `POST /api/auth/verify` | JSON `{code}` | 200 `{"email", "verified": true}` | 400 wrong or expired code, 401 no session, 429 after 5 wrong codes |
| `POST /api/auth/resend` | none | 204, new code sent | 401 no session, 429 within 60 s of the last code, 502 Resend unavailable |

Codes are 6 digits from `secrets.randbelow`, stored only as SHA-256 hashes,
expire after 10 minutes and allow 5 attempts; a new code resets both. Resend
requests use a 10-second timeout and up to 3 retries with exponential backoff
and jitter on 429, 5xx and network errors. The page shows a code step with
Verify and Send a new code, then continues to product setup. Tests in
`discover/test_email_code.py` use a fake mailer and never contact Resend.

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

## Fit check

    pip install anthropic
    ANTHROPIC_API_KEY=... python -m discover --auth --sources hn,reddit --fit-check

The fit check is off unless the server starts with `--fit-check`, the
`ANTHROPIC_API_KEY` environment variable and the `anthropic` package. Without
any of them Discover works as before and every card says why the fit check is
off. The key stays in the environment: the SDK reads it, and the code, logs,
responses and database never contain it. `--fit-model` or `EB_FIT_MODEL`
chooses the model; the default is `claude-opus-5-5`.

**Extraction** (`discover/fit.py`). After each successful refresh, every card
labeled `request` whose text is not cached is sent to the model: only its
title and excerpt, never the author, URL or product facts. Structured output
returns up to eight requirements with `name`, `kind` (capability, price,
platform, limit or other), `must` and a `quote`. A requirement whose quote is
not in the post text is dropped. Results are cached in `fit_extractions` by
card ID and a SHA-256 hash of the sent text, so an unchanged post is never sent
twice and the cache is shared across accounts. One refresh makes at most 20
calls; the rest wait for the next refresh.

**Failures.** Each call has a 30-second timeout. Rate limits, overloads, server
errors, timeouts and network errors are retried up to three attempts with
exponential backoff and full jitter: a random wait up to 1 s, then up to 2 s,
never above 8 s. Other errors, a
refusal or invalid output are not retried. When a post still fails, its card
becomes `unavailable` and the refresh stops calling the model; the next refresh
tries that post once more. Logs name only the error class and HTTP status.

**Comparison.** Rules, not the model, compare each requirement with the
product's current facts from `FactStore`:

- `no_fit` when a related capability fact is `unsupported`, when a related
  limit says paid plans only and the buyer asks for a free plan, or when a
  limit's count or price misses the buyer's number (15 accounts against "Up to
  10 accounts", $20 a month against "$29 per month");
- `fits` when supported capability facts cover every word of the requirement
  and every number is met by a limit;
- `unknown` otherwise. Missing evidence never fits. Audience and task facts
  describe the product but never confirm a requirement.

A fact is related when all words of its name appear in the requirement name,
ignoring filler words and simple word endings. Changing a fact changes the
verdicts on the next request without another model call.

**Card contract.** With a `fit_check` passed to the handler, `GET /api/discover`
adds `fit` to every item:

| Field | Meaning |
| --- | --- |
| `status` | `scored`, or a state without a percentage: `off`, `not_request`, `pending`, `unavailable`, `no_requirements` |
| `percent` | Integer 0-100 for `scored`, otherwise `null`. Floor of confirmed requirements divided by all requirements. Any `no_fit` caps it at 49 |
| `band` | `strong` above 80, `good` 70-80, `moderate` 50-69, `weak` below 50; `null` without a percentage |
| `label` | `Strong match`, `Good match`, `Moderate match` or `Weak match` |
| `overall` | `fits` (all confirmed), `no_fit` (any known mismatch) or `unknown` |
| `reason` | Hint text. For `scored` the main reason: the first must-have mismatch, else the first unconfirmed requirement, else a confirmation. Otherwise an honest note such as "The model was unavailable, so the fit is not checked yet" |
| `confirmed`, `total` | Counts behind the percentage |
| `requirements` | Each requirement with `name`, `kind`, `must`, `quote`, `verdict` and the deciding `facts` (`kind`, `name`, `value`, `source`, `dated`) |

Show `percent` and `band` in the existing "N% match" badge and `reason` in its
hint. Hide the badge when `percent` is `null` and show `reason` instead; a
missing percentage is not a weak match. Example for the PRD case, a buyer who
wants LinkedIn on the free plan against a paid-only LinkedIn integration:

    {"status": "scored", "percent": 0, "band": "weak", "label": "Weak match",
     "overall": "no_fit", "confirmed": 0, "total": 1,
     "reason": "Asks for LinkedIn on the free plan, but LinkedIn: Paid plans only",
     "requirements": [{"name": "LinkedIn on the free plan", "kind": "price",
       "must": true, "quote": "LinkedIn on the free plan", "verdict": "no_fit",
       "facts": [{"kind": "limit", "name": "LinkedIn", "value": "Paid plans only",
         "source": "https://example.com/pricing", "dated": "2026-12-01"}]}]}

Hacker News cards carry no excerpt yet, so the model reads only their title.
Facts are keyed by product name, as in `FactStore`.

**Tests and eval.** `python -B -m unittest discover.test_fit` runs offline with
a scripted model and a fake SDK. `python -B -m discover.fit_eval` scores the
labeled cases in `discover/fixtures/fit_eval.json` with recorded extractions;
`--live` sends those synthetic posts to the real model once each and prints
tokens per post.
