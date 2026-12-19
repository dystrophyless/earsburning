import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { AppLink, Button, buttonClass, EmptyState, Notice, Skeleton, useFeedback } from "@ds";
import { emptyDraft, reduceDrafts, type ComposerEvent, type Drafts } from "@ds/discover/composer";
import { FeedPost, type CopyResult, type PostActions } from "@ds/discover/FeedPost";
import { platformName } from "@ds/discover/platforms";
import { copyConfirmation } from "@ds/discover/post-mode";
import { api, ApiError, type Access, type Feed, type FreeCheckSummary, type FreeCheckView, type Product } from "../api";
import { toConversation } from "../feed-model";
import {
  CHECK_FAILED, CHECKS_USED, DRAFT_LIMIT, FROZEN, RERUN_REQUIRED, checkStage, draftCounter,
  draftResponse, mediumDate, outcomeCopy, sourceList, unscoredLine,
} from "../free-check-view";

type NavLink = { href: string; label: string };
type SummaryUpdate = (update: (summary: FreeCheckSummary) => FreeCheckSummary) => void;

export function FeedLinks({ items }: { items: NavLink[] }) {
  return items.length > 0 && (
    <nav className="free-check-links" aria-label="Feed views">
      {items.map(({ href, label }) => (
        <AppLink key={href} href={href} className={buttonClass({ variant: "ghost" })}>{label}</AppLink>
      ))}
    </nav>
  );
}

export function FeedSkeleton({ label }: { label: string }) {
  return (
    <div className="feed-loading">
      <p className="t-meta" role="status">{label}</p>
      {[0, 1, 2].map((i) => (
        <div className="post post-skeleton" key={i} aria-hidden="true">
          <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
        </div>
      ))}
    </div>
  );
}

export function FeedLoadError({ retry, children }: { retry: () => void; children?: ReactNode }) {
  return (
    <EmptyState title="Couldn't load the feed." icon="alert" actions={<Button onClick={retry}>Try again</Button>}>
      {children}
    </EmptyState>
  );
}

const retryMessages: Record<string, string> = {
  running: "A free check is already running.",
  rerun_unavailable: RERUN_REQUIRED,
  checks_used: CHECKS_USED,
  profile_required: "Save your product before running a free check.",
  unavailable: CHECK_FAILED,
  not_restricted: "Your feed access has changed.",
};

