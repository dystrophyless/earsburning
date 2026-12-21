# UI spec for #340: affectUI Classic registry look

Status: Approved

## Screens

| ID | Route | Layout | Purpose | Prototype key |
| --- | --- | --- | --- | --- |
| S1 | `/login` | `AuthLayout` centered card | Sign-in form showing Classic field edges, hover, mouse focus, keyboard focus, full-box autofill and error focus states | `S1` |
| S2 | `/signup` | `AuthLayout` centered card | Email-first signup step 1 with Email field and Continue action, plus expired-verification banner | `S2` |
| S3 | `/verify` | `AuthLayout` centered card | Six-box email-code step using Classic field-matching ring colors, verifying shimmer, rejected-code state and Verified fold | `S3` |
| S4 | `/signup` | `AuthLayout` centered card | Final signup step with Password and Confirm password, independent eye buttons, requirement hint, mismatch error and resumed state | `S4` |
| S5 | `/settings` | `AppShell` narrow page with `SettingsSection` trays | Settings controls (fields, text area, select, segmented control, toggle group, badges), Classic read-only Invite link states, plus dropdown menu, profile menu, tooltip, skeleton, empty state and kept hand-built controls | `S5` |
| S6 | `/feed` (Feed preferences dialog) | Modal dialog (`project-settings`) | Feed preferences dialog with Classic-styled native source checkboxes and Classic `TextField` Minimum match score with percent suffix | `S6` |

## Layout regions

### S1 Login

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `Notice`, affectUI `TextField` (`type="email"` and `type="password"`), `Button` | Logo, `Welcome back` heading, `Sign in to your account` description, optional alert, Email field, Password field with eye-icon reveal button and optional `Forgot password?` link (in `forgot-link` states only), primary Sign in button, footer link |

### S2 Sign up (email)

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `Notice`, affectUI `TextField` (`type="email"`), `Button` | Logo, `Create your account` heading, 6-digit code description, optional expired-verification alert, Email field, primary Continue button, footer link |

### S3 Email code

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `OtpInput` | Logo, `Check your email` heading, recipient email description, six numeric OTP boxes with gliding focus, error message, Resend control, footer `Use another email` link |

### S4 Sign up (password)

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `Notice`, affectUI `TextField` (`type="password"`), `Button` | Logo, `Set your password` heading, confirmed email description, optional resumed status notice, Password field with eye icon and length hint, Confirm password field with eye icon and mismatch error, primary Create account button, footer `Use another email` link |

### S5 Settings

| Region | Components | Content |
| --- | --- | --- |
| Frame | `AppShell`, `PageHeader` | Sidebar with logo, product switcher, navigation and profile footer on desktop; top bar and bottom tabs below 900 px |
| Account | `SettingsSection`, `ActivityBadge`, `Badge` | Email fact and status badges (`Still active`, `Going quiet`, `Closed`, `Planned · stage 2`) |
| Password | `SettingsSection`, `PasswordField`, `Button` | Current password, new password with hint, primary Change password button |
| Appearance | `SettingsSection`, `ThemeSwitch`, `SegmentedControl` | Light/Dark/System toggle group and Density segmented control |
| Preferences | `SettingsSection`, `Tabs`, `TextField`, `SelectField`, `TextAreaField`, `ToggleGroup`, `Chip`, `SuggestionChip` | Period tabs (underline segmented control), product name, fact kind select, reply note text area with counter, source button toggle group, kept chips |
| Invite & Sign out | `SettingsSection`, `TextField` (`trailing`), `Tooltip`, `Button` | Read-only `Invite link` field with trailing copy icon button (accessible name `Copy invite link`, tooltip `Copy invite link` / `Copied`), Sign out button |
| Field states state | `SettingsSection`, `TextField`, `TextAreaField`, `SelectField` | Rest, hover, mouse focus, keyboard focus, error with mouse focus, error with keyboard focus, disabled, read-only and autofill states |
| Menus & tooltip state | `SettingsSection`, `DropdownMenu`, `ProfileMenuButton`, `Tooltip` | Interactive product switcher menu (radio check, separator, danger item), account profile menu, tooltip with shortcut chip |
| Empty & skeleton state | `SettingsSection`, `Badge`, `ActivityBadge`, `Skeleton`, `EmptyState`, `Button`, `Chip`, `SuggestionChip`, `Notice`, toast | All badge tones, Classic skeleton lines with sheen, empty state card, kept hand-built components |
| Invite states | `SettingsSection`, `TextField` (`readOnly`, `trailing`), `Tooltip` | Read-only `Invite link` field with full-URL select on focus, trailing copy icon button (`Copy invite link`) with tooltip, and polite live-region copy announcement |

