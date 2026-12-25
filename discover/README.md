# Discover search demo

Run from the repository root with Python 3.11+ and no extra packages. The
page is the [earsburning app](../app/README.md); build it once with Node 22.

## Getting started

    (cd design-system && npm ci)
    (cd app && npm ci && npm run build)
    python -m discover --auth --sources hn,stackexchange,lemmy

Open http://127.0.0.1:8767/, create an account, finish onboarding (product
name, a website or description, then the reviewed profile) and the feed, which
is the home page, fills in as the sources answer. Change the phrases later
under Product. Data lives in `.runs/discover.sqlite3`; pass `--db` for another
file and `--port` for another port. With `--auth` the
positional product is optional; without it a product is still required, as in
the examples below.

## PostgreSQL

Production keeps accounts in PostgreSQL on the single Lightsail server (`infra/server/compose.yaml`, loopback only; see [docs/infra/server.md](../docs/infra/server.md)). Pass a URL instead of a file, or set `EB_DATABASE_URL`. Keep the password out of the URL: libpq reads it from `PGPASSWORD` (or `PGUSER` and `PGPASSWORD` together).

    pip install --require-hashes -r discover/requirements-postgres.txt  # Linux image
    PGPASSWORD=... python -m discover --auth \
      --db "postgresql://discover@127.0.0.1:5432/discover"

`discover/db.py` gives every store the same small connection API on both databases and pools PostgreSQL connections. Tables are created on first use unless `EB_MANAGED_SCHEMA=1` is set (production applies migrations with `python -B -m discover.migrate`). Optional AWS, SQS, Monid and Polar integrations remain in the codebase but are disabled on the single server.
`GET /healthz` returns 200 only while the database answers, otherwise 503.
Run the PostgreSQL tests against a disposable database; they drop the Discover
tables first:

    docker run -d --rm --name eb-pg -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:17-alpine
    EB_TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres python -B -m unittest discover.test_postgres

The Reddit collector and its command-line tool use the same database target as the server.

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
  of a conversation. No generation or automatic posting is enabled.

The adapter searches up to eight phrases, takes the latest 50 Ask HN hits per
phrase and checks literal matches locally. It stores no post body. Older hits
can fall out of the window. The demo does not track replies.

## Reddit source

    python -m discover scheduler "scheduling tool" --sources hn,reddit

Include `reddit` in the comma-separated `--sources` list to start the Reddit
scheduler for every confirmed product of every user. The default is `hn`.
The scheduler waits at least 15 minutes between the starts of two cycles
for the same product, even if the first cycle fails. Long cycles delay the
next one. The collector reads Reddit through Monid: each community's newest
posts every cycle and Reddit-wide searches at most once an hour. Set
`MONID_API_KEY`. `MONID_DAILY_USD` caps total Monid spending across Reddit and social sources per UTC day
(default $2).
It matches profile phrases and competitor names locally. It excludes author
names and deletes removed posts.

    python -m discover.reddit_collect status --db PATH

prints the collection status, including the last cycle start and duration.

    python -m discover.reddit_collect live-check --community NAME --query TEXT

runs one live check of a community and query without writing to the database.

The retired monitor no longer runs; its tables stay unused in existing
databases. Run one server process per database.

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

The page is the earsburning app in [`app/`](../app/README.md), a React build
the server hands out from `app/dist`. Build it once with Node 22, then start
the server:

    cd app && npm ci && npm run build && cd ..
    python -m discover --auth

The server answers `/`, `/login`, `/signup`, `/verify`, `/feed`, `/product`
and `/settings` with `index.html` and the app picks the screen. Files under
`app/dist` are served only with a known type and a path inside `app/dist`;
`/assets/` files are content-hashed and cached for a year, everything else is
revalidated. Every page response carries `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer` and a `default-src 'self'`
Content-Security-Policy. Other paths, including `/index.html` and unknown
`/api/` routes, return 404. Without a build the client routes return 503 with
the build command.

