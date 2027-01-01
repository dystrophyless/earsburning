# UI spec for #54: Brand Signals share and mood

Status: Approved
<!-- Allowed values of the status line: Draft, In review (round N), Approved. Exactly one status line stands alone in this file. Only the orchestrator sets Approved, after asking the owner to approve the pictures and receiving approval (Owner pictures: yes), or after the Design Critic passes (Owner pictures: no). -->
<!-- Reasons for decisions belong only in the Designer's reply to the orchestrator. Never write them in this file, in code comments or in the revision log. -->

## Screens

| ID | Route | Layout | Purpose | Prototype key |
|---|---|---|---|---|
| S1 | `/signals` | `AppShell` (`current="signals"`), page without trays around analytics or feed | Share of mentions, mood breakdown, and matching posts for the founder's product and competitors | `S1` |

## Layout regions

### S1 Brand Signals

| Region | Components | Content |
|---|---|---|
| Header | `h1.t-h3`, `Button` (`variant="ghost"`), `Notice` (`tone="neutral"`, `icon="alert"`) | Page title, `Manage competitors` action (hidden on `no-product` and `error`, unavailable when `onManageCompetitors` is omitted), optional stale notice |
| Share band (`>= 1160 px`, or `empty` at any width) | `ShareBand` | Section heading, period line, proportional product blocks (`You` in primary fill, competitors in neutral fill, overflow grouped as `N others`), `others` block with an edge, optional lower-bound note |
| Mood column (`>= 1160 px`) | `MoodColumn` | `How people feel` heading, one row per product with mood bar and clickable mood counts, expandable `Show N others` / `Show fewer` list |
| Product summary (`< 1160 px` with mentions) | `PhoneSignalSummary` | One sideways-scrolling row of product pills with shares, persistent period line, large mention count, label and optional month change, mood bar, three mood filter buttons (active uses `--tray` with an inset `2px` `--ink` outline), optional lower-bound note |
| Mentions feed | `section.signals-mentions`, `Tabs` (hidden below `1160 px` and when the selected total is `0`), `ChoiceMenu` (product filter hidden below `1160 px`, sort menu; both menus hidden when no product has mentions), `PostCard`, `Hint`, `EmptyState`, `Button` | `Mentions` heading, mood tabs with counts, product and sort menus, post cards with mood badge and tooltip, empty state cards |
| Full-page states | `Skeleton`, `EmptyState`, `AppLink`, `Button` | Loading skeletons matching section heights (below `1160 px`: pill row, summary, heading, post cards), `no-product`, `error`, `unavailable`, and `no-competitors` states |

## Copy

| Screen | Element | Exact text |
|---|---|---|
| S1 | Page heading (`h1`) | `Brand Signals` |
| S1 | Header button | `Manage competitors` |
| S1 | Stale notice title | `Sources couldn't be reached.` |
| S1 | Stale notice body | `Showing results from the last successful check.` |
| S1 | Share band heading (mentions exist) | `Share of mentions` |
| S1 | Share band heading (lower bound) | `Share of counted mentions` |
| S1 | Share band heading (no mentions) | `A quiet month for everyone` |
| S1 | Period line (any product has change from `1160 px`; selected product has change below) | `Last 30 days, compared with the 30 before` |
| S1 | Period line (no change available) | `Last 30 days` |
| S1 | Own product label | `You` |
| S1 | Grouped competitors label | `{N} others` |
| S1 | Share percent under 0.5% | `<1%` |
| S1 | Mention count | `{count}{+ if lowerBound} mention` / `mentions` |
| S1 | Change label (band / others) | `same`, `{N} more`, `{N} fewer` |
| S1 | Change label (below `1160 px`) | `Same as last month`, `{N} more than last month`, `{N} fewer than last month` |
| S1 | Lower-bound note (band) | `Some results are limited. Actual numbers may be higher.` |
| S1 | Mood tab `All` count (lower bound) | `{count}+` |
| S1 | Lower-bound note (below `1160 px`) | `Some results are limited. Shares are of counted mentions.` |
| S1 | Mood column heading | `How people feel` |
| S1 | Mood labels | `Positive`, `Neutral`, `Negative` |
| S1 | Mood row zero mentions | `No mentions yet` |
| S1 | Expand/collapse others | `Show {N} others` / `Show fewer` |
| S1 | Mood word accessible name | `Show {n} {mood} about {you \| product}` |
| S1 | Feed heading | `Mentions` |
| S1 | Mood tabs | `All`, `Positive`, `Neutral`, `Negative` |
| S1 | Product filter options | `All competitors`, `Your product`, sorted competitor names |
| S1 | Sort options | `Latest first`, `Oldest first` |
| S1 | Mood badge (multi-product in `All competitors`) | `{Mood} · {name}` |
| S1 | Mood tooltip | `{Judged by AI \| Estimated from wording}: {mood} about {you \| name}.` |
| S1 | Loading status | `Looking for mentions…` |
| S1 | `no-product` title / body / action | `Set up your product first.` / `Brand Signals compares your product with its competitors.` / `Set up product` |
| S1 | `error` title / default body / action | `Couldn't load Brand Signals.` / `Try again in a moment.` / `Try again` |
| S1 | `unavailable` title / body / action | `Sources couldn't be reached.` / `We'll try again in 15 minutes.` / `Check again` |
| S1 | `no-competitors` title / body / action | `Who should we compare you with?` / `Add the products buyers compare with {brand}.` / `Add competitors` |
| S1 | Empty feed (`All competitors`) | `No competitor mentions in the last 30 days.` |
| S1 | Empty feed (own product, 0 mentions) | `Nobody has mentioned you in the last 30 days.` / `Show competitor mentions` |
| S1 | Empty feed (competitor, 0 mentions) | `No mentions of {name} in the last 30 days.` / `Show competitor mentions` |
| S1 | Empty feed (mood filter with 0 matches) | `No {mood} mentions of {you \| your competitors \| name}.` / `Show all moods` |

