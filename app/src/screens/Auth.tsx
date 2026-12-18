import { useState } from "react";
import { EmailCodeForm, SignInForm, SignUpForm, type FormFailure } from "@ds";
import { api, ApiError } from "../api";
import { navigate } from "../router";
import { useSession } from "../session";

const failure = (e: unknown, title: string): FormFailure =>
  ({ title, text: e instanceof Error ? e.message : undefined });

export function SignIn({ notice }: { notice?: string }) {
  const { signedIn } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<FormFailure | undefined>(notice ? { title: notice } : undefined);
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
  const { signedIn } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<FormFailure>();
  return (
    <SignUpForm pending={pending} error={error} signInHref="/login" onSubmit={async ({ email, password }) => {
      setPending(true);
      setError(undefined);
      try {
        const me = await api.signUp(email, password);
        // Leave /signup in the same render as the new session: an unverified session
        // on /signup means "Use another email" and would sign out (App.tsx).
        // Without email verification the account is ready at once; start with onboarding.
        navigate(me.verified === false ? "/verify" : "/onboarding", { replace: true });
        signedIn(me);
      } catch (e) {
        setError(e instanceof ApiError && e.status === 409
          ? { title: "This email already has an account.", text: "Sign in instead." }
          : failure(e, "Couldn't create the account."));
        setPending(false);
      }
    }} />
  );
}

export function Verify({ email }: { email: string }) {
  const { signedIn } = useSession();
  const [pending, setPending] = useState(false);
  const [resending, setResending] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<FormFailure>();
  return (
    // "Use another email" leads to /signup, which signs this unverified session out first (App.tsx).
    <EmailCodeForm email={email} pending={pending} resending={resending} success={success} error={error} changeEmailHref="/signup"
      onSubmit={async (code) => {
        setPending(true);
        setError(undefined);
        try {
          const me = await api.verify(code);
          setSuccess(true);
          const delay = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 900;
          if (delay > 0) await new Promise((r) => window.setTimeout(r, delay));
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
