import { useCallback, useEffect, useRef, useState } from "react";
import { Button, EmailCodeForm, EmptyState, SignInForm, SignUpEmailForm, SignUpForm, SignUpPasswordForm, type FormFailure } from "@ds";
import { api, ApiError, attributionFromSearch, type SignupErrorCode, type SignupStatus } from "../api";
import { navigate, usePath, useSearch } from "../router";
import { useSession } from "../session";

const failure = (e: unknown, title: string): FormFailure =>
  ({ title, text: e instanceof Error ? e.message : undefined });

function signupError(e: unknown, ...codes: SignupErrorCode[]): e is ApiError {
  return e instanceof ApiError && codes.some((code) => e.code === code);
}

function signupFailure(e: unknown, title: string): FormFailure {
  if (signupError(e, "signup_rate_limited")) {
    const wait = e.retryAfter;
    return {
      title: "Too many attempts.",
      text: wait && wait > 0 ? `Try again in ${wait} ${wait === 1 ? "second" : "seconds"}.` : "Try again later.",
    };
  }
  return failure(e, title);
}

function uncertain(e: unknown) {
  return !(e instanceof ApiError) || e.status === 0 || e.status >= 500;
}

function verifiedFold() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return Promise.resolve();
  return new Promise<void>((resolve) => window.setTimeout(resolve, 900));
}

/* Set while this tab shows the password step, so a reload that finds no enrollment can say it ended. */
const PASSWORD_STEP = "eb.signup-password-step";

function passwordStep(next?: boolean): boolean {
  try {
    const seen = sessionStorage.getItem(PASSWORD_STEP) !== null;
    if (next === true) sessionStorage.setItem(PASSWORD_STEP, "1");
    if (next === false) sessionStorage.removeItem(PASSWORD_STEP);
    return seen;
  } catch {
    return false;  // Storage is blocked: the signup form still works.
  }
}

/* Carried from signup to the Login screen it redirects to. */
let loginNotice: FormFailure | undefined;

function endUsedSignup() {
  passwordStep(false);
  loginNotice = { title: "This signup was already completed.", text: "Sign in to continue." };
  navigate("/login", { replace: true });
}

export function SignIn({ notice }: { notice?: string }) {
  const { signedIn } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<FormFailure | undefined>(
    () => loginNotice ?? (notice ? { title: notice } : undefined));
  useEffect(() => { loginNotice = undefined; }, []);
  return (
    <SignInForm pending={pending} error={error} signUpHref="/signup" onSubmit={async ({ email, password }) => {
      setPending(true);
      setError(undefined);
      try {
        await api.signIn(email, password);
        // Sign-in does not report verification; /me does.
        signedIn(await api.me());
      } catch (e) {
        setError(e instanceof ApiError && e.status === 401 ? { title: "Wrong email or password." }
          : e instanceof ApiError && e.status === 429 ? { title: "Too many attempts.", text: "Wait 15 minutes, then try again." }
          : failure(e, "Couldn't sign in."));
        setPending(false);
      }
    }} />
  );
}

