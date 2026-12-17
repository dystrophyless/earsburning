/* Small Discover pieces shared by the feed and the catalog. */
import { useId, useState } from "react";
import { Icon, Notice } from "../ui";
import type { Activity } from "../ui";
import type { Fit, Requirement } from "./fixtures";

const join = (items: string[]) =>
  items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

/**
 * The fit in one plain sentence: what the person needs and whether the
 * product covers it. Facts, never a score (design review, Pass 4).
 */
/**
 * The one deciding fact for the feed; the full list stays under Details.
 * `changed` is the need the latest update is about, so the line can say "it".
 */
export function fitSentence(reqs: Requirement[], productName: string, changed?: string) {
  const of = (f: Fit) => reqs.filter((r) => r.fit === f).map((r) => r.need);
  const [yes, no, unknown] = [of("supported"), of("unsupported"), of("unknown")];
  if (no.length) return `${productName} doesn't cover ${no.length === 1 && no[0] === changed ? "it" : join(no)}.`;
  const lead = changed && yes.includes(changed)
    ? `${productName} covers it`
    : `${productName} covers ${yes.length === reqs.length ? (reqs.length === 1 ? yes[0] : `all ${reqs.length} needs`) : `${yes.length} of ${reqs.length} needs`}`;
  return unknown.length ? `${lead}. Not known yet: ${join(unknown)}.` : `${lead}.`;
}

/** Activity as a fact with a time; the burn-red dot only while people are still talking. */
export function ActivityLine({ activity, fact }: { activity: Activity; fact: string }) {
  return (
    <span className={`activity-line activity-${activity}`}>
      {activity === "active" && <span className="activity-dot" aria-hidden="true" />}
      <span>{fact}</span>
      {activity === "active" && <span className="visually-hidden"> (still active)</span>}
    </span>
  );
}

const fitLabel: Record<Fit, string> = { supported: "Covered", unsupported: "Not covered", unknown: "Not known" };
const fitIcon = { supported: "check", unsupported: "close", unknown: "help" } as const;

/** Requirements with the product fact behind each, shown under "Details". */
export function RequirementList({ requirements }: { requirements: Requirement[] }) {
  return (
    <ul className="requirements">
      {requirements.map((r) => (
        <li key={r.need} className={`requirement fit-${r.fit}`}>
          <Icon name={fitIcon[r.fit]} />
          <span>
            <span className="requirement-need">{r.need.charAt(0).toUpperCase() + r.need.slice(1)}</span> <span className="requirement-fit">· {fitLabel[r.fit]}</span>
            <span className="requirement-evidence t-meta">
              {r.evidence ? `${r.evidence.fact} — ${r.evidence.source}, checked ${r.evidence.checked}` : "No product fact yet"}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/* Source coverage: zero results during an outage must not look like a quiet day. */
export function CoverageNotice({ kind, lastSuccess, sources }: { kind: "partial" | "outage"; lastSuccess: string; sources: { source: string; state: string; when: string }[] }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const failed = sources.filter((s) => s.state !== "Checked").length;
  return (
    <Notice
      tone={kind === "outage" ? "error" : "neutral"}
      icon="alert"
      title={kind === "outage" ? "We couldn't complete the latest check." : `${failed} source couldn't be checked.`}
      actions={
        <button type="button" className="disclosure-button hit" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
          View coverage <Icon name="chevronDown" size={12} />
        </button>
      }
    >
      <span>
        {kind === "outage" ? `Your last successful check was at ${lastSuccess}. The posts below may be out of date.` : "Posts from the other sources are complete."}
      </span>
      <ul className="coverage-list" id={id} hidden={!open}>
        {sources.map((s) => (
          <li key={s.source}>
            <span>{s.source}</span>
            <span className="t-meta">{s.state} · {s.when}</span>
          </li>
        ))}
      </ul>
    </Notice>
  );
}
