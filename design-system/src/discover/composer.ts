/*
 * Reply composer state machine (D7, D13, UX12–UX18).
 *
 * One draft per key: product / conversation / posting account. Every
 * asynchronous result carries the request id it answers, and the store
 * routes it to the draft that started it, so a late result can never land
 * in another conversation. The module has no imports so Node can test it
 * directly.
 */

export type Availability =
  | { kind: "available" }
  | { kind: "view-only"; reason: string }
  | { kind: "posting-off"; reason: string }
  | { kind: "connection-expired"; reason: string }
  | { kind: "availability-unknown"; reason: string };

export type Status =
  | "idle"
  | "generating"
  | "consent"
  | "posting"
  | "posted"
  | "rejected"
  | "unknown"
  | "checking";

export interface PostedResult {
  url: string;
  at: string;
  account: string;
  target: string;
}

export interface Message {
  tone: "info" | "success" | "error";
  text: string;
}

export interface Draft {
  key: string;
  text: string;
  /** Increases on every edit the founder makes. */
  revision: number;
  status: Status;
  /** The in-flight generation, posting or check request. */
  requestId?: string;
  /** Generated text waiting for consent to replace the founder's text. */
  pending?: string;
  posted?: PostedResult;
  message?: Message;
  savedAt?: string;
}

export type ComposerEvent =
  | { type: "edit"; text: string }
  | { type: "generate"; requestId: string }
  | { type: "stop-generating" }
  | { type: "generated"; requestId: string; text: string }
  | { type: "generate-failed"; requestId: string; reason: string }
  | { type: "accept-draft" }
  | { type: "keep-mine" }
  | { type: "post"; requestId: string; availability: Availability }
  | { type: "post-succeeded"; requestId: string; result: PostedResult }
  | { type: "post-rejected"; requestId: string; reason: string }
  | { type: "post-unknown"; requestId: string }
  | { type: "check"; requestId: string }
  | { type: "check-found"; requestId: string; result: PostedResult }
  | { type: "check-absent"; requestId: string }
  | { type: "saved"; at: string };

export type Drafts = Record<string, Draft>;

export const draftKey = (product: string, conversation: string, account: string) =>
  `${product}/${conversation}/${account}`;

export const emptyDraft = (key: string): Draft => ({ key, text: "", revision: 0, status: "idle" });

type Verdict = { ok: true } | { ok: false; reason: string };

/** Why Post reply is unavailable, or ok. The reason is shown next to the button (ST7). */
export function canPost(draft: Draft, availability: Availability): Verdict {
  if (availability.kind !== "available") return { ok: false, reason: availability.reason };
  switch (draft.status) {
    case "posting":
      return { ok: false, reason: "Posting…" };
    case "unknown":
    case "checking":
      return { ok: false, reason: "We're checking whether your last reply was posted." };
    case "posted":
      return { ok: false, reason: "You already replied in this conversation." };
    case "generating":
      return { ok: false, reason: "Wait for the draft, or stop it." };
    case "consent":
      return { ok: false, reason: "Choose which text to keep first." };
  }
  if (!draft.text.trim()) return { ok: false, reason: "Write a reply first." };
  return { ok: true };
}

export function canGenerate(draft: Draft, availability: Availability): Verdict {
  if (availability.kind === "view-only") return { ok: false, reason: availability.reason };
  if (["posting", "unknown", "checking", "posted", "consent", "generating"].includes(draft.status)) {
    return { ok: false, reason: "Not available while this reply is being handled." };
  }
  return { ok: true };
}

/** The founder's text is locked while its public fate is open or settled. */
export const isLocked = (draft: Draft) =>
  draft.status === "posting" || draft.status === "unknown" || draft.status === "checking" || draft.status === "posted";

export function reduce(draft: Draft, event: ComposerEvent): Draft {
  const answers = "requestId" in event && event.type !== "generate" && event.type !== "post" && event.type !== "check";
  if (answers && event.requestId !== draft.requestId) return draft; // stale or foreign result

  switch (event.type) {
    case "edit":
      if (isLocked(draft) || draft.status === "consent") return draft;
      return {
        ...draft,
        text: event.text,
        revision: draft.revision + 1,
        status: draft.status === "rejected" ? "idle" : draft.status,
        message: draft.status === "rejected" ? draft.message : undefined,
        savedAt: undefined,
      };

    case "generate":
      if (draft.status !== "idle" && draft.status !== "rejected") return draft;
      return { ...draft, status: "generating", requestId: event.requestId, message: undefined };

    case "stop-generating":
      if (draft.status !== "generating") return draft;
      return { ...draft, status: "idle", requestId: undefined };

    case "generated":
      if (!draft.text.trim()) {
        return {
          ...draft,
          status: "idle",
          requestId: undefined,
          text: event.text,
          revision: draft.revision + 1,
          message: { tone: "info", text: "Draft added. Nothing is sent until you press Post reply." },
        };
      }
      // Never replace typed text without asking (DESIGN.md, ST3, UX14).
      return { ...draft, status: "consent", requestId: undefined, pending: event.text, message: undefined };

    case "generate-failed":
      return {
        ...draft,
        status: "idle",
        requestId: undefined,
        message: { tone: "error", text: `${event.reason} Your text is unchanged.` },
      };

    case "accept-draft":
      if (draft.status !== "consent" || draft.pending === undefined) return draft;
      return {
        ...draft,
        status: "idle",
        text: draft.pending,
        pending: undefined,
        revision: draft.revision + 1,
        message: { tone: "info", text: "Your text was replaced with the draft." },
      };

    case "keep-mine":
      if (draft.status !== "consent") return draft;
      return { ...draft, status: "idle", pending: undefined, message: { tone: "info", text: "Draft discarded. Your text is unchanged." } };

    case "post":
      if (!canPost(draft, event.availability).ok) return draft;
      return { ...draft, status: "posting", requestId: event.requestId, message: undefined };

    case "post-succeeded":
    case "check-found":
      return { ...draft, status: "posted", requestId: undefined, posted: event.result, message: undefined };

    case "post-rejected":
      return {
        ...draft,
        status: "rejected",
        requestId: undefined,
        message: { tone: "error", text: `${event.reason} Your reply is still here.` },
      };

    case "post-unknown":
      return { ...draft, status: "unknown", requestId: undefined, message: undefined };

    case "check":
      if (draft.status !== "unknown") return draft;
      return { ...draft, status: "checking", requestId: event.requestId };

    case "check-absent":
      return {
        ...draft,
        status: "idle",
        requestId: undefined,
        message: { tone: "info", text: "Your reply was not posted. You can post it again." },
      };

    case "saved":
      return { ...draft, savedAt: event.at };
  }
}

/** Route an event to the draft it belongs to. Other drafts are untouched. */
export function reduceDrafts(drafts: Drafts, key: string, event: ComposerEvent): Drafts {
  const current = drafts[key] ?? emptyDraft(key);
  const next = reduce(current, event);
  return next === current ? drafts : { ...drafts, [key]: next };
}

/**
 * After a reload nothing is in flight. A send whose answer never arrived is
 * unknown, never failed: a timeout cannot prove the comment does not exist
 * (ST2, UX16). A generation simply stops.
 */
export function restore(draft: Draft): Draft {
  switch (draft.status) {
    case "posting":
    case "checking":
      return { ...draft, status: "unknown", requestId: undefined };
    case "generating":
      return { ...draft, status: "idle", requestId: undefined };
    default:
      return draft;
  }
}