export function SignUp() {
  const { signedIn, refresh } = useSession();
  const path = usePath();
  const search = useSearch();
  const [status, setStatus] = useState<SignupStatus>();
  const [lookupFailure, setLookupFailure] = useState<FormFailure>();
  const [error, setError] = useState<FormFailure>();
  const [passwordError, setPasswordError] = useState<string>();
  const [action, setAction] = useState<"submit" | "resend" | "cancel">();
  const [success, setSuccess] = useState(false);
  const [resumed, setResumed] = useState(false);
  const [ended, setEnded] = useState(false);
  const busy = useRef(false);
  const lookupId = useRef(0);

  const lookup = useCallback(async () => {
    const id = ++lookupId.current;
    setLookupFailure(undefined);
    try {
      const current = await api.signupStatus();
      if (current?.mode !== "email-first" && current?.mode !== "direct") {
        throw new Error("The server did not report a signup mode.");
      }
      if (id !== lookupId.current) return;
      if (current.mode === "email-first" && current.stage !== "password") {
        // Idle also follows a cancellation or a pruned window, so it does not prove an account exists.
        if (passwordStep(false) && current.stage === "idle") setEnded(true);
      }
      setResumed(current.mode === "email-first" && current.stage === "password");
      setStatus(current);
    } catch (e) {
      if (id === lookupId.current) setLookupFailure(failure(e, "Couldn't load signup."));
    }
  }, []);

  useEffect(() => {
    void lookup();
    return () => { lookupId.current += 1; };
  }, [lookup]);

  const reconcile = useCallback(async () => {
    // Unmount the old form before reading the session and cookie-bound enrollment.
    setStatus(undefined);
    setError(undefined);
    setPasswordError(undefined);
    setSuccess(false);
    if ((await refresh()).status === "signed-out") await lookup();
  }, [lookup, refresh]);

  const stage = status?.mode === "email-first" ? status.stage : undefined;
  const target = status && (stage === "code" ? "/verify" : "/signup");
  useEffect(() => {
    if (target && path !== target) navigate(search ? `${target}?${search.slice(1)}` : target, { replace: true });
  }, [path, search, target]);

  const expiresAt = status?.mode === "email-first" && status.stage === "password" ? status.expiresAt : undefined;
  useEffect(() => {
    if (expiresAt === undefined || action) return;
    const delay = Date.parse(expiresAt) - Date.now();
    if (!(delay > 0)) return;
    const timer = window.setTimeout(() => { if (!busy.current) void reconcile(); }, delay);
    return () => window.clearTimeout(timer);
  }, [action, expiresAt, reconcile]);

  useEffect(() => {
    if (stage && stage !== "idle") setEnded(false);
    if (stage === "password") passwordStep(true);
  }, [stage]);

  async function run(kind: NonNullable<typeof action>, submit: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setAction(kind);
    setError(undefined);
    setPasswordError(undefined);
    try {
      await submit();
    } finally {
      busy.current = false;
      setAction(undefined);
    }
  }

  async function recoverEnrollment(e: unknown) {
    if (!signupError(e, "signup_enrollment_changed", "signup_enrollment_missing", "signup_expired", "signup_used", "signup_not_verified")) return false;
    if (e.code !== "signup_used") await reconcile();
    else if ((await refresh()).status === "signed-out") endUsedSignup();
    return true;
  }

  if (lookupFailure) {
    return (
      <main className="app-loading">
        <EmptyState title={lookupFailure.title} icon="alert" actions={<Button variant="primary" onClick={() => void reconcile()}>Try again</Button>}>
          {lookupFailure.text}
        </EmptyState>
      </main>
    );
  }
  if (!status || path !== target) return <main className="app-loading" role="status" aria-busy="true">Loading</main>;
  if (status.mode === "direct") return <DirectSignUp onModeChanged={reconcile} />;

  if (status.stage === "idle" || status.stage === "expired") {
    return (
      <SignUpEmailForm signInHref="/login" pending={action === "submit"} error={error}
        defaultEmail={status.stage === "expired" ? status.email : undefined}
        notice={status.stage === "expired" ? {
          title: "Your email verification expired.",
          text: "Enter your email to request a new code.",
        } : ended ? {
          title: "This signup has ended.",
          text: "Enter your email to start again, or sign in if you already finished.",
        } : undefined}
        onSubmit={({ email }) => void run("submit", async () => {
          try {
            const challenge = await api.signupStart(email, attributionFromSearch(search));
            setStatus({ mode: "email-first", ...challenge });
          } catch (e) {
            setError(signupError(e, "signup_invalid_email") ? { title: "Enter a valid email address." }
              : signupFailure(e, "Couldn't send the code."));
          }
        })}
      />
    );
  }

  // Keep the identifier and address from the same rendered enrollment.
  const { email, enrollmentId } = status;
  const changeEmail = () => void run("cancel", async () => {
    try {
      await api.signupCancel(enrollmentId);
      passwordStep(false);
      await reconcile();
    } catch (e) {
      if (!await recoverEnrollment(e)) setError(signupFailure(e, "Couldn't change your email."));
    }
  });

  if (status.stage === "code") {
    const resendCooldown = Math.max(0, Math.ceil((Date.parse(status.resendAt) - Date.now()) / 1000));
    return (
      <EmailCodeForm key={`${enrollmentId}:${status.resendAt}`} email={email} error={error}
        pending={action === "submit"} resending={action === "resend" || action === "cancel"}
        success={success} resendCooldown={resendCooldown} onChangeEmail={changeEmail}
        onSubmit={(code) => void run("submit", async () => {
          try {
            const verified = await api.signupVerify(enrollmentId, code);
            setSuccess(true);
            await verifiedFold();
            setResumed(false);
            setStatus({ mode: "email-first", ...verified });
          } catch (e) {
            if (await recoverEnrollment(e)) return;
            if (signupError(e, "signup_code_wrong")) setError({ title: "That code didn't work.", kind: "code" });
            else if (signupError(e, "signup_code_expired", "signup_code_attempts", "signup_code_missing")) {
              setError({ title: e.message, kind: "code" });
            } else setError(signupFailure(e, "Couldn't check the code."));
          }
        })}
        onResend={() => run("resend", async () => {
          try {
            const challenge = await api.signupResend(enrollmentId);
            setStatus({ mode: "email-first", ...challenge });
          } catch (e) {
            const recovered = await recoverEnrollment(e);
            const problem = signupFailure(e, "Couldn't send a new code.");
            if (!recovered && signupError(e, "signup_rate_limited") && e.retryAfter) {
              setStatus({ ...status, resendAt: new Date(Date.now() + e.retryAfter * 1000).toISOString() });
              setError(problem);
            }
            // EmailCodeForm announces a new code only when this promise resolves.
            throw problem;
          }
        })}
      />
    );
  }

  return (
    <SignUpPasswordForm key={enrollmentId} email={email} resetKey={enrollmentId}
      pending={action === "submit"} error={error} fieldError={passwordError} onChangeEmail={changeEmail}
      resumedNotice={resumed ? "Verification is active for this browser. Choose a password to finish." : undefined}
      onSubmit={({ password }) => void run("submit", async () => {
        try {
          const me = await api.signupComplete(enrollmentId, password);
          passwordStep(false);
          signedIn(me);
        } catch (e) {
          if (await recoverEnrollment(e)) return;
          if (signupError(e, "signup_invalid_password")) {
            setPasswordError("Use 8 to 1024 characters.");
            return;
          }
          if (uncertain(e)) await reconcile();
          setError(signupFailure(e, "Couldn't create the account."));
        }
      })}
    />
  );
}

