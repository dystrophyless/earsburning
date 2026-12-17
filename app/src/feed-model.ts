/*
 * Turns /api/discover items into the design-system Conversation the feed post renders.
 * Nothing here is invented: posts without a fit check carry no match score, and
 * sources report no reactions or replies.
 */
import type { Conversation, Outcome, View } from "@ds/discover/fixtures";
import type { Decision, Feed, FeedItem } from "./api";

export const DAY = 24 * 60;

export function minutesSince(iso: string, now = Date.now()) {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? 0 : Math.max(0, Math.floor((now - t) / 60000));
}

/** Inbox holds undecided and watched posts; Done holds skipped and replied ones. */
export function viewOf(decision: Decision | null): View {
  return decision === "pass" || decision === "replied" ? "done" : "new";
}

const clock = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

export function outcomeOf(item: FeedItem): Outcome | undefined {
  if (item.decision === "pass") return { kind: "skipped" };
  if (item.decision === "replied") return { kind: "replied", at: clock(item.decided) };
  return undefined;
}

export function toConversation(item: FeedItem, feed: Feed, now = Date.now()): Conversation {
  const stale = feed.state === "stale";
  return {
    id: item.id,
    productId: item.productId,
    title: item.title,
    platform: item.platform as Conversation["platform"],
    community: item.community,
    // Interim until the design-system post takes optional fit and engagement (#56):
    // no author, score or counts come from the sources.
    author: "",
    activity: "active",
    activityFact: "",
    reason: { kind: "new", text: "" },
    metrics: { match: 0, reactions: 0, responses: 0, minutes: minutesSince(item.posted, now) },
    url: item.url,
    requirements: [],
    replies: stale
      ? { kind: "unknown", reason: `Sources couldn't be checked since ${clock(feed.last_success)}.` }
      : { kind: "open" },
    post: item.excerpt ? [item.excerpt] : [],
    view: viewOf(item.decision),
    outcome: outcomeOf(item),
  };
}
