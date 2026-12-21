UI: required

# Implementation plan for #340

Track L. Use the feature specification at `4121c4b` and the approved UI specification, prototype and screenshots at `11cfff5`. The screen references are S1 Login, S2 Signup email, S3 Email code, S4 Signup password, S5 Settings and S6 Feed preferences. Production uses the existing app routes, design-system components and bundled styles. The Designer-owned views, styles, mocks and screenshots are the reference for the implementation.

## Scope and files

| Area | Files and responsibility |
| --- | --- |
| Classic theme | `design-system/src/styles/affect-theme.css`, `design-system/src/styles/otp-input.css`, `design-system/affect/README.md` and `DESIGN.md` for registry parity, OTP edges, the remaining patch rules and the design decision log. |
| Signup state and mail | New `discover/signup.py` and additive migration `discover/migrations/0010_email_first_signup.sql`, paired with SQLite initialization. Integrate with `discover/auth.py`, `discover/verify.py`, `discover/mailer.py` and `discover/account_guard.py`. Document data ownership and expiry in `docs/specs/DATA_MODEL.md`. |
| HTTP and API types | `discover/__main__.py`, `docs/specs/openapi.yaml` and `discover/README.md` for routing, cookies and contracts. Update `app/src/api.ts` and regenerate `app/src/generated/openapi.ts`. |
| Auth screens | `app/src/screens/Auth.tsx`, `app/src/App.tsx` and `app/src/session.tsx` for routing and flow state. Use `design-system/src/app/Auth.tsx`, its public exports, `design-system/src/app/validate.ts` and auth-scoped rules in `design-system/src/styles/app.css` for production forms. Use the vendored reveal action through the project text-field adapter in `design-system/src/ui/TextField.tsx`. |
| Settings invite | `app/src/screens/Settings.tsx` and invite-scoped rules in `design-system/src/styles/app.css` for the read-only field, in-field copy action and feedback. |
| Feed preferences | `design-system/src/discover/FeedPreferences.tsx` and `design-system/src/styles/discover.css` for native checkbox styling and the score field and presets. |
| Verification and handoff | Update the relevant checks in `design-system/tests/contrast.test.mjs`, `design-system/tests/affect-theme.test.mjs`, `design-system/verify.py`, `design-system/verify_affect.py` and `app/e2e.py`. Add focused signup store and HTTP tests and extend the PostgreSQL coverage. Update affected rows in `docs/HANDOFF.md` with actual results. |
| Architecture decisions | `docs/adr/0021-use-pinned-classic-defaults.md` and `docs/adr/0022-email-first-signup.md`. Link ADR 0021 from ADR 0016 as a revision to visual patch policy. Link ADR 0022 from ADR 0018 as a continuation of the completed-signup limit. Both numbers are free on local `main` and `origin/main`. |

## Classic restoration

Remove the project declarations that replace Classic neutral edges, fills, ink, radii, shadows and geometry. Let the pinned registry fallbacks apply directly. Retain the app font, map muted and placeholder tokens to `--text-muted`, and scope app colours to functional and badge states. Warm keeps burn red, neutral and Planned keep Closed grey, and the Warm live dot stays static. Preserve the matte Button and the styling of Chip, Notice, Feedback and Tray.

Restore native Classic size variants. Fine-pointer text is 13.5 px by default, 14 px for `lg`, including `SelectField`, and 13 px for `sm` where available. Remove the project’s blanket 44 px and 680 px overrides. Keep Classic’s own coarse heights, including 44 px for coarse `lg` fields and selects. In the coarse-pointer query use `.ui-tf[data-size], .ui-sel[data-size] { --fs: var(--type-reading-size) }` so the 16 px rule reaches sized fields. The registry already supplies the coarse textarea font and line height.

Use existing focus-source tracking and the 2 px keyboard ring with 2 px offset. Keep the Classic edge on mouse focus, including the select’s active edge when it opens. Preserve error precedence and ring clearance in scrolling menus and trays. Read-only fields retain their Classic resting edge on click. The keyboard ring stays visible on S5’s focusable read-only Invite link and copy action.

