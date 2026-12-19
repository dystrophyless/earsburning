import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AppLink, Button, buttonClass, DEFAULT_MINIMUM, EmptyState, FeedPreferences, fitOf, Icon, matches, Notice,
  readPreferences, relevance, Tabs, useFeedback, type Preferences,
} from "@ds";
import { ChoiceMenu } from "@ds/ui/ChoiceMenu";
import { draftKey, emptyDraft } from "@ds/discover/composer";
import { FeedPost, type CopyResult, type FeedPostHandle, type PostActions } from "@ds/discover/FeedPost";
import { useDrafts } from "@ds/discover/store";
import { platformName } from "@ds/discover/platforms";
import { copyConfirmation } from "@ds/discover/post-mode";
import type { Conversation, View } from "@ds/discover/fixtures";
import { api, ApiError, type Access, type Decision, type Feed, type FreeCheckSummary } from "../api";
import { feedView, links } from "../feed-access";
import { DAY, toConversation } from "../feed-model";
import { FROZEN, frozenCopy } from "../free-check-view";
import { useProduct } from "../product";
import { navigate, usePath, useSearch } from "../router";
import { FeedLinks, FeedLoadError, FeedSkeleton, FreeCheck } from "./FreeCheck";
import { SavedDrafts } from "./SavedDrafts";

/** No posting connection exists, so drafts belong to the founder rather than to an account. */
const AUTHOR = "you";
const PENDING_POLL = 4000;
const READY_POLL = 60000;
const time = () => new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

type Load = { status: "loading" } | { status: "no-product" } | { status: "error"; message: string } | { status: "ok"; feed: Feed };
type Age = "all" | "day" | "week" | "month";
type Sort = "match" | "newest";
const PREFERENCES_NS = "app";

export function FeedScreen() {
  const { product } = useProduct();
  const path = usePath();
  const search = useSearch();
  const [access, setAccess] = useState<Access>();
  const [error, setError] = useState(false);
  const [showStart, setShowStart] = useState(false);

  const refreshAccess = useCallback(async () => {
    try {
      const next = await api.access();
      setAccess(next);
      setError(false);
      return next;
    } catch {
      setError(true);
    }
  }, []);
  const updateSummary = useCallback((update: (summary: FreeCheckSummary) => FreeCheckSummary) => {
    setAccess((current) => current && { ...current, free_check: update(current.free_check) });
  }, []);
  useEffect(() => { void refreshAccess(); }, [refreshAccess, path, search, product]);
  useEffect(() => { setShowStart(false); }, [path, search]);
  useEffect(() => {
    if (path === "/feed/drafts" && access && access.mode !== "restricted") navigate("/feed", { replace: true });
  }, [access, path]);

  if (!access) return (
    <div className="feed">
      <header className="feed-head"><h1 className="t-h3">Feed</h1></header>
      {error ? <FeedLoadError retry={() => void refreshAccess()} /> : <FeedSkeleton label="Loading the feed…" />}
    </div>
  );
  const requestedView = new URLSearchParams(search).get("view");
  const view = feedView(access, Boolean(product), requestedView);
  if (path === "/feed/drafts" && access.mode === "restricted") return <SavedDrafts />;
  if (view === "no-product") return <div className="feed"><NoProduct /></div>;
  if (product && (view === "free-check-start" || view === "free-check-result" || (view === "feed-frozen" && showStart))) {
    return <FreeCheck access={access} product={product}
      items={showStart && view === "feed-frozen"
        ? [{ href: "/feed?view=saved", label: "View saved posts" }, ...links(access, view)]
        : links(access, view)}
      updateSummary={updateSummary} refreshAccess={refreshAccess} />;
  }
  return <PostFeed frozen={view === "feed-frozen" ? access : undefined} runFreeCheck={() => setShowStart(true)}
    refreshAccess={refreshAccess} />;
}

function NoProduct() {
  return (
    <EmptyState title="Tell us about your product before we look for posts." icon="settings"
      actions={<AppLink className={buttonClass({ variant: "primary" })} href="/product">Set up your product</AppLink>}>
      Add a name and the phrases buyers use when they ask for something like it.
    </EmptyState>
  );
}

