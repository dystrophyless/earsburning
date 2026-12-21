# UI spec for #340: affectUI Classic registry look

Status: Approved

## Screens

| ID | Route | Layout | Purpose | Prototype key |
| --- | --- | --- | --- | --- |
| S1 | `/login` | `AuthLayout` centered card | Sign-in form showing Classic field edges, hover, mouse focus, keyboard focus, full-box autofill and error focus states | `S1` |
| S2 | `/signup` | `AuthLayout` centered card | Sign-up form showing Classic fields, password hint, autofill and inline validation errors | `S2` |
| S3 | `/verify` | `AuthLayout` centered card | Six-box email-code step using Classic field-matching ring colors, verifying shimmer, rejected-code state and Verified fold | `S3` |
| S4 | `/settings` | `AppShell` narrow page with `SettingsSection` trays | Settings controls (fields, text area, select, segmented control, toggle group, badges) plus dropdown menu, profile menu, tooltip, skeleton, empty state and kept hand-built controls | `S4` |

## Layout regions

### S1 Login

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `Notice`, `TextField`, `PasswordField`, `Button` | Logo, heading, optional alert, Email field, Password field with Show/Hide toggle, primary Sign in button, footer link |

### S2 Sign up

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `Notice`, `TextField`, `PasswordField`, `Button` | Logo, heading, 6-digit code lead, Email field, Password field with length hint, primary Continue button, footer link |

### S3 Email code

| Region | Components | Content |
| --- | --- | --- |
| Auth card | `AuthLayout`, `OtpInput` | Logo, heading, recipient email with Use another email link, six numeric OTP boxes with gliding focus, error message, Resend control |

### S4 Settings

| Region | Components | Content |
| --- | --- | --- |
| Frame | `AppShell`, `PageHeader` | Sidebar with logo, product switcher, navigation and profile footer on desktop; top bar and bottom tabs below 900 px |
| Account | `SettingsSection`, `ActivityBadge`, `Badge` | Email fact and status badges (`Still active`, `Going quiet`, `Closed`, `Planned · stage 2`) |
| Password | `SettingsSection`, `PasswordField`, `Button` | Current password, new password with hint, primary Change password button |
| Appearance | `SettingsSection`, `ThemeSwitch`, `SegmentedControl` | Light/Dark/System toggle group and Density segmented control |
| Preferences | `SettingsSection`, `Tabs`, `TextField`, `SelectField`, `TextAreaField`, `ToggleGroup`, `Chip`, `SuggestionChip` | Period tabs (underline segmented control), product name, fact kind select, reply note text area with counter, source button toggle group, kept chips |
| Invite & Sign out | `SettingsSection`, `TextField`, `Button` | Read-only invite link field, Copy invite link secondary button, Sign out button |
| Field states state | `SettingsSection`, `TextField`, `TextAreaField`, `SelectField` | Rest, hover, mouse focus, keyboard focus, error with mouse focus, error with keyboard focus, disabled, read-only and autofill states |
| Menus & tooltip state | `SettingsSection`, `DropdownMenu`, `ProfileMenuButton`, `Tooltip` | Interactive product switcher menu (radio check, separator, danger item), account profile menu, tooltip with shortcut chip |
| Empty & skeleton state | `SettingsSection`, `Badge`, `ActivityBadge`, `Skeleton`, `EmptyState`, `Button`, `Chip`, `SuggestionChip`, `Notice`, toast | All badge tones, Classic skeleton lines with sheen, empty state card, kept hand-built components |

## Copy

