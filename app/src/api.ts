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
export type SignalCount = S["SignalCount"];
export type SignalPost = S["SignalPost"];
export type Tone = SignalPost["tone"];

export type Billing = S["Billing"];
export type Plan = S["Plan"];
export type Invoice = S["Invoice"];

export type ReplyDraft = JsonOf<"/api/discover/reply/draft", "post", 200>;

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Listener = (status: 401 | 403) => void;
let onSession: Listener = () => {};

/** Called when a signed-in request finds the session gone (401) or unverified (403 verify). */
export function onSessionLost(listener: Listener) {
  onSession = listener;
}

/** Routes where 401 describes the request (wrong password), not a lost session. */
const OWN_401 = new Set(["/api/auth/login", "/api/auth/password", "/api/auth/me"]);

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach earsburning. Check your connection and try again.");
  }
  const data = res.headers.get("Content-Type")?.startsWith("application/json") ? await res.json() : undefined;
  if (res.ok) return data as T;
  const message = typeof data?.error === "string" ? data.error : `Request failed (${res.status})`;
  if (res.status === 401 && !OWN_401.has(path)) onSession(401);
  if (res.status === 403 && data?.error === "verify") onSession(403);
  throw new ApiError(res.status, message);
}

export const api = {
  me: () => call<Me>("GET", "/api/auth/me"),
  referral: () => call<JsonOf<"/api/auth/referral", "get", 200>>("GET", "/api/auth/referral"),
  signUp: (email: string, password: string) => call<Me>("POST", "/api/auth/signup", {
    email, password, ...Object.fromEntries([...new URLSearchParams(location.search)].filter(([name]) =>
      ["ref", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"].includes(name))),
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
  billing: () => call<Billing>("GET", "/api/billing"),
  checkout: (plan: Plan["slug"]) =>
    call<S["RedirectURL"]>("POST", "/api/billing/checkout", { plan } satisfies JsonBody<"/api/billing/checkout", "post">),
  // The wrapper merges the 200 RedirectURL and 202 Error responses into one shape.
  invoice: (id: string) => call<{ url?: string; error?: string }>("GET", `/api/billing/invoice?id=${encodeURIComponent(id)}`),
  decide: (item: string, decision: Decision) =>
    call<FeedItem>("POST", "/api/discover/decisions", { item, decision } satisfies S["DecisionInput"]),
};
