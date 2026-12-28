# Visual screenshot baselines

These local screenshots set the visual standard for earsburning at `1440 px` (desktop) and `390 px` (mobile), light theme, rendered with synthetic sample data free of private or account-specific information.

Open the PNGs directly before designing a new screen so you match the proportions, tray-card nesting, typography rhythm, and quiet density of the strongest existing screens.

---

## Baseline index

### 1. Discover feed — Catalog prototype (`List and feed`)

- **Source:** Design-system catalog prototype (`design-system/src/discover/DiscoverApp.tsx`)
- **Route & state:** `#/app/discover?product=product-a&view=new&queue=ready&theme=light` (`ready` queue, Inbox view)
- **Label:** Catalog prototype
- **Captures:** [Desktop 1440 px](baselines/catalog-discover-feed--desktop.png) · [Mobile 390 px](baselines/catalog-discover-feed--mobile.png)
- **Visual choices worth reusing:**
  - Single-column feed (`AppShell` 232 px sidebar on desktop, top bar + bottom nav on mobile) with no split detail panel.
  - Compact toolbar combining folder menu, underlined Classic `Tabs` with counts (registry height), sort menu, and preferences button (`36 px` visual / `44 px` touch target on non-Classic buttons).
  - Gray tray (`--tray`, 20 px radius) framing each white post card (`--surface`, 16 px radius): metadata and Match badge on the tray head, semibold title + `16/24` reading excerpt inside the card, quiet actions (`Skip`, `Reply`) on the tray foot.

### 2. Product setup — Catalog prototype (`Settings and forms`)