| Screen | Element | Exact text |
| --- | --- | --- |
| S1 | Title | `Sign in to earsburning` |
| S1 | Fields | `Email`, `Password`, `Show` / `Hide` |
| S1 | Primary button | `Sign in` (`Signing in…` while pending) |
| S1 | Server error | `Wrong email or password.` |
| S1 | Field errors | `Check the email address.`, `Check the password.` |
| S1 | Footer | `New here? Create an account` |
| S2 | Title | `Create your account` |
| S2 | Lead | `We send a 6-digit code to your email to confirm it.` |
| S2 | Password hint | `At least 10 characters.` |
| S2 | Primary button | `Continue` (`Sending the code…` while pending) |
| S2 | Field errors | `Enter a valid email address.`, `Use at least 10 characters.` |
| S2 | Footer | `Already have an account? Sign in` |
| S3 | Title | `Check your email` |
| S3 | Lead | `Enter the 6-digit code we sent to founder@example.com. Use another email` |
| S3 | Rejected code message | `That code didn't work.` |
| S3 | Success label | `Verified` |
| S4 | Title | `Settings` |
| S4 | Sections | `Account`, `Password`, `Appearance`, `Preferences`, `Invite a friend`, `Sign out` |
| S4 | Appearance controls | `Theme` (`Light`, `Dark`, `System`), `Density` (`Comfortable`, `Compact`) |
| S4 | Status badges | `Still active`, `New reply today`, `Going quiet`, `Closed`, `Planned · stage 2`, `Posted`, `Posting failed`, `Changed`, `Neutral` |
| S4 | Menu items | `Products`, `ClearDesk`, `NoteDesk`, `Add product`, `Remove product`, `Billing`, `Settings`, `Sign out` |
| S4 | Tooltip | `Copy invite link` + `C` |
| S4 | Empty state | `No posts matched in the last 30 days.` / `Try adding another phrase a buyer would write.` / `Edit search phrases` |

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
| S2 | `default` | Light theme, rest state with password hint | Open `/signup` in light theme |
| S2 | `dark` | Dark theme, rest state with password hint | Open `/signup` in dark theme |
| S2 | `autofill` | Light theme, autofilled Email and Password filling entire box | Browser autofill on `/signup` |
| S2 | `autofill-dark` | Dark theme, autofilled Email and Password filling entire box | Browser autofill in dark theme |
| S2 | `error` | Light theme, invalid Email and short Password with errors replacing hints | Submit invalid `/signup` form |
| S2 | `error-dark` | Dark theme, same validation errors | Submit invalid `/signup` in dark theme |
| S3 | `default` | Light theme, 3 digits entered, gliding focus on box 4, Classic field-matching ring colors | Open `/verify` and type 3 digits |
| S3 | `dark` | Dark theme, 3 digits entered, Classic dark ring colors | Open `/verify` in dark theme |
| S3 | `rejected` | Light theme, rejected code rings in error rose, alert icon and message | Submit invalid 6-digit code |
| S3 | `rejected-dark` | Dark theme, rejected code rings and message | Submit invalid 6-digit code in dark theme |
| S3 | `verifying` | Light theme, 6 digits in verifying shimmer state | Submit 6 digits while request is pending |
| S3 | `success` | Light theme, boxes folded into Verified pill | Server accepts 6-digit code |
| S4 | `default` | Light theme Settings with restored Classic controls, badges and kept buttons/chips | Open `/settings` in light theme |
| S4 | `dark` | Dark theme Settings with live Light/Dark/System switching | Open `/settings` in dark theme |
| S4 | `field-states` | Light theme matrix of TextField, TextAreaField and SelectField states | Interactive states across Settings/Product forms |
| S4 | `field-states-dark` | Dark theme matrix of the same field states | Interactive states in dark theme |
| S4 | `menus-tooltip` | Light theme dropdown menu (with danger item), profile menu and tooltip | Open product switcher, account menu or hover tooltip trigger |
| S4 | `menus-tooltip-dark` | Dark theme menus and inverted light tooltip pill (`#fafafa` bg, `#171717` ink) | Same overlays in dark theme |
| S4 | `empty-skeleton` | Light theme badge tones, Classic skeleton with sheen, empty state and kept hand-built components | Loading, empty and status views |
| S4 | `empty-skeleton-dark` | Dark theme badge tones, Classic skeleton with sheen (`#242428`), empty state and kept hand-built components | Loading, empty and status views in dark theme |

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
| Email-code boxes | Rest / active ring | Matches Classic field (`#e6e6e8` / `#b4b4bb`) | Matches Classic dark field (`#2a2a2e` / `#4e4e55`) | Error/success/resend keep ≥ 4.5:1 functional colors; shimmer, shake and Verified fold unchanged |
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
| S2 | `Email` textbox, `Password` textbox, `Continue` button | `signup-email`, `signup-password`, `signup-submit` |
| S3 | `Email code` numeric textbox | — |
| S4 | `Current password`, `New password`, `Change password`, `Product name`, `Invite link`, `Fact kind` | `settings-current-password`, `settings-new-password`, `settings-change-password`, `settings-product-name`, `settings-invite-link` |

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
  password: string;
  emailPreviewState?: FieldPreviewState;
  passwordPreviewState?: FieldPreviewState;
  formError?: { title: string; text?: string };
  emailError?: string;
  passwordError?: string;
  minPasswordLength?: number;
  codeLength?: number;
  pending?: boolean;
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

export type SettingsClassicMode = "default" | "field-states" | "menus-tooltip" | "empty-skeleton";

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

## Approval

- Approved on: 2026-12-21, by the owner in chat, after Design Critic round 2 (PASS WITH NOTES) and owner revision round 3
- Screenshots: `docs/specs/features/issue-340/design/screens/`
