import { Sparkles } from "lucide-react";
import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { Button, buttonClass, IconButton, Notice } from "../ui";
import { canGenerate, type Draft } from "./composer";
import type { Conversation } from "./fixtures";
import { Match, PostMetrics } from "./PostMetrics";
import { platformName } from "./platforms";
import { PostReading } from "./PostCard";
import { actionsFor, copyConfirmation, type PostMode } from "./post-mode";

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
  mode?: PostMode;
  aiBlocked?: boolean;
  notice?: ReactNode;
}

const PHONE = "(max-width: 599.98px)";
export const FeedPost = forwardRef<FeedPostHandle, Props>(function FeedPost({
  c, draft, editorOpen, copy, onEditor, actions, mode = "full", aiBlocked = false, notice,
}, ref) {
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
  const hasDraft = draft.text.trim().length > 0;
  const closed = c.replies.kind === "closed";
  const done = c.view === "done";
  const allowed = actionsFor(mode);
  const awaitingConsent = allowed.draft && draft.status === "consent";
  const draftLimitReached = allowed.draft && aiBlocked;
  const platform = platformName(c.platform);
  const confirmation = copyConfirmation(mode, platform);
  const noticeId = notice ? `${uid}-actions-note` : undefined;
  const draftLimitId = `${uid}-draft-limit`;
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
      <PostReading c={c} uid={uid} titleRef={titleRef} badge={<Match c={c} />} />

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
          {done && allowed.restore ? (
            <Button variant="ghost" size="sm" onClick={actions.restore}>Move to Inbox</Button>
          ) : (
            <>
              {!done && allowed.skip && <Button variant="ghost" size="sm" onClick={actions.skip}>Skip</Button>}
              {closed && allowed.edit ? (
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
            {!allowed.edit ? "Your reply (read only)" : c.author
              ? <>Reply to <span className="reply-author">{c.author}</span></>
              : <>Reply on <span className="reply-author">{c.community}</span></>}
          </label>
          {allowed.edit && c.replies.kind === "unknown" && <Notice tone="neutral" icon="alert">{c.replies.reason} Check the thread before you reply.</Notice>}
          {awaitingConsent && draft.pending !== undefined && (
            <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
              <>
                <Button size="sm" variant="primary" onClick={actions.accept}>Replace my text</Button>
                <Button size="sm" onClick={actions.keep}>Keep my text</Button>
              </>
            }>
              <blockquote className="pending-draft" tabIndex={0} aria-label="Suggested draft">{draft.pending}</blockquote>
            </Notice>
          )}
          {allowed.draft && draft.message && !awaitingConsent && (
            <Notice tone={draft.message.tone} role={draft.message.tone === "error" ? "alert" : undefined}>{draft.message.text}</Notice>
          )}
          <textarea
            ref={textRef}
            id={`${uid}-text`}
            className="textarea reply-field"
            rows={2}
            placeholder={allowed.edit ? "Write a reply" : undefined}
            value={draft.text}
            readOnly={!allowed.edit || awaitingConsent}
            aria-describedby={`${uid}-note`}
            onChange={allowed.edit ? (e) => actions.edit(e.target.value) : undefined}
          />
          {copy === "failed" && (
            <Notice tone="error" role="alert" title="Couldn't copy." actions={
              <>
                <Button size="sm" onClick={() => { textRef.current?.focus(); textRef.current?.select(); }}>Select the text</Button>
                <a className={buttonClass({ size: "sm" })} href={c.url} target="_blank" rel="noreferrer">Open the thread (new tab)</a>
                {allowed.markReplied && <Button size="sm" variant="ghost" onClick={actions.markReplied}>Replied</Button>}
              </>
            }>
              Your browser blocked copying. Select the text, copy it yourself and paste it in the thread on {c.platform}. Your text is unchanged.
            </Notice>
          )}
          <div className="reply-bar">
            <p className="reply-note t-meta" id={`${uid}-note`}>
              {hasDraft && draft.savedAt && `Saved ${draft.savedAt} · `}
              {hasDraft && !draft.savedAt && allowed.edit && "Saving… · "}
              You post it yourself on {platform}
            </p>
            {!awaitingConsent && <span className="reply-actions" role={noticeId ? "group" : undefined}
              aria-label={noticeId ? "Reply actions" : undefined} aria-describedby={noticeId}>
              <Button size="sm" variant="ghost" onClick={close}>Cancel</Button>
              {allowed.draft && (draft.status === "generating" ? (
                <>
                  <Button size="sm" loading>Drafting…</Button>
                  <Button size="sm" variant="ghost" onClick={actions.stop}>Stop</Button>
                </>
              ) : (
                <Button size="sm" variant={hasDraft ? "ghost" : "primary"} unavailable={draftLimitReached || !gen.ok}
                  aria-describedby={draftLimitReached ? draftLimitId : undefined} onClick={actions.suggest}>
                  <Sparkles size={16} aria-hidden="true" />{hasDraft ? "Redraft with AI" : "Draft with AI"}
                </Button>
              ))}
              {hasDraft && (
                <Button size="sm" variant="primary" ref={copyButton} icon="external" onClick={actions.copyAndOpen}>
                  Copy &amp; open post
                </Button>
              )}
            </span>}
            {(notice || draftLimitReached) && <div style={{ flexBasis: "100%" }}>
              {notice && <p className="t-meta" id={noticeId}>{notice}</p>}
              {draftLimitReached && <p className="t-meta" id={draftLimitId}>
                You've used your 3 free AI drafts. <a className="link" href="/billing/plans">See plans</a>
              </p>}
            </div>}
          </div>
        </section>
      )}
      {editorOpen && copy === "copied" && (
        <div className="toast-region copy-popup" role="region" aria-label="Reply copied" ref={popup} onKeyDown={trapTab}>
          <div className="toast">
            <p><strong>Copied.</strong>{confirmation.slice("Copied.".length)}</p>
            {allowed.markReplied && <Button size="sm" variant="primary" onClick={actions.markReplied}>Replied</Button>}
            <IconButton icon="close" label="Dismiss copy confirmation" tooltipPlacement="bottom" onClick={dismissCopy} />
          </div>
        </div>
      )}
      {mode !== "full" && <p className="visually-hidden" role="status">
        {editorOpen && copy === "copied" ? confirmation : ""}
      </p>}
    </article>
  );
});
