# Tasks for #340

Use the approved specification at `4121c4b`, the approved design at `11cfff5` and the saved implementation plan. Criterion numbers refer to `spec.md`. Screen IDs refer to the approved `ui-spec.md`. Run at most three ready Dev cards at a time. Each file has one owner. The Designer-owned views, prototypes, mocks and screenshots are read-only references for Dev.

Cards marked **Restricted** require independent QA security verification against the candidate using isolated test accounts, databases and mail delivery. Test the stated security properties without using production accounts or sending test mail to real recipients.

### restore-classic-styles

- Goal: Restore pinned Classic styling for S1–S6 through the project patch layer. Keep the app font, readable muted and placeholder text, functional and badge colours, keyboard focus, and scoped integration rules. Restore registry size variants and pointer-specific heights. Apply 16 px text to sized fields and selects on coarse pointers, including `lg`. Paint genuine autofill with the Classic field surface. Preserve invalid-state precedence and the Classic read-only mouse treatment. Restore the Classic skeleton sweep and exact dark fill `#242428`, hide the sheen under reduced motion, and keep the Warm dot static. Match S3 OTP rest, hover and gliding-ring colours to the Classic text field without changing OTP behaviour. Sync the patch table and preserve the pinned inventory and lock.
- Files: `design-system/src/styles/affect-theme.css`, `design-system/src/styles/otp-input.css`, `design-system/affect/README.md`
- Depends: none
- Criteria: 1–15, 18–21, 41, 43
- Tests: Run `npm run affect:check` and the design-system build. Inspect light and dark field states, the `lg` coarse font, the dark-card skeleton with both motion settings, and S3’s rendered ring. The `verify-classic-styles` card owns updates to automated visual assertions.

### implement-signup-storage

- Goal: Implement the S2–S4 enrollment lifecycle, mail admission and completion transaction. **Restricted** for authentication, sessions, migrations, rate limits and email. Use a separate browser-bound enrollment, shared start and per-email send records, and the existing #302 completion admission. Reserve sends before dispatch, preserve legacy account verification, and issue private sign-in guidance for existing verified addresses. Enforce code expiry, five wrong entries and a one-use 15-minute verification. Atomically record the verified account, referral attribution, completion reservation and normal signup session. Add migration 0010, matching SQLite initialization, table ownership classification and data-model documentation.
- Files: `discover/signup.py`, `discover/auth.py`, `discover/verify.py`, `discover/mailer.py`, `discover/account_guard.py`, `discover/migrations/0010_email_first_signup.sql`, `docs/specs/DATA_MODEL.md`, `discover/test_signup_store.py`
- Depends: none
- Criteria: 28–29, 31–40
- Tests: Run the signup store tests with a controlled clock and fake mailer, plus `discover.test_signup_slots`, `discover.test_account_guard`, `discover.test_auth_guard` and `discover.test_purge_accounts`. Check both rolling counters, cross-connection email limits, challenge replacement, expiry boundaries, delivery failure, rollback and account uniqueness.

### define-signup-api

- Goal: Define the typed client and OpenAPI contract for S2–S4 start, status, verification, resend, completion and cancellation. **Restricted** for the public auth API, enrollment cookie and session contract. Specify response states, expiry and retry timing, same public start response for new and registered addresses, and signup-specific errors that bypass global sign-out handling. Document the existing no-verification mode and the separate legacy account verification endpoints. Generate client types from OpenAPI.
- Files: `docs/specs/openapi.yaml`, `app/src/generated/openapi.ts`, `app/src/api.ts`
- Depends: none
- Criteria: 28–40
- Tests: Run `python -B docs/specs/check_openapi.py`. From `app/`, run `npm run gen:api`, verify a second run produces no additional diff, and run `npm run typecheck`. Check that completion’s request schema contains the chosen password only.

### expose-signup-endpoints

