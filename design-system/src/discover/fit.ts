/*
 * Live cards use the server's verified match summary. Illustrative cards can
 * calculate the same summary locally from sample requirements.
 */

export type Fit = "supported" | "unsupported" | "unknown";

export interface Requirement {
  /** What the buyer needs, in their terms. */
  need: string;
  /** Two or three words for compact lists. */
  short?: string;
  fit: Fit;
  /** Contradictions cap the percentage only for mandatory requirements. */
  must?: boolean;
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
      /** What filters and sorting use: the score, capped at 49 when a mandatory requirement does not fit. */
      effective: number;
      band: MatchBand;
      label: string;
      confirmed: number;
      total: number;
      /** True when at least one mandatory requirement does not fit. */
      capped: boolean;
      /** The main reason, for the tooltip. */
      reason: string;
    };

export type MatchSummary =
  | { state: "checked"; percentage: number; band: MatchBand; confirmed: number; total: number; reason: string }
  | { state: "no_requirements"; percentage: null; band: null; confirmed: 0; total: 0; reason: string }
  | { state: "not_checked" | "off"; percentage: null; band: null; confirmed: null; total: null; reason: string };

interface MatchSource {
  match?: MatchSummary;
  requirements?: Requirement[];
}

export const WEAK_CAP = 49;

const neutralHints = {
  no_requirements: "The post names no requirement to check against your product facts.",
  not_checked: "Not checked against your product facts yet.",
  off: "The fit check is off.",
};

const notChecked: MatchSummary = {
  state: "not_checked", percentage: null, band: null, confirmed: null, total: null, reason: neutralHints.not_checked,
};
const noRequirements: MatchSummary = {
  state: "no_requirements", percentage: null, band: null, confirmed: 0, total: 0, reason: neutralHints.no_requirements,
};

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

function fitOfRequirements(requirements: Requirement[] | undefined): FitResult {
  if (requirements === undefined) return { kind: "unchecked" };
  if (requirements.length === 0) return { kind: "none" };
  const total = requirements.length;
  const confirmed = requirements.filter((r) => r.fit === "supported").length;
  const mandatoryMisfit = requirements.find((r) => r.fit === "unsupported" && r.must !== false);
  const misfit = requirements.find((r) => r.fit === "unsupported");
  const unknown = requirements.find((r) => r.fit === "unknown");
  const score = Math.round(100 * confirmed / total);
  const capped = mandatoryMisfit !== undefined;
  const effective = capped ? Math.min(score, WEAK_CAP) : score;
  const { band, label } = matchBand(effective);
  const main = mandatoryMisfit ?? misfit ?? unknown;
  const reason = main ? reasonFor(main) : total === 1 ? "The one requirement is confirmed by your product facts." : `All ${total} requirements are confirmed by your product facts.`;
  return { kind: "scored", score, effective, band, label, confirmed, total, capped, reason };
}

/** Prefer the published summary, using requirements only for the reference fixtures. */
export function fitOf(conversation: MatchSource): MatchSummary;
export function fitOf(requirements: Requirement[] | undefined): FitResult;
export function fitOf(source: MatchSource | Requirement[] | undefined): MatchSummary | FitResult {
  if (source === undefined || Array.isArray(source)) return fitOfRequirements(source);
  if (source.match) return source.match;

  const fit = fitOfRequirements(source.requirements);
  if (fit.kind === "unchecked") return notChecked;
  if (fit.kind === "none") return noRequirements;
  return {
    state: "checked",
    percentage: fit.effective,
    band: fit.band,
    confirmed: fit.confirmed,
    total: fit.total,
    reason: fit.confirmed === fit.total ? "All requirements are confirmed by your product facts." : fit.reason,
  };
}

export function matchLabel(match: MatchSummary): string {
  if (match.state === "checked") return `${match.percentage}% match`;
  return match.state === "no_requirements" ? "No requirements" : "Not checked yet";
}

/** Text for the badge tooltip. */
export function fitHint(fit: MatchSummary | FitResult): string {
  if ("state" in fit) {
    if (fit.state !== "checked") return neutralHints[fit.state];
    return `${labels[fit.band]}. ${sentence(fit.reason)} ${fit.confirmed} of ${fit.total} requirements confirmed.`;
  }

  if (fit.kind === "unchecked") return neutralHints.not_checked;
  if (fit.kind === "none") return neutralHints.no_requirements;
  // Preserve the original tooltip for callers passing a requirement-only result.
  if (fit.confirmed === fit.total) return `${fit.label}. ${fit.total === 1 ? "Your product facts confirm the one requirement." : `Your product facts confirm all ${fit.total} requirements.`}`;
  const share = `${fit.confirmed} of ${fit.total} requirements confirmed.`;
  return `${fit.label}. ${fit.reason} ${share}${fit.capped ? " One requirement does not fit, so the match stays Weak." : ""}`;
}

function percentageOf(fit: MatchSummary | FitResult): number | null {
  if ("state" in fit) return fit.percentage;
  return fit.kind === "scored" ? fit.effective : null;
}

/** Every unnumbered state remains visible at any minimum. */
export function passesMinimum(fit: MatchSummary | FitResult, minimum: number): boolean {
  const percentage = percentageOf(fit);
  return percentage === null || percentage >= minimum;
}

/** Most relevant puts scored posts first and gives all unnumbered posts the same rank. */
export function relevance(fit: MatchSummary | FitResult): number {
  return percentageOf(fit) ?? -1;
}
