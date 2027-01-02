---
# gstack: design-md-format=spec
name: earsburning
description: A quiet, careful reader's tool in the affectUI Classic manner — gray trays, white cards, Inter, matte keys — with one burn-red signal that means "this conversation is still warm".
colors:
  brand: "#FF360B"
  brand-dark: "#FF360B"
  brand-text: "#C42400"
  brand-tint: "#FFEDE8"
  brand-text-dark: "#FF8566"
  brand-tint-dark: "#3A1B14"
  page: "#FFFFFF"
  tray: "#F0F0F0"
  surface: "#FFFFFF"
  subtle: "#F7F7F7"
  ink: "#171717"
  text: "#404040"
  text-muted: "#6B6B6B"
  placeholder: "#A3A3A3"
  border: "#E5E5E5"
  focus: "#0060E2"
  primary: "#18181B"
  on-primary: "#FFFFFF"
  primary-hover: "#2E2E33"
  secondary: "#FFFFFF"
  on-secondary: "#171717"
  secondary-border: "#E0E0E3"
  secondary-hover: "#F7F7F7"
  page-dark: "#121213"
  tray-dark: "#1C1C1E"
  surface-dark: "#232326"
  subtle-dark: "#1A1A1C"
  ink-dark: "#EDEDED"
  text-dark: "#C7C7C7"
  text-muted-dark: "#8F8F8F"
  placeholder-dark: "#6B6B6B"
  border-dark: "#2E2E31"
  primary-dark: "#EDEDED"
  on-primary-dark: "#121213"
  primary-hover-dark: "#D9D9D9"
  secondary-dark: "#232326"
  secondary-border-dark: "#343437"
  cooling: "#A35400"
  cooling-tint: "#FDEEDD"
  closed: "#525252"
  closed-tint: "#E6E6E6"
  info: "#1F5FCC"
  info-tint: "#E8F0FD"
  success: "#1B7A46"
  success-tint: "#E6F5EC"
  error: "#BE1F4A"
  error-tint: "#FDE8EE"
  cooling-dark: "#F2B56B"
  cooling-tint-dark: "#3A2914"
  closed-dark: "#B5B5B5"
  closed-tint-dark: "#2A2A2D"
  info-dark: "#8DB6FF"
  info-tint-dark: "#172A47"
  success-dark: "#72D39B"
  success-tint-dark: "#15301F"
  error-dark: "#FF8FAE"
  error-tint-dark: "#3A1A24"
  field-border: "#858585"
  field-border-dark: "#78787D"
  focus-dark: "#6FA8FF"
  link-visited: "#6A4C9C"
  link-visited-dark: "#C2A9F0"
  selection: "#CFE0FB"
  selection-dark: "#2C4A7A"
typography:
  display:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 4rem
    lineHeight: 1.07
    letterSpacing: -0.036em
  h1:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 1.75rem
    lineHeight: 1.21
    letterSpacing: -0.025em
  h2:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 2.25rem
    lineHeight: 1.17
    letterSpacing: -0.033em
  h3:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 1.125rem
    lineHeight: 1.33
    letterSpacing: -0.017em
  section:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 1.375rem
    lineHeight: 1.75rem
    letterSpacing: -0.02em
  title:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 0.9375rem
    lineHeight: 1.47
  post:
    fontFamily: Inter
    fontWeight: 400
    fontSize: 0.9375rem
    lineHeight: 1.6
  reading:
    fontFamily: Inter
    fontWeight: 400
    fontSize: 1rem
    lineHeight: 1.5
  body:
    fontFamily: Inter
    fontWeight: 400
    fontSize: 0.875rem
    lineHeight: 1.43
  meta:
    fontFamily: Inter
    fontWeight: 400
    fontSize: 0.8125rem
    lineHeight: 1.38
  label:
    fontFamily: Inter
    fontWeight: 500
    fontSize: 0.78125rem
    lineHeight: 1.4
  wordmark:
    fontFamily: Inter
    fontWeight: 700
    letterSpacing: -0.02em
rounded:
  xs: 6px
  sm: 8px
  md: 10px
  lg: 12px
  card: 16px
  tray: 20px
  icon: 22%