- **Source:** Design-system catalog prototype (`design-system/src/app/ProductForm.tsx`)
- **Route & state:** `#/app/account?screen=product&state=idle&theme=light` (`idle` populated product form)
- **Label:** Catalog prototype
- **Captures:** [Desktop 1440 px](baselines/catalog-product--desktop.png) · [Mobile 390 px](baselines/catalog-product--mobile.png)
- **Visual choices worth reusing:**
  - Centered `720 px` form column with one `h1` and calm section-per-tray grouping.
  - Section heading and one-line explanation sit on the gray tray; editable fields (`TextField`, `SelectField`, repeatable phrase rows) live inside the white card with pinned Classic edges (no 3:1 requirement; `field-border` remains only for the dashed suggestion chip and the catalog's native select).
  - Single primary Save action inside the sticky Save bar with status text ("Saved" / "Unsaved changes"). **Known current capture limitation:** `.form-actions-sticky` targets a single `56 px` bottom bar (`bottom: calc(57px + env(safe-area-inset-bottom))`), but with five nav items (`Feed`, `Brand Signals`, `Product`, `Billing`, `Settings`) the 4-column `.shell-tabs` grid wraps onto two rows (`113 px` tall, `y=731..844` at `390×844`). In `catalog-product--mobile.png` (`scrollY=0` and `full_page=True`, `scrollH=2237`), `.shell-bottom` (`z-index: 20`) completely obscures the `Save product` button (`y=735..775` inside `.form-actions-sticky` `z-index: 5`, `y=722..787`). In `catalog-product--desktop.png` (`scrollH=1790`), `.form-actions-sticky` (`y=835..900`) stitches over Fact 1. Scrolling to the bottom (`scrollY=1393` on mobile) ends `.shell-main` at `y=731` and lifts `.form-actions-sticky` to `y=618..683` (`Save product` at `y=631..671`), cleanly above `.shell-bottom`. Fixing the two-row mobile navigation belongs in a separate Issue.

### 3. Account settings — Catalog prototype (`Settings and forms`)

- **Source:** Design-system catalog prototype (`design-system/src/app/SettingsPage.tsx`)
- **Route & state:** `#/app/account?screen=settings&state=idle&theme=light` (`idle` state)
- **Label:** Catalog prototype
- **Captures:** [Desktop 1440 px](baselines/catalog-settings--desktop.png) · [Mobile 390 px](baselines/catalog-settings--mobile.png)
- **Visual choices worth reusing:**
  - Independent settings sections separated into distinct trays rather than one long undifferentiated form.
  - Quiet `ThemeSwitch` toggle group (`Light` / `Dark` / `System`) and self-contained password-change form with clear labels and hints.
  - **Known current capture limitation:** in `catalog-settings--mobile.png` (`390×844`, `scrollH=1075`), the wrapped two-row `.shell-bottom` bar (`y=731..844`) stitches over the bottom of Appearance / top of Sign out in the `full_page=True` capture; at max scroll (`scrollY=231`), `.shell-main` ends cleanly at `y=731` above `.shell-bottom`.

### 4. Sign in — Catalog prototype (`Settings and forms` / signed-out card)

- **Source:** Design-system catalog prototype (`design-system/src/app/Auth.tsx`)
- **Route & state:** `#/app/account?screen=sign-in&state=idle&theme=light` (`idle` state)
- **Label:** Catalog prototype
- **Captures:** [Desktop 1440 px](baselines/catalog-sign-in--desktop.png) · [Mobile 390 px](baselines/catalog-sign-in--mobile.png)
- **Visual choices worth reusing:**
  - Signed-out focus: lowercase `earsburning` logo inside a centered `440 px` max-width container (`.auth-main` with `16 px` horizontal padding), holding a white card (`.auth-card`: `408 px` wide on `1440 px` desktop, `358 px` wide on `390 px` mobile) on `--subtle`, with no sidebar and no decorative illustration.
  - Heading `Welcome back` with muted lead `Sign in to your account`, Email and Password fields using pinned Classic edges and the Classic eye toggle (`Show password` / `Hide password`), a full-width matte `Sign in` primary button (`primary` near-black, never red), and the `Don't have an account? Sign up` footer link below.

### 5. Brand Signals — App screen (`Dashboard and metrics`, partial)

- **Source:** Implemented app route (`app/src/screens/Signals.tsx`)
- **Route & state:** `/signals` (`ready` state with sample product and three competitors)
- **Label:** App screen
- **Captures:** [Desktop 1440 px](baselines/app-signals--desktop.png) · [Mobile 390 px](baselines/app-signals--mobile.png)
- **Visual choices worth reusing:**
  - Quiet page header pairing `h1` with a ghost secondary action (`Manage competitors`).
  - Share-of-voice comparison card inside a `Tray` with tabular numbers (`tnum`), clear brand-first ordering, and restrained bar proportions.
  - Filterable mention stream below the comparison using the same `Tabs`, `ChoiceMenu`, and post-card rhythm as Discover.

### 6. Plans comparison — App screen (`Detail and landing`, partial)

- **Source:** Implemented app route (`app/src/screens/Billing.tsx`, `PlansScreen`)
- **Route & state:** `/billing/plans` (`ready` state with Starter and Pro plans)
- **Label:** App screen
- **Captures:** [Desktop 1440 px](baselines/app-billing-plans--desktop.png) · [Mobile 390 px](baselines/app-billing-plans--mobile.png)
- **Visual choices worth reusing:**
  - Fixed three-column comparison table (feature label, Starter, Pro) with a back link and centered `Choose your plan` heading. Starter and Pro remain side by side at both `1440 px` and `390 px` (feature-label icons appear on desktop and are hidden on mobile).
  - Tabular numeric limits (`tnum`) in both tiers. The rendered table reuses the pilot landing pricing styles in `app/src/app.css`: the Pro column has an orange `#ff956a` border, warm tint, and soft peach vertical gradients in its header and footer, and footer actions use pill-shaped controls (`border-radius: 999px`: muted `Current plan` pill for Starter, dark `Choose Pro` pill for Pro). Note that these pills, gradients, and side-by-side mobile columns differ from the general `DESIGN.md` matte/stacking rules.

### 7. Billing overview — App screen (`Detail and landing` / account summary)

- **Source:** Implemented app route (`app/src/screens/Billing.tsx`, `BillingScreen`)
- **Route & state:** `/billing` (`active` Starter plan with sample invoices)
- **Label:** App screen
- **Captures:** [Desktop 1440 px](baselines/app-billing--desktop.png) · [Mobile 390 px](baselines/app-billing--mobile.png)
- **Visual choices worth reusing:**
  - Structured summary tray showing current plan, renewal date, and next payment in tabular numerals.
  - Clean invoice rows with aligned dates, amounts, and status indicators that remain readable at `390 px`.

---

## Coverage gaps by page archetype

Not every page type has a complete existing screen in earsburning yet:

| Page archetype | Baseline coverage | Gap to keep in mind |
| --- | --- | --- |
| **Dashboard and metrics** | **Partial** (`app-signals`) | `app-signals` covers a single share-of-voice comparison card + mention list, but there is no full multi-KPI strip or chart dashboard baseline yet. Follow [archetypes.md](archetypes.md#1-dashboard-and-metrics) and use `COMPONENT REQUEST` for missing metric/filter controls. |
| **Log and data table** | **None (gap)** | No strong full data-table or log-viewer screen exists in `app/` or the catalog yet. Closest partial references are the invoice rows in `app-billing` and the filter toolbar in `catalog-discover-feed`. Follow [archetypes.md](archetypes.md#2-log-and-data-table) and request `pagination`, `filter-menu`, `code-block`, or `dialog` when needed. |
| **Settings and forms** | **Strong** (`catalog-product`, `catalog-settings`, `catalog-sign-in`) | Complete baselines exist for multi-tray settings, sticky-save forms, and signed-out cards; note the separate-Issue mobile bottom-nav wrapping/overlap limitation documented on `catalog-product` and `catalog-settings`. |
| **List and feed** | **Strong** (`catalog-discover-feed`) | Complete baseline exists for feed toolbar, tray+card posts, badges, and mobile layout. |
| **Detail and landing** | **Partial** (`app-billing-plans`, `app-billing`) | In-app plan comparison and billing detail baselines exist, but there is no implemented marketing landing page in `app/` yet. Follow [archetypes.md](archetypes.md#5-detail-and-landing) and `DESIGN.md` landing rules (light theme only, Display scale, warm `#F8F7F5` bands). |
