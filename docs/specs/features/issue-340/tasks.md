# Tasks for #340

Use the approved specification at `4121c4b`, the approved UI design including the S4 password-copy correction, and the revised implementation plan. Criterion numbers refer to `spec.md`. Screen IDs refer to `ui-spec.md`. Run at most three ready Dev cards at a time. Each file has one owner. Designer-owned views, prototypes, mocks and screenshots are read-only references for Dev.

Cards marked **Restricted** require independent QA security verification against the candidate using isolated test accounts, databases and mail delivery.

### restore-classic-styles

- Goal: Restore pinned Classic styling for S1–S6 through the project patch layer. Keep app typography, accessible text, functional and badge colours, keyboard focus and scoped integrations. Restore Classic variants and pointer-specific heights. Apply 16 px coarse text to sized fields and selects, including `lg`. Paint autofill with the Classic surface and preserve error and read-only states. Restore the skeleton sweep and dark fill `#242428`, hide the sheen for reduced motion, and keep the Warm dot static. Match S3 OTP strokes to Classic text fields while preserving OTP behaviour. Sync the patch table and preserve the registry pin.
- Files: `design-system/src/styles/affect-theme.css`, `design-system/src/styles/otp-input.css`, `design-system/affect/README.md`
- Depends: none
- Criteria: 1–15, 18–21, 41, 43
- Tests: Run `npm run affect:check` and the design-system build. Inspect both themes, coarse `lg` text, dark-card skeletons with both motion settings, and S3 rings.

### implement-signup-storage

- Goal: Implement the S2–S4 enrollment lifecycle and completion transaction. **Restricted** for authentication, sessions, migrations, rate limits and email. Store the non-secret enrollment ID alongside the browser proof. Compare both atomically before mutating enrollment state. Preserve a newer enrollment when a stale form completes or cancels. Implement shared starts and sends, #302 completion admission, legacy verification, private guidance email, expiry and attempt limits. Commit the verified account, attribution, completion reservation, normal session and enrollment consumption together. Add migration 0010, SQLite initialization, table classification and model documentation.
- Files: `discover/signup.py`, `discover/auth.py`, `discover/verify.py`, `discover/mailer.py`, `discover/account_guard.py`, `discover/migrations/0010_email_first_signup.sql`, `docs/specs/DATA_MODEL.md`, `discover/test_signup_store.py`
- Depends: none
- Criteria: 28–29, 31–40
- Tests: Run signup store, signup slot, account guard, auth guard and purge tests. Cover stale ID preservation, matching ID transitions, rolling quotas, challenge replacement, expiry, delivery failure, rollback and account uniqueness.

### define-signup-api

- Goal: Define the S2–S4 OpenAPI and typed client contracts. **Restricted** for the public auth API, enrollment cookie and session contract. Specify `GET /api/auth/signup/status` as the source of `email-first` or `direct` mode. Define the public non-secret `enrollmentId`, required `X-Signup-Enrollment-Id` for email-first mutations of existing enrollments, and typed stale-enrollment errors. Keep the completion body password-only. Document direct signup, the email-first rejection of the direct endpoint, and separate legacy account verification. Generate the client types.
- Files: `docs/specs/openapi.yaml`, `app/src/generated/openapi.ts`, `app/src/api.ts`
- Depends: none
- Criteria: 28–40
- Tests: Run `python -B docs/specs/check_openapi.py`, `npm run gen:api` twice to confirm stable output, and `npm run typecheck` in `app/`. Verify the mode discriminator, request header requirements and password-only completion schema.

### expose-signup-endpoints

- Goal: Connect the S2–S4 API to the enrollment service. **Restricted** for auth routing, cookies, sessions, rate limits and email. Return mode from the actual server configuration. Issue the separate enrollment cookie and enforce the header on verification, resend, completion and cancellation. Return the typed mismatch response without mutating the newer enrollment or changing its cookie. Keep the existing direct signup endpoint in direct mode and preserve legacy verify and resend for existing unverified accounts.
- Files: `discover/__main__.py`, `discover/README.md`, `discover/test_signup_http.py`, `discover/test_email_code.py`, `discover/test_postgres.py`
- Depends: implement-signup-storage, define-signup-api
- Criteria: 28–29, 31–40
- Tests: Run signup HTTP, legacy email-code, auth HTTP and PostgreSQL suites. Cover both real server modes, stale and matching completion and cancellation, cookie scope, session isolation, public response parity, legacy verification and populated migration. Use disposable PostgreSQL and two server instances for shared admission and atomic completion.

### build-auth-forms

- Goal: Build production S1–S4 forms from the approved views and styles. Use 22 px headings with 28 px line height and weight 500, approved copy and spacing, and matte submit buttons. Preserve S3 OTP behaviour and give S1 and S4 masked placeholders and vendored eyes. Keep both S4 eyes independent and preserve Settings reveal. Expose typed form callbacks for the email-first flow and retain the Email and Password form for direct mode. Add S5 invite layout rules in `app.css`. **Restricted** for authentication form validation and password handling. Render the approved S4 copy from `ui-spec.md`, with the “At least 8 characters.” hint derived from the existing `PASSWORD_MIN = 8` and aligned with server validation.
- Files: `design-system/src/app/Auth.tsx`, `design-system/src/app/index.ts`, `design-system/src/app/validate.ts`, `design-system/src/ui/TextField.tsx`, `design-system/src/styles/app.css`, `design-system/src/app/AppDemo.tsx`
- Depends: none
- Criteria: 10–11, 13–15, 22–30, 41
- Tests: Run design-system tests and build. Exercise S1 and S4 reveal by click, Enter and Space, checking names, focus, values and submit counts. Check the approved hint, 7- and 8-character boundaries, mismatch association, S2 email-only validation, S3 states and the direct-mode form.

