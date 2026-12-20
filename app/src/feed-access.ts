import type { Access } from "./api";

export type FeedView = "normal" | "no-product" | "free-check-start" | "free-check-result" | "feed-frozen";

export function feedView(access: Access, hasProduct: boolean, requestedView: string | null = null): FeedView {
  if (access.mode !== "restricted") return "normal";
  if (!hasProduct) return "no-product";

  const { saved_posts, free_check } = access;
  const hasResult = free_check.checks_used > 0;
  if (requestedView === "saved" && saved_posts) return "feed-frozen";
  if (requestedView === "check" && hasResult) return "free-check-result";
  if (free_check.attempt === "running") return "free-check-start";
  if (hasResult) return "free-check-result";
  return saved_posts ? "feed-frozen" : "free-check-start";
}

export function links(access: Access, view: FeedView) {
  const { saved_posts, free_check } = access;
  const result = view === "free-check-result";
  const frozen = view === "feed-frozen";
  const running = view === "free-check-start" && free_check.attempt === "running";
  const rerunning = running && free_check.checks_used > 0;
  const items: { href: "/feed?view=saved" | "/feed?view=check" | "/feed/drafts"; label: string }[] = [];

  if (access.mode !== "restricted") return items;
  if (saved_posts && (running || result)) items.push({ href: "/feed?view=saved", label: "View saved posts" });
  if (frozen && free_check.checks_used > 0) items.push({ href: "/feed?view=check", label: "View free check results" });
  if ((result || frozen || rerunning) && free_check.saved_drafts > 0) items.push({ href: "/feed/drafts", label: "Saved drafts" });
  return items;
}