### S6 Feed preferences

| Region | Components | Content |
| --- | --- | --- |
| Dialog header | `project-settings`, `IconButton` | `Feed preferences` heading, product name, close icon button |
| Sources | `fieldset.source-set`, native `<input type="checkbox">` (Classic-styled), `PlatformLogo` | `Sources` legend, `Select all` / `All selected` button, 2-column grid of source checkboxes (`Reddit`, `Hacker News`, `Threads`, `Bluesky`, `X`), sample note |
| Minimum match score | `fieldset.score-set`, affectUI `TextField` (`inputMode="numeric"`, `suffix="%"`), preset buttons, match badge | `Minimum match score` legend, live match count, Classic numeric text field with `%` suffix, `Any` / `50%` / `70%` / `85%` / `95%` presets, status/error message |
| Actions | `Button` | `Reset` (ghost), `Cancel` (ghost), `Save changes` (primary, disabled when invalid or no source selected) |

## Copy

| Screen | Element | Exact text |
| --- | --- | --- |
| S1 | Title | `Welcome back` |
| S1 | Description | `Sign in to your account` |
| S1 | Fields | `Email` (`you@example.com`), `Password` (`••••••••`), eye icon button (`Show password` / `Hide password`) |
| S1 | Optional link (`forgot-link` states only) | `Forgot password?` |
| S1 | Primary button | `Sign in` (`Signing in…` while pending) |
| S1 | Server error | `Wrong email or password.` |
| S1 | Field errors | Email: `Enter your email.` (empty), `Enter an email like name@example.com.` (malformed); Password: `Enter your password.` (the `S1--error-focus` screenshots show the error edge and focus treatment; their message text is superseded by this row) |
| S1 | Footer | `Don't have an account? Sign up` |
| S2 | Title | `Create your account` |
| S2 | Description | `We send a 6-digit code to confirm your email` |
| S2 | Field | `Email` (`you@example.com`) |
| S2 | Primary button | `Continue` (`Sending the code…` while pending) |
| S2 | Field error | `Enter a valid email address.` |
| S2 | Expired banner | `Your email verification expired.` / `Enter your email to request a new code.` |
| S2 | Ended-signup alert | `This signup has ended.` / `Enter your email to start again, or sign in if you already finished.` |
| S2 | Completed-signup notice (shown on `/login`) | `This signup was already completed.` / `Sign in to continue.` |
| S2 | Footer | `Already have an account? Sign in` |
| S3 | Title | `Check your email` |
| S3 | Description | `Enter the 6-digit code sent to founder@example.com` |
| S3 | Rejected code message | `That code didn't work.` |
| S3 | Success label | `Verified` |
| S3 | Footer | `Wrong email? Use another email` |
| S4 | Title | `Set your password` |
| S4 | Description | `Email confirmed for founder@example.com` |
| S4 | Fields | `Password` (`••••••••`), `Confirm password` (`••••••••`), each with eye icon button (`Show password` / `Hide password`) |
| S4 | Password hint | `At least 8 characters.` |
| S4 | Resumed notice | `Verification is active for this browser. Choose a password to finish.` |
| S4 | Field errors | `Use at least 8 characters.`, `Passwords don't match.` |
| S4 | Primary button | `Create account` (`Creating account…` while pending) |
| S4 | Footer | `Wrong email? Use another email` |
| S5 | Title | `Settings` |
| S5 | Sections | `Account`, `Password`, `Appearance`, `Preferences`, `Invite a friend`, `Sign out` |
| S5 | Appearance controls | `Theme` (`Light`, `Dark`, `System`), `Density` (`Comfortable`, `Compact`) |
| S5 | Status badges | `Still active`, `New reply today`, `Going quiet`, `Closed`, `Planned · stage 2`, `Posted`, `Posting failed`, `Changed`, `Neutral` |
| S5 | Menu items | `Products`, `ClearDesk`, `NoteDesk`, `Add product`, `Remove product`, `Billing`, `Settings`, `Sign out` |
| S5 | Tooltip | `Copy invite link` + `C` |
| S5 | Empty state | `No posts matched in the last 30 days.` / `Try adding another phrase a buyer would write.` / `Edit search phrases` |
| S5 | Invite a friend | `Invite a friend` / `Share this link to invite someone to earsburning.` / `Invite link` / `Copy invite link` (trailing icon button + tooltip) / `Copied` / `Invite link copied.` / `Select the link above and copy it manually.` |
| S6 | Header | `Feed preferences` / `ClearDesk` / `Close preferences` |
| S6 | Sources | `Sources` / `Select all` / `All selected` / `Reddit`, `Hacker News`, `Threads`, `Bluesky`, `X` / `Sample posts only. Threads, Bluesky and X are planned.` |
| S6 | Minimum match score | `Minimum match score` / `Any`, `50%`, `70%`, `85%`, `95%` / `Use whole numbers, 0 to 100.` / `Select a source.` / `Good match` / `Any match` |
| S6 | Actions | `Reset`, `Cancel`, `Save changes` |