## States

| Screen | `?state=` key | What the user sees | Trigger in the real page |
|---|---|---|---|
| S1 | `default` | 4 products (`Buffer`, `Typefully`, `You`, `Hypefury`), `All competitors` selected, 42 posts (light) | Ready data with mentions and comparisons |
| S1 | `loading` | Skeleton layout for band, mood column, and 3 post cards (below `1160 px`: pills, summary, and post cards); polite status text | Initial fetch or pending refresh |
| S1 | `empty` | `A quiet month for everyone`, no share band, empty feed state (light) | Ready data where every product has 0 mentions |
| S1 | `error` | Error `EmptyState` with `Try again`; `Manage competitors` hidden (light) | Request failure with no prior results |
| S1 | `unavailable` | Sources unreachable `EmptyState` with `Check again` | Upstream sources unreachable with no prior results |
| S1 | `stale` | Neutral stale `Notice` above last successful results (light) | Refresh failed while prior results exist |
| S1 | `no-product` | `Set up your product first.` with link to `/product`; header button hidden | Account has no product configured (404) |
| S1 | `no-competitors` | `Who should we compare you with?` with primary `Add competitors` button (light) | Product exists with empty competitor list |
| S1 | `you` | `You` selected in band/pills, 8 own-product posts shown (light) | User selects `You` / `Your product` |
| S1 | `mood-filter` | `Typefully` + `Negative` selected, 2 matching posts shown | User selects a mood word, tab, or summary mood button |
| S1 | `mood-empty` | `You` + `Negative` selected (0 matches), empty state with `Show all moods` | Mood filter with zero matching posts |
| S1 | `zero` | Own product has `0` mentions (`0%`), `No mentions yet`, cannot filter by mood | Selected product has 0 mentions |
| S1 | `no-change` | No product has `change`; period line omits comparison text | Previous 30 days unavailable for all products |
| S1 | `no-change-one` | `Buffer` selected without `change`; `All competitors` has no `change`; other products keep theirs | Previous 30 days unavailable for one competitor |
| S1 | `lower-bound` | `Buffer` shows `22+`, heading reads `Share of counted mentions`, limit note shown (light) | Source returned more posts than checked |
| S1 | `many` | 15 competitors; top 3 + `You` shown, `12 others` grouped, `Show 12 others` collapsed; below `1160 px` every product is a pill | Account tracks up to 15 competitors |
| S1 | `many-others` | `12 others` expanded showing individual rows with share, count, change, bar, and mood counts (light); below `1160 px` the same pills and summary as `many` | User activates `Show 12 others` |
| S1 | `long` | Long competitor name truncated in band/rows/pills and wrapped in phone summary and post card | Competitor name up to 80 characters |
| S1 | `estimated` | Mood tooltips read `Estimated from wording`; multi-product post shows `Negative · Buffer` | Mood judged by rules or post matches multiple competitors |
| S1 | `default-dark` | `default` in dark theme | System or user dark theme |
| S1 | `loading-dark` | `loading` in dark theme | System or user dark theme |
| S1 | `empty-dark` | `empty` in dark theme | System or user dark theme |
| S1 | `error-dark` | `error` in dark theme | System or user dark theme |
| S1 | `stale-dark` | `stale` in dark theme | System or user dark theme |
| S1 | `no-competitors-dark` | `no-competitors` in dark theme | System or user dark theme |
| S1 | `you-dark` | `you` in dark theme | System or user dark theme |
| S1 | `lower-bound-dark` | `lower-bound` in dark theme | System or user dark theme |
| S1 | `many-others-dark` | `many-others` in dark theme | System or user dark theme |
| S1 | `mood-filter-dark` | `mood-filter` in dark theme | System or user dark theme |

