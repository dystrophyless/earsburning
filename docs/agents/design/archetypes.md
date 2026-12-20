# Page archetypes for earsburning

Use these five archetypes as starting points when designing a new screen. Every archetype follows [DESIGN.md](../../../DESIGN.md): gray trays (`--tray`, radius 20 px) around white cards (`--surface`, radius 16 px), Inter with weight 500 headings, one primary action per view, and calm operational density.

Always follow the approved `spec.md` when a feature requires a deviation. If an archetype needs a reusable control not yet in `design-system/src`, check the [affectUI Classic cheat sheet](affectui-classic-catalog.md) and send a `COMPONENT REQUEST` instead of improvising.

---

## 1. Dashboard and metrics

**Main task:** Give a quick, honest read of current status or trends, then let the reader drill into the underlying items or adjust what is tracked.

**Annotated layout (1440 px):**

```text
+-----------------------------------------------------------------------+
| AppShell sidebar (232 px) | PageHeader: h1 + quiet subtitle           |
|                           |   [Primary or secondary action on right]  |
|                           |-------------------------------------------|
|                           | Optional status / stale-data Notice       |
|                           |-------------------------------------------|
|                           | Tray (summary / KPI strip or comparison)  |
|                           |   +----------+ +----------+ +----------+  |
|                           |   | Metric 1 | | Metric 2 | | Metric 3 |  |
|                           |   +----------+ +----------+ +----------+  |
|                           |-------------------------------------------|
|                           | Filter bar (Tabs / ChoiceMenu / sort)     |
|                           |-------------------------------------------|
|                           | Supporting items (cards or breakdown)     |
|                           |   [White Card 1]                          |
|                           |   [White Card 2]                          |
+-----------------------------------------------------------------------+
```

- **Primary action:** Top-right of the header (or inside the empty state when nothing is configured yet). Keep at most one primary button per view; secondary management actions (such as "Manage competitors") use `ghost` or `secondary`.
- **Supporting content:** Summary metrics sit in a quiet tray or comparison card above the fold using `tnum` (tabular numerals). Color signals meaning only (warm/cooling/closed, info/success/error), never decoration.
- **Desktop → Mobile (390 px):**
  - Below `900 px`, `AppShell` switches from the 232 px sidebar to the 56 px top bar + bottom navigation bar.
  - Multi-column metric cards stack into a single column (`grid-template-columns: 1fr`), preserving `12 px` (`--space-md`) gaps.
  - Filter controls wrap cleanly with `44 px` touch targets and `8 px` spacing; no horizontal page scroll.
- **Existing code to study (partial example):**
  - [app/src/screens/Signals.tsx](../../../app/src/screens/Signals.tsx) — illustrates a Brand Signals header with secondary action, stale-source `Notice`, share-of-voice comparison card inside a `Tray`, filter/sort toolbar (`Tabs` + `ChoiceMenu`), loading `Skeleton`, and `EmptyState`. Does **not** yet demonstrate multi-KPI cards or time-series charts.
  - [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) — illustrates a compact plan/usage summary card with status `Badge` and limits.
- **Useful affectUI Classic items (via `COMPONENT REQUEST`):** `change-summary` (metric rows with trends), `filter-menu`, `date-picker`, `pagination`.

---

## 2. Log and data table

**Main task:** Scan, filter, sort, and inspect structured records (audit logs, sync runs, invoices, events) without losing place.

**Annotated layout (1440 px):**

```text
+-----------------------------------------------------------------------+
| AppShell sidebar (232 px) | PageHeader: h1 + record count / range     |
|                           |   [Single primary action if needed]       |
|                           |-------------------------------------------|
|                           | Filter toolbar: Search TextField +        |
|                           |   ChoiceMenu / Tabs + Sort                |
|                           |-------------------------------------------|
|                           | Tray                                      |
|                           |   TrayHead: active filters / summary      |
|                           |   +-------------------------------------+ |
|                           |   | White Card: Data Table              | |
|                           |   | Col 1 (primary) | Status | Time | > | |
|                           |   | Row 1           | Badge  | tnum |   | |
|                           |   | Row 2           | Badge  | tnum |   | |
|                           |   +-------------------------------------+ |
|                           |   TrayFoot: Range + Pagination / Load more|
+-----------------------------------------------------------------------+
```

- **Primary action:** Export, refresh, or create action in `PageHeader` (or none if the screen is read-only). Row actions stay quiet (`ghost` / `IconButton` or `DropdownMenu`) so they do not compete with scanning.
- **Supporting content:** Search and filter controls sit directly above the tray. Keep timestamps and counts in `tnum` (`--type-meta-size`). Long payloads or JSON details open in an expandable row or `Dialog`, never crammed into narrow cells.
- **Desktop → Mobile (390 px):**
  - Below `900 px`, `AppShell` collapses to top/bottom bars.
  - Avoid forcing wide multi-column tables to overflow the page: either convert each row into a stacked summary card (primary label + status `Badge` on top, key-value metadata below) or wrap the table in an explicit inner scroll region with sticky first column and visible affordance.
  - Filter controls stack or collapse into a single filter trigger; every interactive row or button keeps a `44 px` target height.