Use an inset shadow on `.ui-tf__input:-webkit-autofill` with `--ui-tf-surface` and use `--ui-tf-ink` for text and caret. Check that paint stays even through hover, focus and the password action. Remove the static skeleton overrides so the pinned sweep and fills apply, including exact `#242428` on dark cards. Reduced motion hides the sheen.

In `otp-input.css`, mirror the pinned `.ui-tf` rest, hover and focus edges. Light uses `#e6e6e8`, `#d4d4d8` and `#b4b4bb`. Dark uses `#2a2a2e`, `#3a3a40` and `#4e4e55`. Give the gliding ring’s inset stroke its own edge mapping to preserve digit and caret colours and the keyboard ring. Retain the six-box interaction, checking shimmer, rejection shake and clear, and Verified fold.

Update DS2 and the field and target guidance in `DESIGN.md`. Classic parity replaces the project’s edge and height requirements for these controls. Keep 4.5:1 for text and 3:1 for the existing keyboard ring. Record the dated owner decisions, including the Warm-dot motion rule and the Classic skeleton sweep. Update the patch table against the final CSS and keep the pinned item list, registry files and lock intact.

## Email-first signup

### State and migration

Use a short-lived enrollment record separate from `users`, `sessions`, `signup_sessions` and legacy `email_codes`. Bind it to the normalized email and a dedicated opaque cookie, proposed as `eb_signup`. Store a digest of the cookie value, challenge state and expiry, the wrong-entry count, verification expiry and validated referral and UTM data. Use the existing secure cookie conventions, including `HttpOnly`, `SameSite=Strict` and `Secure` in HTTPS deployments. Scope the enrollment cookie to the signup API and return signup-state responses with `Cache-Control: no-store`. Ordinary session lookup continues to recognize only the normal auth cookie.

Add shared storage for signup starts per trusted client key and sends per normalized email. Index the rolling-window lookups, prune expired records, and classify new tables in `account_guard.py` by ownership. Pending enrollment and rate-limit history belong to the signup service. Completion transfers validated attribution to the new account through the existing account-writing path. Record only the normal signup session in `signup_sessions` so the existing cleanup proof continues to work.

Use an additive PostgreSQL migration and matching SQLite initialization. Keep existing account, password, session and legacy verification records usable. Existing unverified accounts finish via the legacy account-backed `/api/auth/verify` and `/api/auth/resend` paths. Starting the new enrollment flow for an address already backed by an account cannot replace its credentials. Test migration from schema 0009, existing unverified and verified accounts, and startup of the previous release against the expanded schema. Apply the migration before the new server image through the existing deployment process.

### API and error contract

The following paths and response shapes are proposed implementation decisions. Define them in OpenAPI before building the typed app client.

| Operation | Contract |
| --- | --- |
| `POST /api/auth/signup/start` | Accept `{email, ref?, utm_source?, utm_medium?, utm_campaign?, utm_term?, utm_content?}`. On acceptance return `202 {stage: "code", email, resendAt}` and set the enrollment cookie. Use the same public response for new and existing addresses. Use `400` for invalid input, `429` for throttling with retry timing, and a generic service error for known delivery failure. |
| `GET /api/auth/signup/status` | Return a typed state of `idle`, `code`, `password` or `expired`. Include the email and relevant deadlines only for the current browser enrollment. Return `idle` without an enrollment cookie. The client uses this endpoint to recover the correct step after refresh. |
| `POST /api/auth/signup/verify` | Accept `{code: string}`. A valid code advances the same enrollment to `password` and starts a 15-minute completion window. Wrong or expired codes produce a code error and keep S3 available. Exhausted attempts return `429`. An absent challenge cannot verify. |
| `POST /api/auth/signup/resend` | Use the cookie-bound address. Return the same public send response and timing in each address case. Every newly issued code replaces the previous code. |
| `POST /api/auth/signup/complete` | Accept `{password: string}`. Resolve the email and attribution from the verified enrollment. Return `201` with the existing signed-in account shape, set the normal session cookie and clear the enrollment cookie after commit. Use `400` for password validation, an enrollment-specific error for missing, expired or used verification, and `429` for completion throttling. A validation or rate-limit error leaves a still-valid verification available. |
| `DELETE /api/auth/signup/status` | End the current enrollment and clear its cookie for “Use another email.” Return `204` when it is already absent. |