## States

| Screen | `?state=` key | What the user sees | Trigger in the real page |
| --- | --- | --- | --- |
| S1 | `default` | Light theme, empty fields at rest (`#e6e6e8` edge, 13.5 px desktop / 16 px touch) | Open `/login` in light theme |
| S1 | `dark` | Dark theme, empty fields at rest (`#19191b` fill, `#2a2a2e` edge) | Open `/login` in dark theme |
| S1 | `hover-focus` | Light theme, Email hovered (`#d4d4d8`), Password mouse-focused (`#b4b4bb`, no blue ring) | Hover Email, click Password |
| S1 | `hover-focus-dark` | Dark theme, Email hovered (`#3a3a40`), Password mouse-focused (`#4e4e55`, no blue ring) | Hover Email, click Password in dark theme |
| S1 | `keyboard-focus` | Light theme, Email with Tab focus (`#b4b4bb` edge + 2 px `#0060E2` ring) | Press Tab to Email |
| S1 | `keyboard-focus-dark` | Dark theme, Email with Tab focus (`#4e4e55` edge + 2 px `#6FA8FF` ring) | Press Tab to Email in dark theme |
| S1 | `autofill` | Light theme, both fields evenly filled across full box with no blue inner patch or gaps | Browser autofill on `/login` |
| S1 | `autofill-dark` | Dark theme, both fields evenly filled across full box | Browser autofill in dark theme |
| S1 | `error-focus` | Light theme, alert banner, Email error + mouse focus (error edge kept), Password error + keyboard focus (error edge + 2 px ring) | Failed submit then focus fields |
| S1 | `error-focus-dark` | Dark theme, same error focus behavior | Failed submit in dark theme |
| S1 | `forgot-link` | Light theme, `Forgot password?` aligned right of the `Password` label | Future password-reset Issue preview (hidden on default S1) |
| S1 | `forgot-link-dark` | Dark theme, `Forgot password?` aligned right of the `Password` label | Future password-reset Issue preview in dark theme |
| S2 | `default` | Light theme, Email field only with `Continue` button | Open `/signup` in light theme |
| S2 | `dark` | Dark theme, Email field only with `Continue` button | Open `/signup` in dark theme |
| S2 | `autofill` | Light theme, autofilled Email filling entire box evenly | Browser autofill on `/signup` |
| S2 | `autofill-dark` | Dark theme, autofilled Email filling entire box evenly | Browser autofill in dark theme |
| S2 | `error` | Light theme, invalid Email error with error edge kept | Submit invalid email on step 1 |
| S2 | `error-dark` | Dark theme, invalid Email error | Submit invalid email in dark theme |
| S2 | `pending` | Light theme, read-only Email and `Sending the code…` button | Email request in flight |
| S2 | `pending-dark` | Dark theme, pending state | Email request in flight in dark theme |
| S2 | `expired` | Light theme, expired-verification alert banner above Email | Return after 15-minute window expires |
| S2 | `expired-dark` | Dark theme, expired-verification alert banner | Expired window in dark theme |
| S2 | — (no prototype state) | Email-only step with the `This signup has ended.` alert above Email | Reload the password step after the enrollment ended |
| S2 | — (no prototype state) | Redirect to `/login` with the `This signup was already completed.` notice | Continue a signup that was already completed, while signed out |
| S3 | `default` | Light theme, 3 digits entered, gliding focus on box 4, Classic field-matching ring colors | Open `/verify` and type 3 digits |
| S3 | `dark` | Dark theme, 3 digits entered, Classic dark ring colors | Open `/verify` in dark theme |
| S3 | `rejected` | Light theme, rejected code rings in error rose, alert icon and message | Submit invalid 6-digit code |
| S3 | `rejected-dark` | Dark theme, rejected code rings and message | Submit invalid 6-digit code in dark theme |
| S3 | `verifying` | Light theme, 6 digits in verifying shimmer state | Submit 6 digits while request is pending |
| S3 | `success` | Light theme, boxes folded into Verified pill | Server accepts 6-digit code |
| S4 | `default` | Light theme, empty `Password` and `Confirm password` with `••••••••` placeholders, eye buttons and length hint | Advance from valid S3 code |
| S4 | `dark` | Dark theme, rest state | Advance from valid S3 code in dark theme |
| S4 | `autofill` | Light theme, autofilled `Password` and `Confirm password` filling entire box evenly | Browser autofill on final signup step |
| S4 | `autofill-dark` | Dark theme, autofilled password fields | Browser autofill in dark theme |
| S4 | `mismatch` | Light theme, mismatch error linked to `Confirm password` | Submit differing password values |
| S4 | `mismatch-dark` | Dark theme, mismatch error | Submit differing password values in dark theme |
| S4 | `password-error` | Light theme, rule error linked to `Password` while verification stays valid | Server or client password-rule failure |
| S4 | `password-error-dark` | Dark theme, password rule error | Password-rule failure in dark theme |
| S4 | `resumed` | Light theme, info notice with empty `Password` and `Confirm password` | Refresh same browser within 15 minutes of verification |
| S4 | `resumed-dark` | Dark theme, resumed state | Refresh in dark theme within 15 minutes |
| S4 | `pending` | Light theme, read-only fields and `Creating account…` button | Final account-creation request in flight |
| S4 | `pending-dark` | Dark theme, pending state | Final request in flight in dark theme |
| S5 | `default` | Light theme Settings with restored Classic controls, badges and kept buttons/chips | Open `/settings` in light theme |
| S5 | `dark` | Dark theme Settings with live Light/Dark/System switching | Open `/settings` in dark theme |
| S5 | `field-states` | Light theme matrix of TextField, TextAreaField and SelectField states | Interactive states across Settings/Product forms |
| S5 | `field-states-dark` | Dark theme matrix of the same field states | Interactive states in dark theme |
| S5 | `menus-tooltip` | Light theme dropdown menu (with danger item), profile menu and tooltip | Open product switcher, account menu or hover tooltip trigger |
| S5 | `menus-tooltip-dark` | Dark theme menus and inverted light tooltip pill (`#fafafa` bg, `#171717` ink) | Same overlays in dark theme |
| S5 | `empty-skeleton` | Light theme badge tones, Classic skeleton with sheen, empty state and kept hand-built components | Loading, empty and status views |
| S5 | `empty-skeleton-dark` | Dark theme badge tones, Classic skeleton with sheen (`#242428`), empty state and kept hand-built components | Loading, empty and status views in dark theme |
| S5 | `invite-default` | Light theme `Invite a friend` card with Classic read-only `Invite link` field (`#fafafa` fill, `#e6e6e8` edge) and trailing copy icon button inside the field (no separate button below) | Open `/settings` with invite link loaded |
| S5 | `invite-focused` | Light theme `Invite link` focused with full URL selected, keeping Classic read-only fill and edge plus 2 px keyboard ring | Tab or click `Invite link` |
| S5 | `invite-copy-focus` | Light theme with 2 px keyboard ring on the trailing `Copy invite link` icon button and tooltip open | Tab from `Invite link` to the copy icon button |
| S5 | `invite-copy-focus-dark` | Dark theme with 2 px keyboard ring on the trailing `Copy invite link` icon button and inverted tooltip open | Tab to the copy icon button in dark theme |
| S5 | `invite-copied` | Light theme with success check icon, `Copied` tooltip and no visible toast (visually hidden polite live region announces `Invite link copied.`) | Click or activate the copy icon button |
| S5 | `invite-copied-dark` | Dark theme with success check icon, `Copied` tooltip and no visible toast (visually hidden polite live region announces `Invite link copied.`) | Click or activate the copy icon button in dark theme |
| S5 | `invite-dark` | Dark theme `Invite a friend` card with Classic read-only dark field (`#151517` fill, `#2a2a2e` edge) and trailing copy icon button | Open `/settings` in dark theme |
| S6 | `default` | Light theme Feed preferences with all 5 sources checked and `70` `%` Classic numeric field | Open Feed preferences on `/feed` |
| S6 | `mixed` | Light theme with checked/unchecked source mix (`Reddit`, `Hacker News`, `X` checked) and `Select all` active | Uncheck one or more sources |
| S6 | `keyboard-focus` | Light theme with 2 px `var(--focus)` ring on `Reddit` checkbox and `Minimum match score` field | Tab through checkbox and score field |
| S6 | `invalid-score` | Light theme with invalid score `125`, error message and `Save changes` disabled | Enter value outside 0–100 or non-integer |
| S6 | `dark` | Dark theme Feed preferences with mixed sources and `70` `%` Classic field | Open Feed preferences in dark theme |
| S6 | `dark-invalid` | Dark theme Feed preferences with invalid score `125` and `Save changes` disabled | Enter invalid score in dark theme |