export function FreeCheck({ access, product, items, updateSummary, refreshAccess }: {
  access: Access;
  product: Product;
  items: NavLink[];
  updateSummary: SummaryUpdate;
  refreshAccess: () => Promise<Access | undefined>;
}) {
  const { toast } = useFeedback();
  const [view, setView] = useState<FreeCheckView | null>(null);
  const [loadingError, setLoadingError] = useState(false);
  const [starting, setStarting] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [completion, setCompletion] = useState<string>();
  const [retry, setRetry] = useState(0);
  const outcomeRef = useRef<HTMLDivElement>(null);
  const retryRef = useRef<HTMLButtonElement>(null);
  const startLock = useRef(false);
  const sawRunning = useRef(false);
  const previousResult = useRef<number | undefined>(undefined);
  const summary = access.free_check;
  const stage = checkStage(view, summary.attempt);
  const result = view?.result;
  const sources = sourceList(product.sources.map(platformName));

  useEffect(() => {
    if (summary.attempt === "none") return;
    let mounted = true;
    let timer: number;
    async function read() {
      try {
        const next = await api.freeCheck();
        if (!mounted) return;
        setLoadingError(false);
        setView(next);
        const attempt = next.attempt.state;
        if (attempt === "running") {
          sawRunning.current = true;
          timer = window.setTimeout(() => void read(), 4000);
        } else if (attempt !== summary.attempt || next.result?.seq !== (summary.checks_used || undefined)) {
          updateSummary((s) => ({
            ...s, attempt, checks_used: next.result?.seq ?? 0, drafts_used: next.result?.drafts_used ?? 0,
            rerun: next.result?.seq === 2 ? "used" : s.rerun,
          }));
          void refreshAccess();
        }
      } catch {
        if (mounted) setLoadingError(true);
      }
    }
    if (summary.attempt === "running") sawRunning.current = true;
    void read();
    return () => { mounted = false; window.clearTimeout(timer); };
  }, [summary.attempt, summary.checks_used, retry, refreshAccess, updateSummary]);

  useEffect(() => {
    if (stage === "failed") retryRef.current?.focus();
    if ((stage === "result" || stage === "failed-rerun") && result && sawRunning.current) {
      sawRunning.current = false;
      if (stage === "result" && previousResult.current !== result.check_id) {
        outcomeRef.current?.querySelector("h2")?.focus();
        setCompletion(result.seq === 2 ? "Check finished. You have 3 new AI drafts." : "Check finished.");
      }
    }
    if (result) previousResult.current = result.check_id;
  }, [stage, result]);

  const start = async () => {
    if (startLock.current) return;
    startLock.current = true;
    setStarting(true);
    setCompletion(undefined);
    try {
      const next = await api.startFreeCheck();
      setView(null);
      updateSummary(() => next);
      setLoadingError(false);
    } catch (error) {
      const code = error instanceof ApiError ? error.code : undefined;
      if (code !== "unavailable") {
        await refreshAccess();
        setRetry((n) => n + 1);
      }
      toast({ text: (code && retryMessages[code]) || CHECK_FAILED });
    } finally {
      startLock.current = false;
      setStarting(false);
    }
  };

  const refreshDraftCount = useCallback(async () => {
    try {
      const saved = await api.savedDrafts();
      updateSummary((s) => ({ ...s, saved_drafts: saved.length }));
    } catch {
      // Opening the feed again will fetch the current count.
    }
  }, [updateSummary]);

  const copy = result && outcomeCopy(result, access.trial_eligible, summary.rerun);
  return (
    <div className="feed free-check">
      <header className="feed-head free-check-heading">
        <h1 className="t-h3">Feed</h1>
        <FeedLinks items={items} />
      </header>
      <div className="visually-hidden" role="status">{completion}</div>
      {loadingError ? <FeedLoadError retry={() => { setLoadingError(false); setRetry((n) => n + 1); }} /> :
        stage === "loading" || (!view && summary.checks_used > 0 && stage !== "running") ? <FeedSkeleton label="Loading the feed…" /> :
        stage === "running" ? (
          <>
            <FeedSkeleton label={`Checking the last 30 days on ${sources}…`} />
            <p className="t-meta">This can take a few minutes. You can leave this page. Your results will be here when you come back.</p>
          </>
        ) : stage === "failed" ? (
          <div role="alert">
            <EmptyState title="The check couldn't finish." icon="alert"
              actions={<Button ref={retryRef} variant="primary" disabled={starting} onClick={() => void start()}>Try again</Button>}>
              Something went wrong on our side or at a source. This didn't use up your free check.
            </EmptyState>
          </div>
        ) : result && copy ? (
          <div className="free-check-flow">
            {stage === "failed-rerun" && (
              <Notice heading="h2" tone="error" title={CHECK_FAILED}
                actions={<Button disabled={starting} onClick={() => void start()}>Try again</Button>} />
            )}
            <div ref={outcomeRef}>
              <Notice heading="h2" tone={copy.tone} title={copy.title} actions={copy.action && (
                <AppLink className={buttonClass({ variant: copy.tone === "success" ? "primary" : "secondary" })}
                  href={copy.action.href}>{copy.action.label}</AppLink>
              )}>
                <div className="free-check-flow">
                  <p>{copy.body}</p>
                  {copy.details && (
                    <dl className="free-check-details">
                      {copy.details.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
                    </dl>
                  )}
                  {copy.note && <p>{copy.note}</p>}
                </div>
              </Notice>
            </div>
            <div className="free-check-summary t-meta">
              <p>Free check · last 30 days · {sourceList(result.sources)} · checked {mediumDate(result.finished)}</p>
              <div className="free-check-summary-actions">
                <p role="status" aria-atomic="true">{draftCounter(Math.max(result.drafts_used, summary.drafts_used))}</p>
                <RerunControl rerun={summary.rerun} starting={starting} open={confirm} setOpen={setConfirm} start={() => void start()} />
              </div>
              {result.unscored > 0 && <p>{unscoredLine(result.unscored)}</p>}
            </div>
            <ResultPosts key={result.check_id} result={result} used={Math.max(result.drafts_used, summary.drafts_used)}
              updateSummary={updateSummary} refreshDraftCount={refreshDraftCount} />
          </div>
        ) : (
          <section className="card free-check-start free-check-flow">
            <h2 className="t-h3">See who asked for something like {product.product}</h2>
            <p>We'll look through the last 30 days on {sources} and show up to 20 posts with a match score. You can draft 3 replies with AI. This check is free and needs no card.</p>
            <p className="t-meta">The check runs once. It doesn't keep looking for new posts.</p>
            <div className="notice-actions">
              <Button variant="primary" disabled={starting} onClick={() => void start()}>{starting ? "Starting…" : "Run free check"}</Button>
              <AppLink className={buttonClass({ variant: "ghost" })} href="/product">Edit product first</AppLink>
              <AppLink className={buttonClass({ variant: "ghost" })} href="/billing/plans">Skip and see plans</AppLink>
            </div>
          </section>
        )}
    </div>
  );
}

function RerunControl({ rerun, starting, open, setOpen, start }: {
  rerun: FreeCheckSummary["rerun"]; starting: boolean; open: boolean; setOpen: (open: boolean) => void; start: () => void;
}) {
  const reason = useId();
  const title = useId();
  const body = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (open && dialog.current && !dialog.current.open) dialog.current.showModal();
  }, [open]);
  if (rerun === "used") return <p>{CHECKS_USED}</p>;

  const available = rerun === "available";
  return (
    <div className="free-check-rerun">
      <Button ref={trigger} unavailable={!available} disabled={starting} aria-describedby={!available ? reason : undefined}
        onClick={() => setOpen(true)}>Check again</Button>
      {available ? <p>1 free check left.</p> : (
        <p id={reason}>{RERUN_REQUIRED} <AppLink href="/product">Edit product</AppLink></p>
      )}
      <dialog ref={dialog} className="free-check-dialog free-check-flow" aria-labelledby={title} aria-describedby={body}
        onClose={() => { setOpen(false); trigger.current?.focus(); }}>
        <h2 className="t-h3" id={title}>Run your last free check?</h2>
        <p id={body}>We'll search the last 30 days again with your current phrases. This replaces your results and gives you 3 new AI drafts. Your previous drafts will still be available in Saved drafts.</p>
        <div className="notice-actions">
          <Button autoFocus variant="primary" onClick={() => { dialog.current?.close(); start(); }}>Run check</Button>
          <Button onClick={() => dialog.current?.close()}>Cancel</Button>
        </div>
      </dialog>
    </div>
  );
}

