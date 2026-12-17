import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button, CodeField, PasswordField, TextField, useFeedback } from "../ui";
import { FormError, toFailure, useFocusFirstError } from "./form";
import { AppLink } from "./link";
import { useLandmarks } from "./scope";
import { CODE_LENGTH, codeError, PASSWORD_MIN, validateSignIn, validateSignUp, type Errors, type SignInField } from "./validate";

/** A failure the server reported. `title` is the short headline, `text` says what to do. */
export interface FormFailure { title: string; text?: string }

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
    <AuthLayout title="Sign in to earsburning" footer={<>New here? <AppLink className="link hit" href={signUpHref}>Create an account</AppLink></>}>
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        <TextField ref={field("email")} readOnly={pending} label="Email" type="email" name="email" autoComplete="email" inputMode="email" autoCapitalize="off" spellCheck={false}
          value={email} error={errors.email} onChange={(e) => { setEmail(e.target.value); clear(setErrors, "email"); }} />
        <PasswordField ref={field("password")} readOnly={pending} label="Password" name="password" autoComplete="current-password"
          labelAction={forgotHref && <AppLink className="link hit t-meta" href={forgotHref}>Forgot password?</AppLink>}
          value={password} error={errors.password} onChange={(e) => { setPassword(e.target.value); clear(setErrors, "password"); }} />
        <Button type="submit" variant="primary" size="lg" block loading={pending}>{pending ? "Signing in…" : "Sign in"}</Button>
      </form>
    </AuthLayout>
  );
}

export interface SignUpValues { email: string; password: string }

export function SignUpForm({ onSubmit, pending, error, defaultEmail = "", signInHref = "/sign-in", minPasswordLength = PASSWORD_MIN, codeLength = CODE_LENGTH }: {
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
    <AuthLayout title="Create your account"
      lead={<p className="t-body">We send a {codeLength}-digit code to your email to confirm it.</p>}
      footer={<>Already have an account? <AppLink className="link hit" href={signInHref}>Sign in</AppLink></>}>
      <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && <FormError title={error.title}>{error.text}</FormError>}
        <TextField ref={field("email")} readOnly={pending} label="Email" type="email" name="email" autoComplete="email" inputMode="email" autoCapitalize="off" spellCheck={false}
          value={email} error={errors.email} onChange={(e) => { setEmail(e.target.value); clear(setErrors, "email"); }} />
        <PasswordField ref={field("password")} readOnly={pending} label="Password" name="new-password" autoComplete="new-password"
          hint={`At least ${minPasswordLength} characters.`}
          value={password} error={errors.password} onChange={(e) => { setPassword(e.target.value); clear(setErrors, "password"); }} />
        <Button type="submit" variant="primary" size="lg" block loading={pending}>{pending ? "Sending the code…" : "Continue"}</Button>
      </form>
    </AuthLayout>
  );
}

export function EmailCodeForm({ email, onSubmit, onResend, pending, resending, error, length = CODE_LENGTH, resendCooldown = 30, changeEmailHref = "/sign-up" }: {
  /** Where the code was sent. Shown so a typo is easy to spot. */
  email: string;
  onSubmit: (code: string) => void;
  /** Called on Send a new code. Return a promise to keep the button busy until it settles. */
  onResend: () => void | Promise<void>;
  pending?: boolean;
  resending?: boolean;
  /** Server failure, e.g. wrong or expired code, too many attempts. */
  error?: FormFailure;
  length?: number;
  /** Seconds before Send a new code becomes available, counted from mount and from each resend. */
  resendCooldown?: number;
  changeEmailHref?: string;
}) {
  const [code, setCode] = useState("");
  const [fieldError, setFieldError] = useState<string>();
  const [attempt, setAttempt] = useState(0);
  const [wait, setWait] = useState(resendCooldown);
  const [sent, setSent] = useState(false);
  const [resendFailure, setResendFailure] = useState<FormFailure>();
  // A server error is about the old code; hide it once a new code is on its way, show the next one.
  const [errorHidden, setErrorHidden] = useState(false);
  useEffect(() => setErrorHidden(false), [error]);
  const busy = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  const { announce } = useFeedback();
  const statusId = useId();
  const field = useFocusFirstError({ code: fieldError }, attempt, ["code"]);
  useEffect(() => {
    if (wait <= 0) return;
    const t = window.setTimeout(() => setWait((s) => s - 1), 1000);
    return () => window.clearTimeout(t);
  }, [wait]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const problem = codeError(code, length);
    setFieldError(problem);
    setAttempt((n) => n + 1);
    if (!problem) onSubmit(code);
  };
  const resend = async () => {
    if (wait > 0 || resending || busy.current) return;
    busy.current = true;
    setSent(false);
    setResendFailure(undefined);
    try {
      await onResend();
      setSent(true);
      setWait(resendCooldown);
      setCode("");
      setFieldError(undefined);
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
    <AuthLayout title="Check your email"
      lead={<p className="t-body">Enter the {length}-digit code we sent to <strong className="auth-email">{email}</strong>. <AppLink className="link hit" href={changeEmailHref}>Use another email</AppLink></p>}>
      <form ref={formRef} className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
        {error && !errorHidden && <FormError title={error.title}>{error.text}</FormError>}
        {resendFailure && <FormError title={resendFailure.title}>{resendFailure.text ?? "Try again in a moment."}</FormError>}
        <CodeField ref={field("code")} readOnly={pending} label="Code" name="code" length={length} value={code} error={fieldError}
          onChange={(v) => { setCode(v); setFieldError(undefined); }} />
        <Button type="submit" variant="primary" size="lg" block loading={pending}>{pending ? "Checking…" : "Confirm email"}</Button>
        <div className="auth-resend">
          <Button variant="ghost" size="sm" loading={resending} unavailable={wait > 0} aria-describedby={statusId} onClick={resend}>
            Send a new code
          </Button>
          <span className="t-meta" id={statusId}>
            {wait > 0 ? `${sent ? "New code sent. " : ""}Available in ${wait} s` : "Didn't get it? Check spam, then send a new code."}
          </span>
        </div>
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