The plain page from before the app stays at `/classic` (files in
`discover/web`, served as `/web/app.js` and `/web/app.css`). It still has
product profile onboarding and pass reasons, which the app does not have yet.

## Decisions

Each item carries `decision` (`pass`, `watch`, `ready`, `replied` or null),
`decided` (UTC time of the latest decision or null) and `reason` (null unless
the latest decision is a pass with a reason). Save one with:

    POST /api/discover/decisions
    Content-Type: application/json

    {"item": "hn:123", "decision": "watch"}

A pass accepts one optional `reason`: `not_request`, `no_fit`, `too_late`,
`advertising` or `other`. Sending the same pass again with a reason saves a
new history entry; a reason on `watch` or `ready` is rejected. Decisions saved
before reasons existed return `reason: null`. The reason belongs to the
account and product like the decision itself.

The response is 200 with the updated item. Status codes: 400 for a missing
or non-JSON content type, a missing or invalid Content-Length, a body over
4096 bytes, malformed JSON, a non-object body, missing or non-string fields or
an unknown decision value, a non-string reason or an unknown reason; 403 for a wrong Host header; 404 for another path
or an item not in the current feed. Rejected requests store nothing.

Every saved decision is kept as ordered history in SQLite. Decisions and
history survive refreshes, items that leave and return to the feed, and
restarts. History (including reasons) is not returned over HTTP.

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
| `POST /api/auth/password` | JSON `{current, new}` | 204, other sessions of the account end | 400 new password not 8 to 1024 characters or malformed body, 401 no session or wrong current password, 429 locked |

The cookie is `eb_session=<token>; HttpOnly; SameSite=Strict; Path=/`, plus
`Secure` with `--secure-cookies`. Sessions last 7 days. Error bodies are JSON
`{"error": "..."}`; unknown email and wrong password give the same 401.
After 5 failed logins for one email within 15 minutes, logins for that email
return 429 until the window passes. Wrong current passwords on
`/api/auth/password` count towards the same limit. A password change keeps
the session that made it and ends every other session of the account.

Emails are stored in lowercase. Each user gets an opaque account name such as
`u0123456789abcdef`. Passwords are stored as PBKDF2-SHA256 with a random
16-byte salt and 200,000 iterations; session tokens are stored as SHA-256
hashes. Users, sessions and failed logins live in the same SQLite file. A new
user has no products: configure one with `--account <their account name>`,
which `Auth(db).account(email)` returns. The background refresh covers only
the process `--account`.

## Email verification

