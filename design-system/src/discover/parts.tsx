/* Small Discover pieces shared by the feed and the catalog. */
import { useId, useState } from "react";
import { Icon, Notice } from "../ui";
import type { Activity } from "../ui";
import type { Conversation, Fit, Requirement, Verdict } from "./fixtures";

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

/** Activity as a neutral counter: a time fact, never an alarm colour (premortem, #56). */
export function ActivityLine({ activity, fact }: { activity: Activity; fact: string }) {
  return (
    <span className={`activity-line activity-${activity}`}>
      <Icon name="comment" size={16} />
      <span>{fact}</span>
      {activity === "active" && <span className="visually-hidden"> (still active)</span>}
    </span>
  );
}

export function verdictOf(c: Conversation): Verdict {
  if (c.verdict) return c.verdict;
  const yes = c.requirements.filter((r) => r.fit === "supported").length;
  const no = c.requirements.filter((r) => r.fit === "unsupported").length;
  return no === 0 ? "fits" : yes === 0 ? "no-fit" : "partial";
}

export const verdictText: Record<Verdict, string> = { fits: "Fits", partial: "Partial", "no-fit": "No fit" };
const verdictIcon = { fits: "check", partial: "help", "no-fit": "close" } as const;

/** The verdict a reader scans first: icon plus word, never colour alone. */
export function VerdictLabel({ verdict }: { verdict: Verdict }) {
  return (
    <span className={`verdict verdict-${verdict}`}>
      <Icon name={verdictIcon[verdict]} size={16} />
      {verdictText[verdict]}
    </span>
  );
}

/** One short signal per need: ✓ covered, ✕ not covered, ? not known. */
export function Signals({ requirements, max = 4 }: { requirements: Requirement[]; max?: number }) {
  const order = { unsupported: 0, supported: 1, unknown: 2 } as const;
  const sorted = [...requirements].sort((a, b) => order[a.fit] - order[b.fit]);
  const shown = sorted.slice(0, max);
  return (
    <ul className="signals" aria-label="Needs">
      {shown.map((r) => (
        <li key={r.need} className={`signal fit-${r.fit}`}>
          <Icon name={fitIcon[r.fit]} size={16} />
          <span>{r.short ?? r.need}</span>
          <span className="visually-hidden"> — {fitLabel[r.fit]}</span>
        </li>
      ))}
      {sorted.length > max && <li className="signal signal-more">+{sorted.length - max}</li>}
    </ul>
  );
}

/** A neutral monogram for the source platform; no third-party logos. */
export function PlatformMark({ platform }: { platform: string }) {
  const mark = platform === "Hacker News" ? "HN" : platform === "Stack Exchange" ? "SE" : platform === "Indie Hackers" ? "IH" : platform.charAt(0);
  return <span className="platform-mark" aria-hidden="true">{mark}</span>;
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
