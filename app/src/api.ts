/*
 * Typed client for the Discover server (discover/__main__.py). Every call sends
 * the HttpOnly session cookie; the server keeps it SameSite=Strict.
 */

import type { components, paths } from "./generated/openapi";

type S = components["schemas"];

/** JSON body of one documented response. */
type JsonOf<P extends keyof paths, M extends keyof paths[P], Status extends number> =
  paths[P][M] extends { responses: Record<Status, { content: { "application/json": infer Body } }> }
    ? Body
    : never;

/** JSON body of one documented request. */
type JsonBody<P extends keyof paths, M extends keyof paths[P]> =
  paths[P][M] extends { requestBody: { content: { "application/json": infer Body } } }
    ? Body
    : never;

export type Me = S["Identity"];
export type SignupStatus = S["SignupStatus"];
export type SignupChallenge = S["SignupChallengeResponse"];
export type SignupVerified = S["SignupVerifiedResponse"];
export type SignupStartRequest = S["SignupStartInput"];
export type SignupAttribution = Omit<SignupStartRequest, "email">;
export type SignupErrorCode = S["SignupErrorCode"];
export type SignupErrorBody = S["SignupError"];
export type Product = S["Product"];
export type Feed = S["Feed"];
export type FeedState = Feed["state"];
export type FeedItem = S["FeedItem"];
export type Decision = NonNullable<FeedItem["decision"]>;

export type ProfileItem = S["ProfileItem"];
export type ProfileSource = ProfileItem["source"];
export type ProfileSaved = S["ProfileState"];
export type ProfileList = "capabilities" | "limits" | "plans" | "audience" | "competitors" | "phrases" | "communities";

export interface ProfileDetails {
  product: string;
  url: string;
  description: string;
}

// OpenAPI mismatch: ProfileInput: the app sends ProfileItem[] for plans without the required ProfilePlan.price and requires every list, url and description.
export interface ProfileSave extends ProfileDetails {
  confirmed: true;
  capabilities: ProfileItem[];
  limits: ProfileItem[];
  plans: ProfileItem[];
  audience: ProfileItem[];
  competitors: ProfileItem[];
  phrases: ProfileItem[];
  communities: ProfileItem[];
}

// OpenAPI mismatch: ProfileDraftInput: the spec's anyOf requires url or description, while the app uses an all-optional object.
export interface ProfileDraftRequest {
  url?: string;
  product?: string;
  description?: string;
  exclude_host?: string;
}

export type ProfileDraftResult = S["ProfileDraft"];
export type DraftStatus = ProfileDraftResult["draft_status"];
export type CompetitorSearch = ProfileDraftResult["competitor_search"];
export type CompetitorSearchStatus = CompetitorSearch["status"];
export type CompetitorSuggestion = CompetitorSearch["items"][number];

export type Signals = S["Signals"];
export type SignalProduct = S["SignalProduct"];
export type SignalTotals = S["SignalTotals"];
export type SignalPost = S["SignalPost"];
export type Tone = S["SignalAbout"]["mood"];

export type Billing = S["Billing"];
export type Plan = S["Plan"];
export type Invoice = S["Invoice"];

export type ReplyDraft = JsonOf<"/api/discover/reply/draft", "post", 200>;

export type Access = S["Access"];
export type FreeCheckSummary = S["FreeCheckSummary"];
export type FreeCheckView = S["FreeCheck"];
export type SavedDraft = S["FreeCheckDraft"];
export type Subscription = S["Subscription"];

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly retryAfter?: number;
  constructor(status: number, message: string, code?: string, retryAfter?: number) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

type Listener = (status: 401 | 403) => void;
let onSession: Listener = () => {};

/** Called when a signed-in request finds the session gone (401) or unverified (403 verify). */
export function onSessionLost(listener: Listener) {
  onSession = listener;
}

/** Routes where 401 describes the request (wrong password or signup step), not a lost session. */
const OWN_401 = new Set([
  "/api/auth/login",
  "/api/auth/password",
  "/api/auth/me",
  "/api/auth/signup/status",
  "/api/auth/signup/start",
  "/api/auth/signup/verify",
  "/api/auth/signup/resend",
  "/api/auth/signup/complete",
]);

const ATTRIBUTION_KEYS = ["ref", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;

/** Read referral and UTM parameters from a query string. */
export function attributionFromSearch(search = location.search): SignupAttribution {
  return Object.fromEntries(
    [...new URLSearchParams(search)].filter(([name]) =>
      (ATTRIBUTION_KEYS as readonly string[]).includes(name)),
  ) as SignupAttribution;
}

type EnrollmentHeader = paths["/api/auth/signup/verify"]["post"]["parameters"]["header"];

const enrollmentHeaders = (enrollmentId: string): EnrollmentHeader => ({
  "X-Signup-Enrollment-Id": enrollmentId,
});

function parseRetryAfter(data: unknown, header: string | null): number | undefined {
  if (typeof data === "object" && data !== null && "retryAfter" in data) {
    const value = (data as { retryAfter?: unknown }).retryAfter;
    if (typeof value === "number" && Number.isFinite(value) && value >= 0) return value;
  }
  if (header !== null && /^\d+$/.test(header.trim())) {
    const parsed = Number.parseInt(header.trim(), 10);
    if (Number.isFinite(parsed) && parsed >= 0) return parsed;
  }
  return undefined;
}

async function call<T>(
  method: string,
  path: string,
  body?: unknown,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const headers: Record<string, string> = { ...extraHeaders };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: Object.keys(headers).length === 0 ? undefined : headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach earsburning. Check your connection and try again.");
  }
  const data = res.headers.get("Content-Type")?.startsWith("application/json") ? await res.json() : undefined;
  if (res.ok) return data as T;
  const message = typeof data?.error === "string" ? data.error : `Request failed (${res.status})`;
  const code = typeof data?.code === "string" ? data.code : undefined;
  const retryAfter = parseRetryAfter(data, res.headers.get("Retry-After"));
  if (res.status === 401 && !OWN_401.has(path)) onSession(401);
  if (res.status === 403 && (code === "verify" || data?.error === "verify")) onSession(403);
  throw new ApiError(res.status, message, code, retryAfter);
}