`--verify-email` (requires `--auth`) switches signup to email first: a person
proves they own the address before an account exists. The server sends mail
through the [Resend](https://resend.com) API from a sender on the project
domain. It reads two environment variables and refuses to start if either is
missing:

| Variable | Meaning |
| --- | --- |
| `RESEND_API_KEY` | Resend API key with permission to send email |
| `EB_MAIL_FROM` | Sender, for example `earsburning <noreply@earsburning.app>` |

    RESEND_API_KEY=... EB_MAIL_FROM="earsburning <noreply@earsburning.app>" \
      python -m discover --auth --verify-email --secure-cookies

Keep the key in the environment or a secret store, never in the repository.
It is sent only in the `Authorization` header to Resend and never appears in
logs or responses.

### Signup modes

`GET /api/auth/signup/status` reports the configured mode. Without
`--verify-email` it returns `{"mode": "direct"}`: `POST /api/auth/signup`
creates the account and signs in at once, and the routes below return 404.
With it, the response is `{"mode": "email-first", "stage": ...}`, where the
stage is `idle`, `code`, `password` or `expired`, and `POST /api/auth/signup`
returns 409 `signup_email_first_required` without creating anything.

| Route | Request | Success |
| --- | --- | --- |
| `POST /api/auth/signup/start` | JSON `{email}` plus optional `ref` and `utm_*` | 202 `{"stage": "code", "enrollmentId", "email", "resendAt"}`, sets `eb_signup` |
| `POST /api/auth/signup/verify` | header, JSON `{code}` | 200 `{"stage": "password", "enrollmentId", "email", "expiresAt"}` |
| `POST /api/auth/signup/resend` | header | 202, same shape as start |
| `POST /api/auth/signup/complete` | header, JSON `{password}` | 201 `{"email", "verified": true}`, sets `eb_session` |
| `DELETE /api/auth/signup/status` | header | 204 |

The header is `X-Signup-Enrollment-Id`, carrying the `enrollmentId` of the form
that sends the request. The `eb_signup` cookie (`HttpOnly; SameSite=Strict;
Path=/api/auth/signup`, plus `Secure` with `--secure-cookies`) proves the
browser and grants no access to signed-in routes. If it names another
enrollment, the server answers 409 `signup_enrollment_changed` and changes
nothing, the cookie included.
[openapi.yaml](../docs/specs/openapi.yaml) lists every error code.

Codes are 6 digits, stored only as hashes, expire after 10 minutes and allow 5
wrong entries. A verified browser has 15 minutes to choose a password. Limits
are shared by all instances through the database: 5 signup starts and 5
completed signups per connection in an hour, and one email per address a minute
up to 5 an hour. A verified address gets the same responses as a new one, and
its owner receives sign-in guidance by email instead of a code. The link in that
email uses the origin of `POLAR_SUCCESS_URL`; a server with `--secure-cookies`
and no such value sends the guidance without a link.

A rejected email answers 502 `signup_delivery_failed`. When Resend does not
confirm a message, the request is accepted because the code may have arrived.

### Accounts left unverified by the earlier flow

They sign in with their existing password. Until the code is entered,
`/api/discover` routes return 403 `{"error": "verify"}` and
`GET /api/auth/me` returns `{"email", "verified": false}`.

| Route | Request | Success | Errors |
| --- | --- | --- | --- |
| `POST /api/auth/verify` | JSON `{code}` | 200 `{"email", "verified": true}` | 400 wrong or expired code, 401 no session, 429 after 5 wrong codes |
| `POST /api/auth/resend` | none | 204, new code sent | 401 no session, 429 within 60 s of the last code or after 5 in an hour, 502 Resend unavailable |

Tests in `discover/test_signup_http.py` and `discover/test_email_code.py` use a
fake mailer and never contact Resend.

## Verification

Run offline tests from the repository root:

    python -B -m unittest discover.test_feed discover.test_decisions discover.test_decisions_http discover.test_accounts discover.test_accounts_http discover.test_web discover.test_password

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

## Product profile onboarding

Onboarding starts from the product URL. The founder may also give a product
name and a short description, but both are optional for a draft; a URL or a
description is required. The server fetches the public text of that one page
(no crawling, public hosts only, 8 second and 300 KB limits). If the fetch
fails it falls back to the description. A language model then drafts the
product name (only as the page states it, never invented), a one or two
sentence description, capabilities, limits, plans and prices, audience,
competitors, request phrases and 5 to 15 Reddit communities. Name and
description the founder typed win over the model's. The founder edits, removes
and adds items and must confirm before anything is saved; saving still needs
a product name. Drafts are never stored. Without a configured model the
founder fills the profile by hand. Each account can request 10 model drafts
per rolling hour (in memory, per server process); the next returns 429.

`POST /api/discover/profile/draft` takes `{"url", "product", "description", "exclude_host"}`
(all optional strings, but a URL or a description is required; `exclude_host`
must be a bare hostname when present) and returns
`{"page", "page_failed", "model", "draft", "details", "draft_status", "competitor_search"}`,
plus `model_failed` when the model reply was unusable. `details` is
`{"product": str, "description": str}` (empty strings when unknown) or `null`
when there is no draft. `draft_status` is `"ready"`, `"needs_details"` (for
unreadable pages without a description, or valid JSON missing product name,
description, capabilities, phrases, 5 to 15 communities, or at least 1 audience
item), or `"model_unavailable"`. When `draft_status` is `"ready"`,
`Model.search_competitors` runs an `openrouter:web_search` call (or uses an
injected `search_competitors` hook) and returns
`competitor_search: {"status": "found" | "empty" | "failed" | "not_run", "items": [{"name", "url"}]}`.
Only public `http`/`https` URLs confirmed by tool citations are kept; the
product's own domain (from `url` or `exclude_host`, ignoring case, `www.`, and
trailing dot) is excluded, names are normalized to 1..80 characters, duplicates
by domain or casefolded name are dropped, and at most 15 items are returned.