Use typed error codes so the client can distinguish expiry, code rejection, throttling, validation and transport failure. Enrollment errors stay within the signup flow and do not trigger the app’s global signed-out recovery. A new start in the same browser replaces its earlier enrollment on acceptance. A fresh browser requires its own code. Clearing or replacing an enrollment does not erase rate history.

With email verification enabled, the old password-first creation endpoint must hand clients off to email-first signup without creating an account. Keeping it active in this mode would leave an alternate account-creation path. Preserve the direct signup contract for the existing server mode without email verification. Keep the legacy account verification endpoints distinct from enrollment endpoints. Verify rollout behaviour with a cached previous frontend and exercise both explicit server modes.

### Admission, verification and delivery

Reuse the #302 trusted client key rules and database write-lock convention. Admission checks every applicable key. Maintain separate five-per-rolling-hour counters for accepted starts and completed signups. Reserve the start and email send allowance before dispatch. The email ledger enforces a 60-second interval and five sends per rolling hour across connections, repeat starts, resends and private guidance. Apply the shared send allowance wherever either signup path can send to the same address. Test the verification-enabled configuration with trusted connection keys and the existing shared fallback.

Use the established code generation mechanism and store only a verifier for the code. Keep the 10-minute lifetime and five wrong entries. Serialize failed-attempt updates, replacement and successful transition against the active challenge. Successful verification consumes the code. Retrying it cannot extend the password window. Existing accounts receive private sign-in guidance through the configured mailer. The publicly visible stage, response shape and restrictions are the same as when a code is sent to a new address.

Keep email delivery outside the database transaction. Use a stable delivery identifier for retries of a single dispatch through the existing Resend integration. A timeout with uncertain delivery retains its allowance and does not trigger a second dispatch under a new identifier. A known failure gets retry guidance subject to the same send controls. Keep credentials, codes and enrollment proofs out of logs and provider metadata.

Validate the chosen password independently on the server. In one transaction recheck the verified enrollment and expiry, reserve completion slots, enforce unique email, insert the verified account and attribution, create the normal session and signup proof, and consume the enrollment. A rollback leaves no partial account, session or completion count. A simultaneous request for the same enrollment or address cannot create a second account, rotate a password or mint another signup session. If the client loses the completion response, it checks `/api/auth/me` before prompting for a fresh enrollment. Use the existing same-origin request policy for state-changing endpoints.

## Production screens

**S1–S4.** Port the approved `ClassicAuthViews.tsx` and `classic-look.css` layout into the existing production forms. Keep a semantic `h1` at 22 px with 28 px line height and weight 500. Use the approved muted description, spacing and larger gap before visible submit buttons. Keep shared auth spacing scoped to auth. Use `••••••••`, visible labels and the registry eye in S1 and S4. Both S4 eyes work independently. Preserve the existing Settings password reveal. Login has no production Forgot password link, OAuth controls or divider.

Use server enrollment state to distinguish `/signup` email and password steps. `/verify` renders S3 for a pending signup or for a legacy unverified account. Give a real signed-in or legacy unverified account precedence over a stale enrollment. Keep the current keyboard focus and validation behaviour, S3 resend, Verified fold, and reduced-motion transition. S4 compares passwords on the page and submits only the chosen password. Password values live in component state and are cleared when the step ends. Keep the existing `ref` and UTM capture at the email step so it survives code verification and refresh.