## Classic visual values

| Control | Property | Light (Classic) | Dark (Classic) | Exception kept |
| --- | --- | --- | --- | --- |
| Text field / Text area / Select | Rest edge | `#e6e6e8` | `#2a2a2e` | None |
| Text field / Text area / Select | Hover edge | `#d4d4d8` | `#3a3a40` | None |
| Text field / Text area / Select | Mouse focus edge | `#b4b4bb` (no ring) | `#4e4e55` (no ring) | Keyboard Tab adds 2 px `var(--focus)` ring |
| Text field / Text area / Select | Fill (rest / readonly) | `#ffffff` / `#fafafa` | `#19191b` / `#151517` | None |
| Text field / Text area / Select | Input font size | `13.5 px` fine / `16 px` coarse | `13.5 px` fine / `16 px` coarse | App font (`Inter`), `16 px` touch |
| Placeholder / Hint / Counter / Message | Text color | `var(--text-muted)` (`#6B6B6B`) | `var(--text-muted-dark)` (`#8F8F8F`) | Keeps ≥ 4.5:1 contrast |
| Error / Danger | Edge & wash | `var(--error)` / `var(--error-tint)` | `var(--error-dark)` / `var(--error-tint-dark)` | Functional colors kept |
| Badges | Shape & colors | Classic pill (`20 px` / `22 px`, `999 px` radius, `6 px` dot) | Classic pill | App status colors kept (`brand`, `closed`, `cooling`, `error`, `success`, `info`) |
| Email-code boxes | Rest / hover / filled edge / active ring | `#e6e6e8` / `#d4d4d8` / `#b4b4bb` / `#171717` (ink) | `#2a2a2e` / `#3a3a40` / `#4e4e55` / `#EDEDED` (ink) | 2 px `var(--focus)` ring only on keyboard (Tab) focus, not on screen open, click or tap; error/success/resend keep ≥ 4.5:1 functional colors; shimmer, shake and Verified fold unchanged |
| Tooltip | Surface / text | `#171717` / `#ffffff` | `#fafafa` / `#171717` | App font |
| Dropdown menu | Item height / row glow | `34 px` fine, `40 px` coarse / `#f4f4f5` | `34 px` fine, `40 px` coarse / `#26262a` | Danger item uses `var(--error)` / `var(--error-tint)` |
| Profile menu | Item height / tray | `36 px` / `#f0f0f0` | `36 px` / `#161618` | App font |
| Segmented control (md) | Height | `30 px` tray (`36 px` underline) fine; `40 px` coarse | Same | App font, `var(--text-muted)` for labels |
| Toggle group (md) | Height | `30 px` fine; `36 px` coarse | Same | App font |
| Skeleton | Fill & sheen | `#efefef`, sheen `rgba(255, 255, 255, 0.8)` | `#242428`, sheen `rgba(255, 255, 255, 0.05)` | Classic `::after` sweep; hidden under `prefers-reduced-motion: reduce` |
| Empty state | Frame / tile | `#fafafa` dashed `#e5e5e5` / `#ffffff` tile | `rgba(255,255,255,0.02)` / `#232326` tile | `var(--text-muted)` body text |
| Button, Chip, Notice, Toast, Tray | All | Unchanged | Unchanged | Out of scope |

