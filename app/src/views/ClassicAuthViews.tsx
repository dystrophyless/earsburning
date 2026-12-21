import { useEffect, useId, useState, type ReactNode } from "react";
import { AuthLayout, Button, Icon, Notice, OtpInput, type OtpStatus } from "@ds";
import { TextField as AffectTextField } from "@ds/ui/affect/text-field";
import "./classic-look.css";

export type FieldPreviewState =
  | "rest"
  | "hover"
  | "mouse-focus"
  | "keyboard-focus"
  | "error-mouse-focus"
  | "error-keyboard-focus"
  | "autofill";

function FieldErrorLine({ text }: { text: string }) {
  return (
    <span className="field-error">
      <Icon name="alert" size={12} />
      {text}
    </span>
  );
}

function ClassicPasswordField({
  label,
  name,
  autoComplete,
  placeholder = "••••••••",
  readOnly,
  hint,
  value,
  error,
  forgotHref,
  testId,
  onChange,
}: {
  label: string;
  name: string;
  autoComplete: string;
  placeholder?: string;
  readOnly?: boolean;
  hint?: ReactNode;
  value: string;
  error?: string;
  forgotHref?: string;
  testId?: string;
  onChange: (value: string) => void;
}) {
  const autoId = useId();
  const fieldId = `${autoId}-pw`;
  const labelId = `${autoId}-label`;

  const field = (
    <AffectTextField
      id={fieldId}
      type="password"
      name={name}
      autoComplete={autoComplete}
      placeholder={placeholder}
      spellCheck={false}
      autoCapitalize="off"
      readOnly={readOnly}
      label={forgotHref ? undefined : label}
      aria-labelledby={forgotHref ? labelId : undefined}
      hint={hint}
      value={value}
      error={error ? <FieldErrorLine text={error} /> : undefined}
      data-testid={testId}
      onChange={(e) => onChange(e.target.value)}
    />
  );

  if (!forgotHref) return field;

  return (
    <div className="classic-auth-pw-field">
      <div className="classic-auth-pw-row">
        <label className="ui-tf__label" id={labelId} htmlFor={fieldId}>
          {label}
        </label>
        <a className="link hit t-meta" href={forgotHref} data-testid="login-forgot-link">
          Forgot password?
        </a>
      </div>
      {field}
    </div>
  );
}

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

export function LoginClassicView({
  email: initialEmail,
  password: initialPassword,
  emailPreviewState = "rest",
  passwordPreviewState = "rest",
  forgotHref,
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
    <div className="eb-classic classic-auth">
      <AuthLayout
        title="Welcome back"
        lead={<p className="t-body">Sign in to your account</p>}
        footer={
          <>
            Don&apos;t have an account?{" "}
            <a className="link hit" href="/signup">
              Sign up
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
            <AffectTextField
              label="Email"
              type="email"
              name="email"
              autoComplete="email"
              inputMode="email"
              autoCapitalize="off"
              spellCheck={false}
              readOnly={pending}
              placeholder="you@example.com"
              value={email}
              error={emailError ? <FieldErrorLine text={emailError} /> : undefined}
              data-testid="login-email"
              onChange={(e) => {
                setEmail(e.target.value);
                onEmailChange?.(e.target.value);
              }}
            />
          </PreviewWrap>
          <PreviewWrap state={passwordPreviewState}>
            <ClassicPasswordField
              label="Password"
              name="password"
              autoComplete="current-password"
              readOnly={pending}
              value={password}
              error={passwordError}
              forgotHref={forgotHref}
              testId="login-password"
              onChange={(value) => {
                setPassword(value);
                onPasswordChange?.(value);
              }}
            />
          </PreviewWrap>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            block
            loading={pending}
            className="classic-auth-submit"
            data-testid="login-submit"
          >
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </AuthLayout>
    </div>
  );
}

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

export function SignUpClassicView({
  email: initialEmail,
  emailPreviewState = "rest",
  formError,
  emailError,
  codeLength = 6,
  pending = false,
  onEmailChange,
  onSubmit,
}: SignUpClassicViewProps) {
  const [email, setEmail] = useState(initialEmail);

  return (
    <div className="eb-classic classic-auth">
      <AuthLayout
        title="Create your account"
        lead={<p className="t-body">We send a {codeLength}-digit code to confirm your email</p>}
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
            <AffectTextField
              label="Email"
              type="email"
              name="email"
              autoComplete="email"
              inputMode="email"
              autoCapitalize="off"
              spellCheck={false}
              readOnly={pending}
              placeholder="you@example.com"
              value={email}
              error={emailError ? <FieldErrorLine text={emailError} /> : undefined}
              data-testid="signup-email"
              onChange={(e) => {
                setEmail(e.target.value);
                onEmailChange?.(e.target.value);
              }}
            />
          </PreviewWrap>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            block
            loading={pending}
            className="classic-auth-submit"
            data-testid="signup-submit"
          >
            {pending ? "Sending the code…" : "Continue"}
          </Button>
        </form>
      </AuthLayout>
    </div>
  );
}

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

export function SignUpPasswordClassicView({
  email,
  password: initialPassword,
  confirmPassword: initialConfirm,
  passwordPreviewState = "rest",
  confirmPreviewState = "rest",
  resumedNotice,
  formError,
  passwordError,
  confirmError,
  minPasswordLength = 10,
  pending = false,
  onPasswordChange,
  onConfirmChange,
  onSubmit,
}: SignUpPasswordClassicViewProps) {
  const [password, setPassword] = useState(initialPassword);
  const [confirmPassword, setConfirmPassword] = useState(initialConfirm);

  return (
    <div className="eb-classic classic-auth">
      <AuthLayout
        title="Set your password"
        lead={
          <p className="t-body">
            Email confirmed for <strong className="auth-email">{email}</strong>
          </p>
        }
        footer={
          <>
            Wrong email?{" "}
            <a className="link hit" href="/signup">
              Use another email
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
          {resumedNotice && (
            <Notice tone="info" role="status">
              {resumedNotice}
            </Notice>
          )}
          <PreviewWrap state={passwordPreviewState}>
            <ClassicPasswordField
              label="Password"
              name="new-password"
              autoComplete="new-password"
              readOnly={pending}
              hint={`At least ${minPasswordLength} characters.`}
              value={password}
              error={passwordError}
              testId="signup-password"
              onChange={(value) => {
                setPassword(value);
                onPasswordChange?.(value);
              }}
            />
          </PreviewWrap>
          <PreviewWrap state={confirmPreviewState}>
            <ClassicPasswordField
              label="Confirm password"
              name="confirm-password"
              autoComplete="new-password"
              readOnly={pending}
              value={confirmPassword}
              error={confirmError}
              testId="signup-confirm-password"
              onChange={(value) => {
                setConfirmPassword(value);
                onConfirmChange?.(value);
              }}
            />
          </PreviewWrap>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            block
            loading={pending}
            className="classic-auth-submit"
            data-testid="signup-create-account"
          >
            {pending ? "Creating account…" : "Create account"}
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
    <div className="eb-classic classic-auth">
      <AuthLayout
        title="Check your email"
        lead={
          <p className="t-body">
            Enter the {length}-digit code sent to <strong className="auth-email">{email}</strong>
          </p>
        }
        footer={
          <>
            Wrong email?{" "}
            <a className="link hit" href="/signup">
              Use another email
            </a>
          </>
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