The model is reached through OpenRouter chat completions.

| Variable | Meaning |
| --- | --- |
| `OPENROUTER_API_KEY` | OpenRouter key, sent only as the `Authorization: Bearer` header; AI drafts are off without a key |
| `OPENROUTER_SECRET_ID` | Secrets Manager secret holding the key, read once at start when `OPENROUTER_API_KEY` is unset; a failed read turns AI drafts off |
| `EB_MODEL_ID` | OpenRouter model ID, default `deepseek/deepseek-v4.1-flash-1214` |
| `EB_MODEL_URL` | Optional endpoint, default `https://openrouter.ai/api/v1/chat/completions` |

Confirmed items are stored as dated product facts (`discover.facts`) with
source `product page` or `founder`, one snapshot per confirmation, scoped to
the signed-in account. The key and page text are never logged or returned.
Endpoints: `GET` and `PUT /api/discover/profile`, `POST /api/discover/profile/draft`.
`GET /api/discover/profile` reports `"model": true` when AI drafts are available.

## Reply drafts

`POST /api/discover/reply/draft` with `{"item": "<feed item id>"}` drafts a
reply to one post in the signed-in account's current feed (`discover.reply`).
Only the post title and excerpt and the confirmed profile go to the model. The
prompt asks for a helpful, honest plain-text reply under about 900 characters
that mentions the product only when it fits, says the founder makes it, never
claims anything beyond the profile and treats the post as untrusted data.
Nothing is stored or posted; the founder edits and copies the text.

| Status | Body |
| --- | --- |
| 200 | `{"text": "..."}` (trimmed, at most 2000 characters) |
| 400 | `{"error": "Send a JSON object with the feed item"}` |
| 404 | `{"error": "That post is no longer in your feed."}` |
| 409 | `{"error": "Confirm your product profile first."}` |
| 429 | `{"error": "You've used 10 AI drafts this hour. Try again later."}` |
| 502 | `{"error": "The AI couldn't draft a reply. Try again or write it yourself."}` |
| 503 | `{"error": "AI drafts aren't available on this server. Write the reply yourself."}` |

Each account gets 10 reply model calls per rolling hour, counted when the call
is attempted, separately from profile drafts.

## Wide post collection (#155)

`discover/reddit_collect.py` collects candidate Reddit posts for the confirmed
profile (`discover.profile`) every 15 minutes. It never judges meaning; scoring
is #145. Three channels feed one pool:

| Channel | Reads |
| --- | --- |
| `community:<name>` | all new posts of each profile community, no phrase filter |
| `phrase:<text>` | a Reddit-wide search for each request phrase |
| `competitor:<name>` | a Reddit-wide search for `alternative to <name>` |

The first run for a product backfills the last 30 days. Later runs read only
posts newer than each channel's saved watermark, so a channel added by a new
profile version backfills while the others stay incremental. Only removed or
deleted posts are dropped. A post found through several channels is kept once
with every channel recorded. Author names are never read; `u/` mentions in the
excerpt are masked. Posts older than 30 days expire.

A run is all or nothing. On a failure (HTTP 429 or 5xx after backoff, timeout,
malformed listing) the status becomes `unavailable`, the last good posts and
watermarks stay, and the next try is due in 15 minutes. User-Agent, timeout,
pacing and backoff come from `reddit.Client`.