function ResultPosts({ result, used, updateSummary, refreshDraftCount }: {
  result: NonNullable<FreeCheckView["result"]>;
  used: number;
  updateSummary: SummaryUpdate;
  refreshDraftCount: () => Promise<void>;
}) {
  const { toast, announce } = useFeedback();
  const [drafts, setDrafts] = useState<Drafts>({});
  const latest = useRef<Drafts>({});
  const timers = useRef(new Map<string, { timer: number; save: () => void }>());
  const writes = useRef(new Map<string, Promise<void>>());
  const [open, setOpen] = useState<string>();
  const [copied, setCopied] = useState<{ id: string; result: CopyResult }>();
  const checkId = result.check_id;

  const dispatch = (item: string, event: ComposerEvent) => {
    const next = reduceDrafts(latest.current, item, event);
    latest.current = next;
    setDrafts(next);
  };

  useEffect(() => {
    let mounted = true;
    void api.savedDrafts().then((rows) => {
      if (!mounted) return;
      const saved: Drafts = {};
      for (const row of rows) {
        if (row.check_id === checkId) saved[row.item] = { ...emptyDraft(row.item), text: row.text };
      }
      latest.current = { ...saved, ...latest.current };
      setDrafts(latest.current);
    }).catch(() => {});
    const pending = timers.current;
    return () => {
      mounted = false;
      for (const { timer, save } of pending.values()) {
        window.clearTimeout(timer);
        save();
      }
      pending.clear();
    };
  }, [checkId]);

  const saveOwn = (item: string, text: string) => {
    const previous = timers.current.get(item);
    if (previous) window.clearTimeout(previous.timer);
    const save = () => {
      timers.current.delete(item);
      const write = (writes.current.get(item) ?? Promise.resolve()).then(async () => {
        try {
          await api.saveDraft(checkId, item, text);
          if (latest.current[item]?.text === text) {
            dispatch(item, { type: "saved", at: new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) });
          }
          await refreshDraftCount();
        } catch (error) {
          toast({ text: error instanceof ApiError && error.code === "frozen" ? FROZEN : "Couldn't save your reply. Try again." });
        }
      });
      writes.current.set(item, write);
    };
    timers.current.set(item, { timer: window.setTimeout(save, 600), save });
  };

  const actionsFor = (item: string, url: string, platform: string): PostActions => ({
    edit: (text) => {
      const limited = text.slice(0, 10_000);
      dispatch(item, { type: "edit", text: limited });
      setCopied(undefined);
      saveOwn(item, limited);
    },
    suggest: () => {
      if (used >= 3 || latest.current[item]?.status === "generating") return;
      const requestId = crypto.randomUUID();
      dispatch(item, { type: "generate", requestId });
      void (async () => {
        const fallback = "The AI couldn't draft a reply. Write it yourself.";
        const current = () => latest.current[item]?.requestId === requestId;
        try {
          const pending = timers.current.get(item);
          if (pending) {
            window.clearTimeout(pending.timer);
            pending.save();
          }
          await writes.current.get(item);
          const reply = await api.draftReply(item);
          const change = draftResponse(checkId, reply);
          void refreshDraftCount();
          if (change.savedOnly) return;
          updateSummary((s) => s.checks_used === result.seq ? { ...s, drafts_used: Math.max(s.drafts_used, change.used) } : s);
          if (!current()) return;
          dispatch(item, { type: "generated", requestId, text: reply.text });
          announce("Draft ready.");
        } catch (error) {
          const code = error instanceof ApiError ? error.code : undefined;
          const reason = code === "draft_limit" ? DRAFT_LIMIT : code === "frozen" ? FROZEN : fallback;
          if (code === "draft_limit") {
            updateSummary((s) => s.checks_used === result.seq ? { ...s, drafts_used: 3 } : s);
            toast({ text: DRAFT_LIMIT });
          } else if (code === "frozen") toast({ text: FROZEN });
          if (!current()) return;
          dispatch(item, { type: "generate-failed", requestId, reason });
          announce(`${reason} Your text is unchanged.`);
        }
      })();
    },
    stop: () => dispatch(item, { type: "stop-generating" }),
    accept: () => {
      dispatch(item, { type: "accept-draft" });
      saveOwn(item, latest.current[item].text);
    },
    keep: () => {
      dispatch(item, { type: "keep-mine" });
      saveOwn(item, latest.current[item].text);
    },
    copyAndOpen: async () => {
      try {
        await navigator.clipboard.writeText(latest.current[item]?.text ?? "");
      } catch {
        setCopied({ id: item, result: "failed" });
        return;
      }
      window.open(url, "_blank", "noopener,noreferrer");
      setCopied({ id: item, result: "copied" });
      announce(copyConfirmation("restricted", platformName(platform)));
    },
    dismissCopy: () => setCopied(undefined),
    markReplied: () => {},
    skip: () => {},
    restore: () => {},
  });
  if (!result.items.length) return <EmptyState title="No posts matched in the last 30 days." />;
  const feed: Feed = {
    state: "ready", items: result.items, last_success: result.finished, checked: result.finished,
    productId: result.items[0].productId, terms: result.terms,
  };
  return (
    <div className="posts">
      {result.items.map((item) => (
        <FeedPost key={item.id} c={toConversation(item, feed)} draft={drafts[item.id] ?? emptyDraft(item.id)}
          mode="restricted" aiBlocked={used >= 3}
          notice={<>Sorting posts requires a plan. <AppLink href="/billing/plans">See plans</AppLink></>}
          editorOpen={open === item.id} copy={copied?.id === item.id ? copied.result : undefined}
          onEditor={(on) => { setOpen(on ? item.id : undefined); setCopied(undefined); }}
          actions={actionsFor(item.id, item.url, item.platform)} />
      ))}
    </div>
  );
}
