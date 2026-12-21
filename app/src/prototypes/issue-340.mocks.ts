import type {
  LoginClassicViewProps,
  SignUpClassicViewProps,
  SignUpPasswordClassicViewProps,
  VerifyCodeClassicViewProps,
} from "../views/ClassicAuthViews";
import type { SettingsClassicViewProps } from "../views/ClassicSettingsView";
import type { FeedPreferencesClassicViewProps } from "../views/FeedPreferencesClassicView";

export const loginMocks = {
  default: {
    email: "",
    password: "",
  } satisfies LoginClassicViewProps,
  filled: {
    email: "founder@example.com",
    password: "correct-horse-battery",
  } satisfies LoginClassicViewProps,
  forgotLink: {
    email: "",
    password: "",
    forgotHref: "/forgot-password",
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
    codeLength: 6,
  } satisfies SignUpClassicViewProps,
  autofill: {
    email: "new.founder@example.com",
    codeLength: 6,
    emailPreviewState: "autofill",
  } satisfies SignUpClassicViewProps,
  error: {
    email: "not-an-email",
    codeLength: 6,
    emailError: "Enter a valid email address.",
    emailPreviewState: "error-mouse-focus",
  } satisfies SignUpClassicViewProps,
  pending: {
    email: "new.founder@example.com",
    codeLength: 6,
    pending: true,
  } satisfies SignUpClassicViewProps,
  expired: {
    email: "",
    codeLength: 6,
    formError: {
      title: "Your email verification expired.",
      text: "Enter your email to request a new code.",
    },
  } satisfies SignUpClassicViewProps,
};

export const signUpPasswordMocks = {
  default: {
    email: "founder@example.com",
    password: "",
    confirmPassword: "",
    minPasswordLength: 10,
  } satisfies SignUpPasswordClassicViewProps,
  autofill: {
    email: "founder@example.com",
    password: "example-password-123",
    confirmPassword: "example-password-123",
    minPasswordLength: 10,
    passwordPreviewState: "autofill",
    confirmPreviewState: "autofill",
  } satisfies SignUpPasswordClassicViewProps,
  mismatch: {
    email: "founder@example.com",
    password: "correct-horse-battery",
    confirmPassword: "correct-horse-batter",
    minPasswordLength: 10,
    confirmError: "Passwords don't match.",
    confirmPreviewState: "error-keyboard-focus",
  } satisfies SignUpPasswordClassicViewProps,
  passwordError: {
    email: "founder@example.com",
    password: "short",
    confirmPassword: "short",
    minPasswordLength: 10,
    passwordError: "Use at least 10 characters.",
    passwordPreviewState: "error-mouse-focus",
  } satisfies SignUpPasswordClassicViewProps,
  resumed: {
    email: "founder@example.com",
    password: "",
    confirmPassword: "",
    minPasswordLength: 10,
    resumedNotice: "Verification is active for this browser. Choose a password to finish.",
  } satisfies SignUpPasswordClassicViewProps,
  pending: {
    email: "founder@example.com",
    password: "correct-horse-battery",
    confirmPassword: "correct-horse-battery",
    minPasswordLength: 10,
    pending: true,
  } satisfies SignUpPasswordClassicViewProps,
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

const prefSources = ["Reddit", "Hacker News", "Threads", "Bluesky", "X"];

const prefSamplePosts = [
  { source: "Reddit", score: 92 },
  { source: "Reddit", score: 78 },
  { source: "Reddit", score: 45 },
  { source: "Hacker News", score: 86 },
  { source: "Hacker News", score: 62 },
  { source: "Threads", score: 81 },
  { source: "Threads", score: 54 },
  { source: "Bluesky", score: 74 },
  { source: "X", score: 88 },
];

export const feedPreferencesMocks = {
  default: {
    productName: "ClearDesk",
    sources: prefSources,
    selectedSources: prefSources,
    minimumScore: "70",
    samplePosts: prefSamplePosts,
  } satisfies FeedPreferencesClassicViewProps,
  mixed: {
    productName: "ClearDesk",
    sources: prefSources,
    selectedSources: ["Reddit", "Hacker News", "X"],
    minimumScore: "70",
    samplePosts: prefSamplePosts,
  } satisfies FeedPreferencesClassicViewProps,
  keyboardFocus: {
    productName: "ClearDesk",
    sources: prefSources,
    selectedSources: ["Reddit", "Hacker News", "X"],
    minimumScore: "70",
    samplePosts: prefSamplePosts,
    focusedSource: "Reddit",
    scorePreviewState: "keyboard-focus",
  } satisfies FeedPreferencesClassicViewProps,
  invalidScore: {
    productName: "ClearDesk",
    sources: prefSources,
    selectedSources: ["Reddit", "Hacker News", "X"],
    minimumScore: "125",
    samplePosts: prefSamplePosts,
  } satisfies FeedPreferencesClassicViewProps,
};