- **Existing code to study (partial examples — no full log/table screen exists yet):**
  - [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) — illustrates a structured invoice rows list inside a card with tabular amounts, dates, and status labels.
  - [app/src/screens/Feed.tsx](../../../app/src/screens/Feed.tsx) and [design-system/src/discover/DiscoverApp.tsx](../../../design-system/src/discover/DiscoverApp.tsx) — illustrate the `36 px` visual / `44 px` target filter and sort toolbar (`Tabs` + `ChoiceMenu`).
- **Useful affectUI Classic items (via `COMPONENT REQUEST`):** `pagination`, `filter-menu`, `code-block` (for raw log payloads), `date-picker`, `time-picker`, `scroll-area`, `dialog` (for row detail).

---

## 3. Settings and forms

**Main task:** Review and safely edit structured configuration or account fields, with clear validation and unmistakable save confirmation.

**Annotated layout (1440 px, max-width 720 px centered):**

```text
+-----------------------------------------------------------------------+
| AppShell sidebar (232 px) | PageHeader: h1 + quiet description        |
|                           |-------------------------------------------|
|                           | Optional server-error Notice (rose)       |
|                           |-------------------------------------------|
|                           | Tray: Section heading + short help line   |
|                           |   +-------------------------------------+ |
|                           |   | White Card                          | |
|                           |   |   Field 1 (label + input + hint)    | |
|                           |   |   Field 2 (label + select/textarea) | |
|                           |   +-------------------------------------+ |
|                           |   TrayFoot (or sticky Save bar):          |
|                           |     "Unsaved changes"   [Primary: Save]   |
|                           |-------------------------------------------|
|                           | Tray: Second independent section          |
|                           |   +-------------------------------------+ |
|                           |   | White Card (e.g. Password / Theme)  | |
|                           |   +-------------------------------------+ |
+-----------------------------------------------------------------------+
```