spacing:
  2xs: 2px
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
  3xl: 48px
  section: 88px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    rounded: "{rounded.lg}"
    height: 40px
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.on-secondary}"
    borderColor: "{colors.secondary-border}"
    rounded: "{rounded.lg}"
    height: 40px
  button-secondary-hover:
    backgroundColor: "{colors.secondary-hover}"
  button-small:
    rounded: "{rounded.md}"
    height: 32px
  button-xsmall:
    rounded: "{rounded.sm}"
    height: 28px
  badge-warm:
    backgroundColor: "{colors.brand-tint}"
    textColor: "{colors.brand-text}"
    rounded: 999px
  badge-cooling:
    backgroundColor: "{colors.cooling-tint}"
    textColor: "{colors.cooling}"
    rounded: 999px
  badge-closed:
    backgroundColor: "{colors.closed-tint}"
    textColor: "{colors.closed}"
    rounded: 999px
  tray:
    backgroundColor: "{colors.tray}"
    rounded: "{rounded.tray}"
    padding: 6px
  card:
    backgroundColor: "{colors.surface}"
    borderColor: "{colors.border}"
    rounded: "{rounded.card}"
  input:
    backgroundColor: "{colors.surface}"
    borderColor: "#E6E6E8"
    rounded: "{rounded.md}"
    height: 36px
  nav-link:
    textColor: "{colors.text}"
---

# earsburning

## Overview

**Creative North Star:** A careful reader's desk — quiet gray trays, white cards, plain Inter, and one burn-red signal that only ever means "people are still talking". It fits users who want to answer a real person in their own words, not an automation dashboard.