function PostFeed({ frozen, runFreeCheck, refreshAccess }: {
  frozen?: Access; runFreeCheck: () => void; refreshAccess: () => Promise<Access | undefined>;
}) {
  const { product } = useProduct();
  const { announce, toast } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [view, setView] = useState<View>("new");
  const [age, setAge] = useState<Age>("all");
  const [open, setOpen] = useState<string>();
  const [sort, setSort] = useState<Sort>("match");
  const [editingPreferences, setEditingPreferences] = useState(false);
  const [savedPreferences, setSavedPreferences] = useState<Record<string, Preferences>>({});
  const [copied, setCopied] = useState<{ id: string; result: CopyResult }>();
  const { drafts, dispatch, get } = useDrafts("app");
  const posts = useRef<Record<string, FeedPostHandle | null>>({});
  const saveTimers = useRef<Record<string, number>>({});
  const readonly = Boolean(frozen);

  const fetchFeed = useCallback(async () => {
    try {
      setLoad({ status: "ok", feed: await api.feed() });
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setLoad({ status: "no-product" });
      else if (!(e instanceof ApiError && (e.status === 401 || e.status === 403)))
        setLoad((l) => (l.status === "ok" ? l : { status: "error", message: e instanceof Error ? e.message : String(e) }));
    }
  }, []);

  // Reload when the product changes; poll quickly while the first search runs.
  useEffect(() => { void fetchFeed(); }, [fetchFeed, product?.product, product?.phrases.join("\n")]);
  const state = load.status === "ok" ? load.feed.state : undefined;
  useEffect(() => {
    if (readonly || load.status !== "ok") return;
    const timer = window.setTimeout(() => void fetchFeed(), state === "pending" ? PENDING_POLL : READY_POLL);
    return () => window.clearTimeout(timer);
  }, [load, state, fetchFeed, readonly]);

  const feed = load.status === "ok" ? load.feed : undefined;
  const items = useMemo(() => (feed ? feed.items.map((i) => toConversation(i, feed)) : []), [feed]);
  // Minimum match and sources apply to the Inbox; Done keeps everything the founder handled.
  const productName = product?.product ?? "";
  const sources = product?.sources ?? [];
  const preferences = savedPreferences[productName] ?? readPreferences(PREFERENCES_NS, productName, sources);
  const narrowed = preferences.minimum > 0 || preferences.sources.length < sources.length;
  const customized = preferences.minimum !== DEFAULT_MINIMUM || preferences.sources.length < sources.length;
  const inbox = items.filter((c) => c.view === "new");
  const inView = view === "new" ? inbox.filter((c) => matches(c, preferences)) : items.filter((c) => c.view === "done");
  const groups: Record<Age, Conversation[]> = {
    all: inView,
    day: inView.filter((c) => c.metrics.minutes < DAY),
    week: inView.filter((c) => c.metrics.minutes < 7 * DAY),
    month: inView.filter((c) => c.metrics.minutes < 30 * DAY),
  };
  // Stable sorting keeps the server's #145 order for ties and unnumbered posts.
  const visible = [...groups[age]].sort((a, b) => sort === "match"
    ? relevance(fitOf(b)) - relevance(fitOf(a))
    : a.metrics.minutes - b.metrics.minutes);
  const done = items.filter((c) => c.view === "done").length;

  /** Save a decision; the feed shows it at once and rolls back if the server refuses. */
  const decide = async (c: Conversation, decision: Decision) => {
    if (!feed || readonly) return;
    const before = feed.items.find((item) => item.id === c.id);
    if (!before) return;
    const now = new Date().toISOString();
    setLoad({ status: "ok", feed: { ...feed, items: feed.items.map((i) => (i.id === c.id ? { ...i, decision, decided: now } : i)) } });
    try {
      const saved = await api.decide(c.id, decision);
      // The decision endpoint can return an item without the match attached by GET.
      setLoad((l) => {
        if (l.status !== "ok") return l;
        const items = l.feed.items.map((item) =>
          item.id === saved.id ? { ...saved, match: saved.match ?? item.match } : item);
        return { status: "ok", feed: { ...l.feed, items } };
      });
      return true;
    } catch (e) {
      setLoad((l) => l.status === "ok" ? {
        status: "ok", feed: { ...l.feed, items: l.feed.items.map((item) =>
          item.id === c.id && item.decided === now && item.decision === decision ? before : item) },
      } : l);
      if (e instanceof ApiError && e.status === 403 && e.code !== "verify") {
        toast({ text: FROZEN });
        void refreshAccess();
      } else toast({ text: `Couldn't save that. ${e instanceof Error ? e.message : ""}`.trim() });
      return false;
    }
  };

  const actionsFor = (c: Conversation, index: number): PostActions => {
    const key = draftKey(c.productId, c.id, AUTHOR);
    const previous = feed?.items.find((i) => i.id === c.id)?.decision ?? null;
    const move = async (decision: Decision, message: string) => {
      const next = visible[index + 1] ?? visible[index - 1];
      if (!(await decide(c, decision))) return;
      if (open === c.id) setOpen(undefined);
      toast({ text: message, action: { label: "Undo", run: () => {
        void decide(c, previous ?? "watch").then((ok) => {
          if (!ok) return;
          announce("Undone.");
          window.setTimeout(() => posts.current[c.id]?.focusTitle(true), 0);
        });
      } } });
      if (next) window.setTimeout(() => posts.current[next.id]?.focusTitle(), 0);
    };
    return {
      edit: (text) => {
        dispatch(key, { type: "edit", text });
        setCopied(undefined);
        window.clearTimeout(saveTimers.current[key]);
        saveTimers.current[key] = window.setTimeout(() => dispatch(key, { type: "saved", at: time() }), 600);
      },
      suggest: () => {
        const requestId = Math.random().toString(36).slice(2, 10);
        dispatch(key, { type: "generate", requestId });
        // The reducer drops answers for a stopped or replaced request; announce only the current one.
        const current = () => get(key).requestId === requestId;
        const fallback = "The AI couldn't draft a reply. Write it yourself.";
        void (async () => {
          let reason = fallback;
          try {
            const { text } = await api.draftReply(c.id);
            if (!current()) return;
            if (text?.trim()) {
              dispatch(key, { type: "generated", requestId, text });
              announce("Draft ready.");
              return;
            }
          } catch (e) {
            if (e instanceof ApiError && e.status === 403 && e.code !== "verify") {
              toast({ text: FROZEN });
              void refreshAccess();
              reason = FROZEN;
            } else if (e instanceof ApiError && e.message && !e.message.startsWith("Request failed")) {
              reason = e.message;
            }
            if (!current()) return;
          }
          dispatch(key, { type: "generate-failed", requestId, reason });
          announce(`${reason} Your text is unchanged.`);
        })();
      },
      stop: () => dispatch(key, { type: "stop-generating" }),
      accept: () => dispatch(key, { type: "accept-draft" }),
      keep: () => dispatch(key, { type: "keep-mine" }),
      copyAndOpen: async () => {
        try {
          await navigator.clipboard.writeText(get(key).text);
        } catch {
          setCopied({ id: c.id, result: "failed" });
          return;
        }
        window.open(c.url, "_blank", "noopener,noreferrer");
        setCopied({ id: c.id, result: "copied" });
        announce(readonly ? copyConfirmation("readonly", platformName(c.platform))
          : `Copied. Paste it in the thread on ${c.platform}, then mark the post as replied.`);
      },
      dismissCopy: () => setCopied(undefined),
      markReplied: () => { setCopied(undefined); void move("replied", "Marked as replied. It's in Done."); },
      skip: () => void move("pass", "Skipped. It's in Done."),
      restore: () => void move("watch", "Moved back to Inbox."),
    };
  };

  const banner = frozen && frozenCopy(frozen);
  return (
    <div className={readonly ? "feed free-check" : "feed"}>
      <header className="feed-head">
        <div className={readonly ? "free-check-heading" : "feed-title"}>
          <h1 className="t-h3">Feed</h1>
          {frozen && <FeedLinks items={links(frozen, "feed-frozen")} />}
          {!readonly && feed && <ChoiceMenu label="Folder" value={view} onChange={(v) => { setOpen(undefined); setAge("all"); setView(v); }}
            options={[{ id: "new", label: "Inbox" }, { id: "done", label: `Done (${done})` }]} />}
        </div>
        {banner && (
          <Notice heading="h2" tone="neutral" icon="clock" title={banner.title} actions={(
            <>
              {banner.run === "primary" && <Button variant="primary" onClick={runFreeCheck}>Run free check</Button>}
              <AppLink className={buttonClass({ variant: banner.run === "primary" ? "ghost" : "primary" })}
                href="/billing/plans">{banner.planAction}</AppLink>
              {banner.run === "ghost" && <Button variant="ghost" onClick={runFreeCheck}>Run free check</Button>}
            </>
          )}>{banner.body}</Notice>
        )}
        {readonly && feed && items.length > 0 && (
          <div className="feed-title">
            <ChoiceMenu label="Folder" value={view} onChange={(v) => { setOpen(undefined); setAge("all"); setView(v); }}
              options={[{ id: "new", label: "Inbox" }, { id: "done", label: `Done (${done})` }]} />
          </div>
        )}
        {!readonly && feed?.state === "stale" && (
          <Notice tone="neutral" icon="alert" title="Some sources couldn't be checked.">
            These posts are from the last successful check. Check each thread before you reply.
          </Notice>
        )}
        {feed && (readonly ? items.length > 0 : feed.state === "ready" || feed.state === "stale") && (
          <div className="feed-controls">
            <Tabs idPrefix="feed" label="Post filters" value={age} onChange={(a) => { setOpen(undefined); setAge(a); }} items={[
              { id: "all", label: "All", count: inView.length },
              { id: "day", label: "24 hours", count: groups.day.length },
              { id: "week", label: "7 days", count: groups.week.length },
              { id: "month", label: "30 days", count: groups.month.length },
            ]} />
            <div className="feed-tools">
              <ChoiceMenu label="Sort posts" value={sort} onChange={setSort} options={[
                { id: "match", label: "Most relevant" },
                { id: "newest", label: "Latest first" },
              ]} />
              <Button variant="ghost" onClick={() => setEditingPreferences(true)}>
                Feed preferences{customized && <Icon name="check" />}
              </Button>
            </div>
            {editingPreferences && product && (
              <FeedPreferences key={productName} productName={productName} sources={sources} inbox={inbox}
                value={preferences} onClose={() => setEditingPreferences(false)} onSave={(next) => {
                  setSavedPreferences((all) => ({ ...all, [productName]: next }));
                  setOpen(undefined);
                  setAge("all");
                  try {
                    localStorage.setItem(`discover-preferences:${PREFERENCES_NS}:${productName}`, JSON.stringify(next));
                    toast({ text: "Feed preferences saved on this device." });
                  } catch {
                    toast({ text: "Preferences apply only until you reload." });
                  }
                }} />
            )}
          </div>
        )}
        {readonly && <p className="t-meta">Not checking for new posts.</p>}
      </header>
      <div id="feed-panel">
        {load.status === "loading" || (!readonly && feed?.state === "pending") ? (
          <FeedSkeleton label={readonly ? "Loading the feed…" : "Checking your sources…"} />
        ) : load.status === "no-product" ? (
          <NoProduct />
        ) : load.status === "error" ? (
          <FeedLoadError retry={() => void fetchFeed()}>{load.message}</FeedLoadError>
        ) : readonly && !items.length ? (
          <EmptyState title="You have no saved posts." icon="clock"
            actions={<AppLink className={buttonClass({})} href="/feed">Back to feed</AppLink>} />
        ) : !readonly && feed?.state === "unavailable" ? (
          <EmptyState title="Your sources couldn't be checked." icon="alert" actions={<Button onClick={() => void fetchFeed()}>Check again</Button>}>
            We'll try again in 15 minutes. Nothing was found yet for {product?.product ?? "your product"}.
          </EmptyState>
        ) : visible.length ? (
          <div className="posts">
            {visible.map((c, i) => (
              <FeedPost key={c.id} ref={(h) => { posts.current[c.id] = h; }} c={c}
                mode={readonly ? "readonly" : "full"} notice={readonly ? FROZEN : undefined}
                draft={drafts[draftKey(c.productId, c.id, AUTHOR)] ?? emptyDraft(draftKey(c.productId, c.id, AUTHOR))}
                editorOpen={open === c.id} copy={copied?.id === c.id ? copied.result : undefined}
                onEditor={(on) => { setOpen(on ? c.id : undefined); if (!on) setCopied(undefined); }}
                actions={actionsFor(c, i)} />
            ))}
          </div>
        ) : age !== "all" ? (
          <EmptyState title="No posts match this filter." icon="search" actions={<Button onClick={() => setAge("all")}>Show all</Button>}>
            Try another post filter.
          </EmptyState>
        ) : view === "new" && narrowed && inbox.length > 0 ? (
          <EmptyState title="No posts match these preferences." icon="search"
            actions={<Button onClick={() => setEditingPreferences(true)}>Edit preferences</Button>}>
            Select more sources or lower the minimum match score.
          </EmptyState>
        ) : view === "done" ? (
          <EmptyState title="Nothing done yet." icon="clock">Posts you reply to or skip appear here.</EmptyState>
        ) : readonly ? (
          <EmptyState title="You're caught up." icon="feed">No new posts for {product?.product}.</EmptyState>
        ) : feed?.state === "empty" || !items.length ? (
          <EmptyState title="No matching posts in the sources checked." icon="search"
            actions={<AppLink className={buttonClass({})} href="/product">Edit search phrases</AppLink>}>
            We check again every 15 minutes.
          </EmptyState>
        ) : (
          <EmptyState title="You're caught up." icon="feed">No new posts for {product?.product}. We check again every 15 minutes.</EmptyState>
        )}
      </div>
    </div>
  );
}
