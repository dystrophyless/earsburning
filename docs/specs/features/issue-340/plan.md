UI: required

# Implementation plan for #340

Track L. Use the feature specification at `4121c4b` and the approved UI specification and design artifacts, including the S4 password-copy correction. The screen references are S1 Login, S2 Signup email, S3 Email code, S4 Signup password, S5 Settings and S6 Feed preferences. Production uses the existing app routes, design-system components and bundled styles. The Designer-owned views, styles, mocks and screenshots are implementation references.

## Scope and files

| Area | Files and responsibility |
| --- | --- |
| Classic theme | `design-system/src/styles/affect-theme.css`, `design-system/src/styles/otp-input.css`, `design-system/affect/README.md` and `DESIGN.md` for registry parity, OTP edges, remaining patches and the design decision log. |
| Signup state and mail | New `discover/signup.py` and additive migration `discover/migrations/0010_email_first_signup.sql`, paired with SQLite initialization. Integrate with `discover/auth.py`, `discover/verify.py`, `discover/mailer.py` and `discover/account_guard.py`. Document data ownership and expiry in `docs/specs/DATA_MODEL.md`. |
| HTTP and API types | `discover/__main__.py`, `docs/specs/openapi.yaml` and `discover/README.md` for server-mode discovery, routing, cookies and enrollment binding. Update `app/src/api.ts` and regenerate `app/src/generated/openapi.ts`. |
| Auth screens | `app/src/screens/Auth.tsx`, `app/src/App.tsx` and `app/src/session.tsx` for routing and flow state. Use `design-system/src/app/Auth.tsx`, `design-system/src/app/index.ts`, `design-system/src/app/validate.ts`, `design-system/src/app/AppDemo.tsx` and auth-scoped rules in `design-system/src/styles/app.css` for forms and catalog coverage. Use the vendored reveal action through `design-system/src/ui/TextField.tsx`. |
| Settings invite | `app/src/screens/Settings.tsx` and invite-scoped rules in `design-system/src/styles/app.css` for the read-only field, in-field copy action and feedback. |
| Feed preferences | `design-system/src/discover/FeedPreferences.tsx` and `design-system/src/styles/discover.css` for native checkbox styling, the score field and presets. |
| Verification and handoff | Update the relevant checks in `design-system/tests/contrast.test.mjs`, `design-system/tests/affect-theme.test.mjs`, `design-system/verify.py`, `design-system/verify_affect.py` and `app/e2e.py`. Add signup store and HTTP tests and extend the PostgreSQL coverage. Update affected rows in `docs/HANDOFF.md` with actual results. |
| Architecture decisions | `docs/adr/0021-use-pinned-classic-defaults.md` and `docs/adr/0022-email-first-signup.md`. Link ADR 0021 from ADR 0016 for visual patch policy. Link ADR 0022 from ADR 0018 for email-first signup and its use of the completed-signup limit. |

## Classic restoration

Remove project declarations that replace Classic neutral edges, fills, ink, radii, shadows and geometry. Let the pinned registry fallbacks apply. Retain the app font, map muted and placeholder tokens to `--text-muted`, and scope app colours to functional and badge states. Warm keeps burn red, neutral and Planned use Closed grey, and the Warm live dot stays static. Preserve the matte Button and the styling of Chip, Notice, Feedback and Tray.

Restore Classic size variants. Fine-pointer text is 13.5 px by default, 14 px for `lg`, including `SelectField`, and 13 px for `sm` where available. Remove the project’s blanket 44 px and 680 px overrides. Keep Classic’s own coarse heights, including 44 px for coarse `lg` fields and selects. In `@media (pointer: coarse)`, use `.ui-tf[data-size], .ui-sel[data-size] { --fs: var(--type-reading-size) }` so the 16 px rule reaches sized fields. The registry supplies the coarse textarea font and line height.

Use existing focus-source tracking and the 2 px keyboard ring with 2 px offset. Keep the Classic edge on mouse focus, including the select’s active edge when it opens. Preserve error precedence and ring clearance in scrolling menus and trays. Read-only fields retain their Classic resting edge on click. Keep keyboard focus visible on S5’s Invite link field and copy action.

