import { useId, useState, type ReactNode, type Ref } from "react";
import { Icon } from "../ui";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";
import { ageLabel, PostMetrics } from "./PostMetrics";
import { PlatformLogo, platformName } from "./platforms";

const EXCERPT_LINES = 2;

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Wrap whole-word, case-insensitive matches of any name in <mark>. */
export function highlight(text: string, names: readonly string[] = []): ReactNode {
  const wanted = names.filter((n) => n.trim());
  if (!wanted.length) return text;
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_])(${wanted.map(escape).join("|")})(?![\\p{L}\\p{N}_])`, "giu");
  const parts = text.split(pattern);
  return parts.map((part, i) => (i % 2 ? <mark key={i} className="post-mark">{part}</mark> : part));
}

type Reading = Pick<Conversation, "title" | "platform" | "community" | "author" | "metrics" | "url" | "post" | "illustrative" | "lang">;

/**
 * The reading part of a post, shared by every list of other people's posts:
 * source and age, a badge on the right, the title with its link and the
 * quoted text, clamped to two lines with a toggle.
 */
export function PostReading({ c, uid, badge, titleRef, marks }: {
  c: Reading; uid: string; badge?: ReactNode; titleRef?: Ref<HTMLHeadingElement>;
  /** Names to highlight in the title and the quote. */
  marks?: readonly string[];
}) {
  const [expanded, setExpanded] = useState(false);
  const long = c.post.join(" ").length > 160 || c.post.length > 1;
  return (
    <>
      <div className="post-head">
        <p className="post-source t-meta">
          <span><Hint text={c.illustrative ? `Illustrative post on ${c.platform}.` : `Posted on ${platformName(c.platform)}.`}><PlatformLogo platform={c.platform} /></Hint>{c.community === c.platform ? (c.author ?? platformName(c.platform)) : c.community}</span>
          {c.community !== c.platform && c.author && <span>{c.author}</span>}
          <span>{ageLabel(c.metrics.minutes)}</span>
        </p>
        {badge}
      </div>

      <h2 className="post-title" id={`${uid}-title`} ref={titleRef} tabIndex={-1}>
        {highlight(c.title, marks)} <a className="post-open link-inline-icon" href={c.url} target="_blank" rel="noreferrer" aria-label={`Open the thread on ${c.platform} (new tab)`}>
          <Icon name="external" size={16} />
        </a>
      </h2>

      {c.post.length > 0 && (
        <blockquote className="post-quote" cite={c.url}>
          <div className={expanded || !long ? "post-body" : "post-body is-clamped"} style={{ ["--lines" as string]: EXCERPT_LINES }} lang={c.lang} id={`${uid}-body`}>
            {c.post.map((p, i) => <p key={i}>{highlight(p, marks)}</p>)}
          </div>
          {long && (
            <button type="button" className={`quote-toggle hit${expanded ? " is-open" : ""}`} aria-expanded={expanded} aria-controls={`${uid}-body`} aria-label={expanded ? "Show less of the post" : "Show the whole post"} onClick={() => setExpanded(!expanded)}>
              <Icon name="chevronDown" size={16} />
            </button>
          )}
        </blockquote>
      )}
    </>
  );
}

/** A read-only post: the Feed card without reply or decision actions. */
export function PostCard({ c, badge, actions, marks }: { c: Reading & { id: string }; badge?: ReactNode; actions?: ReactNode; marks?: readonly string[] }) {
  const uid = useId();
  return (
    <article className="post" aria-labelledby={`${uid}-title`} data-id={c.id}>
      <PostReading c={c} uid={uid} badge={badge} marks={marks} />
      <div className="post-foot">
        <div className="post-metrics"><PostMetrics c={c} /></div>
        {actions && <span className="post-actions">{actions}</span>}
      </div>
    </article>
  );
}
