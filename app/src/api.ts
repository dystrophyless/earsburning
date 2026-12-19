/*
 * Typed client for the Discover server (discover/__main__.py). Every call sends
 * the HttpOnly session cookie; the server keeps it SameSite=Strict.
 */

import type { MatchSummary } from "@ds/discover/fit";

export type FeedState = "pending" | "ready" | "empty" | "unavailable" | "stale";
export type Decision = "pass" | "watch" | "ready" | "replied";

export interface FeedItem {
  id: string;
  productId: string;
  title: string;
  platform: string;
  community: string;
  url: string;
  /** ISO 8601 time the post was published. */
  posted: string;
  intent?: string;
  matched_terms: string[];
  excerpt?: string;
  /** Verified match summary from the feed. Older servers may omit it. */
  match?: MatchSummary;
  decision: Decision | null;
  decided: string | null;
}

export interface Feed {
  productId: string;
  terms: string[];
  state: FeedState;
  checked: string | null;
  last_success: string | null;
  items: FeedItem[];
}

export interface Product {
  product: string;
  phrases: string[];
  sources: string[];
}

export interface Me {
  email: string;
  /** Absent when the server runs without --verify-email. */
  verified?: boolean;
}

/** Where a profile item came from; the server accepts only these two. */
export type ProfileSource = "product page" | "founder";

export interface ProfileItem {
  text: string;
  source: ProfileSource;
}

export interface ProfileDetails {
  product: string;
  url: string;
  description: string;
}

/** What the founder sends to draft a profile: a website or a description; the name is optional. */
export interface ProfileDraftRequest {
  url?: string;
  product?: string;
  description?: string;
  exclude_host?: string;
}

export type DraftStatus = "ready" | "needs_details" | "model_unavailable";
export type CompetitorSearchStatus = "found" | "empty" | "failed" | "not_run";

export interface CompetitorSuggestion {
  name: string;
  url: string;
}

export interface CompetitorSearch {
  status: CompetitorSearchStatus;
  items: CompetitorSuggestion[];
}

/** POST /api/discover/profile/draft: a model draft, or null when no model is configured or it failed. */
export interface ProfileDraftResult {
  page: boolean;
  page_failed: boolean;
  model: boolean;
  model_failed?: boolean;
  draft_status: DraftStatus;
  competitor_search: CompetitorSearch;
  draft: Partial<Record<ProfileList, ProfileItem[]>> | null;
  /** The product name and description the model read from the page or description, when it drafted. */
  details: { product: string; description: string } | null;
}

/** POST /api/discover/reply/draft: an AI reply draft for one feed post. */
export interface ReplyDraft {
  text: string;
  check_id?: number;
  drafts_used?: number;
  current?: boolean;
}

export type ProfileList = "capabilities" | "limits" | "plans" | "audience" | "competitors" | "phrases" | "communities";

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

export interface ProfileSaved {
  profile: (ProfileDetails & { confirmed: string } & Record<ProfileList, ProfileItem[]>) | null;
  model: boolean;
  sources: string[];
}

export interface SignalCount {
  name: string;
  /** True for the founder's own product. */
  brand: boolean;
  count: number;
  /** Percent of all counted mentions, one decimal. */
  share: number;
  /** More posts exist than were checked, so the count is a lower bound. */
  capped: boolean;
}

export type Tone = "positive" | "neutral" | "negative";

export interface SignalPost {
  id: string;
  title: string;
  platform: string;
  community: string;
  url: string;
  posted: string;
  /** Set when the source reports one. */
  author?: string;
  /** Points and comments; Hacker News reports them for stories only. */
  reactions?: number;
  responses?: number;
  /** The passage that names the first matched competitor. */
  excerpt: string;
  /** Attitude toward the first matched competitor, and whether the model or word rules judged it. */
  tone: Tone;
  tone_by: "ai" | "rules";
  /** Competitors named in the post. */
  matched: string[];
}

export interface Signals {
  brand: string;
  competitors: string[];
  window_days: number;
  state: "pending" | "ready" | "stale" | "unavailable";
  checked: string | null;
  refreshing: boolean;
  counts: SignalCount[];
  items: SignalPost[];
  /** More posts exist than were checked or returned, so a filter can miss some. */
  partial: boolean;
}

export interface Plan {
  slug: "starter" | "pro";
  name: string;
  price: number;
  pitch: string;
  /** Values in the order of Billing.features. */
  features: string[];
  /** False while checkout or this plan's Polar product is not configured. */
  available: boolean;
}

export interface Invoice {
  id: string;
  created_at: string;
  product: string;
  /** Minor units, e.g. cents. */
  amount: number;
  currency: string;
  status: string;
  paid: boolean;
}

export interface FreeCheckSummary {
  attempt: "none" | "running" | "failed" | "done";
  checks_used: number;
  rerun: "unavailable" | "available" | "used";
  drafts_used: number;
  saved_drafts: number;
}