## Interactions

- Hover field → edge transitions to Classic hover (`#d4d4d8` light / `#3a3a40` dark).
- Click field with mouse → edge transitions to Classic focus (`#b4b4bb` light / `#4e4e55` dark); 2 px focus ring does not appear.
- Focus field or control with Tab → 2 px solid `var(--focus)` ring with 2 px offset appears alongside Classic focus edge.
- Focus error field with mouse → keeps `var(--error)` edge and `var(--error-tint)` wash, never neutral focus grey.
- Focus error field with keyboard → keeps `var(--error)` edge and adds 2 px `var(--focus)` ring.
- Click disabled or read-only field → keeps Classic readonly/disabled fill and rest edge; no focus edge or ring appears.
- Browser autofill on email/password → inset `box-shadow` paints full input area in `--ui-tf-surface` with no blue rectangle, white gaps or edge shift.
- Switch Light/Dark/System in Settings → updates Classic light and dark colors immediately without reload, including email-code ring tokens.

## Responsive notes

- 1440: Auth screens center a 440 px card; Settings renders inside the 232 px sidebar + 720 px narrow page. Fine-pointer input text is 13.5 px; control heights follow Classic desktop values.
- 390: Auth card sits top-aligned with full-width fields; Settings uses 56 px top bar and bottom navigation. On coarse-pointer touch screens, input text is 16 px (no iOS zoom) and heights follow Classic registry heights without raising them to 44 px.

