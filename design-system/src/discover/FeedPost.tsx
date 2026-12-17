import { Sparkles } from "lucide-react";
import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { Button, buttonClass, Icon, IconButton, Notice } from "../ui";
import { canGenerate, type Draft } from "./composer";
import type { Conversation } from "./fixtures";
import { Hint } from "../ui/ChoiceMenu";
import { ageLabel, Match, PostMetrics } from "./PostMetrics";
import { PlatformLogo, platformName } from "./platforms";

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
    const top = (document.querySelector(".shell-top")?.getBoundingClientRect().bottom ?? 0) + 8;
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
  }, [editorOpen]);
  // On a phone the sheet is modal. A layout effect, so the page is live again before focus returns to Reply.
  useLayoutEffect(() => {
    if (!editorOpen) return;
    if (!matchMedia(PHONE).matches) return;
    document.documentElement.classList.add("sheet-open");
    // The sheet is modal: everything outside it (and its copy popup) leaves the tab order and the accessibility tree.
    const sheet = articleRef.current?.querySelector<HTMLElement>(".post-editor");
    const made: HTMLElement[] = [];
    for (let node: HTMLElement | null = sheet ?? null; node && node !== document.body; node = node.parentElement) {
      for (const sib of Array.from(node.parentElement?.children ?? [])) {
        if (sib === node || !(sib instanceof HTMLElement) || sib.inert) continue;
        if (sib.matches(".copy-popup, [aria-live], [role=status], [role=alert], script")) continue;
        sib.inert = true;
        made.push(sib);
      }
    }
    return () => {
      document.documentElement.classList.remove("sheet-open");
      for (const el of made) el.inert = false;
    };
  }, [editorOpen]);
  // After Keep or Replace, the choice disappears: put focus back in the text.
  const wasConsent = useRef(false);
  useEffect(() => {
    const now = draft.status === "consent";
    if (wasConsent.current && !now && editorOpen) textRef.current?.focus({ preventScroll: true });
    wasConsent.current = now;
  }, [draft.status, editorOpen]);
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
  /** On a phone the sheet and its copy confirmation are modal: Tab wraps around both. */
  const trapTab = (e: ReactKeyboardEvent) => {
    if (e.key !== "Tab" || !matchMedia(PHONE).matches) return;
    const items = Array.from(articleRef.current?.querySelectorAll<HTMLElement>(
      ':is(.post-editor, .copy-popup) :is(button:not([disabled]), a[href], textarea, input, [tabindex="0"])') ?? [])
      .filter((el) => el.getClientRects().length > 0);
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
  };
  const gen = canGenerate(draft, { kind: "available" });
  const replyTarget = c.author ? `Reply to ${c.author}` : `Reply on ${c.community}`;

  return (
    <article ref={articleRef} className={`post${editorOpen ? " is-writing" : ""}`} aria-labelledby={`${uid}-title`} data-id={c.id}>
      <div className="post-head">
        <p className="post-source t-meta">
          <span><Hint text={c.illustrative ? `Illustrative post on ${c.platform}.` : `Posted on ${platformName(c.platform)}.`}><PlatformLogo platform={c.platform} /></Hint>{c.community === c.platform ? (c.author ?? platformName(c.platform)) : c.community}</span>
          {c.community !== c.platform && c.author && <span>{c.author}</span>}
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
        <section className="post-editor" id={`${uid}-editor`} aria-label={`${replyTarget}: ${c.title}`}
          onKeyDown={(e) => {
            if (e.key === "Escape") { e.preventDefault(); close(); return; }
            trapTab(e);
          }}>
          <div className="sheet-head">
            <p className="sheet-title">{c.title}</p>
            <Match c={c} />
          </div>
          <label className="reply-to" htmlFor={`${uid}-text`}>
            {c.author ? <>Reply to <span className="reply-author">{c.author}</span></> : <>Reply on <span className="reply-author">{c.community}</span></>}
          </label>
          {c.replies.kind === "unknown" && <Notice tone="neutral" icon="alert">{c.replies.reason} Check the thread before you reply.</Notice>}
          {draft.status === "consent" && draft.pending !== undefined && (
            <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
              <>
                <Button size="sm" variant="primary" onClick={actions.accept}>Replace my text</Button>
                <Button size="sm" onClick={actions.keep}>Keep my text</Button>
              </>
            }>
              <blockquote className="pending-draft" tabIndex={0} aria-label="Suggested draft">{draft.pending}</blockquote>
            </Notice>
          )}
          {draft.message && draft.status !== "consent" && (
            <Notice tone={draft.message.tone} role={draft.message.tone === "error" ? "alert" : undefined}>{draft.message.text}</Notice>
          )}
          <textarea
            ref={textRef}
            id={`${uid}-text`}
            className="textarea reply-field"
            rows={2}
            placeholder="Write a reply"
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
                <Button size="sm" variant="ghost" onClick={actions.markReplied}>Replied</Button>
              </>
            }>
              Your browser blocked copying. Select the text, copy it yourself and paste it in the thread on {c.platform}. Your text is unchanged.
            </Notice>
          )}
          <div className="reply-bar">
            <p className="reply-note t-meta" id={`${uid}-note`}>
              {hasDraft ? (draft.savedAt ? `Saved ${draft.savedAt} · ` : "Saving… · ") : ""}You post it yourself on {platformName(c.platform)}
            </p>
            {draft.status !== "consent" && <span className="reply-actions">
              <Button size="sm" variant="ghost" onClick={close}>Cancel</Button>
              {draft.status === "generating" ? (
                <>
                  <Button size="sm" loading>Drafting…</Button>
                  <Button size="sm" variant="ghost" onClick={actions.stop}>Stop</Button>
                </>
              ) : (
                <Button size="sm" variant={hasDraft ? "ghost" : "primary"} unavailable={!gen.ok} onClick={actions.suggest}>
                  <Sparkles size={16} aria-hidden="true" />{hasDraft ? "Redraft with AI" : "Draft with AI"}
                </Button>
              )}
              {hasDraft && (
                <Button size="sm" variant="primary" ref={copyButton} icon="external" onClick={actions.copyAndOpen}>
                  Copy &amp; open post
                </Button>
              )}
            </span>}
          </div>
        </section>
      )}
      {editorOpen && copy === "copied" && (
        <div className="toast-region copy-popup" role="region" aria-label="Reply copied" ref={popup} onKeyDown={trapTab}>
          <div className="toast">
            <p><strong>Copied.</strong> Paste it in the post on {platformName(c.platform)}, then press Replied.</p>
            <Button size="sm" variant="primary" onClick={actions.markReplied}>Replied</Button>
            <IconButton icon="close" label="Dismiss copy confirmation" tooltipPlacement="bottom" onClick={dismissCopy} />
          </div>
        </div>
      )}
    </article>
  );
});
