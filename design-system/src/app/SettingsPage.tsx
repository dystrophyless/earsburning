import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Button, Notice, PasswordField, ThemeSwitch } from "../ui";
import type { ThemeChoice } from "../theme";
import type { FormFailure } from "./Auth";
import { FormError, useFocusFirstError } from "./form";
import { PageHeader } from "./AppShell";
import { PASSWORD_MIN, validatePasswordChange, type Errors, type PasswordChangeField } from "./validate";

/** One settings block: a heading and a description on the tray, controls in the card. */
export function SettingsSection({ title, description, children }: { title: string; description?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section className="tray settings-section" aria-labelledby={id}>
      <div className="tray-head settings-section-head">
        <h2 className="t-title" id={id}>{title}</h2>
        {description && <p className="t-meta">{description}</p>}
      </div>
      <div className="card settings-card">{children}</div>
    </section>
  );
}

export interface PasswordChange { current: string; next: string }

/**
 * Current and new password. `onSubmit` returns a promise: on success the
 * fields clear and a success notice stays; on failure the fields keep what
 * was typed and the reason shows above them.
 */
export function ChangePasswordForm({ onSubmit, minPasswordLength = PASSWORD_MIN }: {
  onSubmit: (values: PasswordChange) => Promise<void>;
  minPasswordLength?: number;
}) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [errors, setErrors] = useState<Errors<PasswordChangeField>>({});
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ kind: "idle" | "pending" | "done" } | { kind: "failed"; failure: FormFailure }>({ kind: "idle" });
  const field = useFocusFirstError(errors, attempt, ["current", "next"]);
  const pending = state.kind === "pending";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const found = validatePasswordChange({ current, next }, minPasswordLength);
    setErrors(found);
    setAttempt((n) => n + 1);
    if (Object.keys(found).length) return;
    setState({ kind: "pending" });
    try {
      await onSubmit({ current, next });
      setCurrent("");
      setNext("");
      setState({ kind: "done" });
    } catch (err) {
      setState({ kind: "failed", failure: toFailure(err, "Couldn't change the password.") });
    }
  };
  const edit = (key: PasswordChangeField, set: (v: string) => void) => (e: { target: { value: string } }) => {
    set(e.target.value);
    if (state.kind === "done") setState({ kind: "idle" });
    if (errors[key]) setErrors((x) => { const y = { ...x }; delete y[key]; return y; });
  };
  return (
    <form className="form" noValidate onSubmit={submit} aria-busy={pending || undefined}>
      {state.kind === "failed" && <FormError title={state.failure.title}>{state.failure.text}</FormError>}
      {state.kind === "done" && <Notice tone="success" role="status">Password changed.</Notice>}
      <PasswordField ref={field("current")} label="Current password" autoComplete="current-password" value={current} error={errors.current} onChange={edit("current", setCurrent)} />
      <PasswordField ref={field("next")} label="New password" autoComplete="new-password" hint={`At least ${minPasswordLength} characters.`} value={next} error={errors.next} onChange={edit("next", setNext)} />
      <div className="form-actions">
        <Button type="submit" variant="primary" loading={pending}>{pending ? "Changing…" : "Change password"}</Button>
      </div>
    </form>
  );
}

export interface SettingsPageProps {
  email: string;
  theme: ThemeChoice;
  onThemeChange: (theme: ThemeChoice) => void;
  onChangePassword: (values: PasswordChange) => Promise<void>;
  onSignOut: () => void;
  signingOut?: boolean;
  /** Shown when sign-out failed, e.g. the network is down. */
  signOutError?: string;
  minPasswordLength?: number;
}

/** Account, password, appearance and sign-out. Goes inside <AppShell current="settings">. */
export function SettingsPage({ email, theme, onThemeChange, onChangePassword, onSignOut, signingOut, signOutError, minPasswordLength }: SettingsPageProps) {
  return (
    <div className="page page-narrow">
      <PageHeader title="Settings" />
      <SettingsSection title="Account">
        <dl className="settings-facts">
          <div>
            <dt className="t-meta">Email</dt>
            <dd className="settings-email">{email}</dd>
          </div>
        </dl>
      </SettingsSection>
      <SettingsSection title="Password">
        <ChangePasswordForm onSubmit={onChangePassword} minPasswordLength={minPasswordLength} />
      </SettingsSection>
      <SettingsSection title="Appearance" description="Applies on this device right away.">
        <div className="settings-row">
          <span className="field-label">Theme</span>
          <ThemeSwitch value={theme} onChange={onThemeChange} icons label="Theme" />
        </div>
      </SettingsSection>
      <SettingsSection title="Sign out" description="Ends the session in this browser. Your product and decisions stay saved.">
        {signOutError && <FormError title="Couldn't sign out.">{signOutError}</FormError>}
        <div className="form-actions">
          <Button icon="signOut" loading={signingOut} onClick={onSignOut}>{signingOut ? "Signing out…" : "Sign out"}</Button>
        </div>
      </SettingsSection>
    </div>
  );
}

/** Turns a thrown value into a headline and a hint. Throw a FormFailure for full control. */
export function toFailure(err: unknown, fallback: string): FormFailure {
  if (err && typeof err === "object" && "title" in err && typeof (err as FormFailure).title === "string") return err as FormFailure;
  return { title: fallback, text: err instanceof Error && err.message ? err.message : "Check your connection and try again." };
}