## Interactions

- Click a share band block → toggles selection of that product (`mood: "all"`). Clicking the already-selected product with `mood: "all"` resets to `All competitors`.
- Click a mood word in `How people feel` → toggles `{ product, mood }`; activating a mood scrolls the first matching post into view if needed (honoring `prefers-reduced-motion`) without moving focus. Disabled/non-interactive when count is `0`.
- Click `Show {N} others` / `Show fewer` → expands/collapses grouped competitors in `section.md`.
- Select a mood tab (`All`, `Positive`, `Neutral`, `Negative`) → filters the feed for the selected product; selecting a specific mood scrolls the first matching post into view if needed (honoring `prefers-reduced-motion`).
- Select a product in `Filter by product` → changes the selected product while keeping the current mood filter.
- Select `Latest first` or `Oldest first` → sorts matching posts by age, breaking ties by `id`.
- Below `1160 px`, click a product pill → selects that product with `mood: "all"`. The active pill stays scrolled into view horizontally on initial selection, responsive transitions, resizes, and resets.
- Below `1160 px`, a vertical mouse wheel over an overflowing pill row scrolls it sideways; at either end the page scrolls as usual. Keyboard focus scrolls the focused pill into view.
- Below `1160 px`, click a mood button → toggles that mood filter; activating a mood scrolls the first matching post into view if needed (honoring `prefers-reduced-motion`). Buttons with count `0` are disabled, except the active mood, which stays pressed and enabled so that a tap clears it.
- Every filter change announces product, mood, and matching post count once through `FeedbackProvider` (`useFeedback().announce`).
- Click `Show competitor mentions` → resets selection to `All competitors` / `all` and moves focus to the product menu trigger from `1160 px` or the `All competitors` pill (`button[data-pill-all]`) below.
- Click `Show all moods` → resets mood to `all` and moves focus to `#tone-tab-all` (or the sort menu trigger below `1160 px`).
- Click `Try again` / `Check again` → calls `onRetry`.
- Click `Manage competitors` / `Add competitors` → calls `onManageCompetitors`.

## Responsive notes

- `1440`: Two-column grid below the full-width share band: feed (`744 px` max, post quote max width `32.5rem` = 69 characters per line max measured) and `320 px` sticky mood column with `44 px` non-overlapping mood word hit targets. First post is fully visible without scrolling (`top: 403.9 px`, `bottom: 616.9 px` within `900 px` height).
- `1160 px` and up: feed menus keep their content width (at most `15rem` each) and align to the right edge, also when they wrap below the tabs.
- `600–1159`: The same one-product-at-a-time layout as on phone, single column. Product pills stay in one sideways-scrolling row. Post quote max width stays `32.5rem`. The `Mentions` heading shares the summary's `8 px` inset, with the sort menu beside it. Page title and section heading keep their larger sizes.
- `390`: One-product-at-a-time layout: horizontal scrolling pills (`44 px` tall), large count, mood bar, three mood filter buttons (`56 px` tall), and bare feed (sort menu only; tone tabs and product menu hidden). Header action `Manage competitors` (`40 px` tall) sits beside the heading.
- `320`: Same phone layout with stacked feed heading/sort menu and no horizontal page scroll (`0 px` overflow across 320–1440 px).

## Test hooks

