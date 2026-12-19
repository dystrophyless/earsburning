# earsburning app

The application founders use: sign in, sign up with an emailed code, and a
workspace with a sidebar for **Feed**, **Product** and **Settings**. It is
React, Vite and TypeScript built from the [design system](../design-system/README.md)
and talks to the Discover server in [`discover/`](../discover/README.md).

earsburning never posts anywhere. Reply opens a comment field under the post;
the founder copies the text, opens the thread and marks the post as replied.

## Run it

Use Node 22 and Python 3.11+ from the repository root.

```sh
(cd design-system && npm ci)
(cd app && npm ci && npm run build)
python -m discover --auth --sources hn,stackexchange,lemmy
```

Open <http://127.0.0.1:8767/>. The server hands out `app/dist` for `/`,
`/login`, `/signup`, `/verify`, `/onboarding`, `/feed`, `/product` and `/settings`. Add
`--verify-email` with the Resend variables from the Discover README to require
the emailed code.

For live reloading, keep the server running and start Vite on port 5190. It
forwards `/api` to the server (`EB_API` overrides the address).

```sh
cd app && npm run dev
```

## Screens

| Path | Screen |
| --- | --- |
| `/login`, `/signup` | Sign in and create an account. On production the landing page links here with Sign in and Get started |
| `/verify` | The 6-digit code from the sign-up email, with a resend |
| `/onboarding` | First run, step 1: a centered hero asks for the product's website (a bare domain gets `https://`), or a name and description with `"No website? Describe your product instead"`. `POST /api/discover/profile/draft` reads one public page and drafts the profile (`draft_status: "ready"`), or returns `needs_details` / `model_unavailable` while staying on step 1 with input preserved for retry, URL correction or the 2-field fallback (including `exclude_host` only when a URL was previously submitted). Step 2 ("Step 2 of 3") opens only for `draft_status: "ready"` and shows editable product name and description with `Back` and `Next`. Step 3 ("Step 3 of 3") shows two wrapping competitor groups (dashed `+ Name` suggestions moving to light-gray `Name ×` chips with linked websites and separate `×` remove buttons, distinguishing `empty` and `failed` searches) with `Back` and `Save and start my feed`. Save goes through `PUT /api/discover/profile` with `confirmed: true`, the edited profile, background AI discovery lists and selected competitors (`[]` allowed), opening `/feed` on success |
| `/feed` | Posts from `/api/discover` in the design-system feed, sorted by relevance or age, with feed preferences for the minimum match and the product's sources. Skip, Replied and Move to Inbox save a decision through `/api/discover/decisions` |
| `/product` | Product name and up to ten search phrases on `/api/discover/product`. Product facts come from the product profile, which is still on the classic page at `/classic` |
| `/settings` | Account email, password change, light, dark or system theme, sign out |

Signed-out visitors go to sign in and unverified accounts to the code step.
A signed-in account without a product goes to onboarding from every page,
including the feed, product and settings. Once it has a product, `/`, the
auth pages and onboarding lead to the feed, the home page. A failed product
load shows a retry instead of onboarding. A lost session anywhere
returns to sign in. Feed decisions: Inbox shows new and watched posts, Done
shows skipped (`pass`) and replied (`replied`) ones. Reply drafts stay in this
browser. Draft with AI calls `POST /api/discover/reply/draft` with the post id
and fills the field with an editable draft, asking before it replaces typed
text; a failure shows the server's reason and leaves the text unchanged. Match
scores are not connected yet: the match badge reads "Not checked yet" until the
fit check (#145) exists.

## Layout

```text
src/api.ts         typed client for the Discover server
src/router.ts      path routes on the History API
src/session.tsx    session state: loading, signed out, unverified, ready
src/product.tsx    the account's product, shared by the sidebar and screens
src/feed-model.ts  /api/discover items to design-system posts
src/screens/       Auth, Feed, Product, Settings
e2e.py             browser check against the real server
```

Components and styles come from `../design-system/src` through the `@ds`
alias. Build new parts in the design system, not here.

## Prototypes

Designers build screens as presentational views and list every screen and state
in `src/prototypes/issue-N.tsx` (the type is in `src/prototypes/types.ts`;
`example.tsx` is a working fixture). The prototype entry is development only:
`npm run build` never includes it.

```text
http://127.0.0.1:5190/prototype.html?feature=issue-N&screen=<id>&state=<state>
```

Without `screen` the page lists every feature, screen and state as links. An
unknown feature, screen or state, or a render that throws, shows a message
marked `data-prototype-error`.

```sh
npm run build:prototype              # static bundle in dist-prototype/
npm run snap -- issue-N              # PNG for every screen x state at 1440 and 390
python snap.py example --out DIR     # the fixture needs --out
```

`snap` writes `<screen>--<state>--<desktop|mobile>.png` into
`docs/specs/features/issue-N/design/screens/` and replaces that folder only when
every capture succeeds. It exits 2 for a missing bundle or unknown feature and 1
for any render error. It needs Playwright for Python and reaches only 127.0.0.1.

## Checks

```sh
npm run typecheck
npm run build
npm run e2e        # needs the build and Playwright for Python
```

`npm run e2e` starts the Discover server on a temporary database with a fake
mailer and a fixed source, then drives Chrome through sign up, the emailed
code, product setup, the feed and its preferences. It copies a reply and opens the post, checks
that Skip and Replied survive a reload, then switches the theme, changes the
password, signs out, signs in with the new password and signs out again from
the profile menu.

## API types

`docs/specs/openapi.yaml` is the source of truth for the API. After you change
it, run `npm run gen:api` in `app/` and commit the result,
`src/generated/openapi.ts`. Never edit `src/generated/` by hand.

The generator is pinned in its own package, `tools/openapi-gen/`, because it
needs TypeScript 5 and the app runs on TypeScript 7. CI runs
`app/scripts/check-api-types.sh` as the "OpenAPI type drift" check. It
fails if `src/generated/` has uncommitted changes, then regenerates the file
and fails if the committed copy differs.
