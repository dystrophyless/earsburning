# Page archetypes for earsburning

Each of the five page archetypes below is a **real, runnable React template** built with `@ds` components and design-system tokens in [app/src/prototypes/archetypes.tsx](../../../app/src/prototypes/archetypes.tsx) (styles in [archetypes.css](../../../app/src/prototypes/archetypes.css)).

Run `npm run dev` (or `npm run build:prototype`) in `app/` and open `http://127.0.0.1:5190/prototype.html?feature=archetypes&screen=<id>&state=default`, or inspect the rendered `1440 px` and `390 px` PNGs below.

The archetype PNGs show the default light state in full-page fine-pointer captures at `scrollY=0` and device scale factor `1`. The desktop viewport was `1440×900` CSS px and the mobile-width viewport was `390×844` CSS px. Use `is_mobile=False` and `has_touch=False` for both in Playwright. The image links give the recorded PNG dimensions.

Always follow the approved `spec.md` when a feature requires a deviation. If an archetype needs a reusable control not yet in `design-system/src`, check the [affectUI Classic cheat sheet](affectui-classic-catalog.md) and send a `COMPONENT REQUEST` instead of improvising.

---

## 1. Dashboard and metrics

- **Runnable React template:** `archetypes.tsx` (`DashboardArchetype`) · `?feature=archetypes&screen=dashboard&state=default`
- **Rendered captures:** [Desktop 1440×900](archetypes/archetype-dashboard--desktop.png) · [Mobile 390×1175](archetypes/archetype-dashboard--mobile.png)
- **Main task:** Give a quick, honest read of current status or trends, then let the reader drill into the underlying items or adjust what is tracked.
- **Primary action & supporting content:** Keep at most one primary button per view; management actions (`Manage sources` / `Manage competitors`) use `secondary` or `ghost` at the top right. Summary metrics sit in a quiet `Tray` using tabular numerals (`tnum`) and semantic `Badge` tones (never decorative colors), followed by filter controls (`Tabs` + `ChoiceMenu`) and a breakdown card.
- **Desktop → Mobile (390 px):** Below `900 px`, `AppShell` switches from the 232 px sidebar to the 56 px top bar and bottom navigation bar. The three-column KPI strip stacks into a single column and the filters wrap without horizontal page scroll. Preserve the `44 px` touch targets for non-Classic controls and the registry heights for Classic controls (`Tabs`, menu rows, fields, selects, toggle items) per `DESIGN.md`.
- **Known capture limitation:** Five nav items wrap in the four-column `.shell-tabs` grid. At `scrollY=0` the `113 px` `.shell-bottom` (`y=731..844`) covers mid-page content in the full-page dashboard, table, and feed PNGs, whose recorded heights are `1175`, `988`, and `1085 px` respectively. At maximum scroll, `.shell-main` ends at `y≈731`, above the nav. Separate touch-emulated measurements (`390×844` viewport, `is_mobile=True`, `has_touch=True`) give full-page heights of `1179`, `996`, and `1089 px` respectively. Fixing the two-row navigation belongs in a separate Issue.
- **Existing app code (partial):** [app/src/screens/Signals.tsx](../../../app/src/screens/Signals.tsx) illustrates the header, stale-source `Notice`, share-of-voice comparison card, and mention filters (no multi-KPI strip yet); [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) illustrates a plan/limits summary card.
- **Useful affectUI Classic items (`COMPONENT REQUEST`):** `change-summary`, `filter-menu`, `date-picker`, `pagination`.

---

## 2. Log and data table

- **Runnable React template:** `archetypes.tsx` (`TableArchetype`) · `?feature=archetypes&screen=table&state=default`
- **Rendered captures:** [Desktop 1440×900](archetypes/archetype-table--desktop.png) · [Mobile 390×988](archetypes/archetype-table--mobile.png)
- **Main task:** Scan, filter, sort, and inspect structured records (audit logs, sync runs, invoices, events) without losing place.
- **Primary action & supporting content:** One primary trigger in `PageHeader` (or none on read-only logs). Search (`TextField`), status `Tabs`, and sort `ChoiceMenu` sit directly above the `Tray`. Table rows live inside a white `Card` with `tnum` IDs/durations/timestamps and semantic status `Badge` labels; `TrayFoot` holds range and pagination controls.
- **Desktop → Mobile (390 px):** Below `680 px`, the multi-column table switches to stacked summary cards (`source` + status `Badge` on top, tabular metadata below) so nothing overflows horizontally.
- **Existing app code (partial — no full log/table screen yet):** [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) illustrates structured invoice rows; [app/src/screens/Feed.tsx](../../../app/src/screens/Feed.tsx) illustrates the filter and sort toolbar.
- **Useful affectUI Classic items (`COMPONENT REQUEST`):** `pagination`, `filter-menu`, `code-block`, `date-picker`, `time-picker`, `scroll-area`, `dialog`.

---

## 3. Settings and forms