| Screen | Role or label | `data-testid` |
|---|---|---|
| S1 | `heading` level 1 `Brand Signals` | — |
| S1 | `region` `Share of mentions` / `Share of counted mentions` / `A quiet month for everyone` (`#an-title`) (`>= 1160 px`, or empty) | — |
| S1 | `region` `How people feel` (`#md-title`) (`>= 1160 px`) | — |
| S1 | `region` `Mentions` (`#signals-feed`) | — |
| S1 | `tablist` `Mention mood`, tabs `#tone-tab-all`, `#tone-tab-positive`, `#tone-tab-neutral`, `#tone-tab-negative`, `#tone-panel` | — |
| S1 | `button` `Manage competitors`, `Add competitors`, `Try again`, `Check again`, `Show competitor mentions`, `Show all moods` | — |
| S1 | `button` `Show {n} {mood} about {you \| product}`, `Show {N} others`, `Show fewer` | — |
| S1 | `group` `Product, with its share of mentions` (or `Product, with its share of counted mentions`), `group` `Filter by mood` | — |
| S1 | `status` `Looking for mentions…` | — |

## Components

| Component | Existing or new | Need (only for a new component) |
|---|---|---|
| `AppShell`, `FeedbackProvider`, `AppLink`, `Button`, `buttonClass`, `EmptyState`, `Notice`, `PostCard`, `Skeleton`, `Tabs`, `ChoiceMenu`, `Hint`, `ShareBand`, `MoodColumn`, `PhoneSignalSummary` | existing | |

## Props contract

```ts
export type Mood = "positive" | "neutral" | "negative";
export type MoodFilter = "all" | Mood;
export type MoodCounts = Record<Mood, number>;

export interface MentionTotals {
  count: number;
  lowerBound: boolean;
  change?: number;
  moods: MoodCounts;
}

export interface ProductSignals extends MentionTotals {
  name: string;
  own: boolean;
  share: number;
}

export interface SignalMention {
  id: string;
  title: string;
  platform: string;
  community: string;
  author?: string;
  url: string;
  minutes: number;
  reactions?: number;
  responses?: number;
  matched: string[];
  about: Record<string, { mood: Mood; by: "ai" | "rules"; excerpt?: string }>;
}

export interface Selection {
  product: string;
  mood: MoodFilter;
}

export type BrandSignalsViewProps = {
  onManageCompetitors?: () => void;
  onRetry: () => void;
  initialSelection?: Selection;
  initialOthersOpen?: boolean;
} & (
  | { status: "loading" }
  | { status: "no-product" }
  | { status: "error"; message?: string }
  | { status: "unavailable" }
  | {
      status: "ready";
      brand: string;
      stale?: boolean;
      products: ProductSignals[];
      allCompetitors: MentionTotals;
      posts: SignalMention[];
    }
);
```

## Open questions

- Tokens to add at implementation for remaining unregistered sizes in `app/src/views/brand-signals.css`:
  - `1.375rem` / `1.75rem` / `-0.02em` (`--bs-section-size`, `--bs-section-line`, `--bs-section-track`) on `.signals #signals-feed` and `.signals h1` (`<= 599.98 px`)
  - `320px` (`--bs-aside`) on `.an-page` second grid column
  - `15rem` (`--bs-menu`) on `.signals .feed-tools > .choice` (`max-width`, `>= 1160 px`)
  - `32.5rem` (`--bs-quote`) on `.signals .post-quote` (`max-width`)
  - `36.5rem` (`--bs-title`) on `.signals .post-title` (`max-width`)
  - `213px` on `.bs-feedskel .post-skeleton` (`min-height`, `>= 600 px`)
  - `265px` on `.bs-feedskel .post-skeleton` (`min-height`, `<= 599.98 px`)
  - `1px` hairline offset on `.signals .signals-head .button` (`margin-inline-end: calc(-1px - var(--space-lg))`)

## Required implementation changes

Dev moves these into `design-system/` and then removes the matching override from `app/src/views/brand-signals.css`.