Per-community counts, zeros included, show which communities never yield:

    python -m discover.reddit_collect once --db discover.sqlite3 --account ACCOUNT
    python -m discover.reddit_collect show --db discover.sqlite3 --account ACCOUNT
    python -m discover.reddit_collect counts --db discover.sqlite3 --account ACCOUNT

The transport is replaceable: an object with `community(name, after)` and
`search(query, after)` returning `(posts, after)`. The default
`ListingTransport` reads public JSON listings and is for fixtures and permitted
manual checks only. Commercial use needs the written Reddit agreement described
in `docs/product/source-access/reddit-api.md`; swap in the approved API client
then. Offline tests: `python -B -m unittest discover.test_reddit_collect`.

## Scoring and ranking (#145)

`GET /api/discover` adds a `fit` object to each card and sorts the items by
`request × fit × (1 + 0.5 × 0.5^(age in hours / 48))`. Scored items come
first, best first. Items with no score (Unknown) follow, newest first. The
page shows the top 10 and a "Show N more" button.

- `fit.verdict` is `fits`, `partial`, `no_fit` or `unknown` (`fit.label` is
  Fits, Partial, No fit or Unknown), with `reason`, `rank`, `request`, `fit`
  and `hard_rule`. `fit.fact` carries the deciding profile fact with its
  `kind`, `name`, `source` and `dated`, or `null`. The match percentage is in
  `items[].match`. The response also has `provider`, the name of the scoring
  provider.
- A provider returns `request` and `fit` probabilities for one post and the
  confirmed profile. Choose it with `EB_SCORER`: `rules` (default; dictionary
  rules, offline, free) or `openrouter` (needs `OPENROUTER_API_KEY`; model
  `perplexity/pplx-decider-flash-v1.3`, override with `EB_SCORER_MODEL`).
  `openrouter` without a key falls back to `rules`. Only the public post
  title and excerpt and the confirmed profile are sent, and the key is a
  request header only. The model choice is not final; see #149.
- Hard rules run on every read from the current facts and override the
  provider: a post that asks for something named in a profile limit, or
  states a budget below the cheapest plan, is No fit with that fact.
- A refresh scores only posts without a stored result for the same text and
  profile snapshot (`post_scores` table). A failed call stores nothing: the
  legacy verdict is `unknown` and the next refresh retries. At most 100 posts
  are tried per refresh. The log line per post has provider, post ID, seconds
  and cost when the provider reports it. It omits post text.
- Posts collected by `reddit_collect` are not wired into the feed yet; that
  needs an approved Reddit API client first.

Offline tests with fake providers: `discover/test_scoring.py` and
`discover/test_scoring_http.py`.

## Verified match percentage (#224)

`GET /api/discover` returns `items[].match` for every item. It also keeps the
legacy `items[].fit` object and the #145 server order. The GET uses the
current inputs to look up cached summaries and makes no model calls or
cache writes.

| `state` | `percentage` | `band` | `confirmed` and `total` | `reason` |
| --- | --- | --- | --- | --- |
| `checked` | Integer from 0 to 100, after any cap | `strong` (81–100), `good` (70–80), `moderate` (50–69) or `weak` (0–49) | Integers with `0 ≤ confirmed ≤ total` and `total > 0` | One nonempty reason string |
| `no_requirements` | `null` | `null` | Both `0` | The post names no requirement to check against your product facts. |
| `not_checked` | `null` | `null` | Both `null` | Not checked against your product facts yet. |
| `off` | `null` | `null` | Both `null` | The fit check is off. |

Example `match` objects:

```json
[
  {"state":"checked","percentage":100,"band":"strong","confirmed":1,"total":1,"reason":"All requirements are confirmed by your product facts."},
  {"state":"no_requirements","percentage":null,"band":null,"confirmed":0,"total":0,"reason":"The post names no requirement to check against your product facts."},
  {"state":"not_checked","percentage":null,"band":null,"confirmed":null,"total":null,"reason":"Not checked against your product facts yet."},
  {"state":"off","percentage":null,"band":null,"confirmed":null,"total":null,"reason":"The fit check is off."}
]
```

