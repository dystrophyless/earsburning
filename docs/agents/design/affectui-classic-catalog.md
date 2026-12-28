# affectUI Classic free catalog cheat sheet

- **Verified on:** 2026-12-28
- **Sources checked:**
  - [`https://www.affectui.com/r/registry.json`](https://www.affectui.com/r/registry.json) — 128 total entries; excluding the 53 `-clean` style variants leaves the 75 unique non-`-clean` slugs below (51 UI components, 2 page blocks, 4 motion primitives, and 18 interactive illustrations).
  - [`https://www.affectui.com/sitemap.xml`](https://www.affectui.com/sitemap.xml) — confirms every catalog URL listed in the tables below appears in the public sitemap.
  - [`https://www.affectui.com/pricing`](https://www.affectui.com/pricing) — states *"75 items are free forever; Pro unlocks the rest. Free – $0: 75 open-source items"* and *"The free items are yours to keep, no account needed."*
- **Availability and license evidence:** Public registry and pricing pages substantiate that 75 non-`-clean` items are offered free today (`2026-12-28`). Neither `registry.json`, the sampled item JSON (`avatar.json`), `/pricing`, nor `/license` (which summarizes the Pro license) declares an explicit `MIT` license field covering all 75 items. Within this repository, `"license": "MIT"` and `"retrieved": "2026-12-20"` are recorded in [registry.lock.json](../../../design-system/affect/registry.lock.json) and [LICENSE-affectui.txt](../../../design-system/affect/LICENSE-affectui.txt) **only for the 11 vendored components**. Historical catalog-wide free/MIT availability prior to `2026-12-28` is not independently reproduced here.

## How to use this cheat sheet

- **Available in earsburning (`@ds`):** Use the existing design-system component directly. Do not request a duplicate.
- **Hand-built in earsburning:** earsburning intentionally keeps a matte hand-built version per [DESIGN.md](../../../DESIGN.md) and [ADR 0016](../../adr/0016-affectui-registry-vendoring.md). Use the existing `@ds` component unless the approved spec explicitly asks to change it.
- **Needs `COMPONENT REQUEST`:** Not yet imported into `design-system/`. If your screen needs it, pause and send a `COMPONENT REQUEST` with the direct catalog link below (see [designer.md](../team/designer.md#missing-components)).

---

## UI components (51)

| Slug | Title | Catalog link | Typical uses | Status in earsburning |
| --- | --- | --- | --- | --- |
| `avatar` | Avatar | [affectui.com/components/avatar](https://www.affectui.com/components/avatar) | User pictures/initials, workspace rounded squares, status dot, `+N` avatar stack | Needs `COMPONENT REQUEST` |
| `badge` | Badge | [affectui.com/components/badge](https://www.affectui.com/components/badge) | Soft-tone status labels, leading dot/icon, numeric counts (live pulse disabled in earsburning) | Available in earsburning (`Badge`, `ActivityBadge` in `@ds`) |
| `breadcrumb` | Breadcrumb | [affectui.com/components/breadcrumb](https://www.affectui.com/components/breadcrumb) | Page hierarchy trail with collapsed middle menu for nested detail pages | Needs `COMPONENT REQUEST` |
| `button` | Button | [affectui.com/components/button](https://www.affectui.com/components/button) | Primary, secondary, ghost, and destructive actions | Hand-built in earsburning (`Button` in `@ds`; keep matte) |
| `card` | Card | [affectui.com/components/card](https://www.affectui.com/components/card) | Surface container with header, content, footer, and selectable state | Hand-built in earsburning (`Tray`/`Card` in `@ds`) |
| `change-summary` | Change Summary | [affectui.com/components/change-summary](https://www.affectui.com/components/change-summary) | Compact metric-per-row delta summary with colored trend indicators | Needs `COMPONENT REQUEST` |
| `checkbox` | Checkbox | [affectui.com/components/checkbox](https://www.affectui.com/components/checkbox) | Labeled checkbox with helper line, indeterminate select-all, error, or card row | Needs `COMPONENT REQUEST` |
| `code-block` | Code Block | [affectui.com/components/code-block](https://www.affectui.com/components/code-block) | Read/copy code or JSON log payloads with header, copy button, line numbers, highlights | Needs `COMPONENT REQUEST` |
| `color-picker` | Color Picker | [affectui.com/components/color-picker](https://www.affectui.com/components/color-picker) | Swatch trigger opening hue/saturation/brightness/hex picker with presets | Needs `COMPONENT REQUEST` |
| `comment-thread` | Comment Thread | [affectui.com/components/comment-thread](https://www.affectui.com/components/comment-thread) | Comment with nested replies, collapsible details, and `@mentions` | Needs `COMPONENT REQUEST` |
| `context-menu` | Context Menu | [affectui.com/components/context-menu](https://www.affectui.com/components/context-menu) | Right-click / long-press / `Shift+F10` menu with icons, shortcuts, and submenus | Needs `COMPONENT REQUEST` |
| `date-picker` | Date Picker | [affectui.com/components/date-picker](https://www.affectui.com/components/date-picker) | Single-date calendar popover matching Text Field geometry and keyboard control | Needs `COMPONENT REQUEST` |
| `decision-inbox` | Decision Inbox | [affectui.com/components/decision-inbox](https://www.affectui.com/components/decision-inbox) | Triage queue of open decisions with two quick answers that confirm and fold away | Needs `COMPONENT REQUEST` |
| `dialog` | Dialog | [affectui.com/components/dialog](https://www.affectui.com/components/dialog) | Modal window with fixed header/footer, mobile sheet, and destructive `AlertDialog` | Needs `COMPONENT REQUEST` |
| `dropdown-menu` | Dropdown Menu | [affectui.com/components/dropdown-menu](https://www.affectui.com/components/dropdown-menu) | Action/choice menu behind a trigger with icons, checks, type-ahead, and keyboard nav | Available in earsburning (`ChoiceMenu`, `MenuButton` in `@ds`; no `Menu` export) |
| `email-draft` | Email Draft | [affectui.com/components/email-draft](https://www.affectui.com/components/email-draft) | Reviewable draft composer with recipient/tone switcher, inline edit, and undo | Needs `COMPONENT REQUEST` |
| `empty-state` | Empty State | [affectui.com/components/empty-state](https://www.affectui.com/components/empty-state) | Empty list/table/panel placeholder with muted icon tile, heading, copy, and first-step CTA | Available in earsburning (`EmptyState` in `@ds`) |
| `filter-menu` | Filter Menu | [affectui.com/components/filter-menu](https://www.affectui.com/components/filter-menu) | Multi-facet filter popover with removable chips, collapsible checkbox groups, and Clear all | Needs `COMPONENT REQUEST` |
| `form-field` | Form Field | [affectui.com/components/form-field](https://www.affectui.com/components/form-field) | Label, required/optional marker, hint, error, and counter wrapper wired with ARIA | Hand-built in earsburning (`TextField`, `PasswordField`, `TextAreaField` in `@ds`; no standalone `Field` export) |
| `hover-card` | Hover Card | [affectui.com/components/hover-card](https://www.affectui.com/components/hover-card) | Rich preview popover on pointer rest or keyboard focus (never on touch) | Needs `COMPONENT REQUEST` |
| `icon-button` | Icon Button | [affectui.com/components/icon-button](https://www.affectui.com/components/icon-button) | Square icon-only button with ghost/outlined/solid variants and tooltip label | Hand-built in earsburning (`IconButton` in `@ds`) |
| `kbd` | Kbd | [affectui.com/components/kbd](https://www.affectui.com/components/kbd) | Keyboard shortcut chip (`⌘` on Mac, `Ctrl` elsewhere) with screen-reader text | Needs `COMPONENT REQUEST` |
| `message-actions` | Message Actions | [affectui.com/components/message-actions](https://www.affectui.com/components/message-actions) | Quiet action bar under generated text (copy, regenerate, version switcher, feedback) | Needs `COMPONENT REQUEST` |
| `notification-stack` | Notification Stack | [affectui.com/components/notification-stack](https://www.affectui.com/components/notification-stack) | Stacked dismissible notice cards revealing the next card on dismiss | Needs `COMPONENT REQUEST` |
| `number-input` | Number Input | [affectui.com/components/number-input](https://www.affectui.com/components/number-input) | Numeric stepper with `−`/`+`, arrow/Page keys, min/max/step, and unit suffix | Needs `COMPONENT REQUEST` |
| `otp-input` | OTP Input | [affectui.com/components/otp-input](https://www.affectui.com/components/otp-input) | 6-box verification code input with paste/SMS autofill, shimmer, shake, and Verified state | Available in earsburning (legacy Classic port `OtpInput` in `@ds`; no lock hash/date recorded) |
| `pagination` | Pagination | [affectui.com/components/pagination](https://www.affectui.com/components/pagination) | Table/list pagination with visible range, prev/next, ellipsis pages, and rows-per-page | Needs `COMPONENT REQUEST` |
| `popover` | Popover | [affectui.com/components/popover](https://www.affectui.com/components/popover) | Floating card anchored to a trigger with title, arbitrary content, and Escape focus return | Needs `COMPONENT REQUEST` |
| `profile-menu` | Profile Menu | [affectui.com/components/profile-menu](https://www.affectui.com/components/profile-menu) | Account card with signed-in identity, menu actions, and optional setup progress | Available inside `AppShell` (internal `ProfileMenuButton` adapter; not directly exported from `@ds`) |
| `progress-tracker` | Progress Tracker | [affectui.com/components/progress-tracker](https://www.affectui.com/components/progress-tracker) | Multi-step onboarding/setup checklist with progress bar and completed step ticks | Needs `COMPONENT REQUEST` |
| `rating` | Rating | [affectui.com/components/rating](https://www.affectui.com/components/rating) | Star or thumbs rating control with keyboard arrows and read-only half-star display | Needs `COMPONENT REQUEST` |
| `reaction-bar` | Reaction Bar | [affectui.com/components/reaction-bar](https://www.affectui.com/components/reaction-bar) | Compact bar of reaction counts (like, comment, repost, share) | Needs `COMPONENT REQUEST` |
| `resizable` | Resizable | [affectui.com/components/resizable](https://www.affectui.com/components/resizable) | Draggable split panes with percentage min/max sizes, folding, and keyboard handle | Needs `COMPONENT REQUEST` |
| `scroll-area` | Scroll Area | [affectui.com/components/scroll-area](https://www.affectui.com/components/scroll-area) | Scrollable region with slim custom scrollbar and soft edge fades | Needs `COMPONENT REQUEST` |
| `segmented-control` | Segmented Control | [affectui.com/components/segmented-control](https://www.affectui.com/components/segmented-control) | 2–6 option switcher (raised pill or underline) with icons, counts, and badges | Available in earsburning (`Tabs` in `@ds`, drag disabled) |
| `select` | Select | [affectui.com/components/select](https://www.affectui.com/components/select) | Single-option dropdown matching Text Field geometry with optional icons and subtitles | Internal adapter only (`SelectField` in `design-system/src/ui/ChoiceMenu.tsx`, used by `ProductForm`; not exported from `@ds`) |
| `separator` | Separator | [affectui.com/components/separator](https://www.affectui.com/components/separator) | Horizontal or vertical hairline divider with optional centered label | Needs `COMPONENT REQUEST` |
| `skeleton` | Skeleton | [affectui.com/components/skeleton](https://www.affectui.com/components/skeleton) | Placeholder shapes matching loading content (Classic sweep, hidden under `prefers-reduced-motion: reduce`) | Available in earsburning (`Skeleton` in `@ds`) |
| `smart-recommendation` | Smart Recommendation | [affectui.com/components/smart-recommendation](https://www.affectui.com/components/smart-recommendation) | Suggestion card with confidence indicator, switchable alternatives, and accept with undo | Needs `COMPONENT REQUEST` |
| `spinner` | Spinner | [affectui.com/components/spinner](https://www.affectui.com/components/spinner) | Small turning arc for inline work inside buttons or status rows | Needs `COMPONENT REQUEST` |
| `switch` | Switch | [affectui.com/components/switch](https://www.affectui.com/components/switch) | Immediate on/off toggle with label and helper line for settings rows | Needs `COMPONENT REQUEST` |
| `tag-input` | Tag Input | [affectui.com/components/tag-input](https://www.affectui.com/components/tag-input) | Multi-value chip input with paste-list support, per-value validation, and duplicate feedback | Needs `COMPONENT REQUEST` |
| `text-area` | Text Area | [affectui.com/components/text-area](https://www.affectui.com/components/text-area) | Auto-growing multi-line text input with character count and keyboard submit | Available in earsburning (`TextAreaField` in `@ds`; no `TextArea` export) |
| `text-field` | Text Field | [affectui.com/components/text-field](https://www.affectui.com/components/text-field) | Single-line text/password input with label, hint, error, affixes, and visibility toggle | Available in earsburning (`TextField`, `PasswordField` in `@ds`) |
| `thinking-loader` | Thinking Loader | [affectui.com/components/thinking-loader](https://www.affectui.com/components/thinking-loader) | Working status pill for AI generation phases (note: keep static label per `DESIGN.md`) | Needs `COMPONENT REQUEST` |
| `time-picker` | Time Picker | [affectui.com/components/time-picker](https://www.affectui.com/components/time-picker) | Locale-aware 12/24h time input and dropdown with flexible typing (`930`, `21.30`) | Needs `COMPONENT REQUEST` |
| `tips-panel` | Tips Panel | [affectui.com/components/tips-panel](https://www.affectui.com/components/tips-panel) | Grid of short actionable tips that transition to a done state once taken | Needs `COMPONENT REQUEST` |
| `toggle-group` | Toggle Group | [affectui.com/components/toggle-group](https://www.affectui.com/components/toggle-group) | Single- or multi-select row of toggle buttons in a tray or button group | Available in earsburning (`ThemeSwitch` in `@ds`) |
| `tool-call-card` | Tool Call Card | [affectui.com/components/tool-call-card](https://www.affectui.com/components/tool-call-card) | Collapsible execution/log row with timer, status, summary, arguments/result, and retry | Needs `COMPONENT REQUEST` |
| `tooltip` | Tooltip | [affectui.com/components/tooltip](https://www.affectui.com/components/tooltip) | Compact dark help label on hover/focus with optional keyboard shortcut | Available in earsburning (`Tooltip` in `@ds`) |
| `tree-view` | Tree View | [affectui.com/components/tree-view](https://www.affectui.com/components/tree-view) | WAI-ARIA expandable hierarchy list with indent guides, selection, and type-ahead | Needs `COMPONENT REQUEST` |

---

## Page blocks (2)

| Slug | Title | Catalog link | Typical uses | Status in earsburning |
| --- | --- | --- | --- | --- |
| `logo-marquee` | Logo Marquee | [affectui.com/blocks/logo-marquee](https://www.affectui.com/blocks/logo-marquee) | Seamless "Trusted by" logo strip for landing pages (pauses on hover; respect reduced motion) | Needs `COMPONENT REQUEST` |
| `testimonial-wall` | Testimonial Wall | [affectui.com/blocks/testimonial-wall](https://www.affectui.com/blocks/testimonial-wall) | Multi-column customer quote wall for landing or Showcase pages (pauses on hover) | Needs `COMPONENT REQUEST` |

---

## Motion primitives (4)

> `DESIGN.md` requires minimal, functional motion, no pulsing, and `prefers-reduced-motion: reduce`. Only request these when explicitly justified by the approved spec.

| Slug | Title | Catalog link | Typical uses | Status in earsburning |
| --- | --- | --- | --- | --- |
| `grid-background` | Grid Background | [affectui.com/motion/grid-background](https://www.affectui.com/motion/grid-background) | Subtle fading line-grid backdrop for landing sections | Needs `COMPONENT REQUEST` |
| `number-ticker` | Number Ticker | [affectui.com/motion/number-ticker](https://www.affectui.com/motion/number-ticker) | Odometer-style rolling numeric counters for landing or summary metrics | Needs `COMPONENT REQUEST` |
| `shimmer-loader` | Shimmer Loader | [affectui.com/motion/shimmer-loader](https://www.affectui.com/motion/shimmer-loader) | Sweeping shimmer loading blocks (Classic `Skeleton` already sweeps unless reduced motion is set; extra shimmer motion still needs spec justification per `DESIGN.md`) | Needs `COMPONENT REQUEST` |
| `text-reveal` | Text Reveal | [affectui.com/motion/text-reveal](https://www.affectui.com/motion/text-reveal) | Scroll-triggered word/letter reveal for landing hero copy | Needs `COMPONENT REQUEST` |

---

## Interactive illustrations (18)

> `DESIGN.md` forbids decorative illustrations and mascots in working app screens. Only consider these blocks for landing or marketing pages when explicitly approved by the owner.

| Slug | Title | Catalog link | Typical uses | Status in earsburning |
| --- | --- | --- | --- | --- |
| `agent-team` | Agent Team | [affectui.com/illustrations/agent-team](https://www.affectui.com/illustrations/agent-team) | Landing feature illustration showing a prompt branching into multiple agent roles | Needs `COMPONENT REQUEST` |
| `cover-flow` | Cover Flow | [affectui.com/illustrations/cover-flow](https://www.affectui.com/illustrations/cover-flow) | Interactive 3D cover/card showcase carousel | Needs `COMPONENT REQUEST` |
| `empty-calendar` | Empty Calendar | [affectui.com/illustrations/empty-calendar](https://www.affectui.com/illustrations/empty-calendar) | Fanning empty-calendar card stack illustration | Needs `COMPONENT REQUEST` |
| `enrichment-orbit` | Enrichment Orbit | [affectui.com/illustrations/enrichment-orbit](https://www.affectui.com/illustrations/enrichment-orbit) | Orbiting data-enrichment ring illustration | Needs `COMPONENT REQUEST` |
| `frost-cloud` | Frost Cloud | [affectui.com/illustrations/frost-cloud](https://www.affectui.com/illustrations/frost-cloud) | Interactive cloud character illustration | Needs `COMPONENT REQUEST` |
| `ghosted-chat` | Ghosted Chat | [affectui.com/illustrations/ghosted-chat](https://www.affectui.com/illustrations/ghosted-chat) | Unanswered chat messages illustration | Needs `COMPONENT REQUEST` |
| `glow-cloud` | Glow Cloud | [affectui.com/illustrations/glow-cloud](https://www.affectui.com/illustrations/glow-cloud) | Glowing cloud character illustration | Needs `COMPONENT REQUEST` |
| `integration-beam` | Integration Beam | [affectui.com/illustrations/integration-beam](https://www.affectui.com/illustrations/integration-beam) | Product hub connected by curved beams to external tools | Needs `COMPONENT REQUEST` |
| `integration-grid` | Integration Grid | [affectui.com/illustrations/integration-grid](https://www.affectui.com/illustrations/integration-grid) | Honeycomb wall of integration logos around a central product mark | Needs `COMPONENT REQUEST` |
| `layer-stack` | Layer Stack | [affectui.com/illustrations/layer-stack](https://www.affectui.com/illustrations/layer-stack) | Interactive five-layer isometric stack paired with a selectable list | Needs `COMPONENT REQUEST` |
| `lead-sourcing` | Lead Sourcing | [affectui.com/illustrations/lead-sourcing](https://www.affectui.com/illustrations/lead-sourcing) | Tool-connection flow illustration | Needs `COMPONENT REQUEST` |
| `logo-cluster` | Logo Cluster | [affectui.com/illustrations/logo-cluster](https://www.affectui.com/illustrations/logo-cluster) | Company logos arranged around a central product disc | Needs `COMPONENT REQUEST` |
| `model-orbit` | Model Orbit | [affectui.com/illustrations/model-orbit](https://www.affectui.com/illustrations/model-orbit) | Orbiting AI model tiles around a central hub | Needs `COMPONENT REQUEST` |
| `model-wheel` | Model Wheel | [affectui.com/illustrations/model-wheel](https://www.affectui.com/illustrations/model-wheel) | Turning drum selector of AI model names | Needs `COMPONENT REQUEST` |
| `region-dach` | DACH Region | [affectui.com/illustrations/region-dach](https://www.affectui.com/illustrations/region-dach) | Switchable regional map illustration (DACH, US, China, India, Brazil, Japan) | Needs `COMPONENT REQUEST` |
| `side-folder` | Side Folder | [affectui.com/illustrations/side-folder](https://www.affectui.com/illustrations/side-folder) | Hover-opening folder with sliding documents | Needs `COMPONENT REQUEST` |
| `tab-overload` | Tab Overload | [affectui.com/illustrations/tab-overload](https://www.affectui.com/illustrations/tab-overload) | Overlapping browser windows illustration | Needs `COMPONENT REQUEST` |
| `team-invite` | Team Invite | [affectui.com/illustrations/team-invite](https://www.affectui.com/illustrations/team-invite) | Interactive team-connection invite illustration | Needs `COMPONENT REQUEST` |
