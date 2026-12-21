# Specification for #340: affectUI Classic registry look

## Goal

People who sign in, sign up and change settings on earsburning see form controls, menus, badges, tooltips and email-code boxes that do not look like affectUI Classic, even though the components are vendored from the affectUI registry (follow-up to #293). Project overrides replace the Classic edges, sizes, heights and colours. Field edges and focus share one dark grey (#858585), so a mouse click on a field changes nothing visible. Browser autofill paints a pale-blue rectangle with white gaps inside the field.

After this change, every vendored affectUI component looks the same as the affectUI Classic registry in both light and dark themes, on desktop and on touch screens. This covers text field, text area, select, segmented control, toggle group, badge, tooltip, dropdown menu, profile menu, skeleton and empty state. The email-code boxes use the Classic light ring colours that match the fields. Three deliberate exceptions remain:

- our font;
- our functional colours for error, success, info and badge statuses;
- a 16 px input font on touch screens so phones do not zoom.

Clicking a field shows the Classic focus edge, keyboard focus keeps the 2 px ring, and autofill fills the whole field box evenly.

## Acceptance criteria

- [ ] At rest, a text field, text area and select show the registry Classic light edge colour (#e6e6e8). On hover the edge is #d4d4d8, and on mouse focus it is #b4b4bb. The colours are measured in the browser on /login and on Settings.
- [ ] In the dark theme, the same three controls show the registry Classic dark values for edge, hover, focus, fill and text. The dark values follow the app's Light/Dark/System theme toggle without a page reload.
- [ ] Segmented control, toggle group, badge, tooltip, dropdown menu, profile menu, skeleton and empty state use the registry Classic colours, edges, fills, shadows and radii in both themes, apart from the exceptions listed in this specification.
- [ ] Badges keep the app's status colours: burn red for warm, and the closed grey for neutral and planned, in both themes. Badge shape, size, padding, radius and dot match registry Classic.
- [ ] On a non-touch screen (fine pointer), the input text in text field, text area and select uses the registry Classic size of 13.5 px.
- [ ] On a touch screen (coarse pointer), the input text in those controls is 16 px. Focusing a field in iOS Safari does not zoom the page.
- [ ] On touch screens and at narrow widths, field heights, menu rows, select options, segmented options and toggle items use the exact registry Classic heights. They are not raised to 44 px. The 16 px input font is the only touch-specific difference from Classic.
- [ ] Clicking a text field, text area or select with the mouse visibly changes its edge to the Classic focus colour. The 2 px keyboard focus ring does not appear after a mouse click.
- [ ] Moving to a text field, text area, select, segmented option, toggle item, menu item or tooltip trigger with Tab shows the existing 2 px focus ring at its current colour and contrast.
- [ ] When the browser autofills email or password on /login and /signup, the fill covers the whole visible field box evenly in both themes. No inner rectangle, white gap or edge shift appears.
- [ ] The email-code boxes use the affectUI Classic OTP ring colours that match the fields: light grey at rest and the Classic hover/focus grey, with the matching Classic dark values in the dark theme. Their six-box behaviour, gliding focus, verifying shimmer, the calm shake that clears a rejected code, and the Verified fold work as before.
- [ ] Error, success and info states (error edge, error message, danger menu items, success and info badges, rejected-code boxes) keep the app's functional colours. The text of each such state passes 4.5:1 contrast in both themes.
- [ ] Placeholder, hint, counter and message text inside the restored components passes 4.5:1 contrast against its background in both themes.
- [ ] All restored components and the email-code boxes render in the app font family.
- [ ] The matte Button and the hand-built components with no registry counterpart (Chip, Notice, Feedback, Tray) look the same as before this change. Before and after screenshots of /login, /signup and Settings show no difference in them.
- [ ] DESIGN.md no longer requires 3:1 contrast for field and component edges, and no longer requires 44 px heights for fields and menu rows on touch screens. DS2 and the field rules state the new rules, and the decision log records the date, the owner's choice of registry Classic and the reason for each change.
- [ ] The automated contrast test no longer checks field, component or email-code box edges against 3:1. It still checks text at 4.5:1 and the keyboard focus ring at its current threshold, and it passes.
- [ ] The vendored registry code stays unchanged: the registry import check (`affect-import.mjs --check`) passes.
- [ ] The design-system patch table lists only the overrides that remain, each with its reason: font, functional and badge status colours, the 16 px touch input font, autofill fill, keyboard focus ring, and any kept non-visual accessibility rule. It lists no override for touch-target height, edge colour or desktop font size.
- [ ] Negative case: a field in its error state still shows the error edge and message after mouse focus and after keyboard focus. It never shows only the neutral Classic focus grey.
- [ ] Negative case: a disabled or read-only field keeps the registry Classic disabled and read-only look. Clicking it does not show the focus edge or the keyboard ring.

## Out of scope

- The matte Button and every button variant.
- Hand-built components with no registry counterpart: Chip, Notice, Feedback and Tray.
- Changes to email-code box behaviour, timing, the shimmer exception or the shake.
- New components, new variants, layout or copy changes on any screen.
- Changing the vendored registry source or upgrading the registry version.
- Restyling non-affectUI parts of the app (page backgrounds, cards, navigation, landing page).
- Changing the keyboard focus ring colour, width or contrast.

## Constraints

- Change only the project override layer, the email-code box styles, the design rules and the contrast test. The vendored registry code is not edited.
- The keyboard focus ring keeps its current colour, width and contrast threshold. Text keeps the 4.5:1 minimum in both themes.
- The removal of the 3:1 edge rule and of the 44 px touch height rule follows the owner's explicit decision and covers future components too. Both must be written down in DESIGN.md with their reasons.
- The dark theme uses the registry Classic dark values and switches with the existing theme toggle and the System setting.
- Pointer focus and keyboard focus stay distinct: mouse focus shows the Classic edge only, and keyboard focus shows the ring.
- The 16 px touch input font applies only to coarse-pointer devices and must not change Classic sizes on desktop.
- Behaviour, accessible names, roles, ARIA links between fields and hints or errors, autocomplete attributes and existing keyboard interactions must not change.
- Production verification is done in a real browser against the deployed page, in both themes, on desktop and on a phone-sized touch viewport.

Track: L (full)
UI class: required
