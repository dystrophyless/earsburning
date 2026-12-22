# Specification for #340: affectUI Classic registry look and email-first signup

## Goal

People creating an earsburning account enter only their email to start. They confirm the address with a six-digit code, then enter and confirm a password. Saving a valid password creates the account, signs them in and opens onboarding. People who already chose a password under the previous signup flow can finish with that password and an email code.

Login, Signup and Email code share affectUI Classic headings, muted descriptions and spacing. Login and the final signup step use masked password placeholders and the Classic eye control. The approved Login and Email code designs carry forward into the new flow.

People using auth, Settings and other screens with vendored affectUI components see Classic edges, colours, fills, typography and sizes in light and dark themes on desktop and touch devices. This covers text field, text area, select, segmented control, toggle group, badge, tooltip, dropdown menu, profile menu, skeleton and empty state. Email-code box edges match the Classic text field palette. The app font, functional and badge status colours, and 16 px touch input text are retained.

The Settings invite link and the Feed preferences minimum score become Classic text fields. The Feed preferences source checkboxes get the Classic look and retain native checkbox behaviour.

Mouse focus shows the Classic focus edge, keyboard focus keeps the 2 px ring, and browser autofill fills the visible field box evenly.

## Acceptance criteria

- [ ] Text fields, text areas and selects show the registry Classic light edge colour (#e6e6e8) at rest, #d4d4d8 on hover and #b4b4bb on mouse focus. Measure text fields on /login and /settings, the select on /product and the text area in the feed reply editor, and record the route for each browser measurement.
- [ ] In the dark theme, the same three controls show the registry Classic dark values for edge, hover, focus, fill and text. The dark values follow the app's Light/Dark/System theme toggle without a page reload.
- [ ] Segmented control, toggle group, badge, tooltip, dropdown menu, profile menu, skeleton and empty state use the registry Classic colours, edges, fills, shadows and radii in both themes, apart from the exceptions listed in this specification.
- [ ] Badges keep the app's status colours: burn red for warm, and the closed grey for neutral and planned, in both themes. Badge shape, size, padding, radius and dot match registry Classic.
- [ ] On a fine-pointer device, input text in text fields, text areas and selects follows the registry Classic size variants. The default is 13.5 px, lg is 14 px (including the SelectField select), and sm is 13 px where that variant is available.
- [ ] On a touch screen (coarse pointer), the input text in those controls is 16 px. Focusing a field in iOS Safari does not zoom the page.
- [ ] On touch screens and at narrow widths, field heights, menu rows, select options, segmented options and toggle items use the exact registry Classic heights. They are not raised to 44 px. The 16 px input font is the only touch-specific difference from Classic.
- [ ] Clicking a text field, text area or select with the mouse visibly changes its edge to the Classic focus colour. The 2 px keyboard focus ring does not appear after a mouse click.
- [ ] Moving to a text field, text area, select, segmented option, toggle item, menu item or tooltip trigger with Tab shows the existing 2 px focus ring at its current colour and contrast.
- [ ] When the browser autofills email or password on /login, email on the first signup step, or a password field on the final signup step, the fill covers the whole visible field box evenly in both themes. No inner rectangle, white gap or edge shift appears.
- [ ] The email-code boxes use the affectUI Classic OTP colours: light grey edges at rest (#e6e6e8) and on hover (#d4d4d8), and the Classic focus grey (#b4b4bb) on filled boxes, with the matching Classic dark values (#2a2a2e, #3a3a40, #4e4e55) in the dark theme. When the Email code screen opens, the active box shows the Classic active-box ring in the theme's ink colour, exactly as in the approved S3 screens: dark in the light theme and light in the dark theme, with no blue ring. The existing 2 px blue keyboard ring is added only when the person moves focus to the code boxes with the keyboard (Tab), not on screen open, click or tap. Their six-box behaviour, gliding focus, verifying shimmer, the calm shake that clears a rejected code, and the Verified fold work as before.
- [ ] Error, success and info states (error edge, error message, danger menu items, success and info badges, rejected-code boxes) keep the app's functional colours. The text of each such state passes 4.5:1 contrast in both themes.
- [ ] Placeholder, hint, counter and message text inside the restored components passes 4.5:1 contrast against its background in both themes.
- [ ] All restored components and the email-code boxes render in the app font family.
- [ ] The matte Button and its variants and the hand-built Chip, Notice, Feedback and Tray keep their component styling. Compare before and after screenshots of /login, /signup and /settings, accounting for the approved spacing around the auth buttons.
- [ ] DESIGN.md no longer requires 3:1 contrast for field and component edges, and no longer requires 44 px heights for fields and menu rows on touch screens. DS2 and the field rules state the new rules, and the decision log records the date, the owner's choice of registry Classic and the reason for each change.
- [ ] The automated contrast test no longer checks field, component or email-code box edges against 3:1. It still checks text at 4.5:1 and the keyboard focus ring at its current threshold, and it passes.
- [ ] The vendored registry code stays unchanged: the registry import check (`affect-import.mjs --check`) passes.
- [ ] The design-system patch table lists only the overrides that remain, each with its reason: font, functional and badge status colours, the 16 px touch input font, autofill fill, keyboard focus ring, and any kept non-visual accessibility rule. It lists no override for touch-target height, edge colour or desktop font size.
- [ ] Negative case: a field in its error state still shows the error edge and message after mouse focus and after keyboard focus. It never shows only the neutral Classic focus grey.
- [ ] Negative case: a disabled or read-only field keeps the registry Classic disabled and read-only look. Clicking it does not show the focus edge or the keyboard ring.
- [ ] Login, the first and final Signup steps, and Email code each show one heading with a font size of 22 px, a line height of 28 px and a font weight of 500, followed by a muted description. Login uses the exact heading “Welcome back” and description “Sign in to your account”. Email code uses the approved S3 copy. Both Signup steps use the copy approved in the revised S2 UI spec. The descriptions pass 4.5:1 contrast in both themes.
- [ ] The spacing from header to first field, between fields and from the last field to the primary action follows the same approved affectUI reference on S1, S2 and S3 wherever those elements are present. The gap before the visible primary buttons on Login and Signup is larger than in the previous design. Email code still submits after all six digits are entered.
- [ ] On Login and the final Signup step, each empty password input shows the exact placeholder “••••••••” alongside its own visible label. The placeholder disappears once that input has a value. The final Signup step displays the existing password requirement hint and links it to the Password field.
- [ ] On Login and the final Signup step, each password input starts masked and has exactly one reveal action, the vendored Classic eye button. It is reachable by Tab, shows the existing keyboard focus ring, and toggles with pointer, Enter and Space. Its accessible name changes from “Show password” to “Hide password” when revealed and back when masked. Each toggle affects only its own input, preserves its value and does not submit the form.
- [ ] On /login, “Forgot password?” is absent visually and from keyboard navigation and the accessibility tree, including in pending and error states.
- [ ] Login, Signup and Email code show no OAuth controls or “or” divider. The visible primary buttons on Login and Signup retain the app’s matte styling and colour.
- [ ] A new signup begins on /signup with Email as the only input and Continue as the primary action. Invalid email stays on this step, shows a field error and sends no email. Continuing with an eligible email opens the approved S3 “Check your email” screen.
- [ ] After a valid six-digit code, the new signup advances to the final step with Password and Confirm password as its two inputs. Wrong or expired codes keep the person on S3. “Use another email” returns to the email step, and verification of the first address cannot be used to complete signup for the replacement address.
- [ ] If Password and Confirm password differ, the final signup form shows a clearly labelled error linked to Confirm password and sends no completion request. When the values match, only the chosen password is sent. The confirmation value is never transmitted or stored.
- [ ] The server applies the existing signup password rules independently of the page. A missing, invalid or expired email verification, a verification from another browser, or a verification for a different address cannot create an account. A password validation error lets the person retry while their verification is still valid.
- [ ] Starting signup and confirming the code create no account, signed-in session or account-owned data for a new email. An unfinished signup has no access to signed-in routes or APIs.
- [ ] For 15 minutes after successful code verification, the same browser can resume the password step, including after a refresh. Once the 15 minutes expire, or when continuing from another browser or device, the person must request and verify a fresh code before choosing a password.
- [ ] Saving a valid password with a valid, unused verification creates one verified account, signs the person in and opens onboarding. The verification can complete at most one signup. Repeated or simultaneous completion attempts cannot create a second account or change its password.
- [ ] An email that already belongs to a verified account receives the same public “Check your email” screen as a new email. The account owner receives private sign-in guidance under the same send limits. Signup for that address cannot open the password step, replace the existing password or create a signed-in session.
- [ ] The server allows at most five new signup starts per connection in a rolling hour. It checks the limit before dispatching a code or guidance email, across all serving instances. A sixth start within that hour sends no signup email.
- [ ] The separate #302 limit still allows at most five completed signups per connection in a rolling hour across all serving instances. A sixth completion within that hour creates no account or signed-in session, including when completion requests overlap.
- [ ] A signup code expires after 10 minutes and permits at most five wrong entries. After the fifth wrong entry, that code cannot advance the signup. A newly issued code replaces the old code.
- [ ] Signup email sends to the same address observe a 60-second wait and a maximum of five sends in a rolling hour. The limits cover initial requests, repeat starts, resends and sign-in guidance for a verified address, including requests from different connections. A blocked send dispatches no email.
- [ ] People with accounts that were unverified before the change can sign in with their existing password and finish with the existing email-code flow. Successful verification opens onboarding without asking them to choose another password.
- [ ] On /settings in “Invite a friend”, measure the Invite link field’s rendered edge, fill and text against the Classic read-only field in light and dark themes. Its accessible name remains “Invite link”. The field is read-only and reachable by Tab, and focusing it selects the full URL for manual copying. The only copy button is the trailing icon inside the field, with the accessible name “Copy invite link” and keyboard activation. A successful copy writes the full URL to the clipboard, shows a success check icon and a “Copied” tooltip above the button, and announces “Invite link copied.” through a polite status message. Success shows no toast. If the clipboard rejects the copy, the field selects the full URL and shows “Select the link above and copy it manually.”
- [ ] On /feed in the Feed preferences dialog, verify that the source checkboxes match the approved Classic styling for checked, unchecked and keyboard-focused states in both themes. Each checkbox keeps its source label and native checked state. Clicking its label or pressing Space after Tab toggles that source. “Select all” selects missing sources, an empty selection prevents saving, and saved selections are restored when the dialog reopens.
- [ ] On /feed in the Feed preferences dialog, measure the “Minimum match score” field’s rendered edge, fill, text and focus against the Classic text field in both themes. It keeps its accessible name, percent suffix, numeric keyboard on touch and select-on-focus behaviour. It accepts whole numbers from 0 through 100 and rejects empty, fractional and out-of-range input with the existing feedback and Save disabled. Each score preset matches the rendered height of the score field on fine and coarse pointers. Presets, the live match preview, Reset, Cancel and saved values behave as before.

## Out of scope

- Changes to the matte Button or any button variant, including a green auth button.
- OAuth sign-in or sign-up buttons and an “or” divider.
- Password reset, including its link, screen, API and email flow. Password reset is tracked separately.
- Hand-built components with no registry counterpart, including Chip, Notice, Feedback and Tray.
- Changes to the approved Email code screen’s box interaction, verifying shimmer, rejection shake or Verified fold.
- Requiring existing accounts to set a new password or reverify a verified address.
- Layout or copy changes outside the approved S1 Login, revised S2 Signup and approved S3 Email code designs. The Settings and Feed preferences changes are limited to the three specified controls.
- Adding items to the pinned registry, changing the vendored registry source or upgrading the registry version.
- Restyling page backgrounds, card surfaces, navigation or the landing page.
- Changing the keyboard focus ring colour, width or contrast threshold.

## Constraints

- Keep the complete change in #340. Use the approved S1 and S3 designs and obtain approval of the revised S2 design before implementing its visual changes.
- The restricted areas in scope are signup authentication and session issuance, the public auth API and its OpenAPI contract, signup and verification data and any required database migrations, shared rate limiting, and signup email delivery. Preserve the pinned registry source and import lock.
- Use the existing pinned Classic text field for the Invite link and Minimum match score. The current pin contains no checkbox item. Vendoring a checkbox would expand the pinned item list and change the import lock and generated bundle even if every existing item kept its current hash. Keep the source checkboxes native and apply their Classic styling in project-owned CSS.
- Preserve existing verified accounts and the credentials and account data of people finishing the old flow. The new flow must keep email verification separate from account creation and normal sign-in.
- Enforce signup limits against the existing trusted per-connection identity. Limits must hold across serving instances. Keep the new start limit separate from #302’s completed-signup limit and keep the per-email send limits independent of the connection.
- Keep credentials, email codes and verification proofs out of logs. Keep unfinished signup state separate from normal authenticated sessions. Completion must require proof for the same email and browser within the approved 15-minute window.
- Follow the approved auth copy and spacing. Login and the final Signup step use the vendored text field’s eye control. Keep the existing password reveal presentation on Settings and other screens.
- Preserve Login validation and error behaviour, password autocomplete semantics, Email code’s recipient and “Use another email” action, and the existing email-code interactions.
- Preserve accessible names and roles, visible field labels, links from fields to hints and errors, and existing keyboard interactions. Password placeholders supplement the visible labels.
- The keyboard focus ring keeps its current colour, width and contrast threshold. Text keeps the 4.5:1 minimum in both themes.
- Document the owner’s removal of the blanket 3:1 field and component edge rule and the blanket 44 px field and menu-row height rule in DESIGN.md, with the reason for each change. Preserve the Classic skeleton sweep and hide it under reduced motion. The no-pulse, blink or shimmer rule applies to the Warm live dot.
- Use the registry’s Classic dark values with the existing Light/Dark/System settings, without a page reload.
- Mouse focus shows the Classic edge. On the Email code screen, focus set when the screen opens or by a mouse click shows the dark Classic active-box ring. Only keyboard focus (Tab) shows the existing ring. The project’s 16 px input font rule applies only to coarse pointers.
- Verify the deployed candidate in a real browser in both themes, with desktop and phone-sized touch coverage. Verify the signup limits, expiry, concurrent completion and old-flow compatibility with controlled test accounts and email delivery.

Track: L (full)  
UI class: required
