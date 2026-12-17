# EarsBurning design system

The living version of [DESIGN.md](../DESIGN.md): tokens, React components, an
interactive catalog and the reference screens for the Discover scenario.
The future application builds its screens from these parts.

Everything here is a local prototype. It has no backend, never contacts a
source and never posts anything. The data is illustrative.

## Run it on localhost

Use Node 22 from this directory.

```sh
npm ci
npm run dev
```

Open <http://127.0.0.1:5180/>. The catalog has four pages:

| Page | What it shows |
| --- | --- |
| Foundations | Colour, type, shape, space and motion tokens in the current theme |
| Components | Base components with the variants and states Discover uses |
| Discover parts | Conversation row, requirement strip, posting facts, coverage and submission results |
| Discover screens | The working prototype on desktop and phone side by side, with a scenario panel |

Use the theme switch in the header for light, dark or the system setting.
In **Discover screens**, choose a queue state and the outcome of Post reply,
Generate reply and Check again, then use the previews. **Open full screen**
opens the same prototype at the browser's size; resize the window to see the
1200 px and 900 px layouts. **Reset the prototype** clears saved drafts and moves.

The full-screen address is `#/app/discover?…`. Its parameters:

| Parameter | Values |
| --- | --- |
| `product` | `product-a`, `product-b`, `product-c` (setup incomplete) |
| `tab` | `review`, `saved`, `history` |
| `c` | conversation id, for example `c1` (fits), `c3` (Still active, Not supported, posting off), `c4` (long multilingual post, view only), `c6` (posting not confirmed) |
| `queue` | `ready`, `partial`, `loading`, `caught-up`, `setup`, `no-source`, `no-matches`, `outage` |
| `post` | `success`, `reject`, `unknown` |
| `generate` | `success`, `fail`, `withheld` |
| `check` | `found`, `absent` |
| `seed` | composer on `c1`: `none`, `typed`, `consent`, `rejected`, `unknown`, `posted` |
| `theme` | `light`, `dark` |

## Checks

```sh
npm test          # tokens match DESIGN.md, contrast pairs, composer state machine
npm run build     # type check and production build
npm run verify    # browser check in Google Chrome (needs Python and Playwright)
```

`npm run verify` serves the build on a random local port and checks the
catalog and the Discover screens at 320, 390, 768, 899, 900, 1199, 1200 and
1440 px in both themes: no horizontal overflow, no console errors, no axe-core
WCAG 2.2 AA violations, 44 px effective targets, the keyboard path, list-to-detail
restoration on a phone, a shrunken viewport with the editor focused, the
composer flows and reduced motion.

## Layout

```text
src/styles/tokens.css    tokens: DESIGN.md values, then light and dark semantics
src/styles/*.css         base, components, Discover workspace, catalog chrome
src/ui/                  base components
src/discover/composer.ts reply composer state machine (pure, tested)
src/discover/            Discover components, screens, fixtures, routing, storage
src/catalog/             catalog pages
tests/                   Node tests
verify.py                browser check
```

Rules for building with the system are in [AGENTS.md](AGENTS.md).