| Component | Selector | Rule or change | Prototype shows |
|---|---|---|---|
| `ShareBand` | `.share-band-band` | `max-width: none` | Full |
| `ShareBand` | `.share-band-part.is-others .share-band-block` | `box-shadow: inset 0 0 0 1px var(--field-border)` | Full |
| `PhoneSignalSummary` | `.phone-signal-summary-pills` | A `wheel` listener (`passive: false`) turns a vertical wheel over the overflowing row into sideways scrolling, leaving `ctrl`, `shift` and horizontal wheel events and both row ends to the browser; and a `focusin` handler calls `scrollIntoView({ block: "nearest", inline: "nearest" })` on a `:focus-visible` pill; with tests in `design-system/tests`. Then remove `scrollPillRow` from `BrandSignalsView.tsx` | Full, through `scrollPillRow` in the view |
| `PhoneSignalSummary` | `.phone-signal-summary-moods [aria-pressed="true"]` | Add `box-shadow: inset 0 0 0 2px var(--ink)` | Full |
| `PhoneSignalSummary` | mood buttons | `disabled={!count && selectedMood !== mood}`, `aria-pressed={selectedMood === mood}`; the active button keeps its mood color at `0` | Look only: the `0` button stays disabled, is not exposed as pressed and a tap does not clear it. Mandatory, with a test in `design-system/tests` that the active `0` button is enabled, has `aria-pressed="true"` and clears the mood on click |
| `MoodColumn` | `.mood-column-more` | Chevron after the label, pointing down when collapsed and up when expanded | Full look, through CSS on `.mood-column-more::after` |
| `ChoiceMenu` | `.signals-mentions .choice-trigger` | Keeps its standard `size="sm"` spacing at every width (`padding-inline: var(--space-md)`, `gap: var(--space-sm)`, `--type-meta-size`): remove the rule for this selector in `app/src/app.css`, and exclude `.signals-mentions` from `.feed-tools .choice-trigger` in `design-system/src/styles/discover.css` (`max-width: 680px`). Other screens do not change | Full, through CSS in `brand-signals.css` |
| `Tabs` | `TabItem.count` | Accept `number \| string`; the view passes `{count}+` for `All` when the selected total is a lower bound | Full look, through CSS generated content on `#tone-tab-all` |

## Revision log

| Round | Date | Owner feedback | Change made |
|---|---|---|---|
| 0 | 2026-12-31 | Initial design | Ported approved desktop and phone Brand Signals views and added required spec states |
| 1 | 2026-12-31 | Round 1 review findings | Added conditional reduced-motion scroll on explicit mood selection, persistent phone period line, horizontal active-pill visibility on mount/resize/reset, single live announcement per filter change, non-overlapping 44 px desktop mood targets, mobile zero-state focus to `All competitors` pill, exact token replacements, and dedicated preview port |
| 2 | 2027-01-01 | Component request resolved (`367fe93a`) | Adopted `ShareBand`, `MoodColumn`, and `PhoneSignalSummary` in `BrandSignalsView.tsx`, removed replaced markup and CSS, replaced `60 px` and `104 px` skeleton heights with existing-token `calc()`, and refreshed screenshots |
| 3 | 2027-01-01 | Design Critic findings 1–10 (`others` edge, phone pressed mood, band right edge, `600 px` inset, `600–1159` mood counts, `All` lower bound, active zero mood, empty menus, phone skeleton, error header) | Added token-only overrides and required implementation changes, `mood-filter-dark` state, `600 px` screenshot, phone loading skeleton; hid menus on empty and `Manage competitors` on error |
| 4 | 2027-01-01 | Reuse the approved design from `d6e8ac3d` without redesign | Copied the design files to issue 54, updated references and retook screenshots |
| 5 | 2027-01-01 | Design Critic findings 1, 2, 3, 5 and 6 | Feed menus keep content width and right alignment from `600 px`, added a `1280 px` picture, exact mood-count items and mandatory zero-mood test in the required changes, chevron on the others control, `tone` wording changed to `mood` |
| 6 | 2027-01-01 | «Не должно показывать так негативные позитивные нейтральные на планшете - должно быть как на телефоне» | The phone presentation now covers every width below `1160 px`, with wrapping product pills from `600 px`; removed the tablet band-count change; retook screenshots |
| 7 | 2027-01-01 | Product pills must stay in one sideways-scrolling row, not wrap | Removed pill wrapping below `1160 px`, added mouse-wheel scrolling of the row and keyboard scroll-into-view, retook screenshots |
| 8 | 2027-01-01 | The sort dropdown padding looks too small | Feed menu buttons keep their standard spacing and text size at every width, added open-menu before and after screenshots, retook screenshots |

## Approval

- Approved on: 2027-01-01
- Approved by: owner
- Screenshots: `docs/specs/features/issue-54/design/screens/`
