# Discover smoke-test landing

The English landing page for EarsBurning Discover with a two-step fake checkout (#31). It follows [the landing plan](../docs/product/landing-plan.md) and [DESIGN.md](../DESIGN.md). Nothing is charged and no payment provider exists. Publishing, domain, HTTPS and the per-id report are tracked in #35.

## How it is built

- `src/` — React and TypeScript. `pages/Landing.tsx` (hero, demo, plans, planned modules, FAQ), `components/Demo.tsx` (historical example, simulated replay, reply composer), `pages/Checkout.tsx` (order summary, reveal, error).
- `src/tiers.json` — the one tier table (name, proposed price, scope). The React build and the server both read it.
- `npm run build` type-checks, builds the client bundle with Vite and prerenders every page to static HTML in `dist/`: `index.html`, `reserve/<tier>.html`, `reserved/<tier>.html` and `error.html`. Without JavaScript the page still shows both simulated histories, the prepared example and the full checkout.
- `server.py` — zero-dependency Python 3 server. It serves `dist/`, adds the personal `?p=<id>` to every internal link and form, and accepts the two measured actions as native form posts.
- `public/` — Inter (self-hosted variable WOFF2, Latin and Latin Extended, [OFL](public/fonts/inter-LICENSE.txt), from Fontsource 5.3.2) and the logo and favicon copied from [`brand/`](../brand).

## Preview locally

From this folder, with Node 22+ and Python 3.11+:

```sh
npm ci
npm run build
python server.py
```

Open [the local page](http://127.0.0.1:4173/?p=LocalPreview01). Events go to `../.landing-data/events.jsonl` unless `EB_LOG` names another file. Stop with Ctrl+C. Settings: `EB_HOST` (default `127.0.0.1`), `EB_PORT` (`4173`), `EB_LOG`, `EB_EXPERIMENT` (`d14-discover-smoke`), `EB_DIST` (`./dist`).

Opening `dist/index.html` from the file system shows the page and the demo, but the checkout needs the server.

## Routes

| Request | Response | Event |
|---|---|---|
| `GET /?p=<id>` | landing | `landing_requested` |
| `POST /reserve/<tier>?p=<id>` | 303 to the order summary | `reserve_activated` (measured) |
| `GET /reserve/<tier>?p=<id>` | order summary | `summary_requested` (diagnostic) |
| `POST /continue/<tier>?p=<id>` | 303 to the reveal | `continue_activated` (measured) |
| `GET /reserved/<tier>?p=<id>` | "Not open yet. You were not charged." | `reveal_requested` (diagnostic) |
| `POST /event/pricing-visible?p=<id>` | 204 | `pricing_visible` (diagnostic) |
| unknown tier or path | 404 "This page couldn’t open. No order was placed." | `not_found` or `rejected` |

`<tier>` is `starter`, `pro` or `business`. A measured action is written to disk before the redirect; if the write fails the visitor sees the error page and nothing is counted. Cross-origin posts are refused.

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
| `origin_status` | posts only: `same`, `absent` or `null` |
| `reason` | rejections only |

No IP address, cookie or browser storage is used. The counting rules are frozen in the landing plan under **Measurement freeze**. [`fixtures/`](fixtures) holds a synthetic log, a sample register and the counts a correct report must produce.

## Checks

From the repository root, after `npm run build`, with Playwright 1.65 and its Chromium available (for example the copy inside a local gstack install, or `npm install playwright@1.65.2` in a temporary folder followed by `npx playwright install chromium`):

```sh
PLAYWRIGHT_PATH=/absolute/path/to/node_modules/playwright node scripts/check-landing.cjs
```

The script starts `server.py` on a random loopback port with a temporary log and blocks any request that leaves that origin. It checks headers, the first viewport at 1440×900, banned and confirmation wording, equal tiers, the composer states, the keyboard replay, all three checkout journeys with focus and return, that only posts count as actions, rejections, the no-JavaScript page and checkout, widths from 320 to 1440 px, dark theme, reduced motion and the skip link. It cannot check physical devices, screen-reader speech, the hosted HTTPS setup or anyone's willingness to pay.
