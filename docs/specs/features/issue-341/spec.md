## Goal

Founders using earsburning see buttons of different heights inside the same action row or group. For example, a small action can sit next to a default-size main action, or a small text action can sit next to a larger icon or loading control. This makes the interface look uneven and makes the main and secondary choices look unequal. After this change, every primary, secondary, ghost and danger button inside one action row or group is the same height wherever it appears. Each button's width still follows its label. The large full-width main buttons that stand alone on Login, Signup and Onboarding keep their current look.

## Acceptance criteria

- [ ] In every action row or group in the app and the design-system catalog, all visible text buttons of the primary, secondary, ghost and danger variants are the same rendered height. Measure at desktop width with a mouse pointer and at 390 px width with touch emulation. Include notice and empty-state actions, the feed post action bar, the reply editor actions, the draft-replace prompt, the copy confirmation and feedback toasts, the Billing plan actions, the Product form, the competitors dialog and the Settings page.
- [ ] Each group's shared height equals one of the design system's existing button heights (28, 32, 40 or 44 px on desktop). No new button height is introduced.
- [ ] On touch devices every button in scope stays at least 44 px tall, and buttons in the same group stay equal in height.
- [ ] Inside a group, a button's width still follows its own label. Buttons with shorter labels are not stretched to match longer ones, and no group is forced to fill the full row unless it already did before.
- [ ] A button's height stays the same when it shows a loading spinner, an icon, or an unavailable (dimmed) state, so its group stays even when one button changes state.
- [ ] When one button in a group changes variant, the group's heights stay equal. Example: "Draft with AI" (primary) becomes "Redraft with AI" (ghost) once a draft exists.
- [ ] The large full-width main button that stands alone on Login, Signup and Onboarding keeps its current height, width and spacing. Check by comparing before and after screenshots of /login, /signup and the Onboarding first step.
- [ ] Button colours, borders, corner radius, font weight, hover, press and focus ring look the same as before, apart from the height and padding changes this specification requires. Check by comparing before and after screenshots of each changed group in light and dark themes.
- [ ] An automated check fails when an action row or group renders text buttons of different heights. It passes on the updated app.
- [ ] Negative case: a button that sits alone, outside any action row or group, keeps its current size. Examples: the Settings "Sign out" button and a lone notice action.

## Out of scope

- Making buttons in a group the same width, or stretching them to fill the row.
- The standalone large full-width main buttons on Login, Signup and Onboarding, and the auth screen spacing approved in #340.
- Square icon-only buttons such as the close and remove icons. They keep their own size, but text buttons next to them follow these criteria.
- Chips, tabs, choice menus, toggles, segmented controls, text links and link-style buttons.
- New button variants, new colours or a redesign of the matte button look.
- Text or label changes.

## Constraints

- Implementation starts only after #340 is merged into `main`. #340 requires buttons to stay unchanged and compares before and after screenshots of /login, /signup and /settings, so this work must not change those screens before #340 lands.
- The design-system catalog and the running app must show the same button heights for the same group.
- Keep the existing keyboard focus ring, accessible names, the `unavailable` behaviour and the 44 px minimum touch target.
- Light and dark themes must both pass the visual comparison.
- Track: full
- UI class: required
