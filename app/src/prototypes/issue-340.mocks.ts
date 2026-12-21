import type { LoginClassicViewProps, SignUpClassicViewProps, VerifyCodeClassicViewProps } from "../views/ClassicAuthViews";
import type { SettingsClassicViewProps } from "../views/ClassicSettingsView";

export const loginMocks = {
  default: {
    email: "",
    password: "",
  } satisfies LoginClassicViewProps,
  filled: {
    email: "founder@example.com",
    password: "correct-horse-battery",
  } satisfies LoginClassicViewProps,
  error: {
    email: "founder@example.com",
    password: "wrong-password",
    formError: {
      title: "Wrong email or password.",
    },
    emailError: "Check the email address.",
    passwordError: "Check the password.",
    emailPreviewState: "error-mouse-focus",
    passwordPreviewState: "error-keyboard-focus",
  } satisfies LoginClassicViewProps,
};

export const signUpMocks = {
  default: {
    email: "",
    password: "",
    minPasswordLength: 10,
    codeLength: 6,
  } satisfies SignUpClassicViewProps,
  autofill: {
    email: "new.founder@example.com",
    password: "example-password-123",
    minPasswordLength: 10,
    codeLength: 6,
    emailPreviewState: "autofill",
    passwordPreviewState: "autofill",
  } satisfies SignUpClassicViewProps,
  error: {
    email: "not-an-email",
    password: "short",
    minPasswordLength: 10,
    codeLength: 6,
    emailError: "Enter a valid email address.",
    passwordError: "Use at least 10 characters.",
    emailPreviewState: "error-mouse-focus",
    passwordPreviewState: "error-keyboard-focus",
  } satisfies SignUpClassicViewProps,
};

export const verifyMocks = {
  default: {
    email: "founder@example.com",
    code: "482",
    status: "idle",
    resendIn: 24,
    length: 6,
  } satisfies VerifyCodeClassicViewProps,
  rejected: {
    email: "founder@example.com",
    code: "",
    status: "error",
    errorMessage: "That code didn't work.",
    resendIn: 0,
    length: 6,
  } satisfies VerifyCodeClassicViewProps,
  verifying: {
    email: "founder@example.com",
    code: "482913",
    status: "verifying",
    resendIn: 18,
    length: 6,
  } satisfies VerifyCodeClassicViewProps,
  success: {
    email: "founder@example.com",
    code: "482913",
    status: "success",
    resendIn: 18,
    length: 6,
  } satisfies VerifyCodeClassicViewProps,
};

export const settingsBaseMock: Omit<SettingsClassicViewProps, "mode" | "theme"> = {
  email: "founder@example.com",
  accountName: "Alex Lind",
  accountPlan: "Trial · 7 days left",
  productName: "ClearDesk",
  inviteLink: "https://earsburning.app/signup?ref=alex-cleardesk",
  replyDraft: "We built a small shared inbox for teams tired of juggling threads across channels.",
  replyLimit: 500,
  factKind: "supported",
  periodTab: "all",
};
