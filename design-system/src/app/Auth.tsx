import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button, Notice, OtpInput, TextField, useFeedback } from "../ui";
import { FormError, toFailure, useFocusFirstError } from "./form";
import { AppLink } from "./link";
import { useLandmarks } from "./scope";
import {
  CODE_LENGTH,
  PASSWORD_MIN,
  validateSignIn,
  validateSignUp,
  validateSignUpEmail,
  validateSignUpPassword,
  type Errors,
  type SignInField,
  type SignUpEmailField,
  type SignUpPasswordField,
} from "./validate";

/** A failure the server reported. `title` is the short headline, `text` says what to do. */
export interface FormFailure { title: string; text?: string; kind?: "code" }

/**
 * Centered card for signed-out screens: logo, one h1, the form. No sidebar,
 * no illustration.
 */
export function AuthLayout({ title, lead, children, footer }: { title: string; lead?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const Main = useLandmarks() ? "main" : "div";
  return (
    <div className="auth">
      <Main className="auth-main" tabIndex={-1}>
        <span className="logo auth-logo" role="img" aria-label="earsburning" />
        <div className="auth-card">
          <h1 className="t-h3 auth-title">{title}</h1>
          {lead && <div className="auth-lead">{lead}</div>}
          {children}
        </div>
        {footer && <p className="auth-footer t-body">{footer}</p>}
      </Main>
    </div>
  );
}

export interface SignInValues { email: string; password: string }

export function SignInForm({ onSubmit, pending, error, defaultEmail = "", signUpHref = "/sign-up", forgotHref }: {
  onSubmit: (values: SignInValues) => void;
  pending?: boolean;
  /** Server failure, e.g. wrong email or password, too many attempts. */
  error?: FormFailure;
  defaultEmail?: string;
  signUpHref?: string;
  /** Omit while password reset does not exist; the link is then not shown. */
  forgotHref?: string;
}) {
  const [email, setEmail] = useState(defaultEmail);
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors<SignInField>>({});
  const [attempt, setAttempt] = useState(0);
  const field = useFocusFirstError(errors, attempt, ["email", "password"]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const next = validateSignIn({ email, password });
    setErrors(next);
    setAttempt((n) => n + 1);
    if (Object.keys(next).length === 0) onSubmit({ email: email.trim(), password });
  };
  return (
    <AuthLayout
      title="Welcome back"
      lead={<p className="t-body">Sign in to your account</p>}
      footer={<>Don&apos;t have an account? <AppLink className="link hit" href={signUpHref}>Sign up</AppLink></>}
    >
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        <TextField
          ref={field("email")}
          readOnly={pending}
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          autoCapitalize="off"
          spellCheck={false}
          placeholder="you@example.com"
          value={email}
          error={errors.email}
          data-testid="login-email"
          onChange={(e) => { setEmail(e.target.value); clear(setErrors, "email"); }}
        />
        <TextField
          ref={field("password")}
          readOnly={pending}
          label="Password"
          type="password"
          reveal
          name="password"
          autoComplete="current-password"
          spellCheck={false}
          autoCapitalize="off"
          placeholder="••••••••"
          labelAction={forgotHref ? <AppLink className="link hit t-meta" href={forgotHref} data-testid="login-forgot-link">Forgot password?</AppLink> : undefined}
          value={password}
          error={errors.password}
          data-testid="login-password"
          onChange={(e) => { setPassword(e.target.value); clear(setErrors, "password"); }}
        />
        <Button type="submit" variant="primary" size="lg" block loading={pending} className="auth-submit" data-testid="login-submit">
          {pending ? "Signing in…" : "Sign in"}
        </Button>
      </form>
    </AuthLayout>
  );
}

export interface SignUpEmailValues { email: string }

/** Email-first signup step 1 (S2): Email input only, sends a 6-digit code. */
export function SignUpEmailForm({
  onSubmit,
  pending,
  error,
  notice,
  defaultEmail = "",
  signInHref = "/sign-in",
  codeLength = CODE_LENGTH,
}: {
  onSubmit: (values: SignUpEmailValues) => void;
  pending?: boolean;
  /** Server failure, e.g. rate limit or delivery error. */
  error?: FormFailure;
  /** Alert above the field, e.g. expired email verification. */
  notice?: FormFailure;
  defaultEmail?: string;
  signInHref?: string;
  codeLength?: number;
}) {
  const [email, setEmail] = useState(defaultEmail);
  const [errors, setErrors] = useState<Errors<SignUpEmailField>>({});
  const [attempt, setAttempt] = useState(0);
  const field = useFocusFirstError(errors, attempt, ["email"]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const next = validateSignUpEmail({ email });
    setErrors(next);
    setAttempt((n) => n + 1);
    if (Object.keys(next).length === 0) onSubmit({ email: email.trim() });
  };
  return (
    <AuthLayout
      title="Create your account"
      lead={<p className="t-body">We send a {codeLength}-digit code to confirm your email</p>}
      footer={<>Already have an account? <AppLink className="link hit" href={signInHref}>Sign in</AppLink></>}
    >
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        {notice && (
          <Notice tone="error" role="alert" title={notice.title}>
            {notice.text}
          </Notice>
        )}
        <TextField
          ref={field("email")}
          readOnly={pending}
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          autoCapitalize="off"
          spellCheck={false}
          placeholder="you@example.com"
          value={email}
          error={errors.email}
          data-testid="signup-email"
          onChange={(e) => { setEmail(e.target.value); clear(setErrors, "email"); }}
        />
        <Button type="submit" variant="primary" size="lg" block loading={pending} className="auth-submit" data-testid="signup-submit">
          {pending ? "Sending the code…" : "Continue"}
        </Button>
      </form>
    </AuthLayout>
  );
}

export interface SignUpPasswordValues { password: string }

/** Email-first signup final step (S4): Password and Confirm password. Only the password is submitted. */
export function SignUpPasswordForm({
  email,
  onSubmit,
  onChangeEmail,
  pending,
  error,
  fieldError,
  resumedNotice,
  minPasswordLength = PASSWORD_MIN,
  changeEmailHref = "/sign-up",
  resetKey,
}: {
  /** Confirmed email bound to the active enrollment. */
  email: string;
  /** Called with only the chosen password; confirmation is never transmitted. */
  onSubmit: (values: SignUpPasswordValues) => void;
  /** Optional handler for "Use another email". */
  onChangeEmail?: () => void;
  pending?: boolean;
  /** Form-level server failure. */
  error?: FormFailure;
  /** Field-level server error linked to Password. */
  fieldError?: string;
  /** Info notice shown when resuming a verified enrollment. */
  resumedNotice?: string;
  minPasswordLength?: number;
  changeEmailHref?: string;
  /** Changing this clears both password fields (e.g. enrollment change). */
  resetKey?: string | number;
}) {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errors, setErrors] = useState<Errors<SignUpPasswordField>>({});
  const [fieldErrorHidden, setFieldErrorHidden] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const field = useFocusFirstError(errors, attempt, ["password", "confirmPassword"]);

  useEffect(() => {
    setFieldErrorHidden(false);
  }, [fieldError]);

  useEffect(() => {
    setPassword("");
    setConfirmPassword("");
    setErrors({});
    setFieldErrorHidden(false);
  }, [resetKey, email]);

  const shownPasswordError = errors.password ?? (fieldError && !fieldErrorHidden ? fieldError : undefined);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const next = validateSignUpPassword({ password, confirmPassword }, minPasswordLength);
    setErrors(next);
    setAttempt((n) => n + 1);
    if (Object.keys(next).length === 0) {
      setFieldErrorHidden(false);
      onSubmit({ password });
    }
  };

  return (
    <AuthLayout
      title="Set your password"
      lead={<p className="t-body">Email confirmed for <strong className="auth-email">{email}</strong></p>}
      footer={
        <>
          Wrong email?{" "}
          {onChangeEmail ? (
            <button type="button" className="link-button hit" disabled={pending} onClick={onChangeEmail}>
              Use another email
            </button>
          ) : (
            <AppLink className="link hit" href={changeEmailHref}>Use another email</AppLink>
          )}
        </>
      }
    >
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        {resumedNotice && <Notice tone="info" role="status">{resumedNotice}</Notice>}
        <TextField
          ref={field("password")}
          readOnly={pending}
          label="Password"
          type="password"
          reveal
          name="new-password"
          autoComplete="new-password"
          spellCheck={false}
          autoCapitalize="off"
          placeholder="••••••••"
          hint={`At least ${minPasswordLength} characters.`}
          value={password}
          error={shownPasswordError}
          data-testid="signup-password"
          onChange={(e) => {
            setPassword(e.target.value);
            clear(setErrors, "password");
            if (fieldError) setFieldErrorHidden(true);
          }}
        />
        <TextField
          ref={field("confirmPassword")}
          readOnly={pending}
          label="Confirm password"
          type="password"
          reveal
          name="confirm-password"
          autoComplete="new-password"
          spellCheck={false}
          autoCapitalize="off"
          placeholder="••••••••"
          value={confirmPassword}
          error={errors.confirmPassword}
          data-testid="signup-confirm-password"
          onChange={(e) => {
            setConfirmPassword(e.target.value);
            clear(setErrors, "confirmPassword");
          }}
        />
        <Button type="submit" variant="primary" size="lg" block loading={pending} className="auth-submit" data-testid="signup-create-account">
          {pending ? "Creating account…" : "Create account"}
        </Button>
      </form>
    </AuthLayout>
  );
}