**Product context:** earsburning has three modules: Discover (find public conversations asking for a tool like yours), Monitor (mentions of your product) and Showcase (public praise, used only with the author's yes). Users: segment A (primary) and segment M. Peers sell volume and automation (Bazzly, RedShip, F5Bot, Syften, Octolens, Brand24, Senja, Testimonial.to); earsburning looks deliberately calmer than all of them. The landing and the future app share this one system.

**Mode per surface:**
- Landing: Persuade. An illustrated introduction and one interactive conversation. The landing stays light for all system preferences.
- App: Operate. A dense list and its detail; nothing moves unless the user presses.
- Post text: Read. Other people's words at reading size, never truncated mid-sentence on the detail view.

**Reference sites:** https://www.affectui.com/ (Classic style: structure, tokens and component behaviour; researched 2026-12-15). Competitors are listed above, for contrast only.

**Key characteristics:**
- Gray tray around a white card (outside analytics screens); actions live on the tray.
- One family (Inter), weight 500 for headings; feed post titles are semibold (600). Nothing else is bold in the UI.
- Colour carries meaning, never decoration. Burn red means warm.
- Matte buttons with no gloss, gradient or pill shape.
- Planned functions are visibly marked as planned.

## Colors

**Strategy:** Restrained. Neutrals do the work. The brand red `brand` appears only in the logo, the wordmark's "burning", the detective illustration and the Warm state. Primary buttons stay near-black, so red never reads as "act now" and never collides with error.

**Light or dark:** Follow the system until the reader chooses a theme. The sun and moon control in Discover saves that choice on this device. Dark is fully supported with its own surface ladder (page → tray → surface get lighter, not just inverted). In dark theme the primary button becomes the light key (`primary-dark` with `on-primary-dark`).

**Meaning of colour (time, not score):**
- Warm (label "Still active"): `brand-tint` with `brand-text`, plus a static dot. People are still talking. Next to it, a time fact such as "New reply today".
- Cooling (label "Going quiet"): amber. The last reply was days ago, for example "Last reply 4 days ago".
- Closed (label "Closed"): gray. The thread has stopped, or replies are closed, with the reason, for example "Buyer chose a tool on day 2".
- Info and Changed: blue.
- Posted: green.
- Error: rose (`error`). It is deliberately a different hue from the burn red, so "failed" never looks like "warm".

**Contrast (WCAG 2.2, checked):**

| Pair | Ratio | Use |
| --- | --- | --- |
| `brand` on white | 3.63 | logo, icons, large text only |
| `brand` on `page-dark` | 5.16 | any size |
| `brand-text` on `brand-tint` | 5.15 | Warm badge |
| `text-muted` on `tray` | 4.68 | meta text on the tray |
| `text-muted` on white | 5.33 | meta text |
| amber, green and blue text on their tints | 4.76 to 5.13 | badges and notices |
| `focus` / `focus-dark` on every working surface | 3 or more | keyboard focus ring |

`design-system/tests/contrast.test.mjs` recomputes these pairs for both themes and fails below 4.5:1 for text or 3:1 for the keyboard focus ring. It does not check field, component or email-code box edges against 3:1 (see Field edges).

Never set small red text in `brand`; use `brand-text`. Never put white text on `brand` below 18 px (contrast 3.63).

**Focus:** the ring is solid `focus` (`focus-dark` in dark theme), 2 px, offset 2 px. It shows for keyboard focus only; mouse focus on a field shows the Classic focus edge. The earlier 70% opacity fell to about 3:1 on the tray and 2:1 in dark theme.

**Field edges (DS2):** fields, text areas, selects and email-code boxes use the pinned affectUI Classic edges. They carry no 3:1 requirement (owner, #340). Text, including placeholders, hints, counters and messages, keeps 4.5:1. Error edges keep `error`. Dividers and card edges keep `border`; `field-border` remains for the dashed suggestion chip and the catalog's native select.

| Edge | Light | Dark |
| --- | --- | --- |
| Rest | `#e6e6e8` | `#2a2a2e` |
| Hover | `#d4d4d8` | `#3a3a40` |
| Mouse focus | `#b4b4bb` | `#4e4e55` |

**Links and selection:** links to other people's sources show a visited state in `link-visited`; selected text uses `selection`. Placeholders never carry information. Inside the affectUI Classic components they use `text-muted`; the `placeholder` token is below 4.5:1.

## Typography

- **Font:** Inter, the variable OFL font affectUI also uses. Self-host it as WOFF2 with Latin and Latin Extended subsets (OFL allows subsetting). Turn on `cv11` and `ss01` for the single-storey a and open digits, and `tnum` for counts and times.
- **Weights:** 400 for text, 500 for headings and labels, 600 for Discover feed post titles (18/24), 700 only inside the logo wordmark, which is outlines.
- **Display** is used once per page, for the landing hero. Use up to 64 px on desktop, 40 px below 900 px and 34 px below 360 px.
- **Section headings** on analytics screens use `section`, 22/28 (`1.375rem`/`1.75rem`), weight 500, tracking `-0.02em`.
- **Posts** (other people's words) use the `post` style, 15/24, on the landing. In the application, original posts and the reply composer use `reading`, 16/24, so careful reading and mobile editing (no zoom on focus) work.
- **Mono:** none in the UI. If code ever has to be shown, use JetBrains Mono (OFL); never the system mono, which differs per OS.

Why Inter, although it is on the overused list: the owner asked for affectUI's look, and Inter is what makes it. Identity comes from the logo, the burn red and the tray/card structure, not from the typeface.

## Layout

- **Grid:** 2 px base. Steps: 2, 4, 6, 8, 12, 16, 24, 32, 48 and 88 (sections).
- **Landing:** a split hero up to 1160 px wide, a 1104 px three-scene Discover example and an equally wide plan comparison. Use a warm off-white (#F8F7F5) background behind Discover and the planned modules. Stack columns below 900 px.
- **App:** from 900 px a 232 px sidebar (`--sidebar`) on `page` beside the page on `subtle`. Top to bottom: the logo; a product switcher card (a 28 px initial tile, the product name and an up-down chevron) whose menu lists the products with a check on the current one, Add product and Product settings; Feed / Product / Settings, each with a 20 px line icon; and at the foot, above a divider, the profile (a round initial avatar, the name and a plan or email line; the whole row has the navigation hover and opens a menu with Settings and Sign out). Below 900 px a 56 px top bar (logo, product switcher, profile avatar with the same menu) and a bottom navigation bar with the same three destinations, icon over label, 56 px high above the safe area; the bar hides while the reply sheet is open. On a phone the reply sheet is modal: the page behind it is inert and Tab stays inside. Focused controls scroll clear of the sticky bars. Pages are centred, 960 px at most (720 px for Product and Settings), with one h1. The feed has no detail panel: a post is read, judged and answered in place.
- **Analytics screens:** on analytics screens, bands, charts, tables and their headings sit directly on the page background, with no tray around cards, charts or tables. A card is used only for a single post or an empty or error state. No highlight sits behind product names. Supporting size tokens: `--aside` (320 px secondary column), `--menu-max` (15 rem widest feed menu), `--measure-quote` (32.5 rem post quote max width), `--measure-title` (36.5 rem post title max width), `--skeleton-post` (213 px feed skeleton minimum height), `--skeleton-post-phone` (265 px feed skeleton minimum height below 600 px) and `--hairline` (1 px border offset).
- **Signed-out screens** (sign in, create account, email code): the logo over one centred white card, 440 px at most, on `subtle`; no sidebar and no illustration. Each has one `h1` at 22/28, weight 500, and a muted description: 4 px from title to description, 32 px to the first field, 16 px between fields and 24 px from the last field to the primary button. No OAuth controls, "or" divider or Forgot password link.
- **Breakpoints:** the feed is the same at every width. Below 600 px posts lose some padding and their actions take a row of their own. Multi-column card grids become one column below 900 px.
- **Effective targets:** interactive elements have a 44 × 44 px target, except the affectUI Classic fields, selects, menu rows, select options, segmented options and toggle items. Those keep the exact registry heights on touch screens and at narrow widths. Other controls keep their visual 28–40 px heights and get an invisible hit area; keep 8 px between neighbours.
- **Control heights:** 28, 32, 36 (inputs), 40 (default button) and 44 (large). Classic fields and selects are 32 / 36 / 40 px (`sm` / default / `lg`) with a fine pointer and 36 / 40 / 44 px with a coarse pointer. Buttons in one action group share a height; see [Components](#components), Buttons.

## Elevation & Depth

Depth comes from the tray–card nesting, not from shadows:
- **Card:** a 1 px `border` plus `0 1px 2px rgba(0,0,0,.06)`.
- **Popovers, dialogs and toasts:** `0 8px 24px rgba(0,0,0,.08), 0 1px 2px rgba(0,0,0,.06)`.
- **Dark theme:** shadows get stronger (`.4` and `.5` alpha), and popovers add a 1 px `border-dark` ring.

affectUI Classic controls keep the registry's own edges, fills, shadows and radii. No coloured shadows, and no glow outside the registry's menu row highlight.

## Shapes

| Element | Radius |
| --- | --- |
| Badge | 999 (Classic pill) |
| Small button | `md` 10 |
| Button | `lg` 12 |
| Card | `card` 16 |
| Tray | `tray` 20 |
| App icon | `icon` 22% |

A card inside a tray uses radius 16 because the tray is 20 with 6 px of padding (inner = outer − gap, rounded). Apart from the Classic badge, nothing is pill-shaped. Chips use 8–10; segmented controls follow Classic.

## Components

**Buttons:** matte keys with a solid fill and a 1 px ring, no gradient, highlight or drop shadow.

| Kind | Look |
| --- | --- |
| Primary | `primary` |
| Secondary | white with the `secondary-border` ring |
| Ghost | transparent, with a 4% ink fill on hover |
| Danger | `error-tint` with `error` |

States:
- **Hover:** changes the fill.
- **Pressed:** moves the button 1 px down.
- **Focus:** the keyboard ring.
- **Loading:** a 14 px spinner and a static label such as "Posting…". The label never fades or pulses.
- **Disabled:** 45% opacity and the not-allowed cursor. When the user needs to know why, the button stays focusable (`aria-disabled`) and a visible reason next to it is linked with `aria-describedby`.

Icon-only buttons are square and carry a tooltip.

**Button heights in action groups:** text buttons of any variant in one action group share one height, including after wrapping.
- With a fine pointer, post and reply bars use 32, as do notices with only small buttons. Footers, forms, billing, empty-state, page-header and copy-confirmation groups use 40. The plan table uses 44.
- On touch every group uses 44.
- Rows other than post, reply and copy confirmation count as groups only with two or more text buttons.
- Width follows the label. Lone buttons, icon-only buttons and the standalone large main button keep their size.

**Tray + card:** used for the app Discover card, pricing tiers and checkout—not on analytics screens, where bands, charts, tables and their headings sit directly on the page background. The landing shows Find, Check and Reply as three open illustrated scenes on a shared off-white background. Put the simulated follow-up in a separate section.
- **Tray head:** title (`title` style), badge, meta and time.
- **Card:** the content.
- **Tray foot:** actions, plus a quiet note such as "Draft kept on this card if you leave".

**Discover card:**
- On the landing: shows the original post (marked "Paraphrase of a public post") and a reply composer labelled "Posting as u/…"; Generate reply and Post reply act only on press (D7).
- In the app prototype: the feed post in "Discover feed (proposed, #56)" replaces it; nothing posts from earsburning until a posting connection is approved.
- Generate never replaces text the user has typed without asking first ("Replace your text with a draft?").
- If Post fails, the text is kept.

**affectUI Classic controls** use the [official registry](https://www.affectui.com/) with source, retrieval dates and license recorded in the [registry lock](design-system/affect/registry.lock.json). The port moves injected styles into bundled CSS. The [patch layer](design-system/src/styles/affect-theme.css) keeps only the app exceptions: Inter, accessible muted and placeholder text, functional and badge status colours, 16 px input text on coarse pointers, the autofill fill, the keyboard ring and documented non-visual integration rules. Neutral colours, geometry, sizes and dark values come from the pinned stylesheet and follow the Light/Dark/System control without a reload ([ADR 0021](docs/adr/0021-use-pinned-classic-defaults.md)). Adapters keep click and keyboard selection while blocking segment dragging, render menu destinations as real anchors, and preserve radio menu roles for toolbar choices and the combobox role for the fact kind.

**Badges:** Status labels use the Classic badge (shape, size, padding, pill radius and 6 px dot) with its live marker disabled. Still active keeps the Warm treatment with a `brand-tint` background, `brand-text` label and static red `brand` dot. Going quiet uses warning colors, Posting failed uses danger colors, and Closed and Planned use the neutral closed colors. Match, Recent post and Popular keep their hand-built post details.

**Button:** The hand-built matte button uses Classic radius, edge, spacing, type and color tokens. Its fills stay flat and its shape stays the same across states.

**Fields:** affectUI Classic text fields, text areas and selects with registry heights and a label that is always visible. Input text is 13.5 px by default, 14 px for `lg` (including selects) and 13 px for `sm` with a fine pointer, and 16 px with a coarse pointer so phones do not zoom. Mouse focus shows the Classic focus edge; keyboard focus adds the 2 px ring. Disabled and read-only fields keep the Classic look and show neither on click. The hint sits below the input. An error replaces the hint with a message and alert icon, keeps the rose edge and wash through both kinds of focus, and is linked with `aria-describedby`. Autofill paints the whole field box in the Classic surface.

**Password fields:** on Login and the signup password step each input shows `••••••••` when empty and has one Classic eye button (Show password / Hide password). Settings and other screens keep their Show/Hide presentation. The minimum length is 8 characters.

**Email code:** affectUI Classic OTP boxes (6 boxes backed by one real numeric input with `autocomplete="one-time-code"`). Box edges match the text field palette: rest `#e6e6e8` / `#2a2a2e`, hover `#d4d4d8` / `#3a3a40` and filled box `#b4b4bb` / `#4e4e55` (light / dark). The active box ring uses the theme ink (`#171717` light, `#EDEDED` dark), including when the screen opens or a box is clicked or tapped, with no blue ring. The 2 px keyboard ring is added only on Tab focus. They keep gliding focus, the shimmer while verifying, a calm shake that clears a rejected code (exception to "never clear what the user typed") and the fold into a Verified state.

**Signup:** email only, then the email code, then Password and Confirm password. The account is created when a valid password is saved ([ADR 0022](docs/adr/0022-email-first-signup.md)). A server without email verification keeps the one-step Email and Password form.

**Invite link:** a read-only Classic field that selects the whole URL on focus, with a trailing copy icon button (Copy invite link). Success shows a check icon and a "Copied" tooltip and is announced politely, without a toast. If the clipboard refuses, the URL stays selected and the page says to copy it manually.

**Forms:** checks run on submit and move focus to the first field with an error; a server failure appears above the form as a rose alert and keeps everything typed. The submit button shows progress in place ("Signing in…", "Saving…"). Settings and product sections are trays with a heading and description on the tray and the controls in a white card; Product keeps a sticky Save bar with "Unsaved changes" or "Saved 10:42".

**Product form:** a name, up to ten search phrases (each its own field, Add phrase and a counter, duplicates refused) and product facts. A fact has a kind (Audience, Task, Supported, Not supported, Limit), the text, a source and the date it was last confirmed. While facts cannot be saved, the facts section is replaced by a neutral notice and nothing is sent. An empty phrase row is reused before a new one is added; empty rows are dropped on save. Saved confirms only the version that was sent: edits made while saving stay marked unsaved. A failed save also shows “Couldn't save. Try again.” in the sticky Save bar with a link to the details. Switching products with unsaved edits asks first (Keep editing / Discard changes); Add product opens a blank form.

**Text area:** the Classic text area: the Fields input sizes, growing with the content.

**Other controls:**
- **Tabs:** plain text views with a 2 px ink underline on the current one and a count, for example Inbox 5 and Done 2.
- **Segmented control:** a raised white segment on the tray, for small toggles only.
- **Switch:** 32×20; the on state is ink.
- **Checkbox:** 16 px, 5 px radius. Feed preferences source checkboxes are native inputs styled like Classic in project CSS; the pinned list has no checkbox item.
- **Tooltip:** a dark label that opens after a short wait, or at once on keyboard focus; it can show a key hint.

**Required states for every list or card:**
- empty;
- loading (Classic skeleton with its sweep; the sweep is hidden under reduced motion);
- consent before a draft replaces text;
- a failure that keeps the user's text and says so;
- a read-only variant when the thread no longer accepts replies.

**Discover feed (proposed, #56).** Live in `design-system/`; its catalog shows every state, and `design-system/research/discover-feed.md` records why.
- **Feed post.** In the 1160 px feed, place the platform logo, community, author and age opposite a compact Match badge. Put the external link beside the semibold title. Follow with an expandable excerpt at 16/24 and a footer with matte tags and Skip and Reply actions.
- **Post details.** Use softly rounded tags with small line icons beside the text. Give votes and comments distinct icons. Show Recent post for ages under 24 hours and Popular from 50 combined reactions and responses; hide the counts when the source does not report them. Pair upvotes or points with comments, and likes with replies on social networks. Explain each detail and platform logo on hover and focus; only sample data says "illustrative". Platforms without an approved mark use a neutral globe.
- **Match badge ("N% match").** The model does not invent the number. It extracts what the buyer requires; code compares each requirement with the saved product facts. N is the share of requirements a fact confirms; a requirement without a fact is unknown and never counts as confirmed. If any requirement does not fit, the badge is Weak whatever N is, and the minimum-match filter treats it as 49%. Strong above 80% and good from 70% through 80% use green, moderate from 50% through 69% amber, weak below 50% red. The tooltip leads with the band and the main reason, for example "Weak match. Asks for LinkedIn on the free plan; you have it on paid plans only.", then "3 of 4 requirements confirmed." Before the check runs the badge reads "Not checked yet" in neutral gray; such posts are never hidden by the minimum filter.
- **Reply** is a plain comment field under the post, like a video-site comment box: the label "Reply to u/author", a two-line field that grows, and one row of actions: Cancel, Draft with AI, Copy & open post. It moves focus into the field; on a phone it is a full-screen sheet with the post title and match badge pinned on top and the actions pinned above the keyboard. Only one editor is open at a time. Cancel or Escape closes it; the draft stays, the reader's place in the feed stays, focus returns to the button, which then reads Continue reply, and the card says Draft saved.
- **Draft with AI** acts only on press and is the main action while the field is empty; once there is text it becomes Redraft with AI and Copy & open post becomes the main action. A draft never replaces typed text without "Replace my text" / "Keep my text", and a late draft only reaches the post that asked for it.
- **No publishing promise.** earsburning does not post. The note by the actions says "You post it yourself on X". Copy & open post copies the text and opens the post; a confirmation then offers Replied, which records the reply and moves the post to Done with Undo. A posting flow, with its identity line and posted, rejected and unknown results, waits for an approved connection; `design-system/src/discover/composer.ts` already holds and tests that contract.
- **Views.** All, 24 hours, 7 days and 30 days filter the selected folder by elapsed time. Use the same clock for ages and counts. The four tabs follow the Classic segmented control heights. Keep the sort menu and Feed preferences button 36 px high with 44 px touch targets. Inbox and Done share a compact folder menu. Sort by relevance, recency or comment count. Feed preferences stores the selected sources and a whole-number minimum score from 0% to 100% per product on the device. The score is a Classic numeric text field with a % suffix, and each preset matches its height. Preview both filters together for Inbox. Done stays unchanged. Skip and Replied support Undo.
- **Closed threads** show "Replies closed" instead of Reply.
- **Source coverage notice:** partial coverage in neutral gray, an interrupted check in rose, both with the last successful check and a coverage list.
- **Toasts** confirm reversible moves and project settings changes.

Amber marks Going quiet and moderate matches. System notices use neutral, blue, green or rose.

**Planned functions** (Monitor, Showcase):
- They appear with a gray "Planned · stage N" badge and a "Mockup of a planned function" note.
- Their buttons are disabled.
- They are never shown as if they work.

**Icons:** Use Hugeicons at 16 px with a 1.5 px stroke. Lucide supplies Gauge for Match, ArrowUp for votes or points and MessageCircle for responses.

## Brand

Files come from the owner's brand kit (2026-12-15, fixed version). Put them in the repo under `brand/` (the vector files and the PNG exports) and in the site root (`favicon.ico`).

**Logo:** a flame with an ear inside it, plus the wordmark `earsburning`.
- The wordmark is one lowercase word in Inter Bold outlines.
- "ears" is in `ink` (white on dark) and "burning" is in `brand`.
- **Files:** `earsburning-light.svg` for light pages, `earsburning-dark.svg` for dark ones, and `earsburning-icon.svg` for the mark alone.

**Favicon:**
- Source: `earsburning-favicon.svg`, a simplified mark with a thicker ear cut-out.
- Exports: `favicon.ico` (16, 32, 48) and `favicon-16/32/48.png`.
- Never shrink the full mark to 16 px; the ear disappears.

**App icons:** `app-icon-red` (white mark on brand) and `app-icon-white` (brand mark on white), each as SVG and as 180 and 512 PNG. The radius is applied by the platform.

**Clear space and minimum size:**
- Keep clear space of at least the mark's width around the lockup.
- The minimum lockup height on screen is 20 px; below that, use the mark only.
- Running text, headings, titles and the logo always write the name in lowercase, "earsburning", even at the start of a sentence.

**No mascot.** The owner dropped the flame-detective mascot. Empty states, 404 and error pages use a muted 24 px line icon, a heading and one sentence; the brand appears only through the logo and the burn red.

## Do's and Don'ts

Do:
- Do keep every action on the tray foot or the tray head, and every piece of content in the white card (outside analytics screens, where bands, charts, tables and their headings sit directly on the page background with no tray around cards, charts or tables).
- Do use colour only for time states (warm, cooling, closed) and system states (info, posted, error).
- Do mark every planned function as planned, and disable its controls.
- Do keep the user's typed text through every error, every Generate and every page leave.
- Do use the `post` style for other people's words, and show their source.

Don't:
- Don't use red for primary buttons or calls to action. Red marks active conversations and weak matches.
- Don't use pill-shaped buttons, gloss, gradients or glow.
- Don't add a second typeface to the UI, and don't use bold for UI headings.
- Don't borrow the category's language or look: "AI finds buyers", "never miss", "leads", relevance scores as big numbers, or flame emoji in the UI.
- Don't use a mascot or decorative illustrations.

## Motion

- **Approach:** minimal and functional. Nothing moves on its own, except loading states.
- **Easing:** `cubic-bezier(0.22, 1, 0.36, 1)` to enter and exit; `cubic-bezier(0.65, 0, 0.35, 1)` to move; `linear` for spinners and sheens. Never ease-in.
- **Durations (affectUI scale):**

  | Duration | Use |
  | --- | --- |
  | 120 ms | press, hover |
  | 160 ms | controls |
  | 220 ms | switches, popovers |
  | 320 ms | toasts, dialogs |
  | 420 ms | landing sections |

- **No pulse on the Warm dot.** When new replies arrive, the Still active badge appears with a static red dot. The no-pulse, blink or shimmer rule applies to that live dot; the Classic skeleton sweep and the email-code shimmer stay.
- **Reduced motion:** turn off all animation; the states stay visible through colour and text.

## Decisions Log

| Date | Decision | Rationale |
| --- | --- | --- |
| 2026-12-15 | The structure follows affectUI Classic: gray tray, white card, Inter 500, soft badges | The owner chose it; affectUI's Email Draft matches the Discover card almost one to one |
| 2026-12-15 | The first preview was rejected: Schibsted Grotesk, four typefaces, bold hero, stickers | The owner said it looked like a generic SaaS template |
| 2026-12-15 | Buttons use the affectUI dark-mode key shape on light pages, then made matte; no pills | The owner disliked pill CTAs and the gloss |
| 2026-12-15 | Inter is the only typeface; the system mono is not used | It matches affectUI; system mono differs per OS |
| 2026-12-15 | `text-muted` is #6B6B6B, not affectUI's #8F8F8F | Meta text must pass AA on the gray tray |
| 2026-12-15 | The Landing and App sections were removed from the design-system preview | The real landing and app will be designed later and will not look like the preview |
| 2026-12-16 | Brand red is #FF360B, from the owner's brand kit; small red text uses #C42400 | Owner's logo; #FF360B is 3.63:1 on white |
| 2026-12-16 | Logo: a flame-ear mark plus `ears` + `burning` split by colour | Owner's logo and brand kit |
| 2026-12-16 | Mascot: the flame detective, limited to empty states, 404, onboarding, social posts and small landing spots | Owner's mascot; kept away from decisions and working screens so the UI stays calm |
| 2026-12-16 | Red is not used for primary buttons; error uses rose, not red | Red means warm; a red "Post reply" would push posting (D13) and collide with error |
| 2026-12-16 | The Warm dot no longer pulses; it is static red | The owner does not like the pulse |
| 2026-12-16 | Badges read Still active, Going quiet and Closed, each with a time fact; Warm, Cooling and Closed stay as token names | "Warm" alone is not understandable to a visitor (DR8, DR27) |
| 2026-12-17 | The living system is `design-system/`: tokens, components, a catalog and Discover reference screens; tests fail when tokens drift from this file | One source for the future app; screens are built from components, not re-invented (#56) |
| 2026-12-17 | Added `field-border`, `focus-dark`, `link-visited`, `selection`; the focus ring is solid | Field edges, dark focus and visited links failed WCAG 1.4.11 or were missing (DS2, DS3, DS7) |
| 2026-12-17 | `closed-tint` is #E6E6E6 | At #F0F0F0 it equalled the tray, so a Closed badge on a tray had no visible edge; the landing already used #E6E6E6 |
| 2026-12-17 | App posts and the composer use `reading` 16/24 | Careful reading and no zoom on mobile focus (DS1, UX31) |
| 2026-12-17 | Loading keeps a static label; no breathing | It contradicted the no-pulse rule (DS5, UX32) |
| 2026-12-17 | Proposed, not yet approved: Discover is one feed; Comment opens the editor under the post; no sidebar, detail panel, active-row stripe or badge rows | The owner rejected the three-column list and detail prototype; see `design-system/research/discover-feed.md` |
| 2026-12-17 | Proposed: no publishing from earsburning; Copy and open thread, then Mark as replied | No source or posting connection is cleared; the UI must not promise one |
| 2026-12-17 | Amber is reserved for Going quiet | Keeps colour meaning stable for system notices |
| 2026-12-17 | Discover posts carry a match label (Fits, Partial, No fit) and a signal row; feed post titles are semibold | Owner approved the Bazzly-like structure in our style after the visual premortem; the reader must see which post to answer without reading every card |
| 2026-12-17 | Discover v5 replaces verdicts and requirement ticks with Match and contextual badges | Owner requested segmented filters, project settings and post-level discovery metrics for the prototype |
| 2026-12-17 | Discover v6 uses text for context and a neutral relevance meter. The top bar offers light and dark themes on every screen size. | Keep posts easy to scan without color-coded scores. Save the preference on this device and keep catalog previews isolated. |
| 2026-12-17 | Discover v7 uses compact Match and context badges. Inbox and Done are the two folders. | The owner requested three score bands and removed bookmarking. Drafts still save automatically. |
| 2026-12-18 | The app has a sidebar (Feed / Product / Settings) from 900 px and a bottom navigation bar below it; signed-out screens are one centred card | The owner decided to build the real application with sign-in, email-code sign-up and these three pages; this replaces the earlier "no sidebar" proposal for the app frame, not for the feed |
| 2026-12-18 | "N% match" is the share of requirements the product facts confirm; any misfit caps the badge at Weak; the tooltip gives the main reason; unchecked posts say "Not checked yet" | Owner decision: the model extracts requirements, code compares them with saved facts, so the number is never invented |
| 2026-12-18 | Reply stays a simple comment field with an AI draft: Cancel, Draft with AI, Copy & open post, then Replied | Owner decision: earsburning never posts; the founder pastes the reply on the platform |
| 2026-12-18 | No mascot: empty states use a line icon | The owner dropped the mascot; it supersedes the 2026-12-16 mascot row |
| 2026-12-18 | The sidebar follows the project-tool pattern: logo, product switcher, icon navigation, profile with a menu at the foot | The owner asked for a profile, product switching and the logo in the sidebar, with Bazzly's sidebar as the reference |
| 2026-12-18 | Email code uses affectUI Classic OTP boxes (D1, replaces single numeric input) | One real input underneath six visual boxes gives clear code progress, verifying shimmer and success feedback while keeping paste and SMS autofill |
| 2026-12-18 | Rejected OTP codes shake and clear automatically (D2) | Exception to "never clear what the user typed": a wrong 6-digit code is never edited in place; clearing lets the user retype immediately |
| 2026-12-18 | Added `h1` type role: 1.75rem / 1.21 / -0.025em, weight 500 (D3) | Fits onboarding and signed-out headings without wrapping into three lines or dropping to `h3` |
| 2026-12-18 | OTP box rings use `field-border` rather than affectUI's lighter `#e4e4e7`/`#cfcfd4` (D4) | Preserves DS2 non-text 3:1 AA contrast in both light and dark themes |
| 2026-12-20 | Adopt eleven affectUI Classic registry components with a token patch layer and adapters (#293) | Keep the approved focus, contrast and motion rules, native link behavior and accessible roles. Use a single-selection toggle group for Light, Dark and System. Keep matte buttons and the email-code shimmer exception. |
| 2026-12-21 | Registry controls use the pinned affectUI Classic look in both themes; app exceptions are limited to font, accessible text, functional and badge colours, touch input size, autofill fill and the keyboard ring (#340) | The owner chose the registry Classic appearance over the project's replacement neutrals and sizes |
| 2026-12-21 | Field, component and email-code box edges no longer require 3:1; supersedes the edge part of DS2 and D4 (#340) | The owner chose the registry Classic edges. Text stays at 4.5:1 and the keyboard ring at 3:1 |
| 2026-12-21 | Fields and menu rows are no longer raised to 44 px on touch screens or narrow widths (#340) | The owner chose the exact registry Classic heights; 16 px touch input text is the only touch-specific difference |
| 2026-12-21 | The Classic skeleton sweeps and is hidden under reduced motion; the no-pulse rule covers the Warm live dot (#340) | The owner chose the registry Classic loading look; the dislike was of the pulsing dot |
| 2026-12-21 | Status badges take the Classic pill shape and keep app status colours (#340) | The owner chose registry Classic; colour meaning stays unchanged |
| 2026-12-22 | Signup asks for email, then the code, then the password; auth headings are 22/28 and password fields use the Classic eye (#340) | Owner decision: abandoned signups create no account, and Login, Signup and Email code share one Classic layout |
| 2026-12-22 | The active email-code box ring uses the theme ink; the 2 px keyboard ring appears only after Tab focus (#340) | Owner decision during QA: match the approved S3 screens. Rest, hover and filled-box edges keep the Classic field palette |
| 2026-12-22 | Invite link and Minimum match score are Classic text fields; feed source checkboxes are native with a Classic look (#340) | The owner added these controls to the Classic restoration; vendoring a checkbox would change the pinned list and lock |
| 2026-12-23 | Equal button heights in action groups (#341) | Uneven rows make the main and secondary choices look unequal |
| 2027-01-01 | Analytics screens sit directly on the page background with no tray around cards, charts or tables; added `section` type role and S1 size tokens (#54) | Brand Signals keeps bands, charts, tables and headings open on the page, uses cards only for single posts or empty/error states, and keeps no highlight behind product names |
