import type { Access, FreeCheckSummary, FreeCheckView, ReplyDraft } from "./api";

type Result = NonNullable<FreeCheckView["result"]>;
type Rerun = FreeCheckSummary["rerun"];

export const DRAFT_LIMIT = "You've used your 3 free AI drafts.";
export const FROZEN = "Your feed is paused. Choose a plan to make changes.";
export const RERUN_REQUIRED = "Edit your product description or phrases to run one more free check.";
export const CHECKS_USED = "You've used your free checks.";
export const CHECK_FAILED = "The check couldn't finish. This didn't use up your free check.";

export const mediumDate = (iso: string) => new Date(iso).toLocaleDateString("en-US", { dateStyle: "medium" });
export const sourceList = (sources: string[]) =>
  new Intl.ListFormat("en-US", { style: "short", type: "conjunction" }).format(sources).replace(/,? & /, " and ");
export const draftCounter = (used: number) => `AI drafts: ${used} of 3 used`;
export const unscoredLine = (count: number) => count ? `${count} posts couldn't be scored and aren't shown.` : null;

function eligibilityNote(eligible: boolean) {
  return eligible
    ? "Both plans start with a 7-day free trial. A card is required, and we'll email you 2 days before the first charge."
    : "You've already used your free trial. You'll be charged when you subscribe.";
}

export function outcomeCopy(result: Result, eligible: boolean, rerun: Rerun) {
  if (result.outcome === "offer") return {
    tone: "success" as const,
    title: `We found ${result.qualifying} posts with a match of 70% or higher.`,
    body: "Keep watching for new posts with Starter at $19 / month or Pro at $39 / month.",
    note: eligibilityNote(eligible),
    action: { label: eligible ? "Compare plans" : "Choose a plan", href: "/billing/plans" },
  };
  return {
    tone: "neutral" as const,
    title: "This category is quiet right now.",
    body: `In the last 30 days we found ${result.qualifying} posts with a match of 70% or higher.`,
    details: [
      ["Sources", sourceList(result.sources)],
      ["Phrases", result.terms.join(", ")],
      ["Dates", `${mediumDate(result.window.start)} to ${mediumDate(result.window.end)}`],
    ],
    note: rerun === "available" ? "Edit your search phrases and run one more free check." : null,
    action: rerun === "available" ? { label: "Edit search phrases", href: "/product" } : null,
  };
}

export function checkStage(view: FreeCheckView | null, attempt: FreeCheckSummary["attempt"]) {
  const state = view?.attempt.state ?? attempt;
  if (state === "running") return "running";
  if (view?.result) return state === "failed" ? "failed-rerun" : "result";
  if (state === "failed") return "failed";
  return state === "done" ? "loading" : "ready";
}

export function draftResponse(resultId: number, reply: ReplyDraft) {
  if (reply.current === false || reply.check_id !== resultId || reply.drafts_used === undefined) {
    return { savedOnly: true } as const;
  }
  return { savedOnly: false, used: reply.drafts_used } as const;
}

export function frozenCopy(access: Access) {
  if (access.free_check.checks_used > 0) return {
    title: "Your feed is paused.",
    body: `Your saved posts and decisions are kept, but we've stopped looking for new posts. ${eligibilityNote(access.trial_eligible)}`,
    planAction: access.trial_eligible ? "Start free trial" : "Choose a plan",
    run: null,
  };
  if (access.ended) {
    const { plan, kind, date } = access.ended;
    return {
      title: "Your feed is paused.",
      body: `Your ${plan === "starter" ? "Starter" : "Pro"} ${kind} ended on ${mediumDate(date)}. Your saved posts and decisions are kept, but we've stopped looking for new posts. You can still run one free check of the last 30 days.`,
      planAction: "Choose a plan",
      run: "ghost" as const,
    };
  }
  return {
    title: "earsburning now needs a plan to keep looking for posts.",
    body: "Your saved posts and decisions are kept. New posts have stopped. Run a free check of the last 30 days to see what you'd get.",
    planAction: "See plans",
    run: "primary" as const,
  };
}