## Test hooks

| Screen | Role or label | `data-testid` |
| --- | --- | --- |
| S1 | `Email` textbox, `Password` textbox, `Sign in` button | `login-email`, `login-password`, `login-submit` |
| S2 | `Email` textbox, `Continue` button | `signup-email`, `signup-submit` |
| S3 | `Email code` numeric textbox | — |
| S4 | `Password` textbox, `Confirm password` textbox, `Create account` button | `signup-password`, `signup-confirm-password`, `signup-create-account` |
| S5 | `Current password`, `New password`, `Change password`, `Product name`, `Invite link`, `Copy invite link`, `Fact kind` | `settings-current-password`, `settings-new-password`, `settings-change-password`, `settings-product-name`, `settings-invite-link`, `settings-copy-invite` |
| S6 | `Sources` checkboxes, `Minimum match score` textbox, `Save changes` button | `pref-min-score`, `pref-save` |

## Components

| Component | Existing or new | Need (only for a new component) |
| --- | --- | --- |
| `TextField`, `PasswordField`, `TextAreaField`, `SelectField`, `SegmentedControl`, `Tabs`, `ToggleGroup`, `ThemeSwitch`, `DropdownMenu`, `ProfileMenu`, `Tooltip`, `Badge`, `ActivityBadge`, `Skeleton`, `EmptyState`, `OtpInput` | existing | |
| `Button`, `Chip`, `SuggestionChip`, `Notice`, toast, `Tray`, `AuthLayout`, `AppShell`, `SettingsSection`, `PageHeader` | existing | |

## Props contract