export interface SignUpValues { email: string; password: string }

/** Direct-mode signup form (Email and Password, used when no email verifier is configured). */
export function SignUpForm({ onSubmit, pending, error, defaultEmail = "", signInHref = "/sign-in", minPasswordLength = PASSWORD_MIN, codeLength: _codeLength }: {
  onSubmit: (values: SignUpValues) => void;
  pending?: boolean;
  /** Server failure, e.g. the email already has an account. */
  error?: FormFailure;
  defaultEmail?: string;
  signInHref?: string;
  minPasswordLength?: number;
  codeLength?: number;
}) {
  const [email, setEmail] = useState(defaultEmail);
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors<"email" | "password">>({});
  const [attempt, setAttempt] = useState(0);
  const field = useFocusFirstError(errors, attempt, ["email", "password"]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const next = validateSignUp({ email, password }, minPasswordLength);
    setErrors(next);
    setAttempt((n) => n + 1);
    if (Object.keys(next).length === 0) onSubmit({ email: email.trim(), password });
  };
  return (
    <AuthLayout
      title="Create your account"
      lead={<p className="t-body">Enter your email and choose a password to get started.</p>}
      footer={<>Already have an account? <AppLink className="link hit" href={signInHref}>Sign in</AppLink></>}
    >
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        <TextField
          ref={field("email")}
          readOnly={pending}
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          autoCapitalize="off"
          spellCheck={false}
          placeholder="you@example.com"
          value={email}
          error={errors.email}
          data-testid="signup-email"
          onChange={(e) => { setEmail(e.target.value); clear(setErrors, "email"); }}
        />
        <TextField
          ref={field("password")}
          readOnly={pending}
          label="Password"
          type="password"
          reveal
          name="new-password"
          autoComplete="new-password"
          spellCheck={false}
          autoCapitalize="off"
          placeholder="••••••••"
          hint={`At least ${minPasswordLength} characters.`}
          value={password}
          error={errors.password}
          data-testid="signup-password"
          onChange={(e) => { setPassword(e.target.value); clear(setErrors, "password"); }}
        />
        <Button type="submit" variant="primary" size="lg" block loading={pending} className="auth-submit" data-testid="signup-submit">
          {pending ? "Creating account…" : "Create account"}
        </Button>
      </form>
    </AuthLayout>
  );
}

