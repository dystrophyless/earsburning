import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AppLink, Button, buttonClass, DEFAULT_MINIMUM, EmptyState, FeedPreferences, fitOf, Icon, matches, Notice,
  readPreferences, relevance, Skeleton, Tabs, useFeedback, type Preferences,
} from "@ds";
import { ChoiceMenu } from "@ds/ui/ChoiceMenu";
import { draftKey, emptyDraft } from "@ds/discover/composer";
import { FeedPost, type CopyResult, type FeedPostHandle, type PostActions } from "@ds/discover/FeedPost";
import { useDrafts } from "@ds/discover/store";
import type { Conversation, View } from "@ds/discover/fixtures";
import { api, ApiError, type Decision, type Feed } from "../api";
import { DAY, toConversation } from "../feed-model";
import { useProduct } from "../product";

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
    if (load.status !== "ok") return;
    const timer = window.setTimeout(() => void fetchFeed(), state === "pending" ? PENDING_POLL : READY_POLL);
    return () => window.clearTimeout(timer);
  }, [load, state, fetchFeed]);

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
    if (!feed) return;
    const before = feed;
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
      setLoad({ status: "ok", feed: before });
      toast({ text: `Couldn't save that. ${e instanceof Error ? e.message : ""}`.trim() });
      return false;
    }
  };

  const actionsFor = (c: Conversation, index: number): PostActions => {
    const key = draftKey(c.productId, c.id, AUTHOR);
    const previous = feed?.items.find((i) => i.id === c.id)?.decision ?? null;
    const move = async (decision: Decision, message: string) => {
      const next = visible[index + 1] ?? visible[index - 1];
      if (open === c.id) setOpen(undefined);
      if (!(await decide(c, decision))) return;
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
            if (!current()) return;
            // A response without a server sentence (e.g. a proxy error page) keeps the fallback.
            if (e instanceof ApiError && e.message && !e.message.startsWith("Request failed")) reason = e.message;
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
        announce(`Copied. Paste it in the thread on ${c.platform}, then mark the post as replied.`);
      },
      dismissCopy: () => setCopied(undefined),
      markReplied: () => { setCopied(undefined); void move("replied", "Marked as replied. It's in Done."); },
      skip: () => void move("pass", "Skipped. It's in Done."),
      restore: () => void move("watch", "Moved back to Inbox."),
    };
  };

  return (
    <div className="feed">
      <header className="feed-head">
        <div className="feed-title">
          <h1 className="t-h3">Feed</h1>
          {feed && <ChoiceMenu label="Folder" value={view} onChange={(v) => { setOpen(undefined); setAge("all"); setView(v); }}
            options={[{ id: "new", label: "Inbox" }, { id: "done", label: `Done (${done})` }]} />}
        </div>
        {feed?.state === "stale" && (
          <Notice tone="neutral" icon="alert" title="Some sources couldn't be checked.">
            These posts are from the last successful check. Check each thread before you reply.
          </Notice>
        )}
        {feed && (feed.state === "ready" || feed.state === "stale") && (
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
      </header>
      <div id="feed-panel">
        {load.status === "loading" || feed?.state === "pending" ? (
          <div className="feed-loading">
            <p className="t-meta" role="status">Checking your sources…</p>
            {[0, 1, 2].map((i) => (
              <div className="post post-skeleton" key={i} aria-hidden="true">
                <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
              </div>
            ))}
          </div>
        ) : load.status === "no-product" ? (
          <EmptyState title="Tell us about your product before we look for posts." icon="settings"
            actions={<AppLink className={buttonClass({ variant: "primary" })} href="/product">Set up your product</AppLink>}>
            Add a name and the phrases buyers use when they ask for something like it.
          </EmptyState>
        ) : load.status === "error" ? (
          <EmptyState title="Couldn't load the feed." icon="alert" actions={<Button onClick={() => void fetchFeed()}>Try again</Button>}>
            {load.message}
          </EmptyState>
        ) : feed?.state === "unavailable" ? (
          <EmptyState title="Your sources couldn't be checked." icon="alert" actions={<Button onClick={() => void fetchFeed()}>Check again</Button>}>
            We'll try again in 15 minutes. Nothing was found yet for {product?.product ?? "your product"}.
          </EmptyState>
        ) : visible.length ? (
          <div className="posts">
            {visible.map((c, i) => (
              <FeedPost key={c.id} ref={(h) => { posts.current[c.id] = h; }} c={c}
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