function DirectSignUp({ onModeChanged }: { onModeChanged: () => Promise<void> }) {
  const { signedIn, refresh } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<FormFailure>();
  return (
    <SignUpForm pending={pending} error={error} signInHref="/login" onSubmit={async ({ email, password }) => {
      setPending(true);
      setError(undefined);
      try {
        signedIn(await api.signUp(email, password));
      } catch (e) {
        if (signupError(e, "signup_email_first_required")) {
          await onModeChanged();
          return;
        }
        if (uncertain(e) && (await refresh()).status !== "signed-out") return;
        setError(e instanceof ApiError && e.status === 409
          ? { title: "This email already has an account.", text: "Sign in instead." }
          : failure(e, "Couldn't create the account."));
        setPending(false);
      }
    }} />
  );
}

export function Verify({ email }: { email: string }) {
  const { signedIn, signOut } = useSession();
  const [pending, setPending] = useState(false);
  const [resending, setResending] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<FormFailure>();
  return (
    <EmailCodeForm email={email} pending={pending} resending={resending} success={success} error={error}
      onChangeEmail={async () => {
        setResending(true);
        setError(undefined);
        try {
          await signOut();
          navigate("/signup", { replace: true });
        } catch (e) {
          setError(failure(e, "Couldn't change your email."));
        } finally {
          setResending(false);
        }
      }}
      onSubmit={async (code) => {
        setPending(true);
        setError(undefined);
        try {
          const me = await api.verify(code);
          setSuccess(true);
          await verifiedFold();
          navigate("/onboarding", { replace: true });
          signedIn(me);
        } catch (e) {
          setError(e instanceof ApiError && (e.status === 400 || e.status === 401)
            ? { title: "That code didn't work.", kind: "code" }
            : failure(e, "Couldn't check the code."));
          setPending(false);
        }
      }}
      onResend={async () => {
        // The form shows a failure itself and announces a new code once.
        setResending(true);
        setError(undefined);
        try {
          await api.resend();
        } catch (e) {
          throw failure(e, "Couldn't send a new code.");
        } finally {
          setResending(false);
        }
      }}
    />
  );
}
