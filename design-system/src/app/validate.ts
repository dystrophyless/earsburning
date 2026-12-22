/*
 * Client-side checks for the account and product forms. They only decide
 * what the form says before it is sent; the server stays the authority.
 * Messages say what to do, in plain words.
 */

export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 1024;
export const CODE_LENGTH = 6;
export const MAX_PHRASES = 10;
export const PHRASE_MAX = 80;
export const PRODUCT_NAME_MAX = 80;
export const FACT_MAX = 280;

export type Errors<K extends string> = Partial<Record<K, string>>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function emailError(email: string): string | undefined {
  const value = email.trim();
  if (!value) return "Enter your email.";
  if (value.length > 254 || !EMAIL.test(value)) return "Enter an email like name@example.com.";
  return undefined;
}

export function passwordError(password: string, min = PASSWORD_MIN): string | undefined {
  if (!password) return "Enter a password.";
  if (password.length < min) return `Use at least ${min} characters.`;
  if (password.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`;
  return undefined;
}

export function codeError(code: string, length = CODE_LENGTH): string | undefined {
  if (!code) return "Enter the code from the email.";
  if (!new RegExp(`^\\d{${length}}$`).test(code)) return `The code has ${length} digits.`;
  return undefined;
}

export type SignInField = "email" | "password";
export function validateSignIn(v: { email: string; password: string }): Errors<SignInField> {
  return clean({ email: emailError(v.email), password: v.password ? undefined : "Enter your password." });
}

export type SignUpField = "email" | "password";
export function validateSignUp(v: { email: string; password: string }, min = PASSWORD_MIN): Errors<SignUpField> {
  return clean({ email: emailError(v.email), password: passwordError(v.password, min) });
}

export type SignUpEmailField = "email";
export function validateSignUpEmail(v: { email: string }): Errors<SignUpEmailField> {
  return clean({ email: emailError(v.email) && "Enter a valid email address." });
}

export type SignUpPasswordField = "password" | "confirmPassword";
export function validateSignUpPassword(
  v: { password: string; confirmPassword: string },
  min = PASSWORD_MIN,
): Errors<SignUpPasswordField> {
  const password = passwordError(v.password, min);
  const confirmPassword = !v.confirmPassword
    ? "Confirm your password."
    : v.password !== v.confirmPassword
      ? "Passwords don't match."
      : undefined;
  return clean({ password, confirmPassword });
}

export type PasswordChangeField = "current" | "next";
export function validatePasswordChange(v: { current: string; next: string }, min = PASSWORD_MIN): Errors<PasswordChangeField> {
  const next = passwordError(v.next, min) ?? (v.next && v.next === v.current ? "Choose a password different from the current one." : undefined);
  return clean({ current: v.current ? undefined : "Enter your current password.", next });
}

export type FactKind = "audience" | "task" | "supported" | "unsupported" | "limit";

export interface ProductFact {
  id: string;
  kind: FactKind;
  text: string;
  /** Where the fact comes from: a page, a document or "Founder". */
  source: string;
  /** When the founder last confirmed it, ISO date (yyyy-mm-dd). */
  checked: string;
}

export interface ProductDraft {
  name: string;
  phrases: string[];
  facts: ProductFact[];
}

export const factKinds: { id: FactKind; label: string; hint: string }[] = [
  { id: "audience", label: "Audience", hint: "Who buys it, e.g. solo founders who post on LinkedIn." },
  { id: "task", label: "Task", hint: "What it does for them, e.g. schedules posts to several networks." },
  { id: "supported", label: "Supported", hint: "A capability it has, e.g. LinkedIn company pages on every plan." },
  { id: "unsupported", label: "Not supported", hint: "Something it does not do, e.g. no Instagram Reels." },
  { id: "limit", label: "Limit", hint: "A plan or usage limit, e.g. free plan: one connected account." },
];

/** Keys look like `name`, `phrases`, `phrase-2`, `fact-<id>-text`, `fact-<id>-source`. */
export function validateProduct(p: ProductDraft): Record<string, string> {
  const out: Record<string, string> = {};
  const name = p.name.trim();
  if (!name) out.name = "Name the product.";
  else if (name.length > PRODUCT_NAME_MAX) out.name = `Keep the name under ${PRODUCT_NAME_MAX} characters.`;

  const seen = new Map<string, number>();
  p.phrases.forEach((raw, i) => {
    const phrase = raw.trim();
    if (!phrase) return;
    const key = phrase.toLowerCase().replace(/\s+/g, " ");
    if (phrase.length > PHRASE_MAX) out[`phrase-${i}`] = `Keep a phrase under ${PHRASE_MAX} characters.`;
    else if (seen.has(key)) out[`phrase-${i}`] = `Same as phrase ${seen.get(key)! + 1}.`;
    else seen.set(key, i);
  });
  if (seen.size === 0) out.phrases = "Add at least one search phrase.";
  if (p.phrases.length > MAX_PHRASES) out.phrases = `Use at most ${MAX_PHRASES} phrases.`;

  for (const f of p.facts) {
    const text = f.text.trim();
    if (!text && !f.source.trim()) continue; // an empty row is ignored on save
    if (!text) out[`fact-${f.id}-text`] = "Describe the fact or remove the row.";
    else if (text.length > FACT_MAX) out[`fact-${f.id}-text`] = `Keep a fact under ${FACT_MAX} characters.`;
    if (!f.source.trim()) out[`fact-${f.id}-source`] = "Say where this comes from, e.g. Pricing page.";
  }
  return out;
}

/**
 * What `onSave` receives. `facts` is absent when the form does not edit
 * facts (`factsSlot`), so a caller never mistakes "not sent" for "delete all".
 */
export interface ProductSave {
  name: string;
  phrases: string[];
  facts?: ProductFact[];
}

export function productPayload(p: ProductDraft, withFacts: boolean): ProductSave {
  const clean = normalizeProduct(p);
  return withFacts ? clean : { name: clean.name, phrases: clean.phrases };
}

/** The saved shape: trimmed, without empty rows. */
export function normalizeProduct(p: ProductDraft): ProductDraft {
  return {
    name: p.name.trim(),
    phrases: p.phrases.map((s) => s.trim()).filter(Boolean),
    facts: p.facts
      .map((f) => ({ ...f, text: f.text.trim(), source: f.source.trim() }))
      .filter((f) => f.text || f.source),
  };
}

function clean<K extends string>(e: Partial<Record<K, string | undefined>>): Errors<K> {
  return Object.fromEntries(Object.entries(e).filter(([, v]) => v)) as Errors<K>;
}
