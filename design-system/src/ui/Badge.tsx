import type { ReactNode } from "react";

/** Token names stay internal; visitors read the labels (DESIGN.md, UX8). */
export type Activity = "active" | "quiet" | "closed";

export const activityLabel: Record<Activity, string> = {
  active: "Still active",
  quiet: "Going quiet",
  closed: "Closed",
};

export type BadgeTone = Activity | "info" | "success" | "error" | "planned" | "neutral";

export function Badge({ tone, dot, children }: { tone: BadgeTone; dot?: boolean; children: ReactNode }) {
  return (
    <span className={`badge badge-${tone}`}>
      {dot && <span className="badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

/** Activity is time, not a score: the badge plus a time fact, e.g. "New reply today". */
export function ActivityBadge({ activity, fact }: { activity: Activity; fact?: string }) {
  return (
    <span className="activity">
      <Badge tone={activity} dot={activity === "active"}>
        {activityLabel[activity]}
      </Badge>
      {fact && <span className="t-meta">{fact}</span>}
    </span>
  );
}