Use an inset shadow on `.ui-tf__input:-webkit-autofill` with `--ui-tf-surface` and `--ui-tf-ink` for text and caret. Check paint through hover, focus and the password action. Remove the static skeleton overrides so the pinned sweep and fills apply, including exact `#242428` on dark cards. Reduced motion hides the sheen.

In `otp-input.css`, mirror the pinned `.ui-tf` rest, hover and focus edges. Light uses `#e6e6e8`, `#d4d4d8` and `#b4b4bb`. Dark uses `#2a2a2e`, `#3a3a40` and `#4e4e55`. Give the gliding ring’s inset stroke its own edge mapping to preserve digit and caret colours and the keyboard ring. Retain the six-box interaction, verifying shimmer, rejection shake and clear, and Verified fold.

Update DS2 and the field and target guidance in `DESIGN.md`. Classic parity replaces the project’s edge and height requirements for these controls. Keep 4.5:1 for text and 3:1 for the existing keyboard ring. Record the dated owner decisions, including the Warm-dot motion rule and the Classic skeleton sweep. Sync the patch table with the final CSS and preserve the pinned item list, registry files and lock.

## Signup flow

### State and migration

Use a short-lived enrollment record separate from `users`, `sessions`, `signup_sessions` and legacy `email_codes`. Bind it to the normalized address, a unique non-secret `enrollmentId` and a dedicated opaque cookie, proposed as `eb_signup`. Store the cookie digest, challenge state and expiry, wrong-entry count, verification expiry and validated referral and UTM data. Use `HttpOnly`, `SameSite=Strict` and `Secure` on HTTPS. Scope the cookie to the signup API and return signup-state responses with `Cache-Control: no-store`. Ordinary session lookup uses the normal auth cookie.

Add shared storage for signup starts per trusted client key and sends per normalized email. Index rolling-window lookups, prune expired records and classify the new tables in `account_guard.py` by ownership. Enrollment and quota records belong to the signup service. On completion, use the existing account-writing path to transfer validated attribution and write the normal signup session in `signup_sessions` for the cleanup proof.

Use an additive PostgreSQL migration and matching SQLite initialization. Existing unverified accounts finish via `/api/auth/verify` and `/api/auth/resend` with their existing password. The new enrollment flow cannot replace credentials for an address backed by an account. Test migration from schema 0009 with existing verified and unverified accounts and startup of the previous release against the expanded schema. Apply the migration before the new server image through the existing deployment process.

### API and error contract

Define the following paths and types in OpenAPI before building the app client. Verification, resend, completion and cancellation in email-first mode carry `X-Signup-Enrollment-Id`, taken from the enrollment displayed by the initiating view. The header identifies the intended record. The opaque cookie supplies the browser proof.

| Operation | Contract |
| --- | --- |
| `GET /api/auth/signup/status` | Discover the configured mode. With `--auth` and a verifier, return `{mode: "email-first", stage: "idle" \| "code" \| "password" \| "expired"}` with the `enrollmentId`, email and applicable deadlines for the cookie-bound enrollment when available. With `--auth` and no verifier, return `{mode: "direct"}`. Use `idle` when email-first mode has no enrollment cookie. |
| `POST /api/auth/signup/start` | In email-first mode, accept `{email, ref?, utm_source?, utm_medium?, utm_campaign?, utm_term?, utm_content?}`. On acceptance return `202 {stage: "code", enrollmentId, email, resendAt}` and set the enrollment cookie. Use the same public response for new and existing addresses. Use `400` for invalid input, `429` for throttling with retry timing and a generic service error for known delivery failure. |
| `POST /api/auth/signup/verify` | Accept `{code: string}` and require the enrollment header. A valid code advances that enrollment to `password` and starts its 15-minute completion window. Wrong or expired codes keep S3 available. Use `429` for exhausted attempts. An absent challenge cannot verify. |
| `POST /api/auth/signup/resend` | Require the enrollment header and use the matched enrollment’s address. Return the same public response and timing in each address case. A newly issued code replaces the previous code. |
| `POST /api/auth/signup/complete` | Accept `{password: string}` and require the enrollment header. Resolve email and attribution from the matched verified record. Return `201` with the existing signed-in account shape and set the normal session cookie after commit. Use `400` for password validation, an enrollment error for missing, expired or used verification, and `429` for completion throttling. Validation or rate-limit failure leaves a still-valid verification available. |
| `DELETE /api/auth/signup/status` | Require the enrollment header for “Use another email.” Revoke the matching enrollment idempotently. Return `204` for a match or an already absent enrollment, and `409` when the cookie names another enrollment. Revocation leaves any later browser cookie intact. |
| `POST /api/auth/signup` | In direct mode, retain the existing `{email, password, ...attribution}` request and signed-in response. In email-first mode, return a typed response directing the client to the email-first flow without creating an account. |