**Eligibility and evidence.** Refresh checks posts after #145 scoring,
with a request score of at least 0.4 and a confirmed profile for the
account's current product. The model receives separate public title and
excerpt fields and facts from that confirmed profile, with URL query
parameters removed. The payload omits author, source metadata, fact
provenance, drafts and account identifiers. The model identifies each
requirement, marks whether it is mandatory and judges it `supported`,
`unsupported` or `unknown`. Code keeps an entry only when its nonblank quote
appears verbatim in either prepared post field. A decisive verdict without
a nonblank verbatim quote from one current confirmed fact becomes `unknown`.
The deterministic #145 budget or limit finding contributes one mandatory
`unsupported` requirement, replacing model entries for that same constraint
when present. A valid check with no requirements left yields
`no_requirements`.

Every retained requirement counts once toward `total`. Only `supported`
requirements count toward `confirmed`. The checker rounds
`100 × confirmed ÷ total` to the nearest integer, with halves rounded up.
A mandatory contradiction caps that integer at 49. An optional
contradiction lowers the confirmed share. The band uses the final integer.
The main reason comes from the first mandatory contradiction, then the
first other contradiction, then the first unknown requirement, or, if
all requirements are confirmed, the confirmation shown above. If the
selected contradiction comes from a #145 hard rule, its existing reason
is used.

**Configuration and retries.** Set `OPENROUTER_API_KEY` in the server
environment and pass `--fit-check`. If the flag or key is missing, the
server returns `off` even with a warm cache. With both present, a
missing or invalid `discover/fit-route.json` produces `not_checked`
with a sanitized startup diagnostic. The client requests strict JSON
Schema output with reasoning disabled. The bundled configuration uses
`deepseek/deepseek-v4.1-flash-1214` and an ordered allowlist of
`stepfun/fp8`, `deepinfra/fp8` and `morph/fp8`. The gateway requires
parameter support and fp8, and skips endpoints priced above $0.10 input
or $0.50 output per million tokens. Fallback stays within these limits.

Each attempt has a 30-second timeout. The client makes at most three
attempts, with exponential backoff and jitter for timeouts, transient
network and server errors, and rate limits. Invalid responses, permanent
request errors and exhaustion of the allowed route end the check. Each
attempt logs the outcome, reported provider, input and output token
counts and reported USD cost. Unavailable telemetry is `null`. The logs
omit credentials, post text, facts, prompts and raw provider responses.

**Refresh budget and cache.** One refresh invocation shares a budget of
20 logical checks across its account loop, with at most one check per
post within each account and product. The server coordinates overlapping
refreshes and gives unattempted work priority over repeat failures.
Ineligible, deferred and failed checks return `not_checked` when enabled.
They add no cache row, and later refreshes can check eligible misses.

SQLite stores each successful `checked` or `no_requirements` summary
atomically. Its key includes the account, product, post ID, a digest of
the original title and excerpt as separate fields, a version digest of
the confirmed fact snapshot, the configured model ID and the evaluator
version. An unchanged input with a cached success needs no model call.
A change to the original title or excerpt, including a URL query that
the model never receives, or to the confirmed facts invalidates the old
summary for the current inputs.

In the app, the badge shows the capped percentage and band color. Its
tooltip gives the band, the main reason and the confirmed count, including
for an all-confirmed result. The unnumbered badges read No requirements
or Not checked yet and use the API reason in the tooltip. The Inbox
minimum starts at 70%, and unnumbered cards pass every minimum. Within
the selected date range, Most relevant orders
numbered cards by descending percentage, then shows unnumbered cards.
Ties and unnumbered cards retain #145 order. An older server that omits
`match` is treated as `not_checked` by the app.

Offline checks:

```sh
python -B -m unittest discover.test_fit_http discover.test_fit_refresh discover.test_fit_openrouter discover.test_fit
python -B -m discover.fit_eval
```
