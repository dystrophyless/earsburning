import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { Button, Icon, Notice } from "../ui";
import { canGenerate, type Draft } from "./composer";
import type { Conversation, Product } from "./fixtures";
import { ActivityLine, fitSentence, RequirementList } from "./parts";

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
  focusTitle: () => void;
}

interface Props {
  c: Conversation;
  product: Product;
  draft: Draft;
  editorOpen: boolean;
  copied: boolean;
  onEditor: (open: boolean) => void;
  actions: PostActions;
}

const EXCERPT_LINES = 3;

/**
 * One found post. Source and essence first, details on request, and the
 * comment editor opens right under the post (owner direction, #56).
 * EarsBurning never posts: the founder replies in the thread.
 */
export const FeedPost = forwardRef<FeedPostHandle, Props>(function FeedPost({ c, product, draft, editorOpen, copied, onEditor, actions }, ref) {
  const uid = useId();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const commentRef = useRef<HTMLButtonElement>(null);
  const articleRef = useRef<HTMLElement>(null);
  const anchor = useRef<number | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [details, setDetails] = useState(false);
  const long = c.post.join(" ").length > 240 || c.post.length > 1;
  const hasDraft = draft.text.trim().length > 0;
  const closed = c.replies.kind === "closed";
  const done = c.view === "done";

  useImperativeHandle(ref, () => ({ focusTitle: () => titleRef.current?.focus({ preventScroll: true }) }), []);

  // Opening moves focus into the field; closing keeps the reader's place and returns focus to Comment.
  useEffect(() => {
    if (!editorOpen) return;
    textRef.current?.focus({ preventScroll: true });
    // Bring the whole editor into view without jumping past the post.
    const editor = articleRef.current?.querySelector(".post-editor");
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    editor?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [editorOpen]);
  useLayoutEffect(() => {
    if (editorOpen || anchor.current === null) return;
    const button = commentRef.current;
    if (button) {
      const drift = button.getBoundingClientRect().top - anchor.current;
      if (drift) window.scrollBy(0, drift);
      button.focus({ preventScroll: true });
    }
    anchor.current = null;
  }, [editorOpen]);

  // Keep the field visible when a software keyboard shrinks the viewport.
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv || !editorOpen) return;
    const on = () => document.activeElement === textRef.current && textRef.current?.scrollIntoView({ block: "nearest" });
    vv.addEventListener("resize", on);
    return () => vv.removeEventListener("resize", on);
  }, [editorOpen]);

  const close = () => {
    // Keep the Comment row where the reader sees it, or bring it just into view.
    const top = commentRef.current?.getBoundingClientRect().top;
    anchor.current = top === undefined ? null : Math.min(Math.max(top, 96), window.innerHeight - 96);
    onEditor(false);
  };
  const gen = canGenerate(draft, { kind: "available" });

  return (
    <article ref={articleRef} className={editorOpen ? "post is-writing" : "post"} aria-labelledby={`${uid}-title`} data-id={c.id}>
      <p className="post-source t-meta">
        <span className="post-source-text">
          <span className="post-community">{c.community}</span> · {c.platform} · {c.author} · {c.posted}
        </span>
        <a className="post-open link-inline-icon" href={c.url} target="_blank" rel="noreferrer" aria-label={`Open the thread on ${c.platform} (new tab)`}>
          <Icon name="external" />
        </a>
      </p>

      <h2 className="post-title" id={`${uid}-title`} ref={titleRef} tabIndex={-1}>{c.title}</h2>

      <div className={expanded || !long ? "post-body" : "post-body is-clamped"} style={{ ["--lines" as string]: EXCERPT_LINES }} lang={c.lang} id={`${uid}-body`}>
        {c.post.map((p, i) => <p key={i}>{p}</p>)}
      </div>
      {long && (
        <button type="button" className="text-button hit" aria-expanded={expanded} aria-controls={`${uid}-body`} onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show less" : "Show more"}
        </button>
      )}

      <p className="post-fit">
        {c.reason.kind !== "new" && <span className="post-update">Update: {c.reason.text.replace(/^Back for another look: /, "")} </span>}
        {fitSentence(c.requirements, product.name)}{" "}
        <button type="button" className="text-button hit" aria-expanded={details} aria-controls={`${uid}-details`} onClick={() => setDetails(!details)}>
          {details ? "Hide details" : "Details"}
        </button>
      </p>
      <div className="post-details" id={`${uid}-details`} hidden={!details}>
        <RequirementList requirements={c.requirements} />
        <p className="t-meta">
          Replies: {c.replies.kind === "open" ? `open on ${c.platform}. You reply there from your own account.` : c.replies.reason}
        </p>
      </div>

      <div className="post-foot">
        <span className="post-status t-meta">
          {done && c.outcome ? (
            c.outcome.kind === "replied" ? `You replied · ${c.outcome.at}` : c.outcome.kind === "skipped" ? "Skipped" : `Closed · ${c.outcome.reason}`
          ) : (
            <>
              <ActivityLine activity={c.activity} fact={c.activityFact} />
              {hasDraft && !editorOpen && <span className="post-draft-flag"> · Draft saved</span>}
            </>
          )}
        </span>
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
              ) : (
                <Button
                  ref={commentRef}
                  variant={editorOpen ? "secondary" : "primary"}
                  size="sm"
                  aria-expanded={editorOpen}
                  aria-controls={`${uid}-editor`}
                  onClick={() => (editorOpen ? close() : onEditor(true))}
                >
                  {editorOpen ? "Hide" : hasDraft ? "Continue draft" : "Comment"}
                </Button>
              )}
            </>
          )}
        </span>
      </div>

      {editorOpen && (
        <section className="post-editor" id={`${uid}-editor`} aria-label={`Comment editor: ${c.title}`}
          onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); close(); } }}>
          {c.replies.kind === "unknown" && <Notice tone="neutral" icon="alert">{c.replies.reason} Check the thread before you reply.</Notice>}
          {draft.status === "consent" && draft.pending !== undefined && (
            <Notice tone="info" title="A suggested draft is ready. Replace your text with it?" actions={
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
          <label className="field-label" htmlFor={`${uid}-text`}>Your comment</label>
          <p className="field-hint" id={`${uid}-hint`}>
            You post it yourself in the thread on {c.platform}. EarsBurning doesn't post for you.
          </p>
          <textarea
            ref={textRef}
            id={`${uid}-text`}
            className="textarea"
            rows={4}
            value={draft.text}
            readOnly={draft.status === "consent"}
            aria-describedby={`${uid}-hint ${uid}-saved`}
            onChange={(e) => actions.edit(e.target.value)}
          />
          <p className="t-meta" id={`${uid}-saved`}>
            {!draft.text ? "Your draft stays on this post if you hide the editor or leave." : draft.savedAt ? `Draft saved · ${draft.savedAt}` : "Saving draft…"}
          </p>
          {copied && (
            <Notice tone="info" title="Copied." actions={<Button size="sm" variant="primary" onClick={actions.markReplied}>Mark as replied</Button>}>
              Paste it in the thread on {c.platform}. When it's posted, mark this post as replied.
            </Notice>
          )}
          <div className="editor-actions">
            {draft.status === "generating" ? (
              <>
                <Button size="sm" loading>Suggesting…</Button>
                <Button size="sm" variant="ghost" onClick={actions.stop}>Stop</Button>
              </>
            ) : (
              <Button size="sm" unavailable={!gen.ok} onClick={actions.suggest}>Suggest a draft</Button>
            )}
            <Button size="sm" variant="ghost" onClick={close}>Hide</Button>
            <Button size="sm" variant="primary" icon="external" className="editor-primary" unavailable={!hasDraft || draft.status === "consent"} aria-describedby={!hasDraft ? `${uid}-saved` : undefined} onClick={actions.copyAndOpen}>
              Copy and open thread
            </Button>
          </div>
        </section>
      )}
    </article>
  );
});