- Goal: Connect the S2–S4 API to the enrollment service. **Restricted** for auth routing, cookies, sessions, rate limits and email. Issue and clear the dedicated enrollment cookie separately from the normal session cookie. Match the published error and cache-control contract. Enforce the server mode boundary for the old password-first creation endpoint and retain legacy verify and resend for existing unverified accounts. Keep the plain signup endpoint available in the existing no-verification mode.
- Files: `discover/__main__.py`, `discover/README.md`, `discover/test_signup_http.py`, `discover/test_email_code.py`, `discover/test_postgres.py`
- Depends: implement-signup-storage, define-signup-api
- Criteria: 28–29, 31–40
- Tests: Run signup HTTP, legacy email-code, auth HTTP and PostgreSQL suites. Use a disposable PostgreSQL database and two server instances to verify shared admission and atomic completion. Check enrollment cookie scope and session isolation, generic public responses with the two expected private emails, old-flow completion, and migration from populated schema 0009. Seed accounts for legacy verification tests through fixtures and retain their verification and resend assertions.

### build-auth-forms

- Goal: Build production S1–S4 forms from the approved auth views and styles. Use 22 px headings with 28 px line height and weight 500, the approved copy and spacing, and the existing matte submit buttons. Keep S3’s OTP behaviour. Give S1 and S4 masked placeholders and vendored eye controls. Keep the eyes independent in S4 and retain the existing Settings reveal. Expose typed callbacks for email submission, code verification and resend, password completion, and “Use another email.” Add the S5 invite-specific layout rules in the shared `app.css` for the Settings card to consume. **Restricted** for authentication form validation and password handling. Derive the S4 hint and client validation from the existing `PASSWORD_MIN = 8`, so the hint reads “At least 8 characters.” and matches the server minimum. The prototype’s 10-character value is a mock default. Apply the existing password rule without a design review step.
- Files: `design-system/src/app/Auth.tsx`, `design-system/src/app/index.ts`, `design-system/src/app/validate.ts`, `design-system/src/ui/TextField.tsx`, `design-system/src/styles/app.css`, `design-system/src/app/AppDemo.tsx`
- Depends: none
- Criteria: 10–11, 13–15, 22–30, 41
- Tests: Run the design-system tests and build. Exercise S1 and S4 reveal by click, Enter and Space, checking names, focus, values and submit counts. Check the password hint and mismatch association, S2 email-only validation, the S3 states and the catalog auth examples.

### wire-auth-journey

- Goal: Drive S1–S4 from the typed app API and server enrollment state. **Restricted** for authentication and session routing. Recover S2, S3 or S4 on refresh, distinguish new enrollment from legacy verification, and retain referral and UTM context at signup start. Cancel the current enrollment for “Use another email.” Submit only the chosen password after the form’s match check. Route a completed account to onboarding, and reconcile an uncertain completion through ordinary session status. Keep normal session precedence over stale signup state and keep password values in form state.
- Files: `app/src/screens/Auth.tsx`, `app/src/App.tsx`, `app/src/session.tsx`
- Depends: define-signup-api, expose-signup-endpoints, build-auth-forms
- Criteria: 10–11, 22–35, 38–40
- Tests: Run app tests, typecheck and build. Exercise the real-server path with controlled mail for refresh, expiry, wrong code, address change, mismatch, legacy completion and onboarding. Check that the pending signup state cannot enter signed-in routes and that Login still redirects correctly.

### integrate-settings-invite

- Goal: Implement the S5 Invite link on `/settings` with the existing Classic read-only field, the scoped invite styles and the approved trailing copy icon. Preserve the full URL and select it on input focus. Confirm copy with the check icon, the “Copied” tooltip above the action and a polite status announcement. Success produces no toast. On clipboard rejection, focus and select the full URL and show the manual-copy message.
- Files: `app/src/screens/Settings.tsx`
- Depends: restore-classic-styles, build-auth-forms
- Criteria: 9, 15, 21, 41
- Tests: Run app tests and build. Test pointer and keyboard copying, the clipboard contents, announced text, success and rejected-clipboard feedback, and full URL selection in light and dark.

### integrate-feed-preferences

