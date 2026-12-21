import { useEffect, useState, type ReactNode } from "react";
import { AuthLayout, Button, Notice, OtpInput, PasswordField, TextField, type OtpStatus } from "@ds";
import "./classic-look.css";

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

export function LoginClassicView({
  email: initialEmail,
  password: initialPassword,
  emailPreviewState = "rest",
  passwordPreviewState = "rest",
  formError,
  emailError,
  passwordError,
  pending = false,
  onEmailChange,
  onPasswordChange,
  onSubmit,
}: LoginClassicViewProps) {
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState(initialPassword);

  return (
    <div className="eb-classic">
      <AuthLayout
        title="Sign in to earsburning"
        footer={
          <>
            New here?{" "}
            <a className="link hit" href="/signup">
              Create an account
            </a>
          </>
        }
      >
        <form
          className="form"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit?.();
          }}
        >
          {formError && (
            <Notice tone="error" title={formError.title} role="alert">
              {formError.text}
            </Notice>
          )}
          <PreviewWrap state={emailPreviewState}>
            <TextField
              label="Email"
              type="email"
              name="email"
              autoComplete="email"
              inputMode="email"
              autoCapitalize="off"
              spellCheck={false}
              readOnly={pending}
              placeholder="you@company.com"
              value={email}
              error={emailError}
              data-testid="login-email"
              onChange={(e) => {
                setEmail(e.target.value);
                onEmailChange?.(e.target.value);
              }}
            />
          </PreviewWrap>
          <PreviewWrap state={passwordPreviewState}>
            <PasswordField
              label="Password"
              name="password"
              autoComplete="current-password"
              readOnly={pending}
              value={password}
              error={passwordError}
              data-testid="login-password"
              onChange={(e) => {
                setPassword(e.target.value);
                onPasswordChange?.(e.target.value);
              }}
            />
          </PreviewWrap>
          <Button type="submit" variant="primary" size="lg" block loading={pending} data-testid="login-submit">
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </AuthLayout>
    </div>
  );
}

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

export function SignUpClassicView({
  email: initialEmail,
  password: initialPassword,
  emailPreviewState = "rest",
  passwordPreviewState = "rest",
  formError,
  emailError,
  passwordError,
  minPasswordLength = 10,
  codeLength = 6,
  pending = false,
  onSubmit,
}: SignUpClassicViewProps) {
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState(initialPassword);

  return (
    <div className="eb-classic">
      <AuthLayout
        title="Create your account"
        lead={<p className="t-body">We send a {codeLength}-digit code to your email to confirm it.</p>}
        footer={
          <>
            Already have an account?{" "}
            <a className="link hit" href="/login">
              Sign in
            </a>
          </>
        }
      >
        <form
          className="form"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit?.();
          }}
        >
          {formError && (
            <Notice tone="error" title={formError.title} role="alert">
              {formError.text}
            </Notice>
          )}
          <PreviewWrap state={emailPreviewState}>
            <TextField
              label="Email"
              type="email"
              name="email"
              autoComplete="email"
              inputMode="email"
              autoCapitalize="off"
              spellCheck={false}
              readOnly={pending}
              placeholder="you@company.com"
              value={email}
              error={emailError}
              data-testid="signup-email"
              onChange={(e) => setEmail(e.target.value)}
            />
          </PreviewWrap>
          <PreviewWrap state={passwordPreviewState}>
            <PasswordField
              label="Password"
              name="new-password"
              autoComplete="new-password"
              readOnly={pending}
              hint={`At least ${minPasswordLength} characters.`}
              value={password}
              error={passwordError}
              data-testid="signup-password"
              onChange={(e) => setPassword(e.target.value)}
            />
          </PreviewWrap>
          <Button type="submit" variant="primary" size="lg" block loading={pending} data-testid="signup-submit">
            {pending ? "Sending the code…" : "Continue"}
          </Button>
        </form>
      </AuthLayout>
    </div>
  );
}

export type VerifyCodeClassicViewProps = {
  email: string;
  code: string;
  status: OtpStatus;
  errorMessage?: string;
  resendIn?: number;
  length?: number;
  onResend?: () => void;
};

export function VerifyCodeClassicView({
  email,
  code: initialCode,
  status,
  errorMessage = "That code didn't work.",
  resendIn = 30,
  length = 6,
  onResend,
}: VerifyCodeClassicViewProps) {
  const [code, setCode] = useState(initialCode);
  const [activeStatus, setActiveStatus] = useState<OtpStatus>(status === "error" ? "verifying" : status);

  useEffect(() => {
    if (status === "error") {
      setActiveStatus("error");
    } else {
      setActiveStatus(status);
    }
  }, [status]);

  return (
    <div className="eb-classic">
      <AuthLayout
        title="Check your email"
        lead={
          <p className="t-body">
            Enter the {length}-digit code we sent to <strong className="auth-email">{email}</strong>.{" "}
            <a className="link hit" href="/signup">
              Use another email
            </a>
          </p>
        }
      >
        <form
          className="form"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
          }}
        >
          <OtpInput
            length={length}
            align="center"
            label="Email code"
            value={code}
            onChange={setCode}
            status={activeStatus}
            errorMessage={errorMessage}
            clearOnError={false}
            onResend={onResend ?? (() => {})}
            resendIn={resendIn}
          />
        </form>
      </AuthLayout>
    </div>
  );
}

function PreviewWrap({ state, children }: { state: FieldPreviewState; children: ReactNode }) {
  if (state === "rest") return <>{children}</>;
  return <div data-preview-state={state}>{children}</div>;
}