export const api = {
  me: () => call<Me>("GET", "/api/auth/me"),
  referral: () => call<JsonOf<"/api/auth/referral", "get", 200>>("GET", "/api/auth/referral"),
  signupStatus: () => call<SignupStatus>("GET", "/api/auth/signup/status"),
  signupStart: (email: string, attribution?: SignupAttribution) =>
    call<SignupChallenge>("POST", "/api/auth/signup/start", {
      email,
      ...(attribution ?? attributionFromSearch()),
    } satisfies JsonBody<"/api/auth/signup/start", "post">),
  signupVerify: (enrollmentId: string, code: string) =>
    call<SignupVerified>(
      "POST",
      "/api/auth/signup/verify",
      { code } satisfies JsonBody<"/api/auth/signup/verify", "post">,
      enrollmentHeaders(enrollmentId),
    ),
  signupResend: (enrollmentId: string) =>
    call<SignupChallenge>("POST", "/api/auth/signup/resend", undefined, enrollmentHeaders(enrollmentId)),
  signupComplete: (enrollmentId: string, password: string) =>
    call<Me>(
      "POST",
      "/api/auth/signup/complete",
      { password } satisfies JsonBody<"/api/auth/signup/complete", "post">,
      enrollmentHeaders(enrollmentId),
    ),
  signupCancel: (enrollmentId: string) =>
    call<void>("DELETE", "/api/auth/signup/status", undefined, enrollmentHeaders(enrollmentId)),
  signUp: (email: string, password: string) => call<Me>("POST", "/api/auth/signup", {
    email, password, ...attributionFromSearch(),
  } satisfies JsonBody<"/api/auth/signup", "post">),
  signIn: (email: string, password: string) =>
    call<Me>("POST", "/api/auth/login", { email, password } satisfies S["Credentials"]),
  verify: (code: string) =>
    call<Me>("POST", "/api/auth/verify", { code } satisfies JsonBody<"/api/auth/verify", "post">),
  resend: () => call<void>("POST", "/api/auth/resend"),
  signOut: () => call<void>("POST", "/api/auth/logout"),
  changePassword: (current: string, next: string) =>
    call<void>("POST", "/api/auth/password", { current, new: next } satisfies JsonBody<"/api/auth/password", "post">),
  product: () => call<Product>("GET", "/api/discover/product"),
  saveProduct: (product: string, phrases: string[]) =>
    call<Product>("PUT", "/api/discover/product", { product, phrases } satisfies S["ProductInput"]),
  feed: () => call<Feed>("GET", "/api/discover"),
  draftProfile: (details: ProfileDraftRequest) => call<ProfileDraftResult>("POST", "/api/discover/profile/draft", details),
  saveProfile: (profile: ProfileSave) => call<ProfileSaved>("PUT", "/api/discover/profile", profile),
  signals: () => call<Signals>("GET", "/api/discover/signals"),
  saveCompetitors: (competitors: string[]) =>
    call<S["Competitors"]>("PUT", "/api/discover/competitors", { competitors } satisfies S["Competitors"]),
  draftReply: (item: string) =>
    call<ReplyDraft>("POST", "/api/discover/reply/draft", { item } satisfies JsonBody<"/api/discover/reply/draft", "post">),
  access: () => call<Access>("GET", "/api/access"),
  startFreeCheck: () => call<FreeCheckSummary>("POST", "/api/free-check"),
  freeCheck: () => call<FreeCheckView>("GET", "/api/free-check"),
  savedDrafts: () => call<SavedDraft[]>("GET", "/api/free-check/drafts"),
  saveDraft: (checkId: number, item: string, text: string) =>
    call<void>("PUT", "/api/free-check/drafts", { check_id: checkId, item, text } satisfies JsonBody<"/api/free-check/drafts", "put">),
  billing: () => call<Billing>("GET", "/api/billing"),
  billingReturned: () => call<void>("POST", "/api/billing/return"),
  billingPortal: () => call<S["RedirectURL"]>("POST", "/api/billing/portal"),
  checkout: (plan: Plan["slug"]) =>
    call<S["RedirectURL"]>("POST", "/api/billing/checkout", { plan } satisfies JsonBody<"/api/billing/checkout", "post">),
  // The wrapper merges the 200 RedirectURL and 202 Error responses into one shape.
  invoice: (id: string) => call<{ url?: string; error?: string }>("GET", `/api/billing/invoice?id=${encodeURIComponent(id)}`),
  decide: (item: string, decision: Decision) =>
    call<FeedItem>("POST", "/api/discover/decisions", { item, decision } satisfies S["DecisionInput"]),
};