- **Primary action:** One primary Save/Submit button per form (either in the section's `TrayFoot` or in a sticky Save bar when a page has multiple related sections, as in `ProductForm`). Never clear user-typed text on error.
- **Supporting content:** Group related fields into separate trays (`720 px` max width). Put section titles and one-line explanations on the tray, and the editable fields inside the white card. Validation runs on submit and moves focus to the first invalid field; server errors appear above the form in a rose `Notice`.
- **Desktop → Mobile (390 px):**
  - Fields grow to `44 px` height (`--target-min`) with `16 px` (`reading`) input text to prevent iOS zoom.
  - Sticky Save bars stay above the `56 px` bottom navigation bar and safe-area inset so the primary Save button is never obscured.
  - Two-column field rows collapse to one column; inline remove/add actions remain `44 px` targets.
- **Existing code to study (complete examples):**
  - [design-system/src/app/ProductForm.tsx](../../../design-system/src/app/ProductForm.tsx) and [app/src/screens/Product.tsx](../../../app/src/screens/Product.tsx) — complete multi-section form with `Tray` + white card, repeatable phrase inputs, `Select` for fact kind, `FactsUnavailable` notice, and sticky Save bar.
  - [design-system/src/app/SettingsPage.tsx](../../../design-system/src/app/SettingsPage.tsx) and [app/src/screens/Settings.tsx](../../../app/src/screens/Settings.tsx) — complete multi-tray settings page with theme switch and independent password form.
  - [design-system/src/app/Auth.tsx](../../../design-system/src/app/Auth.tsx) — signed-out single centered card (`440 px` max width, no sidebar) for sign-in, sign-up, and `OtpInput`.
- **Useful affectUI Classic items (via `COMPONENT REQUEST`):** `checkbox`, `switch`, `tag-input`, `number-input`, `date-picker`, `dialog` (for destructive confirmations).

---

## 4. List and feed

**Main task:** Triage a stream of items one by one, reading content comfortably in place and acting (reply, skip, mark done) without losing scroll position.

**Annotated layout (1440 px, max-width 960–1160 px):**

```text
+-----------------------------------------------------------------------+
| AppShell sidebar (232 px) | PageHeader / Feed toolbar:                |
|                           |   Folder ChoiceMenu | Tabs (All/24h/7d)   |
|                           |   Sort ChoiceMenu | Preferences Button    |
|                           |-------------------------------------------|
|                           | Optional source coverage Notice           |
|                           |-------------------------------------------|
|                           | Tray (item 1)                             |
|                           |   TrayHead: source + author + age | Match |
|                           |   +-------------------------------------+ |
|                           |   | White Card: Semibold title + link   | |
|                           |   |   Post excerpt (16/24 reading size) | |
|                           |   +-------------------------------------+ |
|                           |   TrayFoot: quiet meta  [Skip] [Reply]    |
|                           |-------------------------------------------|
|                           | Tray (item 2) ...                         |
+-----------------------------------------------------------------------+
```

- **Primary action:** Item-level primary action lives on `TrayFoot` (e.g., `Reply` or `Copy & open post` once an inline editor is open). Reversible triage actions (`Skip`, `Replied`) confirm with a toast that includes `Undo`.
- **Supporting content:** Keep the feed single-column with no split detail panel so the reader stays in one flow. Other people's words use `reading` (`16/24`) text. Include all required states: `loading` (static `Skeleton`), `empty` (`EmptyState`), `partial`/`error` (`Notice`), and read-only closed items.
- **Desktop → Mobile (390 px):**
  - Toolbar controls wrap cleanly onto two rows without horizontal page scroll, keeping `44 px` touch targets.
  - Below `600 px`, card padding tightens and `TrayFoot` actions take their own full-width row.
  - Inline reply composers become a full-screen modal sheet on phones (background inert, bottom nav hidden, actions pinned above keyboard).
- **Existing code to study (complete examples):**
  - [design-system/src/discover/DiscoverApp.tsx](../../../design-system/src/discover/DiscoverApp.tsx) and [design-system/src/discover/FeedPost.tsx](../../../design-system/src/discover/FeedPost.tsx) — complete reference feed with folder/time/sort controls, `Match` badge, `PostMetrics`, inline reply composer, mobile sheet, and all queue states.
  - [app/src/screens/Feed.tsx](../../../app/src/screens/Feed.tsx) — real application feed screen wired to live data.
- **Useful affectUI Classic items (via `COMPONENT REQUEST`):** `filter-menu`, `pagination`, `decision-inbox`, `comment-thread`, `hover-card`.

---

## 5. Detail and landing

**Main task:** Explain one entity, offer, or plan clearly so the reader can evaluate it and take one clear decision (start trial, pick plan, open details).

**Annotated layout (1440 px, up to 1104–1160 px centered):**

```text
+-----------------------------------------------------------------------+
| Header (or AppShell for in-app detail)                                |
|-----------------------------------------------------------------------|
| Hero / Detail header:                                                 |
|   h1 (or Display on landing) + 1–2 sentence summary                   |
|   [Single primary CTA]  [Optional quiet secondary link]               |
|-----------------------------------------------------------------------|
| Primary comparison or structured content:                             |
|   +-----------------------------+  +-----------------------------+    |
|   | Tray: Option / Section A    |  | Tray: Option / Section B    |    |
|   |   White Card (facts/details)|  |   White Card (facts/details)|    |
|   |   TrayFoot: action          |  |   TrayFoot: action          |    |
|   +-----------------------------+  +-----------------------------+    |
|-----------------------------------------------------------------------|
| Supporting proof / breakdown (feature matrix, FAQ, or detail list)    |
+-----------------------------------------------------------------------+
```

- **Primary action:** One unmistakable primary button (`primary` near-black matte key — never burn-red for CTAs). On plan comparisons, highlight the recommended tier through structure and subtle border/badge contrast rather than loud gradients or glows.
- **Supporting content:** Generous section rhythm (`--space-2xl` / `--space-3xl`, up to `--space-section` 88 px on landing). On landing pages, stay in light theme; inside the app, support both light and dark themes. Mark any planned capability with a gray `Planned` badge and disabled controls.
- **Desktop → Mobile (390 px):**
  - Split heroes and multi-column comparison grids stack into a single column below `900 px`.
  - Display typography scales down (`64 px` → `40 px` below `900 px` → `34 px` below `360 px`).
  - Feature comparison matrices either collapse into per-plan lists or keep clean two-column alignment with zero horizontal overflow.
- **Existing code to study (partial examples — in-app plan/detail screens exist; full marketing landing is not in `app/` yet):**
  - [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) (`PlansScreen` and `BillingScreen`) — illustrates calm plan comparison trays, feature checklist rows, status badges, and billing detail breakdown.
  - [app/src/screens/Onboarding.tsx](../../../app/src/screens/Onboarding.tsx) — illustrates a focused, step-by-step flow in a centered white card (`440 px`–`560 px`).
- **Useful affectUI Classic items (via `COMPONENT REQUEST`):** `testimonial-wall`, `logo-marquee`, `breadcrumb`, `separator`, `card`, `progress-tracker`.
