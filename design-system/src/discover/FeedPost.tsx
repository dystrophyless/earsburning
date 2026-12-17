import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { Button, buttonClass, Icon, IconButton, Notice } from "../ui";
import { canGenerate, type Draft } from "./composer";
import type { Conversation, Product } from "./fixtures";
import { ActivityLine, fitSentence, RequirementList, Signals, verdictOf, VerdictLabel } from "./parts";
import { PlatformLogo } from "./platforms";

export interface PostActions {
  edit: (text: string) => void;
  suggest: () => void;
  stop: () => void;
  accept: () => void;
  keep: () => void;
  copyAndOpen: () => void;
  markReplied: () => void;
  skip: () => void;
  save: () => void;
  unsave: () => void;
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
  product: Product;
  draft: Draft;
  editorOpen: boolean;
  copy: CopyResult;
  onEditor: (open: boolean) => void;
  actions: PostActions;
}

const EXCERPT_LINES = 2;
const PHONE = "(max-width: 599.98px)";
const whyLabel = { fits: "Why it fits", partial: "Why it partly fits", "no-fit": "Why it doesn't fit" } as const;

/**
 * One found post. The verdict and the buyer's needs come first, the buyer's
 * words sit in a quote, and our analysis opens on request in a tinted panel.
 * Reply opens a threaded editor under the post; on a phone it becomes a
 * full-screen sheet. EarsBurning never posts: the founder replies in the thread.
 */
export const FeedPost = forwardRef<FeedPostHandle, Props>(function FeedPost({ c, product, draft, editorOpen, copy, onEditor, actions }, ref) {
  const uid = useId();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const replyRef = useRef<HTMLButtonElement>(null);
  const footRef = useRef<HTMLDivElement>(null);
  const articleRef = useRef<HTMLElement>(null);
  const anchor = useRef<number | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [why, setWhy] = useState(false);
  const long = c.post.join(" ").length > 160 || c.post.length > 1;
  const hasDraft = draft.text.trim().length > 0;
  const closed = c.replies.kind === "closed";
  const done = c.view === "done";
  const verdict = verdictOf(c);
  const changed = c.reason.kind !== "new";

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
    <article ref={articleRef} className={`post post-${verdict}${editorOpen ? " is-writing" : ""}`} aria-labelledby={`${uid}-title`} data-id={c.id}>
      <div className="post-head">
        <p className="post-source t-meta">
          <PlatformLogo platform={c.platform} />
          <span className="post-community">{c.community}</span>
          <span> · {c.platform} · {c.posted}</span>
          {changed && <span> · updated</span>}
          {!done && <span className="post-activity"> · <ActivityLine activity={c.activity} fact={c.activityFact} /></span>}
        </p>
        <a className="post-open link-inline-icon" href={c.url} target="_blank" rel="noreferrer" aria-label={`Open the thread on ${c.platform} (new tab)`}>
          <Icon name="external" size={16} />
        </a>
        <VerdictLabel verdict={verdict} />
      </div>

      <h2 className="post-title" id={`${uid}-title`} ref={titleRef} tabIndex={-1}>{c.title}</h2>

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
        <div className="post-signals">
          <Signals requirements={c.requirements} />
          <button type="button" className={`why-toggle hit${why ? " is-open" : ""}`} aria-expanded={why} aria-controls={`${uid}-why`} onClick={() => setWhy(!why)}>
            {whyLabel[verdict]} <Icon name="chevronDown" size={12} />
          </button>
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
            <Button variant="ghost" size="sm" onClick={actions.restore}>Move back to New</Button>
          ) : (
            <>
              <Button variant="ghost" size="sm" onClick={actions.skip}>Skip</Button>
              {c.view === "saved" ? (
                <Button variant="ghost" size="sm" aria-pressed="true" onClick={actions.unsave}>Saved</Button>
              ) : (
                <Button variant="ghost" size="sm" onClick={actions.save}>Save</Button>
              )}
              {closed ? (
                <span className="post-closed t-meta">Replies closed</span>
              ) : !editorOpen && (
                <Button ref={replyRef} variant="primary" size="sm" aria-expanded={false} aria-controls={`${uid}-editor`} onClick={() => onEditor(true)}>
                  {hasDraft ? "Continue reply" : "Reply"}
                </Button>
              )}
            </>
          )}
        </span>
      </div>

      <div className="post-why" id={`${uid}-why`} hidden={!why}>
        {changed && <p className="why-changed"><span className="t-label">What changed</span> {c.reason.text.replace(/^Back for another look: /, "")}</p>}
        <p>{fitSentence(c.requirements, product.name, changed ? c.reason.need : undefined)}</p>
        <RequirementList requirements={c.requirements} />
        <p className="t-meta">
          Replies: {c.replies.kind === "open" ? `open on ${c.platform}. You reply there from your own account.` : c.replies.reason}
        </p>
      </div>

      {editorOpen && (
        <section className="post-editor" id={`${uid}-editor`} aria-label={`Reply to ${c.author}: ${c.title}`}
          onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); close(); } }}>
          <div className="sheet-head">
            <p className="sheet-title">{c.title}</p>
            <VerdictLabel verdict={verdict} />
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
          {copy === "copied" && (
            <Notice tone="info" title="Copied." actions={<Button size="sm" variant="primary" onClick={actions.markReplied}>Mark as replied</Button>}>
              Paste it in the thread on {c.platform}. When it's posted, mark this post as replied.
            </Notice>
          )}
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
                <Button size="sm" variant={hasDraft ? "ghost" : "primary"} icon="draft" unavailable={!gen.ok} onClick={actions.suggest}>
                  {hasDraft ? "Redraft" : "Draft"}
                </Button>
              )}
              {hasDraft && (
                <Button size="sm" variant="primary" icon="external" unavailable={draft.status === "consent"} onClick={actions.copyAndOpen}>
                  Copy &amp; open
                </Button>
              )}
            </span>
          </div>
        </section>
      )}
    </article>
  );
});