```ts
export type FieldPreviewState =
  | "rest"
  | "hover"
  | "mouse-focus"
  | "keyboard-focus"
  | "error-mouse-focus"
  | "error-keyboard-focus"
  | "autofill";

export type LoginClassicViewProps = {
  email: string;
  password: string;
  emailPreviewState?: FieldPreviewState;
  passwordPreviewState?: FieldPreviewState;
  forgotHref?: string;
  formError?: { title: string; text?: string };
  emailError?: string;
  passwordError?: string;
  pending?: boolean;
  onEmailChange?: (value: string) => void;
  onPasswordChange?: (value: string) => void;
  onSubmit?: () => void;
};

export type SignUpClassicViewProps = {
  email: string;
  emailPreviewState?: FieldPreviewState;
  formError?: { title: string; text?: string };
  emailError?: string;
  codeLength?: number;
  pending?: boolean;
  onEmailChange?: (value: string) => void;
  onSubmit?: () => void;
};

export type SignUpPasswordClassicViewProps = {
  email: string;
  password: string;
  confirmPassword: string;
  passwordPreviewState?: FieldPreviewState;
  confirmPreviewState?: FieldPreviewState;
  resumedNotice?: string;
  formError?: { title: string; text?: string };
  passwordError?: string;
  confirmError?: string;
  minPasswordLength?: number;
  pending?: boolean;
  onPasswordChange?: (value: string) => void;
  onConfirmChange?: (value: string) => void;
  onSubmit?: () => void;
};

export type VerifyCodeClassicViewProps = {
  email: string;
  code: string;
  status: OtpStatus;
  errorMessage?: string;
  resendIn?: number;
  length?: number;
  onResend?: () => void;
};

export type SettingsClassicMode =
  | "default"
  | "field-states"
  | "menus-tooltip"
  | "empty-skeleton"
  | "invite"
  | "invite-focused"
  | "invite-copy-focus"
  | "invite-copied";

export type FeedPreferencesSamplePost = {
  source: string;
  score: number;
};

export type FeedPreferencesClassicViewProps = {
  productName: string;
  sources: string[];
  selectedSources: string[];
  minimumScore: string;
  samplePosts: FeedPreferencesSamplePost[];
  focusedSource?: string;
  scorePreviewState?: FieldPreviewState;
  onSave?: (next: { minimum: number; sources: string[] }) => void;
  onClose?: () => void;
};

export type SettingsClassicViewProps = {
  mode: SettingsClassicMode;
  email: string;
  accountName: string;
  accountPlan: string;
  productName: string;
  theme: ThemeChoice;
  inviteLink: string;
  replyDraft: string;
  replyLimit: number;
  factKind: "supported" | "not_supported" | "limit";
  periodTab: "all" | "24h" | "7d" | "30d";
  onThemeChange?: (next: ThemeChoice) => void;
};
```

## Open questions

- None

## Revision log