Compare the header and cookie-bound enrollment under the same lock as each state change. Reject a missing required header and return a typed `409 signup_enrollment_changed` on mismatch. Completion and cancellation in that case perform no mutation and send no cookie update. Starting a new enrollment in the same browser revokes the prior cookie-bound enrollment on acceptance. Keep the inert enrollment cookie usable only as a lookup reference until expiry or replacement after cancellation or completion. The server-side state is the authority for whether enrollment is active.

Bind the form’s displayed email and identifier together. Submit the identifier captured with that form, including when another tab has since changed the cookie. On a mismatch, clear stale password values and refresh signup status. Require the person to confirm the current step before typing a password again. Do not retry the old completion or cancellation using the refreshed identifier.

Use typed errors for expiry, code rejection, enrollment change, throttling, validation and transport failure. Handle them locally in the signup flow. A failed mode lookup gets the app’s retry state. A successful `mode: "direct"` response is the only signal to use direct signup. Routes for legacy account verification remain distinct. Verify both server modes, including an outdated client that calls the old creation endpoint against email-first mode.

### Admission, verification and delivery

Reuse the #302 trusted client key rules and database write-lock convention. Admission checks every applicable key. Maintain separate five-per-rolling-hour counts for accepted starts and completed signups. Reserve the start and send allowance before dispatch. The shared email ledger enforces a 60-second interval and five sends per rolling hour across connections, repeat starts, resends and private guidance. Apply the send allowance wherever either signup path can send to the same address. Test trusted connection keys and the existing shared fallback.

Use the established code generation mechanism and store only a verifier for the code. Keep the 10-minute lifetime and five wrong entries. Serialize attempts, code replacement and verification against the active challenge. Successful verification consumes the code without extending the password window on retry. Existing accounts receive private sign-in guidance through the configured mailer. Public stage, response shape and restrictions match the new-address case.

Keep mail delivery outside the database transaction. Use a stable delivery identifier for retries of a single dispatch through the existing Resend integration. Uncertain delivery retains its allowance. Known failures get retry guidance under the same send limits. Keep credentials, codes and enrollment proofs out of logs and provider metadata.

Validate the password on the server. In one transaction match the enrollment header and cookie, recheck verified state and expiry, reserve completion slots, enforce unique email, insert the verified account and attribution, create the normal session and signup proof, and consume the enrollment. A rollback leaves no partial account, session or completion count. Concurrent requests cannot create a second account, change its password or issue another signup session. After an uncertain completion response, check `/api/auth/me` before asking the person to restart. Use the existing same-origin policy for state-changing requests.

## Production screens

**S1–S4.** Port the approved `ClassicAuthViews.tsx` and `classic-look.css` layout into the production forms. Keep a semantic `h1` at 22 px with 28 px line height and weight 500. Use the approved muted description, spacing and larger gap before visible submit buttons. Scope auth spacing to auth screens. Use `••••••••`, visible labels and the registry eye on S1 and S4. The two S4 eyes work independently. Preserve the existing Settings password reveal. Login has no production Forgot password link, OAuth controls or divider.

Use the approved S4 hint and error copy in `ui-spec.md`. “At least 8 characters.” is derived from the existing `PASSWORD_MIN = 8`, consistent with the server’s validation.

