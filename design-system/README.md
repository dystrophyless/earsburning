# earsburning design system

The living version of [DESIGN.md](../DESIGN.md): tokens, React components, an
interactive catalog and the reference screens for the Discover scenario:
one feed of found posts in which Reply opens an editor under the post (a
full-screen sheet on a phone).
The feed is a proposal the owner has not approved yet. The future
application builds its screens from these parts.

Everything here is a local prototype. It has no backend, never contacts a
source and never posts anything: the founder copies the comment and posts it
in the thread. The data is illustrative.

## Run it on localhost

Use Node 22 from this directory.

```sh
npm ci
npm run dev
```

Open <http://127.0.0.1:5180/>. The catalog has six pages:

| Page | What it shows |
| --- | --- |
| Foundations | Colour, type, shape, space and motion tokens in the current theme |
| Components | Base components with the variants and states Discover uses |
| Discover parts | The feed post closed and with the reply open, illustrative Match and context badges, product facts, coverage notices |
| Discover screens | The working feed on desktop and phone side by side, with a scenario panel |
| App parts | Text, password and email code fields, form states, theme switch, settings section |
| App screens | Sign-in, account creation, email code, the shell with Feed, Product and Settings, on desktop and phone, with simulated server states |

Use the theme switch in the header for light, dark or the system setting.
In **Discover screens**, choose a feed state, a starting draft and the
outcome of Draft, then use the previews: press Reply, write or press Draft,
close the reply with ×, Skip, Copy & open, Mark as replied. **Open full screen**
opens the same prototype at the browser's size. **Reset the prototype**
clears saved drafts and moves.

Reddit and Hacker News (Ask HN) examples are illustrative. Threads, Bluesky and X show planned coverage. No live source is connected. Mock ages advance while the feed is open and reset on reload.

The full-screen address is `#/app/discover?…`. Its parameters:

| Parameter | Values |
| --- | --- |
| `product` | `product-a`, `product-b`, `product-c` (setup incomplete) |
| `view` | `new`, `done` |
| `open` | a post whose editor starts open: `c1` (fits), `c3` (Still active, Instagram DM inbox not covered), `c4` (long multilingual post), `c6` (replies not confirmed) |
| `queue` | `ready`, `partial`, `loading`, `caught-up`, `setup`, `no-source`, `no-matches`, `outage` |
| `generate` | `success`, `fail`, `withheld` |
| `seed` | draft on `c1`: `none`, `typed`, `consent` |
| `theme` | `light`, `dark` |

## Use it in the application

The application imports the sources through an alias; there is no build step
or published package.

```ts
// app/vite.config.ts
resolve: {
  alias: { "@ds": fileURLToPath(new URL("../design-system/src", import.meta.url)) },
  dedupe: ["react", "react-dom"],
},
```

```ts
import "@ds/styles/index.css";
import { AppShell, SignInForm, LinkProvider } from "@ds";
```

Run `npm ci` in `design-system/` as well: the icon packages resolve from its
`node_modules`. Copy `public/brand/` to the application's `public/` for the
logo.

The entry (`src/index.ts`) exports the base components (`src/ui`), the
application frame and account screens (`src/app`: `AppShell`, `PageHeader`,
`SignInForm`, `SignUpForm`, `EmailCodeForm`, `SettingsPage`,
`ChangePasswordForm`, `ProductForm`, `FactsUnavailable`, `LinkProvider`,
the form checks in `validate.ts`), the theme helpers and the Discover post
(`FeedPost`, `Match`, `PostMetrics`, `PlatformLogo`, the composer). Fixtures and
the catalog are not exported.

- Forms keep their own values and client-side checks. Pass the server state
  through `pending` and `error` (`{ title, text }`); `SettingsPage` and
  `ProductForm` take async callbacks and show the failure they throw.
- `AppShell` takes `products`, `productId`, `onProductChange` and optional `onAddProduct` for the switcher, and `account` (`email`, optional `name` and `plan`) with `onSignOut` for the profile menu. `productName` still works for a single product.
- Wrap the app in `<LinkProvider render={...}>` to route in-app links through
  the application's router; without it they are plain links.
- `ProductForm` takes `factsSlot` to replace the facts section, e.g.
  `<FactsUnavailable />` while facts cannot be saved. `onSave` then gets a
  `ProductSave` without the `facts` key, so stored facts are never cleared.
- Give `ProductForm` a `key` per product (and a separate key for a new one) so
  switching products resets it. `onDirtyChange` reports unsaved edits; ask
  before switching away from them.
- Every screen sits in one `<FeedbackProvider>` for announcements and toasts.

## Checks

```sh
npm test          # tokens match DESIGN.md, contrast pairs, composer state machine
npm run build     # type check and production build
npm run verify    # browser check in Google Chrome (needs Python and Playwright)
```

`npm run verify` serves the build on a random local port and checks the
catalog and the feed at 320, 390, 768, 899, 900, 1199, 1200 and 1440 px in
both themes: no horizontal overflow, no console errors, no axe-core WCAG 2.2
AA violations, undersized targets and no posting promise or score. Effective
targets must be at least 44 px, except the Classic field inputs and actions,
select triggers and options, menu rows, segmented options and toggle items,
which keep their registry heights and must be at least 24 px. `verify_affect.py`,
also part of `npm run verify`, measures the exact Classic heights. On a
phone and on desktop it runs the comment flow: the editor opens under the
post with focus in the field, Escape keeps the draft, the feed position and
returns focus, a suggestion asks before replacing text and never reaches
another post, Copy & open copies and opens the thread, Skip and Mark
as replied undo, and drafts survive reload. It also checks the keyboard path,
a shrunken viewport with the editor focused and reduced motion.

## Layout

```text
src/styles/tokens.css    tokens: DESIGN.md values, then light and dark semantics
src/styles/*.css         base, components, Discover workspace, catalog chrome
src/ui/                  base components
src/discover/composer.ts reply composer state machine (pure, tested)
src/discover/            feed, feed post, fixtures, routing, storage
research/                UX study behind the feed
src/catalog/             catalog pages
tests/                   Node tests
verify.py                browser check
```

Rules for building with the system are in [AGENTS.md](AGENTS.md).
