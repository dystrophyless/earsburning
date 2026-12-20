import type { ReactNode } from "react";
import { Badge as AffectBadge, type BadgeTone as AffectBadgeTone } from "./affect/badge";

/** Token names stay internal; visitors read the labels (DESIGN.md, UX8). */
export type Activity = "active" | "quiet" | "closed";

export const activityLabel: Record<Activity, string> = {
  active: "Still active",
  quiet: "Going quiet",
  closed: "Closed",
};

export type BadgeTone = Activity | "info" | "success" | "error" | "planned" | "neutral";

const badgeTones: Record<BadgeTone, AffectBadgeTone> = {
  active: "success",
  quiet: "warning",
  closed: "neutral",
  error: "danger",
  planned: "purple",
  info: "info",
  success: "success",
  neutral: "neutral",
};

export function Badge({ tone, dot, children }: { tone: BadgeTone; dot?: boolean; children: ReactNode }) {
  const active = tone === "active";
  return (
    <AffectBadge tone={badgeTones[tone]} dot={active || dot} className={active ? "badge-active" : undefined}>
      {children}
    </AffectBadge>
  );
}

/** Activity is time, not a score: the badge plus a time fact, e.g. "New reply today". */
export function ActivityBadge({ activity, fact }: { activity: Activity; fact?: string }) {
  return (
    <span className="activity">
      <Badge tone={activity}>{activityLabel[activity]}</Badge>
      {fact && <span className="t-meta">{fact}</span>}
    </span>
  );
}