In email-first mode, use `/signup` for S2 and S4 and `/verify` for S3. Determine the current step from server state on load and refresh. A signed-in account or legacy unverified account takes precedence over an enrollment. Preserve S3 focus, resend, Verified fold and reduced-motion behaviour. Compare passwords on the page, send only the chosen password in the body, and send the displayed enrollment identifier in the header. Keep password values in component state and clear them on step exit or enrollment change. Capture referral and UTM data at the email step so it survives verification and refresh.

In direct mode, render the existing Email and Password signup form on `/signup` and submit to the direct endpoint with attribution. A successful request signs the person in and opens onboarding without a verification step. Keep existing validation, duplicate-email feedback and password autocomplete for this mode. Use the shared auth heading and form styling.

**S5.** Port the approved invite treatment from `ClassicSettingsView.tsx` into Settings. Preserve the existing URL and loading and error handling. The Classic read-only field selects the full URL on focus and contains the trailing “Copy invite link” icon button. Success shows the check icon and “Copied” tooltip above it, and a polite status region announces “Invite link copied.” Success shows no toast. Clipboard rejection selects the full URL and shows the approved manual-copy message.

**S6.** Port the approved `FeedPreferencesClassicView.tsx` treatment into the existing native dialog after the shared text-field adapter is ready. Keep native checkbox semantics, labels, keyboard and label activation, and Select all. Style checked, unchecked, hover and keyboard focus in project CSS. Keep the score field’s numeric keyboard, percent suffix, select-on-focus and accessible invalid-message association. Preserve whole-number validation from 0 through 100, preview, persistence, Reset and Cancel. Measure all preset heights against the score field. The approved reference is 36 px with a fine pointer and 40 px with a coarse pointer.

## Verification

| Spec criteria | Evidence |
| --- | --- |
| 1–9, 12–14, 20–21 | Measure rendered Classic edges, fills, ink, fonts, keyboard ring, heights and state colours. Record text-field measurements on `/login` and `/settings`, select on `/product` and textarea in the `/feed` reply editor. Check live Light/Dark/System switching, mouse and Tab focus, error precedence and disabled and read-only clicks. Verify the static Warm dot, exact dark skeleton fill on a dark card, normal sweep and hidden reduced-motion sheen. Check narrow fine and wide coarse pointers separately. Use real iOS Safari for the no-zoom check. |
| 10–11 | Trigger genuine autofill in both themes on S1, S2 and S4. Inspect field edges and paint around the eye action. Exercise S3 partial entry, paste, verification, rejection, resend and success. Measure the OTP strokes in both themes. |
| 15–19 | Compare matched before and after screenshots for retained components and matte Buttons. Verify design decisions, patch-table parity, text and ring contrast, and `npm run affect:check`. Update legacy assertions for superseded heights, edges and motion while retaining unrelated checks. |
| 22–30 | Compare S1–S4 with the approved states. Measure headings and spacing. Check that pointer, Enter and Space toggle each eye without clearing the value or submitting. Verify the email-only start, address change, S3 transitions, the approved 8-character hint and mismatch handling. Assert that completion’s JSON body contains only the chosen password and that its header identifies the displayed enrollment. |
| 31–40 | With controlled clocks and mail, check cross-browser and address isolation, expiry, replay, password validation, public response parity, private guidance, quota boundaries, failure and retry, and legacy accounts. Use two same-browser tabs with different displayed enrollments and assert that stale completion and cancellation leave the current enrollment usable. Check the matching paths as positive controls. Exercise both server modes through the real HTTP server and browser, and use concurrent requests against separate instances sharing PostgreSQL to verify shared limits and atomic completion. Run SQLite and populated-database migration checks. |
| 41–43 | Verify S5 copy success and fallback, keyboard activation and the polite announcement. On `/feed`, verify S6 checkbox labels and Space, Select all, blocked saves, invalid scores, preview, persistence, reset, cancellation and preset height equality. |

Run the OpenAPI validator and generated-type drift check. Run design-system tests, build, browser verification and the offline import check. Run app tests, build and real-server E2E in both server modes. Use disposable databases and controlled mail delivery. Verify the approved deployed candidate with test accounts in both themes at desktop and phone-sized widths. Record any pending deployed, genuine autofill or physical-device evidence and keep rollout and rollback results in the handoff.