export function EmailCodeForm({ email, onSubmit, onResend, onChangeEmail, pending, resending, success, error, length = CODE_LENGTH, resendCooldown = 30, changeEmailHref = "/sign-up" }: {
  /** Where the code was sent. Shown so a typo is easy to spot. */
  email: string;
  onSubmit: (code: string) => void;
  /** Called on Resend code. Return a promise to keep the action guarded until it settles. */
  onResend: () => void | Promise<void>;
  /** Optional handler for "Use another email". */
  onChangeEmail?: () => void;
  pending?: boolean;
  resending?: boolean;
  /** True once the server accepts the code; folds the OTP boxes into Verified. */
  success?: boolean;
  /** Server failure, e.g. wrong or expired code (`kind: "code"`), or rate limit / network error. */
  error?: FormFailure;
  length?: number;
  /** Seconds before Resend code becomes available, counted from mount and from each resend. */
  resendCooldown?: number;
  changeEmailHref?: string;
}) {
  const [code, setCode] = useState("");
  const [resendFailure, setResendFailure] = useState<FormFailure>();
  // A server error is about the old code; hide it once a new code is on its way, show the next one.
  const [errorHidden, setErrorHidden] = useState(false);
  useEffect(() => setErrorHidden(false), [error]);
  const busy = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  const { announce } = useFeedback();

  const codeRejected = Boolean(error && !errorHidden && error.kind === "code");
  const nonCodeError = error && !errorHidden && error.kind !== "code" ? error : undefined;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending || success) return;
    if (code.length === length) onSubmit(code);
  };
  const resend = async () => {
    if (resending || busy.current) return;
    busy.current = true;
    setResendFailure(undefined);
    try {
      await onResend();
      setCode("");
      setErrorHidden(true);
      formRef.current?.querySelector<HTMLInputElement>("input")?.focus();
      announce(`New code sent to ${email}.`);
    } catch (err) {
      setResendFailure(toFailure(err, "Couldn't send a new code."));
    } finally {
      busy.current = false;
    }
  };
  return (
    <AuthLayout
      title="Check your email"
      lead={<p className="t-body">Enter the {length}-digit code sent to <strong className="auth-email">{email}</strong></p>}
      footer={
        <>
          Wrong email?{" "}
          {onChangeEmail ? (
            <button type="button" className="link-button hit" disabled={pending || resending} onClick={onChangeEmail}>
              Use another email
            </button>
          ) : (
            <AppLink className="link hit" href={changeEmailHref}>Use another email</AppLink>
          )}
        </>
      }
    >
      <form ref={formRef} className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {nonCodeError && <FormError title={nonCodeError.title}>{nonCodeError.text}</FormError>}
        {resendFailure && <FormError title={resendFailure.title}>{resendFailure.text ?? "Try again in a moment."}</FormError>}
        <OtpInput
          length={length}
          align="center"
          autoFocus
          label="Email code"
          value={code}
          onChange={setCode}
          onComplete={(c) => onSubmit(c)}
          status={success ? "success" : pending ? "verifying" : codeRejected ? "error" : "idle"}
          errorMessage={error?.title ?? "That code didn't work."}
          clearOnError
          onResend={() => void resend()}
          resendIn={resendCooldown}
        />
        <button type="submit" className="visually-hidden" tabIndex={-1}>Confirm email</button>
      </form>
    </AuthLayout>
  );
}

function clear<K extends string>(set: (f: (e: Errors<K>) => Errors<K>) => void, key: K) {
  set((e) => {
    if (!e[key]) return e;
    const next = { ...e };
    delete next[key];
    return next;
  });
}
