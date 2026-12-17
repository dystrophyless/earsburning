# Discover smoke-test landing

The English landing page for earsburning Discover with a two-step fake checkout (#31). It follows [the landing plan](../docs/product/landing-plan.md) and [DESIGN.md](../DESIGN.md). Nothing is charged and no payment provider exists. Publishing, domain, HTTPS and the per-id report are tracked in #35.

## How it is built

- `src/` — React and TypeScript. `pages/Landing.tsx` (hero, demo, plans, planned modules, FAQ), `components/Demo.tsx` (illustrated Find, Check and Reply example, video, simulated follow-up and reply composer), `pages/Checkout.tsx` (order summary, reveal, error).
- `src/tiers.json` — the one tier table (name, proposed price, scope). The React build and the server both read it.
- `npm run build` type-checks, builds the client bundle with Vite and prerenders every page to static HTML in `dist/`: `index.html`, `reserve/<tier>.html`, `reserved/<tier>.html` and `error.html`. Without JavaScript the page still shows both simulated histories, the prepared example and the full checkout.
- `server.py` — zero-dependency Python 3 server. It serves `dist/`, adds the personal `?p=<id>` to every internal link and form (and passes it to React as `data-p`), and accepts the two measured actions as native form posts.
- `make_ids.py` — prints personal link ids for the private recruitment register (`python make_ids.py 30 founder`).
- `public/` — Inter (self-hosted variable WOFF2, Latin and Latin Extended, [OFL](public/fonts/inter-LICENSE.txt), from Fontsource 5.3.2) three local WebP illustrations of the flame detective, two silent 28-second WebM walkthroughs (landscape and portrait, played on request), and the logo and favicon copied from [`brand/`](../brand).

## Preview locally

From this folder, with Node 22+ and Python 3.11+:

```sh
npm ci
npm run build
python server.py
```

Open [the local page](http://127.0.0.1:4173/?p=LocalPreview01). Events go to `../.landing-data/events.jsonl` and technical failures to `../.landing-data/events-ops.jsonl`. Stop with Ctrl+C.

| Setting | Default | Meaning |
|---|---|---|
| `EB_HOST`, `EB_PORT` | `127.0.0.1`, `4173` | listen address; keep it on localhost behind the HTTPS proxy |
| `EB_PUBLIC_ORIGIN` | empty | the public origin, for example `https://earsburning.app`; posts must come from it. Empty means `http://` plus the request's host (local preview only) |
| `EB_LOG`, `EB_OPS_LOG` | see above | event log and operations log |
| `EB_EXPERIMENT` | `d14-discover-smoke` | `experiment_id` written on every row |
| `EB_DIST` | `./dist` | build to serve |

The server is the only supported preview: the pages use root-relative paths, so opening the files directly does not work.

## Routes

| Request | Response | Event |
|---|---|---|
| `GET /?p=<id>` | landing | `landing_requested` |
| `POST /reserve/<tier>?p=<id>` | 303 to the order summary | `reserve_activated` (measured) |
| `GET /reserve/<tier>?p=<id>` | order summary | `summary_requested` (diagnostic) |
| `POST /continue/<tier>?p=<id>` | 303 to the reveal | `continue_activated` (measured) |
| `GET /reserved/<tier>?p=<id>` | "Not open yet. You were not charged." | `reveal_requested` (diagnostic) |
| `POST /event/pricing-visible?p=<id>` | 204 | `pricing_visible` (pricing heading exposure only) |
| unknown tier or path | 404 "This page couldn’t open. No order was placed." | `not_found` or `rejected` |

`<tier>` is `starter`, `pro` or `business`. A demo jump can expose the pricing heading while the plan cards are still below the viewport. Report `pricing_visible` as heading exposure only. It cannot establish that a visitor saw any price.

Every logged page and action is written and synced to disk before the response. If the write fails it is rolled back, the visitor sees the error page with 503 (so nobody acts from a page whose visit was not recorded), and the failure goes to the operations log. Posts are accepted only with an `Origin` that is exactly `EB_PUBLIC_ORIGIN` (`scheme://host[:port]`, nothing after it; port 0 is malformed) or without an `Origin`; `Origin: null`, other and malformed origins get 403. Other methods get 405 with an `Allow` header.

## Event log schema (`measurement_version` 1)

One JSON object per line, appended in order:

| Field | Meaning |
|---|---|
| `experiment_id`, `measurement_version` | experiment and schema version |
| `seq` | strictly increasing number, continues after a restart |
| `ts` | UTC time, milliseconds |
| `event` | see the routes table |
| `method`, `path`, `status` | request method, path without query, response status |
| `tier` | `starter`, `pro`, `business` or null |
| `p`, `p_status` | personal id if valid, else null; `valid`, `missing`, `invalid` or `duplicate` |
| `ua`, `automated_ua`, `prefetch` | user agent (first 300 characters), match against the frozen automated-agent pattern, browser prefetch header |
| `internal_referrer` | the request came from another page of this site |
| `origin_status` | every post: `same`, `absent`, `null` or `cross` |
| `reason` | rejections only: `body_size`, `origin_null`, `origin_cross`, `unknown_action` |

On start the server repairs a torn last line and checks that `seq` only increases. If the log is damaged, every logged page and action returns 503 until it is fixed.

If a failed write cannot be rolled back, or the rollback cannot be synced, the row may still be on disk although its visitor saw an error. The server then halts measurement. It keeps the halt in two places: a marker `events.jsonl.halted` next to the log and a `measurement_halted` line in the operations log, each with the row's `seq`, byte offset and exact content. If either survives, a restart stays halted and leaves the event log untouched. A damaged line in the operations log also counts as a halt, because it may have been one. To resume, check the logs and run `python landing/server.py --repair`: it removes the unconfirmed row only if every byte after the offset belongs to that row (whole or torn), deletes the marker and writes `log_repaired`. Otherwise it refuses; fix the event log by hand and then run `python landing/server.py --repair --checked`, which records a manual repair without touching the event log. If neither record can be written, the server says so on stderr and must not be restarted before a manual check. A halt inside the window makes the result technically compromised.

### Operations log

One JSON object per line: `experiment_id`, `ts`, `kind` and details. Kinds: `event_not_recorded` (with `reason`, `rolled_back`, `rollback_synced`, `seq`, `offset`, `event`, `tier`, `p`), `measurement_halted`, `measurement_still_halted`, `halt_marker_failed`, `log_repaired`, `page_unavailable`, `server_error`, `server_error_unhandled`, `log_tail_repaired`, `log_invalid_line`, `log_sequence_error`. The same lines go to stderr. Neither log contains an IP address; no cookie or browser storage is used. The counting rules are frozen in the landing plan under **Measurement freeze**. [`fixtures/`](fixtures) holds a synthetic log, a sample register and the counts a correct report must produce.

## Checks

From the repository root, after `npm run build`, with Playwright 1.65 and its Chromium available (for example the copy inside a local gstack install, or `npm install playwright@1.65.2` in a temporary folder followed by `npx playwright install chromium`):

```sh
PLAYWRIGHT_PATH=/absolute/path/to/node_modules/playwright node scripts/check-landing.cjs
```

Server contracts and fault injection (failed and unrecoverable writes, halts that survive a restart with or without the marker, repair that refuses foreign bytes, torn or damaged operations-log lines, unrecorded visits, torn log, strict origin policy, id syntax, missing pages and the emergency and 500 error pages keeping the id, errors without addresses, unknown methods):

```sh
python -m unittest landing.test_server -v
```

The browser script starts `server.py` on a random loopback port with a temporary log and blocks any request that leaves that origin. It checks headers, the first viewport at 1440×900, banned and confirmation wording (including closed FAQ answers and checkout pages), frozen prices, equal tiers, video playback and dismissal on desktop and mobile, the composer states, a browser-restored draft, the keyboard replay, in-page focus, all three checkout journeys with focus and return, the personal id through Reserve, Continue and the reveal after a forced hydration recovery, that only posts count as actions, rejections, no cookies or storage, the no-JavaScript page and all three checkouts, a late or missing script, widths from 320 to 1440 px and 200% text, light rendering under both system preferences, motion and the skip link. It cannot check physical devices, screen-reader speech, the hosted HTTPS setup or anyone's willingness to pay.