| Round | Date | Owner feedback | Change made |
| --- | --- | --- | --- |
| 0 | 2026-12-21 | Initial design | First version |
| 1 | 2026-12-21 | Design Critic round 1: S4 overflow at 320/390 px, S1/S2 overflow at 320 px, static menu/tooltip markup, dark skeleton visibility | Constrained tabs, auth/field wrappers and inputs with `min-width: 0` / `max-width: 100%`; switched S4 `menus-tooltip` to interactive `DropdownMenu`, `ProfileMenuButton` and `Tooltip` adapters; rendered S4 skeleton on `var(--page)` surface keeping Classic fill |
| 2 | 2026-12-21 | Design Critic round 2: auth column widened to 1408 px at 1440 px; S4 `menus-tooltip` open tooltip consumed Escape ahead of the focused product menu | Removed `max-width: 100%` from `.auth-main`, `.auth-card` and `.form` while keeping `min-width: 0`; started `tipOpen` as `false` so only the product menu opens at start |
| 3 | 2026-12-21 | Owner review: Classic skeleton sheen with reduced-motion behavior; exact Classic dark skeleton fill `#242428` on real dark cards without extra demo surface; Classic coarse-pointer heights, Classic surface autofill fill and `.ui-tf`-matching OTP edge colours confirmed | Removed skeleton sheen suppression and `.classic-skeleton-surface` wrapper; updated Skeleton table and copy; marked all open questions resolved |
| 4 | 2026-12-21 | Owner review of S1 Login: title/description, generous header-to-field and field-to-button spacing across S1/S2/S3, email/password placeholders, eye-icon reveal button, footer text, and separate `forgot-link` state | Updated S1/S2/S3 auth copy and shared spacing (`h1` title, `4 px` title→description, `32 px` header→first field, `16 px` field→field, `24 px` last field→primary button); switched S1/S2 password field to vendored affectUI `TextField` `type="password"` eye icon with `••••••••` placeholder and `you@example.com` email placeholder; added S1 `forgot-link` and `forgot-link-dark` states (hidden by default) |
| 5 | 2026-12-22 | Owner review of S2 Signup: split signup into email-only step (`S2`), existing code step (`S3`), and final two-password step (`S4`) with confirm password, independent eye buttons, hint, mismatch/rule errors, resumed and expired states | Split `S2` to Email + Continue (added `pending`, `expired` states); added `SignUpPasswordClassicView` as `S4` (`default`, `autofill`, `mismatch`, `password-error`, `resumed`, `pending` in light/dark); moved Settings prototype key to `S5` unchanged; left `S1` and `S3` unchanged |
| 6 | 2026-12-22 | Owner review: auth headings (`Welcome back`, `Create your account`, `Check your email`, `Set your password`) too large; set to 22 px | Scoped `.eb-classic .classic-auth .auth-title` in `app/src/views/classic-look.css` to `font-size: 22px; line-height: 28px; font-weight: 500;` keeping semantic `h1`, letter-spacing, colour, description, labels and all spacings unchanged |
| 7 | 2026-12-22 | Owner scope addition: Settings `Invite link` as Classic read-only text field, Feed preferences source checkboxes with Classic look (native checkbox), and `Minimum match score` as Classic text field with `%` suffix; `S1`–`S4` approved and unchanged | Added `S5` `invite-default`, `invite-focused`, `invite-dark` states with full-URL select-on-focus; added `FeedPreferencesClassicView` as `S6` (`default`, `mixed`, `keyboard-focus`, `invalid-score`, `dark`, `dark-invalid`) with Classic-styled native checkboxes and affectUI `TextField` `%` suffix; left `S1`–`S4` unchanged |
| 8 | 2026-12-22 | Design Critic round 3 (S5/S6): missing 2 px keyboard ring on read-only Invite link, static match count preview on S6, missing `aria-describedby` on invalid score textbox | Restored keyboard-only 2 px focus ring on `[data-readonly]` while keeping read-only fill, rest edge and no-ring-on-click; computed S6 match count from `samplePosts`, `selectedSources` and `minimumScore`; linked S6 invalid score message via `aria-describedby`; left `S1`–`S4` unchanged |
| 9 | 2026-12-22 | Owner review of S6 Feed preferences: make score preset options (`Any`, `50%`, `70%`, `85%`, `95%`) the same height as the Minimum match score input | Set `.score-presets` in `app/src/views/classic-look.css` to `box-sizing: border-box; height: var(--control-input);` (36 px fine pointer) and `height: var(--control-md);` (40 px coarse pointer) to match `.ui-tf__box`; left `S1`–`S5` unchanged |
| 10 | 2026-12-22 | Owner review of S5 Invite link: move the Copy link button inside the text field with a copy icon; S6 approved and unchanged | Placed `.ui-tf__action` copy icon button (`aria-label="Copy invite link"`, `Tooltip`, `Copy`/`Check` icons, clipboard copy with success/fallback toasts) in `TextField`'s `trailing` slot via shared `InviteSection`; removed the separate button below; added `invite-copy-focus`, `invite-copy-focus-dark`, `invite-copied`, `invite-copied-dark` states; left `S1`–`S4` and `S6` unchanged |
| 11 | 2026-12-22 | Owner review of S5 Invite link: remove the toast notification on successful copy; keep the `Copied` tooltip, success icon and fallback message | Removed success toast from `InviteSection` and static toast from `invite-copied` / `invite-copied-dark`; kept visually hidden polite live region (`role="status" aria-live="polite"`) announcing `Invite link copied.` and kept fallback manual-copy toast + URL selection; left `S1`–`S4` and `S6` unchanged |
| 12 | 2026-12-22 | Owner decision: password minimum stays 8 characters; S4 hint must read `At least 8 characters.` | Updated `minPasswordLength` default in `ClassicAuthViews.tsx` and `signUpPasswordMocks` in `issue-340.mocks.ts` from `10` to `8`, updated S4 error copy to `Use at least 8 characters.`, updated S4 copy in `ui-spec.md`, kept `Status: Approved` and approval block, and re-captured S4 screenshots |
| 13 | 2026-12-22 | Owner decision: 8-character password minimum covers Settings `New password` hint as well | Updated `hint` on Settings `New password` in `ClassicSettingsView.tsx` from `At least 10 characters.` to `At least 8 characters.`, kept `Status: Approved` and approval block, and re-captured `S5` `default`/`dark` screenshots |
| 14 | 2026-12-22 | Owner decision during QA: the active email-code box shows the Classic ring in the theme's ink colour with no blue ring on screen open; the 2 px keyboard ring appears only on Tab focus | Corrected the `Email-code boxes` row in Classic visual values to match the approved S3 screenshots and criterion 11; kept `Status: Approved` and approval block |
| 15 | 2026-12-22 | QA round 4: S1 field error copy and signup messages | Replaced the S1 field error copy with the existing Login messages and added the ended-signup and completed-signup messages to the S2 copy and state tables; kept `Status: Approved` and approval block |

## Approval

- Approved on: 2026-12-22
- Screenshots: `docs/specs/features/issue-340/design/screens/`
