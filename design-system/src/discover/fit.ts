/*
 * The match badge, computed in code. The model only extracts what the buyer
 * requires; each requirement is then compared with the saved product facts.
 *   score = confirmed requirements / all requirements
 * A requirement a fact contradicts caps the badge at Weak, whatever the
 * share. A requirement without a fact is unknown: it lowers the share but
 * never counts as confirmed. The tooltip carries the main reason.
 */

export type Fit = "supported" | "unsupported" | "unknown";

export interface Requirement {
  /** What the buyer needs, in their terms. */
  need: string;
  /** Two or three words for compact lists. */
  short?: string;
  fit: Fit;
  /** The product fact that decides it, with where the fact comes from. */
  evidence?: { fact: string; source: string; checked: string };
  /**
   * One plain sentence for the badge tooltip, e.g. "Asks for LinkedIn on the
   * free plan; you have it on paid plans only." Generated from need and fact when absent.
   */
  reason?: string;
}

export type MatchBand = "strong" | "good" | "moderate" | "weak";

export type FitResult =
  | { kind: "unchecked" }
  | { kind: "none" }
  | {
      kind: "scored";
      /** Share of confirmed requirements, 0–100. */
      score: number;
      /** What filters and sorting use: the score, capped at 49 when a requirement does not fit. */
      effective: number;
      band: MatchBand;
      label: string;
      confirmed: number;
      total: number;
      /** True when at least one requirement does not fit. */
      capped: boolean;
      /** The main reason, for the tooltip. */
      reason: string;
    };

export const WEAK_CAP = 49;

const labels: Record<MatchBand, string> = { strong: "Strong match", good: "Good match", moderate: "Moderate match", weak: "Weak match" };

export function matchBand(score: number): { band: MatchBand; label: string } {
  const band: MatchBand = score > 80 ? "strong" : score >= 70 ? "good" : score >= 50 ? "moderate" : "weak";
  return { band, label: labels[band] };
}

const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
const sentence = (s: string) => (/[.!?]$/.test(s) ? s : `${s}.`);

export function reasonFor(r: Requirement): string {
  if (r.reason) return r.reason;
  if (r.fit === "unsupported") return sentence(`Asks for ${r.need}${r.evidence ? `; your facts say: ${lower(r.evidence.fact)}` : ""}`);
  if (r.fit === "unknown") return sentence(`Not confirmed: ${r.need}. Add a product fact to check it`);
  return sentence(`Asks for ${r.need}${r.evidence ? `; ${lower(r.evidence.fact)}` : ""}`);
}

/**
 * `undefined` requirements mean the fit check has not run yet; an empty
 * list means it ran and found nothing the buyer requires.
 */
export function fitOf(requirements: Requirement[] | undefined): FitResult {
  if (requirements === undefined) return { kind: "unchecked" };
  if (requirements.length === 0) return { kind: "none" };
  const total = requirements.length;
  const confirmed = requirements.filter((r) => r.fit === "supported").length;
  const misfit = requirements.find((r) => r.fit === "unsupported");
  const unknown = requirements.find((r) => r.fit === "unknown");
  const score = Math.round((confirmed / total) * 100);
  const capped = misfit !== undefined;
  const { band, label } = capped ? matchBand(0) : matchBand(score);
  const main = misfit ?? unknown;
  const reason = main ? reasonFor(main) : total === 1 ? "The one requirement is confirmed by your product facts." : `All ${total} requirements are confirmed by your product facts.`;
  return { kind: "scored", score, effective: capped ? Math.min(score, WEAK_CAP) : score, band, label, confirmed, total, capped, reason };
}

/** Text for the badge tooltip. */
export function fitHint(fit: FitResult): string {
  if (fit.kind === "unchecked") return "Not checked against your product facts yet.";
  if (fit.kind === "none") return "The post names no requirement to check against your product facts.";
  // Everything confirmed: the reason already says so, a count would repeat it.
  if (fit.confirmed === fit.total) return `${fit.label}. ${fit.total === 1 ? "Your product facts confirm the one requirement." : `Your product facts confirm all ${fit.total} requirements.`}`;
  const share = `${fit.confirmed} of ${fit.total} requirements confirmed.`;
  return `${fit.label}. ${fit.reason} ${share}${fit.capped ? " One requirement does not fit, so the match stays Weak." : ""}`;
}

/** Filters keep unchecked posts visible: nothing is hidden on a score that does not exist. */
export function passesMinimum(fit: FitResult, minimum: number): boolean {
  return fit.kind !== "scored" || fit.effective >= minimum;
}

/** Sort key for Most relevant: scored posts by effective score, then unchecked ones. */
export function relevance(fit: FitResult): number {
  return fit.kind === "scored" ? fit.effective : -1;
}
