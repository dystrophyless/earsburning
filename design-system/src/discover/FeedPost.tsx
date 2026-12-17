import { Sparkles } from "lucide-react";
import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { Button, buttonClass, Icon, IconButton, Notice } from "../ui";
import { canGenerate, type Draft } from "./composer";
import type { Conversation } from "./fixtures";
import { Hint } from "../ui/ChoiceMenu";
import { ageLabel, Match, PostMetrics } from "./PostMetrics";
import { PlatformLogo } from "./platforms";

export interface PostActions {
  edit: (text: string) => void;
  suggest: () => void;
  stop: () => void;
  accept: () => void;
  keep: () => void;
  copyAndOpen: () => void;
  dismissCopy?: () => void;
  markReplied: () => void;
  skip: () => void;
  restore: () => void;
}

export interface FeedPostHandle {
  /** Focus the title; with `reveal`, scroll the post into view only if it is off screen. */
  focusTitle: (reveal?: boolean) => void;
}

/** Result of the last Copy and open press, cleared when the text changes. */
export type CopyResult = "copied" | "failed" | undefined;

interface Props {
  c: Conversation;
  draft: Draft;
  editorOpen: boolean;
  copy: CopyResult;
  onEditor: (open: boolean) => void;
  actions: PostActions;
}