The approved S4 reference shows “At least 10 characters.” The committed feature spec calls for the existing signup rule, and `discover/auth.py` currently accepts 8–1024 characters. Use the server rule as the provisional validation contract. Resolve the hint and error copy with the owner through the design review path before S4 sign-off. The approval should explicitly settle the minimum used by the server, the form and its copy. The approved screen table also identifies S4 as the password step and S5 as Settings. Use that mapping for implementation and QA.

**S5.** Port the approved invite treatment from `ClassicSettingsView.tsx` into the production Settings screen. Keep the existing URL and its loading and error handling. Use a Classic read-only text field that selects the full URL on focus. Its trailing “Copy invite link” icon button is reachable by Tab. Successful copy shows the check icon and “Copied” tooltip above it and announces “Invite link copied.” through a polite status region. It produces no toast. Clipboard rejection selects the full URL and shows the approved manual-copy message.

**S6.** Port the approved treatment from `FeedPreferencesClassicView.tsx` into the existing native dialog. Keep native checkbox semantics, source labels, Space and label activation, and the existing Select all behaviour. Style checked, unchecked, hover and keyboard focus in the project stylesheet. Use the pinned text-field adapter with the existing numeric keyboard, percent suffix, select-on-focus behaviour and accessible invalid-message association. Keep validation at whole numbers from 0 through 100, preview, persistence, Reset and Cancel. Measure the preset group and buttons against the score field in fine and coarse pointer modes. The approved reference is 36 px with a fine pointer and 40 px with a coarse pointer.

## Verification

| Spec criteria | Evidence |
| --- | --- |
| 1–9, 12–14, 20–21 | Measure rendered Classic edges, fills, ink, fonts, keyboard ring, heights and state colours. Record text-field results on `/login` and `/settings`, select results on `/product` and textarea results in the `/feed` reply editor. Check live Light/Dark/System switching, distinct mouse and Tab treatments, error precedence, and read-only and disabled clicks. Verify the static Warm dot, exact dark skeleton fill on a dark card, normal sweep and hidden reduced-motion sheen. Check narrow fine pointer and wide coarse pointer separately. Use real iOS Safari for the no-zoom check. |
| 10–11 | Trigger genuine autofill in both themes on S1, S2 and S4. Compare the field edges and paint around the eye action. Exercise S3 with partial entry, paste, verifying, rejection, resend and success, and measure the OTP strokes in both themes. |
| 15–19 | Compare matched before and after screenshots, including retained hand-built components and matte Buttons. Verify the design decisions and patch table, the updated text and ring contrast checks, and `npm run affect:check`. Update old browser assertions that enforce project heights, edge contrast or static skeletons, keeping unrelated coverage. |
| 22–30 | Compare S1–S4 with the approved states. Measure heading and spacing. Use Tab, Enter and Space on each eye and record that reveal preserves the value without submitting. Verify the email-only start, S3 transitions, address change, the two password fields and mismatch handling. Assert the completion body contains only the chosen password. |
| 31–40 | Run store and HTTP tests with controlled clocks and mail. Cover cross-browser and different-address enrollment, expiry, replay, invalid password, public response parity, private guidance, quota boundaries, failure and retry, and legacy accounts. Use concurrent requests against separate server instances sharing PostgreSQL to prove shared counts, one-use verification, and atomic account creation. Run SQLite coverage and migrations against populated databases. |
| 41–43 | Verify S5 copy success and fallback with controlled clipboard outcomes, including keyboard activation and the polite announcement. On `/feed`, test S6 checkbox labels and Space, Select all, save with no source, invalid scores, preview, persistence, reset, cancellation and preset height equality. |

Run the OpenAPI validator and generated-type drift check. Run design-system tests, build, browser verifier and offline import check, then app tests, build and real-server E2E. Use fresh SQLite and PostgreSQL test databases and controlled delivery. Run the approved deployed candidate against test accounts in both themes, with desktop and phone-sized touch coverage. Report pending deployed, genuine autofill or physical-device evidence as pending. Keep rollout and rollback evidence in the handoff.