- Goal: Implement the approved S6 controls in the existing `/feed` preferences dialog. Style native, labelled source checkboxes in their checked, unchecked and focus states. Use the pinned Classic text field for Minimum match score with the percent suffix, numeric input mode, select-on-focus and linked validation message. Match preset height to the rendered field on fine and coarse pointers. Preserve source selection, the preview, the whole-number range, save, reset, cancel and persistence.
- Files: `design-system/src/discover/FeedPreferences.tsx`, `design-system/src/styles/discover.css`
- Depends: restore-classic-styles
- Criteria: 9, 12–13, 42–43
- Tests: Run design-system tests and build. Check both themes, keyboard checkbox toggles, label clicks, Select all, save with zero sources, empty and invalid scores, boundary values, preset height equality, preview and reopen behaviour.

### verify-classic-styles

- Goal: Update the S1–S6 CSS and browser verification for Classic parity. Replace expectations for app-neutral mappings, blanket 44 px heights, static skeletons and 3:1 decorative edges with the approved values. Retain text and keyboard ring thresholds, hit testing within actual rows, overflow, accessibility and existing behaviour checks. Keep the patch table check. Scope the old test-diff guard to the precise files this issue intentionally updates.
- Files: `design-system/tests/contrast.test.mjs`, `design-system/tests/affect-theme.test.mjs`, `design-system/verify.py`, `design-system/verify_affect.py`
- Depends: restore-classic-styles, build-auth-forms, integrate-settings-invite, integrate-feed-preferences
- Criteria: 1–21, 41–43
- Tests: Run `npm test`, `npm run build`, `npm run verify` and `npm run affect:check` in `design-system/`. Cover both themes, narrow fine and wide coarse pointers, the keyboard ring, error focus, read-only state, badge colours and reduced motion. Capture matched baseline and candidate views and identify the real route for each field measurement. Record genuine autofill and physical iOS Safari evidence separately from emulated or simulated states.

### verify-real-server-journeys

- Goal: Extend real-server browser coverage for S1–S6 with controlled mail, source data and clipboard outcomes. **Restricted** for auth and session verification. Exercise the full email-first journey and legacy completion, alongside the S5 and S6 interactions. Preserve existing session, referral and onboarding coverage. Capture matching screenshots for the approved routes and states.
- Files: `app/e2e.py`
- Depends: wire-auth-journey, integrate-settings-invite, integrate-feed-preferences
- Criteria: 8–15, 20–43
- Tests: Run app tests, build and `npm run e2e`. Confirm email-only start, code entry and resend, verified refresh, mismatch feedback, single completion and onboarding. Cover expired verification, a second browser, existing-address guidance, legacy signup, clipboard rejection and preference persistence. Confirm the signup and Postgres suites supply the independent evidence for limits and concurrent completion.

### record-design-and-architecture-decisions

- Goal: Record the rules approved for S1–S6 in `DESIGN.md`, including Classic edges and heights, the existing keyboard ring threshold, the Warm-dot motion rule, and the loading sweep. Save the two planner drafts under their ADR paths. Add an ADR 0016 note pointing to ADR 0021 for the revised visual patch policy and an ADR 0018 note pointing to ADR 0022 for email-first signup. Preserve the existing ADR decisions for vendoring and completed-signup admission. Update the relevant Design, signup attribution, and signup-limit handoff entries with actual verification and migration status.
- Files: `DESIGN.md`, `docs/HANDOFF.md`, `docs/adr/0016-affectui-registry-vendoring.md`, `docs/adr/0018-shared-signup-limit-in-production.md`, `docs/adr/0021-use-pinned-classic-defaults.md`, `docs/adr/0022-email-first-signup.md`
- Depends: verify-classic-styles, verify-real-server-journeys
- Criteria: 16, 18–19, 31–40
- Tests: Check ADR numbering on the current local `main` and `origin/main`, verify the cross-links, run the design-system token and contrast tests, and check the handoff against the recorded results. Identify any pending independent QA, deployed browser or physical-device verification explicitly.