const EXCERPT_LINES = 2;
const PHONE = "(max-width: 599.98px)";
export const FeedPost = forwardRef<FeedPostHandle, Props>(function FeedPost({ c, draft, editorOpen, copy, onEditor, actions }, ref) {
  const uid = useId();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const replyRef = useRef<HTMLButtonElement>(null);
  const footRef = useRef<HTMLDivElement>(null);
  const articleRef = useRef<HTMLElement>(null);
  const copyButton = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const dismissCopy = () => {
    if (popup.current?.contains(document.activeElement)) copyButton.current?.focus({ preventScroll: true });
    actions.dismissCopy?.();
  };
  useEffect(() => {
    if (!editorOpen || copy !== "copied") return;
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      event.stopPropagation();
      dismissCopy();
    };
    window.addEventListener("keydown", escape, true);
    return () => window.removeEventListener("keydown", escape, true);
  }, [editorOpen, copy, actions.dismissCopy]);
  const anchor = useRef<number | null>(null);
  const [expanded, setExpanded] = useState(false);
  const long = c.post.join(" ").length > 160 || c.post.length > 1;
  const hasDraft = draft.text.trim().length > 0;
  const closed = c.replies.kind === "closed";
  const done = c.view === "done";
  useImperativeHandle(ref, () => ({
    focusTitle: (reveal = false) => {
      titleRef.current?.focus({ preventScroll: true });
      if (reveal) articleRef.current?.scrollIntoView({ block: "nearest" });
    },
  }), []);

  /** On a wide screen, keep the field and the main action in view under the sticky bar. */
  const reveal = (smooth: boolean) => {
    if (matchMedia(PHONE).matches) return;
    const field = textRef.current?.getBoundingClientRect();
    const bar = articleRef.current?.querySelector(".reply-bar")?.getBoundingClientRect();
    if (!field || !bar) return;
    const vv = window.visualViewport;
    const bottom = vv ? vv.offsetTop + vv.height : window.innerHeight;
    const top = (document.querySelector(".topbar")?.getBoundingClientRect().bottom ?? 0) + 8;
    let delta = 0;
    if (bar.bottom + 8 > bottom) delta = Math.min(bar.bottom + 8 - bottom, field.top - top);
    else if (field.top < top) delta = field.top - top;
    if (delta) window.scrollBy({ top: delta, behavior: smooth ? "smooth" : "auto" });
  };

  // Opening moves focus into the field; on a phone the page behind the sheet stops scrolling.
  useEffect(() => {
    if (!editorOpen) return;
    textRef.current?.focus({ preventScroll: true });
    reveal(!matchMedia("(prefers-reduced-motion: reduce)").matches);
    if (!matchMedia(PHONE).matches) return;
    document.documentElement.classList.add("sheet-open");
    return () => document.documentElement.classList.remove("sheet-open");
  }, [editorOpen]);
  // Closing keeps the reader's place and returns focus to Reply.
  useLayoutEffect(() => {
    if (editorOpen || anchor.current === null) return;
    const foot = footRef.current;
    if (foot) {
      const drift = foot.getBoundingClientRect().top - anchor.current;
      if (drift) window.scrollBy(0, drift);
    }
    replyRef.current?.focus({ preventScroll: true });
    anchor.current = null;
  }, [editorOpen]);

  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv || !editorOpen) return;
    const on = () => { if (document.activeElement === textRef.current) reveal(false); };
    vv.addEventListener("resize", on);
    return () => vv.removeEventListener("resize", on);
  }, [editorOpen]);

  const close = () => {
    const top = footRef.current?.getBoundingClientRect().top;
    anchor.current = top === undefined ? null : Math.min(Math.max(top, 96), window.innerHeight - 96);
    onEditor(false);
  };
  const gen = canGenerate(draft, { kind: "available" });

  return (
    <article ref={articleRef} className={`post${editorOpen ? " is-writing" : ""}`} aria-labelledby={`${uid}-title`} data-id={c.id}>
      <div className="post-head">
        <p className="post-source t-meta">
          <span><Hint text={`Illustrative post on ${c.platform}.`}><PlatformLogo platform={c.platform} /></Hint>{c.community === c.platform ? c.author : c.community}</span>
          {c.community !== c.platform && <span>{c.author}</span>}
          <span>{ageLabel(c.metrics.minutes)}</span>
        </p>
        <Match c={c} />
      </div>

      <h2 className="post-title" id={`${uid}-title`} ref={titleRef} tabIndex={-1}>
        {c.title} <a className="post-open link-inline-icon" href={c.url} target="_blank" rel="noreferrer" aria-label={`Open the thread on ${c.platform} (new tab)`}>
          <Icon name="external" size={16} />
        </a>
      </h2>

      <blockquote className="post-quote" cite={c.url}>
        <div className={expanded || !long ? "post-body" : "post-body is-clamped"} style={{ ["--lines" as string]: EXCERPT_LINES }} lang={c.lang} id={`${uid}-body`}>
          {c.post.map((p, i) => <p key={i}>{p}</p>)}
        </div>
        {long && (
          <button type="button" className={`quote-toggle hit${expanded ? " is-open" : ""}`} aria-expanded={expanded} aria-controls={`${uid}-body`} aria-label={expanded ? "Show less of the post" : "Show the whole post"} onClick={() => setExpanded(!expanded)}>
            <Icon name="chevronDown" size={16} />
          </button>
        )}
      </blockquote>

      <div className="post-foot" ref={footRef}>
        <div className="post-metrics">
          <PostMetrics c={c} />
          {(done && c.outcome) || (hasDraft && !editorOpen) ? (
            <span className="post-status t-meta">
              {done && c.outcome
                ? c.outcome.kind === "replied" ? `You replied · ${c.outcome.at}` : c.outcome.kind === "skipped" ? "Skipped" : `Closed · ${c.outcome.reason}`
                : "Draft saved"}
            </span>
          ) : null}
        </div>
        <span className="post-actions">
          {done ? (
            <Button variant="ghost" size="sm" onClick={actions.restore}>Move to Inbox</Button>
          ) : (
            <>
              <Button variant="ghost" size="sm" onClick={actions.skip}>Skip</Button>
              {closed ? (
                <Button variant="primary" size="sm" disabled>Replies closed</Button>
              ) : !editorOpen && (
                <Button ref={replyRef} variant="primary" size="sm" aria-expanded={false} aria-controls={`${uid}-editor`} onClick={() => onEditor(true)}>
                  {hasDraft ? "Continue reply" : "Reply"}
                </Button>
              )}
            </>
          )}
        </span>
      </div>

      {editorOpen && (
        <section className="post-editor" id={`${uid}-editor`} aria-label={`Reply to ${c.author}: ${c.title}`}
          onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); close(); } }}>
          <div className="sheet-head">
            <p className="sheet-title">{c.title}</p>
            <Match c={c} />
          </div>
          <div className="reply-head">
            <label className="reply-to" htmlFor={`${uid}-text`}>
              Your reply <span aria-hidden="true">→</span><span className="visually-hidden">to</span> <span className="reply-author">{c.author}</span> <span className="t-meta">on {c.platform}</span>
            </label>
            <IconButton icon="close" label="Close the reply" size="sm" onClick={close} />
          </div>
          {c.replies.kind === "unknown" && <Notice tone="neutral" icon="alert">{c.replies.reason} Check the thread before you reply.</Notice>}
          {draft.status === "consent" && draft.pending !== undefined && (
            <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
              <>
                <Button size="sm" variant="primary" onClick={actions.accept}>Replace my text</Button>
                <Button size="sm" onClick={actions.keep}>Keep my text</Button>
              </>
            }>
              <blockquote className="pending-draft">{draft.pending}</blockquote>
            </Notice>
          )}
          {draft.message && draft.status !== "consent" && (
            <Notice tone={draft.message.tone} role={draft.message.tone === "error" ? "alert" : undefined}>{draft.message.text}</Notice>
          )}
          <textarea
            ref={textRef}
            id={`${uid}-text`}
            className="textarea reply-field"
            rows={4}
            value={draft.text}
            readOnly={draft.status === "consent"}
            aria-describedby={`${uid}-note`}
            onChange={(e) => actions.edit(e.target.value)}
          />
          {copy === "failed" && (
            <Notice tone="error" role="alert" title="Couldn't copy." actions={
              <>
                <Button size="sm" onClick={() => { textRef.current?.focus(); textRef.current?.select(); }}>Select the text</Button>
                <a className={buttonClass({ size: "sm" })} href={c.url} target="_blank" rel="noreferrer">Open the thread (new tab)</a>
                <Button size="sm" variant="ghost" onClick={actions.markReplied}>Mark as replied</Button>
              </>
            }>
              Your browser blocked copying. Select the text, copy it yourself and paste it in the thread on {c.platform}. Your text is unchanged.
            </Notice>
          )}
          <div className="reply-bar">
            <p className="reply-note t-meta" id={`${uid}-note`}>
              {hasDraft ? (draft.savedAt ? `Saved ${draft.savedAt} · ` : "Saving… · ") : ""}You post it yourself on {c.platform}
            </p>
            <span className="reply-actions">
              {draft.status === "generating" ? (
                <>
                  <Button size="sm" loading>Drafting…</Button>
                  <Button size="sm" variant="ghost" onClick={actions.stop}>Stop</Button>
                </>
              ) : (
                <Button size="sm" variant={hasDraft ? "ghost" : "primary"} title={hasDraft ? "Redraft with AI" : "Draft a reply with AI"} unavailable={!gen.ok} onClick={actions.suggest}>
                  <Sparkles size={16} aria-hidden="true" />{hasDraft ? "Redraft" : "Draft"}
                </Button>
              )}
              {hasDraft && (
                <Button size="sm" variant="primary" ref={copyButton} icon="external" unavailable={draft.status === "consent"} onClick={actions.copyAndOpen}>
                  Copy &amp; open
                </Button>
              )}
            </span>
          </div>
        </section>
      )}
      {editorOpen && copy === "copied" && (
        <div className="toast-region copy-popup" role="region" aria-label="Reply copied" ref={popup}>
          <div className="toast">
            <p><strong>Copied.</strong> Paste it in the thread on {c.platform}. Once posted, mark it as replied.</p>
            <Button size="sm" variant="primary" onClick={actions.markReplied}>Mark as replied</Button>
            <IconButton icon="close" label="Dismiss copy confirmation" tooltipPlacement="bottom" onClick={dismissCopy} />
          </div>
        </div>
      )}
    </article>
  );
});
