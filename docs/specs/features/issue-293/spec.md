# Specification for #293: affectUI registry components

## Goal

People using the earsburning web app (reading the feed, writing replies,
changing settings) currently see form fields, menus, tabs, tooltips, loading
placeholders and empty states that the team built by hand to look like
affectUI Classic. They only roughly match the reference and drift further with
every change. The outcome: each control that has an exact match among the free
affectUI components becomes that official Classic component, adjusted only
where DESIGN.md rules require it. The rest of the interface is aligned visually
so the app looks like one system. No current action, keyboard path or
screen-reader information is lost, and the team gets a report when affectUI
publishes a newer version of a component it took.

## Acceptance criteria

Criteria carried over unchanged from the original Issue:

- [ ] A script in `design-system/` downloads a pinned list of Classic items from the official registry, writes each component file unchanged except for removing its inline `<style>` element, writes its CSS to a bundled stylesheet and records a content hash per item. A check mode verifies the files against the record without network access.
- [ ] No ported file renders a `<style>` element, and the Discover CSP is unchanged.
- [ ] `--aui-*` variables map to our tokens in light and dark themes; every patch is listed with its reason.
- [ ] Hand-built controls are replaced by affectUI components wherever one covers the job, in the design system and in `app/`; each control that stays hand-built is listed with the reason.
- [ ] The catalog shows the ported components, and `DESIGN.md` records the decision.
- [ ] `npm test`, `npm run build` and `npm run verify` pass in `design-system/`; typecheck, build and tests pass in `app/`; the Discover Python tests pass.

Criteria from the approved specification:

- [ ] The text field, password field, multi-line text field, choice menu (select), tabs, theme switch, loading skeleton, tooltip and hint, menu button and empty state each use their affectUI Classic registry counterpart, and the app no longer uses the hand-built version of any of them.
- [ ] The sidebar and top-bar account menu uses the registry profile menu and still offers Settings and Sign out.
- [ ] The product switcher still lists every product with a check on the current one, plus Add product and Product settings.
- [ ] Every status label (Still active, Going quiet, Closed, invoice status, Posted, Posting failed, Planned, New, Changed since you last looked) uses the registry badge without the pulsing live dot. The match percentage, Recent post and Popular post details stay hand-built and are aligned visually.
- [ ] Components with no exact registry pair (Chip, Notice, Feedback and Tray) stay hand-built and match affectUI Classic in radius, edge, spacing, type and color tokens.
- [ ] The button stays the team's own matte button and is aligned visually with affectUI Classic. It has no gloss, gradient, glow or pill shape in any state or theme.
- [ ] Every ported component records its registry item name, style (Classic), source URL, a version or content fingerprint, the retrieval date and the MIT license notice.
- [ ] Each ported component differs from its recorded registry source only by moving its injected styles into bundled CSS and the import changes this requires. All DESIGN.md adjustments live in the project's own stylesheet.
- [ ] Every ported interactive control shows the 2 px solid focus ring with a 2 px offset on keyboard focus, in light and dark themes, and shows no ring on mouse click.
- [ ] Gray text and field edges in ported components meet DESIGN.md contrast in both themes: 4.5:1 for text, and 3:1 for field edges and the focus ring. The contrast test checks the new pairs.
- [ ] No ported component pulses, blinks or shimmers. The loading skeleton is static, and the existing exception for the email-code OTP shimmer is unchanged.
- [ ] Every ported component renders correctly in dark theme through the app's existing theme switch, with no light-theme colors left behind.
- [ ] Served under the unchanged Discover CSP (`default-src 'self'`, no `unsafe-inline`), every app screen renders fully styled and the browser reports no CSP violation. No component injects a `<style>` element at runtime.
- [ ] Every action that worked from the keyboard before still works: Tab order, arrow keys inside menus, selects and tabs, Enter or Space to activate, and Escape to close a menu, select or tooltip with focus returned to its trigger.
- [ ] Screen readers announce for each replaced control at least the same name, role and state as before, including selected, expanded, current, invalid, and the hint or error text linked to the field.
- [ ] Fields keep the always-visible label, the hint above or below the input, the error with its icon linked to the field, Show/Hide on password fields, 16 px text and a 44 px height on touch screens and at 680 px and narrower.
- [ ] A version check command reports, for each ported component, whether the registry has a newer version than the one recorded, names the components that changed and exits with a status that tells "all current" apart from "updates available".
- [ ] The version check never overwrites, downloads into or edits project files. It only reports.
- [ ] When the registry cannot be reached or returns an invalid response, the version check says so clearly and exits with a separate error status, without claiming that components are current.
- [ ] CI and the local test commands pass with no network access. The version check runs only when someone calls it explicitly or opts in, and its own tests use recorded registry responses.
- [ ] Existing design-system, app and Discover tests, including the CSP header assertion, pass without changes to those tests.

The import script from the first criterion is a manual tool that a person runs
to take or refresh components. The version check is a separate command that
only reports. Neither runs in the build or at runtime.

## Out of scope

- affectUI Pro components, bearer keys and any paid tier.
- The affectUI Clean style.
- The affectUI button and its gloss.
- Setting up the shadcn CLI or any registry tooling as a build or runtime dependency.
- Using the affectUI MCP server from the app or the build.
- Automatic updating of ported components. The check only reports.
- New components or screens that the app does not have today, and layout or page-structure redesign.
- The landing page, unless it already uses one of the replaced controls.
- Changes to the Discover CSP or to the email-code OTP component.

## Constraints

- DESIGN.md decisions take precedence over affectUI defaults: matte buttons, darker gray text and edges, a visible keyboard focus ring and no pulsing. Conflicts are fixed in the project's stylesheet, not inside ported component code.
- Ported component code stays identical to the registry source, except for moving styles into bundled CSS. The existing OtpInput port is the precedent.
- The CSP stays `default-src 'self'` with no `unsafe-inline`. No inline or runtime-injected styles.
- No new runtime dependencies. Components stay compatible with the React version the app already uses.
- Keep the MIT license and copyright notice of every ported component in the repository.
- The version check must not make CI or local tests depend on network access by default. It sends only public registry item names and needs no credentials.
- Behavior may change only if nothing is lost: keyboard access, screen-reader information, items and actions must be at least as good as now. QA checks each replaced control.
- Contrast and focus rules follow WCAG 2.2 AA as DESIGN.md records them, in both themes.
- The owner decided that the button stays the team's matte button, aligned visually with affectUI Classic.
- Repository text is in English and uses the lowercase brand name "earsburning". It uses role names only and contains no private examples or chat text.