export interface Access {
  payments: boolean;
  mode: "open" | "active" | "restricted";
  plan: Plan["slug"] | null;
  status: "trialing" | "active" | "past_due" | "canceled" | null;
  access_until: string | null;
  trial_eligible: boolean;
  pending_checkout: boolean;
  provider_error: boolean;
  ended: { plan: Plan["slug"]; kind: "trial" | "plan"; date: string } | null;
  saved_posts: boolean;
  has_profile: boolean;
  free_check: FreeCheckSummary;
}

export interface FreeCheckView {
  attempt: {
    check_id: number;
    seq: 1 | 2;
    state: "running" | "failed" | "done";
    started: string;
    error: "source" | "scoring" | null;
  };
  result: {
    check_id: number;
    seq: 1 | 2;
    finished: string;
    window: { start: string; end: string };
    sources: string[];
    terms: string[];
    items: (FeedItem & { match: MatchSummary })[];
    qualifying: number;
    unscored: number;
    outcome: "offer" | "quiet";
    drafts_used: number;
  } | null;
}

export interface SavedDraft {
  check_id: number;
  item: string;
  post: Pick<FeedItem, "title" | "url" | "platform" | "posted" | "match"> & { author?: string };
  text: string;
  kind: "ai" | "own";
  updated: string;
  check_finished: string;
}

export interface Subscription {
  status: string;
  plan: Plan["slug"];
  trial_end: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  amount: number | null;
  currency: string;
}

/** GET /api/billing: the account's plan, the plans on offer and its Polar orders. */
export interface Billing {
  plan: Plan["slug"] | null;
  plans: Plan[];
  features: string[];
  invoices: Invoice[];
  configured: boolean;
  server: "sandbox" | "production";
  error: string | null;
  /** Renewal of the active Polar subscription; null without one. */
  next_payment: { amount: number; currency: string; date: string } | null;
  subscription: Subscription | null;
  trial_eligible: boolean;
  pending: boolean;
  provider_error: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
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
  const code = typeof data?.code === "string" ? data.code : undefined;
  if (res.status === 401 && !OWN_401.has(path)) onSession(401);
  if (res.status === 403 && (code === "verify" || data?.error === "verify")) onSession(403);
  throw new ApiError(res.status, message, code);
}

export const api = {
  me: () => call<Me>("GET", "/api/auth/me"),
  referral: () => call<{ ref: string }>("GET", "/api/auth/referral"),
  signUp: (email: string, password: string) => call<Me>("POST", "/api/auth/signup", {
    email, password, ...Object.fromEntries([...new URLSearchParams(location.search)].filter(([name]) =>
      ["ref", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"].includes(name))),
  }),
  signIn: (email: string, password: string) => call<Me>("POST", "/api/auth/login", { email, password }),
  verify: (code: string) => call<Me>("POST", "/api/auth/verify", { code }),
  resend: () => call<void>("POST", "/api/auth/resend"),
  signOut: () => call<void>("POST", "/api/auth/logout"),
  changePassword: (current: string, next: string) => call<void>("POST", "/api/auth/password", { current, new: next }),
  product: () => call<Product>("GET", "/api/discover/product"),
  saveProduct: (product: string, phrases: string[]) => call<Product>("PUT", "/api/discover/product", { product, phrases }),
  feed: () => call<Feed>("GET", "/api/discover"),
  draftProfile: (details: ProfileDraftRequest) => call<ProfileDraftResult>("POST", "/api/discover/profile/draft", details),
  saveProfile: (profile: ProfileSave) => call<ProfileSaved>("PUT", "/api/discover/profile", profile),
  signals: () => call<Signals>("GET", "/api/discover/signals"),
  saveCompetitors: (competitors: string[]) => call<{ competitors: string[] }>("PUT", "/api/discover/competitors", { competitors }),
  draftReply: (item: string) => call<ReplyDraft>("POST", "/api/discover/reply/draft", { item }),
  access: () => call<Access>("GET", "/api/access"),
  startFreeCheck: () => call<FreeCheckSummary>("POST", "/api/free-check"),
  freeCheck: () => call<FreeCheckView>("GET", "/api/free-check"),
  savedDrafts: () => call<SavedDraft[]>("GET", "/api/free-check/drafts"),
  saveDraft: (checkId: number, item: string, text: string) =>
    call<void>("PUT", "/api/free-check/drafts", { check_id: checkId, item, text }),
  billing: () => call<Billing>("GET", "/api/billing"),
  billingReturned: () => call<void>("POST", "/api/billing/return"),
  billingPortal: () => call<{ url: string }>("POST", "/api/billing/portal"),
  checkout: (plan: Plan["slug"]) => call<{ url: string }>("POST", "/api/billing/checkout", { plan }),
  invoice: (id: string) => call<{ url?: string; error?: string }>("GET", `/api/billing/invoice?id=${encodeURIComponent(id)}`),
  decide: (item: string, decision: Decision) => call<FeedItem>("POST", "/api/discover/decisions", { item, decision }),
};