- **Runnable React template:** `archetypes.tsx` (`SettingsArchetype`) · `?feature=archetypes&screen=settings&state=default`
- **Rendered captures:** [Desktop 1440×900](archetypes/archetype-settings--desktop.png) · [Mobile 390×844](archetypes/archetype-settings--mobile.png)
- **Main task:** Review and safely edit structured configuration or account fields, with clear validation and unmistakable save confirmation.
- **Primary action & supporting content:** Centered `720 px` column with one `h1` and independent `Tray` sections (section title and quiet help on `TrayHead`, editable controls inside the white `Card`). One primary `Save changes` button sits in `TrayFoot` (or in a sticky Save bar for multi-section forms like `ProductForm`). Never clear user-typed text on error.
- **Desktop → Mobile (390 px):** Classic fields keep their pinned registry heights (`32 / 36 / 40 px` for `sm` / default / `lg` with a fine pointer, `36 / 40 / 44 px` with a coarse pointer) and pinned Classic edges (no 3:1 requirement; light rest `#e6e6e8`, hover `#d4d4d8`, mouse focus `#b4b4bb`; dark rest `#2a2a2e`, hover `#3a3a40`, mouse focus `#4e4e55`). Input text uses `16 px` (`reading`) on coarse pointers so phones do not zoom.
- **Known catalog capture limitation:** The sticky Save bar targets a single-row `56 px` bottom navigation (`bottom: calc(57px + env(safe-area-inset-bottom))`). In the touch-emulated [Product mobile reference](baselines/catalog-product--mobile.png) (`390×844` viewport, `390×2237` PNG), the 4-column `.shell-tabs` grid wraps 5 nav items onto two rows (`113 px`, `y=731..844`). At `scrollY=0`, `.shell-bottom` (`z-index: 20`) obscures the entire `Save product` button (`y=735..775` in `.form-actions-sticky`, `z-index: 5`, `y=722..787`). The full-page PNG shows this overlap. At maximum scroll (`scrollY=1393`), the Save bar moves to `y=618..683` and `Save product` is clickable at `y=631..671`, above `.shell-bottom`. Fixing the underlying navigation belongs in a separate Issue.
- **Existing app/catalog code (complete):** [design-system/src/app/ProductForm.tsx](../../../design-system/src/app/ProductForm.tsx), [design-system/src/app/SettingsPage.tsx](../../../design-system/src/app/SettingsPage.tsx), [design-system/src/app/Auth.tsx](../../../design-system/src/app/Auth.tsx), [app/src/screens/Product.tsx](../../../app/src/screens/Product.tsx), and [app/src/screens/Settings.tsx](../../../app/src/screens/Settings.tsx).
- **Useful affectUI Classic items (`COMPONENT REQUEST`):** `checkbox`, `switch`, `tag-input`, `number-input`, `date-picker`, `dialog`.

---

## 4. List and feed

- **Runnable React template:** `archetypes.tsx` (`FeedArchetype`) · `?feature=archetypes&screen=feed&state=default`
- **Rendered captures:** [Desktop 1440×900](archetypes/archetype-feed--desktop.png) · [Mobile 390×1085](archetypes/archetype-feed--mobile.png)
- **Main task:** Triage a stream of items one by one, reading content comfortably in place and acting (`Reply`, `Skip`, `Replied`) without losing scroll position.
- **Primary action & supporting content:** Single-column feed (no split detail panel) with folder `ChoiceMenu`, underlined time `Tabs`, and sort `ChoiceMenu`. Each item is a `Tray` wrapping a white `Card`: source/author/age + status `Badge` on `TrayHead`, semibold title + `16/24` reading excerpt in `Card`, and metadata with a quiet `Skip` and primary `Reply` on `TrayFoot`.
- **Desktop → Mobile (390 px):** Toolbar wraps onto three rows (title + folder menu, underlined time `Tabs` at Classic registry height, and sort `ChoiceMenu`). In each card's `TrayFoot`, metadata sits on top and `Skip` / `Reply` stack vertically below it. The Discover catalog prototype shows the full-screen reply sheet when `Reply` is opened at this width.
- **Existing app/catalog code (complete):** [design-system/src/discover/DiscoverApp.tsx](../../../design-system/src/discover/DiscoverApp.tsx), [design-system/src/discover/FeedPost.tsx](../../../design-system/src/discover/FeedPost.tsx), and [app/src/screens/Feed.tsx](../../../app/src/screens/Feed.tsx).
- **Useful affectUI Classic items (`COMPONENT REQUEST`):** `filter-menu`, `pagination`, `decision-inbox`, `comment-thread`, `hover-card`.

---

## 5. Detail and landing

- **Runnable React template:** `archetypes.tsx` (`LandingArchetype`) · `?feature=archetypes&screen=landing&state=default`
- **Rendered captures:** [Desktop 1440×1083](archetypes/archetype-landing--desktop.png) · [Mobile 390×1920](archetypes/archetype-landing--mobile.png)
- **Main task:** Explain one entity, offer, or plan clearly so the reader can evaluate it and take one clear decision.
- **Primary action & supporting content:** Centered `1104 px` layout with a calm hero (`h1` + reading-size summary + single matte `primary` CTA + quiet `secondary` button), followed by side-by-side `Tray` comparison cards with tabular limits (`tnum`). Landing pages stay in light theme; in-app detail pages support both themes.
- **Desktop → Mobile (390 px):** Side-by-side comparison trays stack into one column below `900 px`; hero actions wrap with `44 px` targets and zero horizontal overflow.
- **Existing app code (partial — in-app plan/billing screens exist; full marketing landing is not in `app/` yet):** [app/src/screens/Billing.tsx](../../../app/src/screens/Billing.tsx) (`PlansScreen`, `BillingScreen`) and [app/src/screens/Onboarding.tsx](../../../app/src/screens/Onboarding.tsx).
- **Useful affectUI Classic items (`COMPONENT REQUEST`):** `testimonial-wall`, `logo-marquee`, `breadcrumb`, `separator`, `progress-tracker`.
