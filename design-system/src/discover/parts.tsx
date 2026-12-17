/* Discover components: the vocabulary of the review workspace (UX33). */
import { useId, useState, type MouseEvent } from "react";
import { ActivityBadge, Badge, Button, Icon, Notice } from "../ui";
import type { Availability, Draft } from "./composer";
import type { Conversation, Fit, Requirement } from "./fixtures";

const fitLabel: Record<Fit, string> = { supported: "Supported", unsupported: "Not supported", unknown: "Unknown" };
const fitIcon = { supported: "check", unsupported: "close", unknown: "help" } as const;

export function fitSummary(reqs: Requirement[]) {
  const n = (f: Fit) => reqs.filter((r) => r.fit === f).length;
  return [
    n("unsupported") && `${n("unsupported")} not supported`,
    n("supported") && `${n("supported")} supported`,
    n("unknown") && `${n("unknown")} unknown`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/* ── Conversation row ──────────────────────────────────────────
   A flat row in the queue, never a card (AI1). It is a link so that
   selection is a URL and Back works. */
export function ConversationRow({ c, href, selected, onOpen }: { c: Conversation; href: string; selected?: boolean; onOpen?: (e: MouseEvent<HTMLAnchorElement>) => void }) {
  return (
    <li className="row-item">
      <a
        className="conversation-row"
        href={href}
        aria-current={selected ? "true" : undefined}
        data-id={c.id}
        onClick={onOpen}
      >
        <span className="row-title">{c.title}</span>
        <span className="row-meta t-meta">
          {c.platform} · {c.community} · {c.posted}
        </span>
        <span className="row-facts">
          {c.outcome?.kind === "posted" ? (
            <Badge tone="success">Posted</Badge>
          ) : c.outcome?.kind === "closed" ? (
            <Badge tone="closed">Closed</Badge>
          ) : (
            <ActivityBadge activity={c.activity} />
          )}
          {(c.reason.kind === "changed" || c.reason.kind === "returned") && !c.outcome && <Badge tone="info">Changed</Badge>}
          <span className="t-meta">{c.outcome?.kind === "closed" ? c.outcome.reason : fitSummary(c.requirements)}</span>
        </span>
      </a>
    </li>
  );
}

/* ── Why this is here ─────────────────────────────────────────── */
export function WhyHere({ c }: { c: Conversation }) {
  if (c.outcome) return null;
  const changed = c.reason.kind !== "new";
  return (
    <p className="why-here">
      {changed ? <Badge tone="info">Changed since you last looked</Badge> : <Badge tone="neutral">New</Badge>}
      <span>{c.reason.text}</span>
    </p>
  );
}

/* ── Requirement strip with evidence disclosure ──────────────── */
export function RequirementStrip({ requirements, productName }: { requirements: Requirement[]; productName: string }) {
  return (
    <ul className="requirements" aria-label={`Fit with ${productName}`}>
      {requirements.map((r) => (
        <RequirementItem key={r.need} r={r} />
      ))}
    </ul>
  );
}

function RequirementItem({ r }: { r: Requirement }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <li className={`requirement fit-${r.fit}`}>
      <span className="requirement-line">
        <Icon name={fitIcon[r.fit]} />
        <span className="requirement-need">{r.need}</span>
        <span className="requirement-fit">{fitLabel[r.fit]}</span>
        {r.evidence ? (
          <button type="button" className="disclosure-button hit t-meta" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
            Evidence<span className="visually-hidden"> for {r.need}</span>
            <Icon name="chevronDown" size={12} />
          </button>
        ) : (
          <span className="t-meta">No product fact yet</span>
        )}
      </span>
      {r.evidence && (
        <span className="evidence t-meta" id={id} hidden={!open}>
          {r.evidence.fact} · {r.evidence.source}, checked {r.evidence.checked}
        </span>
      )}
    </li>
  );
}

/* ── Posting availability (a fact, separate from activity and fit) ── */
export function PostingFact({ availability, account, target }: { availability: Availability; account?: string; target: string }) {
  if (availability.kind === "available") {
    return (
      <span className="posting-fact">
        <Icon name="check" /> Available as {account} · {target}
      </span>
    );
  }
  const label = {
    "view-only": "View only",
    "posting-off": "Posting turned off",
    "connection-expired": "Connection expired",
    "availability-unknown": "Not confirmed",
  }[availability.kind];
  return (
    <span className="posting-fact">
      <Icon name="lock" /> <span><span className="posting-fact-label">{label}.</span> {availability.reason}</span>
    </span>
  );
}

/* ── Posting identity line ───────────────────────────────────────
   Account and destination, read before the field and next to Post (D13-3). */
export function PostingIdentity({ account, target, id }: { account: string; target: string; id?: string }) {
  return (
    <p className="posting-identity t-meta" id={id}>
      Posting as <span className="identity-strong">{account}</span> to <span className="identity-strong">{target}</span>
    </p>
  );
}

/* ── Source coverage notice ─────────────────────────────────── */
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
        {kind === "outage" ? `Your last successful check was at ${lastSuccess}. Results below may be out of date.` : "Results from the other sources are complete."}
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

/* ── Submission result: durable, never only a toast (ST8, UX16–17) ── */
export function SubmissionResult({ draft, onCheck, discussionUrl }: { draft: Draft; onCheck: () => void; discussionUrl: string }) {
  if (draft.status === "posted" && draft.posted) {
    const p = draft.posted;
    return (
      <Notice tone="success" title={`Posted as ${p.account}`} actions={
        <a className="link link-inline-icon" href={p.url} target="_blank" rel="noreferrer">
          View reply <Icon name="external" size={12} />
        </a>
      }>
        To {p.target} · {p.at}
      </Notice>
    );
  }
  if (draft.status === "unknown") {
    return (
      <Notice tone="info" role="alert" icon="alert" title="We couldn't confirm whether your reply was posted." actions={
        <>
          <Button size="sm" variant="secondary" icon="refresh" onClick={onCheck}>Check again</Button>
          <a className="link link-inline-icon" href={discussionUrl} target="_blank" rel="noreferrer">
            Open the discussion <Icon name="external" size={12} />
          </a>
        </>
      }>
        Don't send it again while we check. Your text is kept below.
      </Notice>
    );
  }
  if (draft.status === "checking") {
    return (
      <Notice tone="info" title="Checking whether your reply was posted…" icon="refresh">
        Posting stays blocked until we know.
      </Notice>
    );
  }
  if (draft.message) {
    return (
      <Notice tone={draft.message.tone} role={draft.message.tone === "error" ? "alert" : undefined}>
        {draft.message.text}
      </Notice>
    );
  }
  return null;
}