### wire-auth-journey

- Goal: Drive S1–S4 from typed API states and explicit server-mode discovery. **Restricted** for authentication and session routing. In email-first mode recover the correct step, distinguish legacy verification, and retain referral context. Bind each S3 or S4 form to its displayed email and enrollment ID. Use that ID for its mutations. On a mismatch clear stale password values and reload the current step without replaying the old action. In direct mode submit Email and Password through the existing endpoint, then sign in and open onboarding. Give existing sessions precedence and reconcile uncertain completion through ordinary session status.
- Files: `app/src/screens/Auth.tsx`, `app/src/App.tsx`, `app/src/session.tsx`
- Depends: define-signup-api, expose-signup-endpoints, build-auth-forms
- Criteria: 10–11, 22–35, 38–40
- Tests: Run app tests, typecheck and build. Exercise both real server modes, mode lookup failure, email-first refresh and expiry, stale-tab recovery, mismatch, legacy completion and onboarding. Check that pending enrollment cannot enter signed-in routes.

### integrate-settings-invite

- Goal: Implement S5 Invite link on `/settings` using the Classic read-only field and scoped invite styles. Select the full URL on focus. The trailing copy icon shows a check, “Copied” tooltip and polite announcement on success, without a toast. Clipboard rejection selects the full URL and shows the manual-copy message.
- Files: `app/src/screens/Settings.tsx`
- Depends: restore-classic-styles, build-auth-forms
- Criteria: 9, 15, 21, 41
- Tests: Run app tests and build. Check pointer and keyboard activation, clipboard contents, announced text and failure fallback in both themes.

### integrate-feed-preferences

- Goal: Implement S6 in the existing `/feed` preferences dialog using the shared text-field adapter from `build-auth-forms`. Style native checkboxes and preserve labels, activation and source selection. Use Classic styling for the score field, preserve its percent suffix, numeric keyboard and linked validation message, and match the preset heights to the field. Keep range validation, preview, save, reset, cancel and persistence.
- Files: `design-system/src/discover/FeedPreferences.tsx`, `design-system/src/styles/discover.css`
- Depends: restore-classic-styles, build-auth-forms
- Criteria: 9, 12–13, 42–43
- Tests: Run design-system tests and build. Check both themes, keyboard and label activation, Select all, blocking saves with zero sources, invalid scores, boundary values, preset heights, preview and reopen behaviour.

### verify-classic-styles

- Goal: Update S1–S6 CSS and browser verification for Classic parity. Replace superseded assertions on mapping, 44 px heights, static skeletons and decorative edge contrast. Preserve text and keyboard ring thresholds, hit testing, overflow, accessibility and existing interactions. Keep the patch-table check and scope the legacy test-diff allowance to the issue’s named files.
- Files: `design-system/tests/contrast.test.mjs`, `design-system/tests/affect-theme.test.mjs`, `design-system/verify.py`, `design-system/verify_affect.py`
- Depends: restore-classic-styles, build-auth-forms, integrate-settings-invite, integrate-feed-preferences
- Criteria: 1–21, 41–43
- Tests: Run `npm test`, `npm run build`, `npm run verify` and `npm run affect:check` in `design-system/`. Verify both themes, narrow fine and wide coarse pointers, focus, errors, read-only controls, badges and reduced motion. Capture matched screenshots and record the route for each field measurement. Record genuine autofill and physical iOS Safari evidence separately from simulations.

### verify-real-server-journeys

- Goal: Extend controlled real-server browser coverage for S1–S6. **Restricted** for auth and session verification. Exercise `--auth --verify-email` and `--auth` without a verifier. Cover preserved legacy account verification, S5 and S6, and existing referral and onboarding behaviour. Capture matching route and state screenshots.
- Files: `app/e2e.py`
- Depends: wire-auth-journey, integrate-settings-invite, integrate-feed-preferences
- Criteria: 8–15, 20–43
- Tests: Run app tests, build and `npm run e2e`. Check email-first start, code, resend, refresh, expiry, mismatch and onboarding. Verify stale-tab completion and cancellation preserve the other tab’s enrollment and that its current form can finish. Check direct signup signs in and opens onboarding without S3. Cover private guidance, legacy verification, clipboard failure and preferences persistence. Use the signup HTTP and PostgreSQL suites as independent evidence for quota and concurrent completion.

### record-design-and-architecture-decisions

- Goal: Record the rules approved for S1–S6 in `DESIGN.md`, including Classic edges and heights, keyboard ring threshold, Warm-dot motion and the skeleton sweep. Save ADR 0021 and the revised ADR 0022. Add notes linking ADR 0016 to the revised visual patch policy and ADR 0018 to email-first enrollment and continued completion admission. Update the Design, signup attribution and signup-limit handoff entries with verification and migration status.
- Files: `DESIGN.md`, `docs/HANDOFF.md`, `docs/adr/0016-affectui-registry-vendoring.md`, `docs/adr/0018-shared-signup-limit-in-production.md`, `docs/adr/0021-use-pinned-classic-defaults.md`, `docs/adr/0022-email-first-signup.md`
- Depends: verify-classic-styles, verify-real-server-journeys
- Criteria: 16, 18–19, 31–40
- Tests: Check ADR numbering on local `main` and `origin/main`, verify cross-links, run design-system token and contrast tests, and compare the handoff against the actual verification results.
