import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Button, EmptyState, FeedbackProvider, Icon, IconButton, Skeleton, Tabs, useFeedback } from "../ui";
import { draftKey, emptyDraft, type Draft } from "./composer";
import { FeedPost, type CopyResult, type FeedPostHandle, type PostActions } from "./FeedPost";
import { conversations, coverage, products, sampleDraft, type Conversation, type Product, type View } from "./fixtures";
import { ChoiceMenu } from "../ui/ChoiceMenu";
import { defaults, DEFAULT_MINIMUM, FeedPreferences, matches, readPreferences, type Preferences } from "./FeedPreferences";
import { day } from "./PostMetrics";
import { fitOf, relevance } from "./fit";
import { CoverageNotice } from "./parts";
import { applyTheme, readTheme } from "../theme";
import { go, useMedia, useRoute, type Route } from "./route";
import { useDrafts, usePlacements, type Placement } from "./store";

const now = () => new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const uid = () => Math.random().toString(36).slice(2, 10);
/** No posting connection exists, so drafts belong to the founder rather than to an account. */
const AUTHOR = "you";

export function DiscoverApp() {
  return (
    <FeedbackProvider>
      <Discover />
    </FeedbackProvider>
  );
}

function Discover() {
  const route = useRoute();
  const { announce, toast } = useFeedback();
  const { drafts, dispatch, replace, get } = useDrafts(route.ns);
  const { placements, place } = usePlacements(route.ns);
  const [open, setOpen] = useState<string | undefined>(route.open);
  const [copied, setCopied] = useState<{ id: string; result: CopyResult } | undefined>();
  const copyVersion = useRef(0);
  const clearCopy = () => {
    copyVersion.current++;
    setCopied(undefined);
  };
  const posts = useRef<Record<string, FeedPostHandle | null>>({});
  const saveTimers = useRef<Record<string, number>>({});

  const product = products.find((p) => p.id === route.product) ?? products[0];
  const state = product.setupComplete ? route.queue : "setup";

  // The mock feed starts at the fixture ages and advances with the clock.
  const [started] = useState(Date.now);
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 60000)), 60000);
    return () => window.clearInterval(timer);
  }, [started]);

  const items = useMemo(
    () =>
      conversations
        .filter((c) => c.productId === product.id)
        .map((c) => ({ ...c, metrics: { ...c.metrics, minutes: c.metrics.minutes + elapsed }, view: placements[c.id]?.view ?? c.view, outcome: placements[c.id] ? placements[c.id].outcome : c.outcome })),
    [product.id, placements, elapsed],
  );
  const inView = (view: View) => {
    if (state === "setup" || state === "no-source" || state === "loading") return [];
    if (view === "new" && (state === "caught-up" || state === "no-matches")) return [];
    return items.filter((c) => c.view === view);
  };
  const [sort, setSort] = useState<"match" | "newest" | "responses">("match");
  const [filter, setFilter] = useState<"all" | "day" | "week" | "month">("all");
  const [editingPreferences, setEditingPreferences] = useState(false);
  const [saved, setSaved] = useState<Record<string, Preferences>>({});
  const preferenceKey = `discover-preferences:${route.ns}:${product.id}`;
  const preferences = useMemo(() => saved[preferenceKey] ?? readPreferences(route.ns, product.id),
    [saved, preferenceKey, route.ns, product.id]);
  const allSources = preferences.sources.length === defaults.sources.length;
  /** Any narrowing of the inbox, used to explain an empty feed. */
  const filtered = preferences.minimum > 0 || !allSources;
  /** Preferences that differ from the default 70% and all sources, marked on the button. */
  const customized = preferences.minimum !== DEFAULT_MINIMUM || !allSources;
  const pool = inView(route.view).filter(c => route.view !== "new" || matches(c, preferences));
  const groups = {
    all: pool,
    day: pool.filter(c => c.metrics.minutes < day),
    week: pool.filter(c => c.metrics.minutes < 7 * day),
    month: pool.filter(c => c.metrics.minutes < 30 * day),
  };
  const visible = [...groups[filter]].sort((a, b) => {
    if (sort === "newest") return a.metrics.minutes - b.metrics.minutes;
    if (sort === "responses") return (b.metrics.responses ?? -1) - (a.metrics.responses ?? -1);
    return relevance(fitOf(b.requirements)) - relevance(fitOf(a.requirements));
  });
  useEffect(() => {
    clearCopy();
  }, [open, route.product, route.view, filter]);

  const resetView = () => { setOpen(undefined); setFilter("all"); };
  const keyOf = (c: Conversation) => draftKey(c.productId, c.id, AUTHOR);

  // Catalog previews can start with a typed draft or a waiting suggestion on the first post.
  const seeded = useRef(false);
  useEffect(() => {
    if (seeded.current || route.seed === "none") return;
    seeded.current = true;
    const k = draftKey("product-a", "c1", AUTHOR);
    const base: Draft = { ...emptyDraft(k), text: "I built this scheduler for agencies like yours — ", revision: 1, savedAt: now() };
    replace(k, route.seed === "consent" ? { ...base, status: "consent", pending: sampleDraft } : base);
  }, [route.seed, replace]);

  const actionsFor = (c: Conversation, index: number): PostActions => {
    const key = keyOf(c);
    const previous = placements[c.id];
    const move = (placement: Placement | undefined, message: string) => {
      const next = visible[index + 1] ?? visible[index - 1];
      place(c.id, placement);
      if (open === c.id) setOpen(undefined);
      toast({ text: message, action: { label: "Undo", run: () => {
        place(c.id, previous);
        announce("Undone.");
        // Focus the restored post where it reappears; scroll only if it is off screen.
        window.setTimeout(() => posts.current[c.id]?.focusTitle(true), 0);
      } } });
      // Keep keyboard users in the feed: focus the next post's title.
      if (next) window.setTimeout(() => posts.current[next.id]?.focusTitle(), 0);
    };
    return {
      edit: (text) => {
        dispatch(key, { type: "edit", text });
        // A copy confirmation describes the old text; drop it once the text changes.
        clearCopy();
        window.clearTimeout(saveTimers.current[key]);
        saveTimers.current[key] = window.setTimeout(() => dispatch(key, { type: "saved", at: now() }), 600);
      },
      suggest: () => {
        const requestId = uid();
        dispatch(key, { type: "generate", requestId });
        announce("Suggesting a draft. You can keep typing.");
        window.setTimeout(() => {
          if (route.generate === "success") {
            const typed = get(key).text.trim();
            dispatch(key, { type: "generated", requestId, text: c.productId === "product-a" ? sampleDraft : "Happy to help — our support inbox is shared on every plan." });
            announce(typed ? "A suggested draft is ready. Choose whether to replace your text." : "Draft added. Edit it before you post.");
          } else {
            const reason = route.generate === "withheld" ? "We couldn't suggest a reply supported by your product facts." : "We couldn't suggest a draft.";
            dispatch(key, { type: "generate-failed", requestId, reason });
            announce(`${reason} Your text is unchanged.`);
          }
        }, 1400);
      },
      stop: () => { dispatch(key, { type: "stop-generating" }); announce("Stopped."); },
      accept: () => { clearCopy(); dispatch(key, { type: "accept-draft" }); announce("Your text was replaced with the draft."); },
      keep: () => { dispatch(key, { type: "keep-mine" }); announce("Suggestion discarded. Your text is unchanged."); },
      copyAndOpen: async () => {
        const version = ++copyVersion.current;
        const text = get(key).text;
        try {
          await navigator.clipboard.writeText(text);
        } catch {
          if (version !== copyVersion.current) return;
          // Confirm only a real copy. The notice offers copying by hand and its own link.
          setCopied({ id: c.id, result: "failed" });
          return;
        }
        if (version !== copyVersion.current) return;
        window.open(c.url, "_blank", "noopener,noreferrer");
        setCopied({ id: c.id, result: "copied" });
        announce(`Copied. Paste it in the thread on ${c.platform}, then mark the post as replied.`);
      },
      dismissCopy: clearCopy,
      markReplied: () => { setCopied(undefined); move({ view: "done", outcome: { kind: "replied", at: now() } }, "Marked as replied. It's in Done."); },
      skip: () => move({ view: "done", outcome: { kind: "skipped" } }, "Skipped. It's in Done."),
      restore: () => move({ view: "new" }, "Moved back to Inbox."),
    };
  };

  const counts = { new: inView("new").length, done: inView("done").length };
  const showViews = state !== "setup" && state !== "no-source";

  return (
    <div className="feed-app">
      <a className="skip" href="#feed" onClick={(e) => { e.preventDefault(); document.getElementById("feed")?.focus(); }}>Skip to posts</a>
      <TopBar product={product} onProduct={(id) => { resetView(); go(route, { product: id, view: "new", open: undefined }); }} />
      <main className="feed" id="feed" tabIndex={-1}>
        <header className="feed-head">
          <div className="feed-title">
            <h1 className="t-h3">Discover</h1>
            {showViews && <ChoiceMenu label="Folder" value={route.view} onChange={view => {
              resetView();
              go(route, { view, open: undefined }, { replace: true });
            }} options={[
              { id: "new", label: "Inbox" },
              { id: "done", label: `Done (${counts.done})` },
            ]} />}
          </div>
          {(state === "partial" || state === "outage") && (
            <CoverageNotice kind={state} lastSuccess={product.lastChecked} sources={state === "outage" ? coverage.map((s) => ({ ...s, state: "Couldn't check", when: `Last success ${product.lastChecked}` })) : coverage} />
          )}
          {showViews && (
            <div className="feed-controls">
              <Tabs
                idPrefix="feed"
                label="Post filters"
                value={filter}
                onChange={id => { setOpen(undefined); setFilter(id); }}
                items={[
                  { id: "all", label: "All", count: pool.length },
                  { id: "day", label: "24 hours", count: groups.day.length },
                  { id: "week", label: "7 days", count: groups.week.length },
                  { id: "month", label: "30 days", count: groups.month.length },
                ]}
              />
              <div className="feed-tools">
                <ChoiceMenu label="Sort posts" value={sort} onChange={setSort} options={[
                  { id: "match", label: "Most relevant" },
                  { id: "newest", label: "Latest first" },
                  { id: "responses", label: "Most discussed" },
                ]} />
                <Button variant="ghost" onClick={() => setEditingPreferences(true)}>
                  Feed preferences{customized && <Icon name="check" />}
                </Button>
              </div>
              {editingPreferences && <FeedPreferences key={preferenceKey} product={product} inbox={inView("new")}
                value={preferences} onClose={() => setEditingPreferences(false)} onSave={next => {
                  setSaved(prev => ({ ...prev, [preferenceKey]: next }));
                  if (route.view === "new") resetView();
                  try {
                    localStorage.setItem(preferenceKey, JSON.stringify(next));
                    toast({ text: "Feed preferences saved on this device." });
                  } catch { toast({ text: "Settings apply only until you reload." }); }
                }} />}
            </div>
          )}
        </header>
        <div id="feed-panel" role={showViews ? "tabpanel" : undefined} aria-labelledby={showViews ? `feed-tab-${filter}` : undefined}>
          {state === "loading" ? (
            <div className="feed-loading">
              <p className="t-meta" role="status">Checking your sources…</p>
              {[0, 1, 2].map((i) => (
                <div className="post post-skeleton" key={i} aria-hidden="true">
                  <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
                </div>
              ))}
            </div>
          ) : visible.length ? (
            <div className="posts">
              {visible.map((c, i) => (
                <FeedPost
                  key={c.id}
                  ref={(h) => { posts.current[c.id] = h; }}
                  c={c}
                  draft={drafts[keyOf(c)] ?? emptyDraft(keyOf(c))}
                  editorOpen={open === c.id}
                  copy={copied?.id === c.id ? copied.result : undefined}
                  onEditor={(on) => { setOpen(on ? c.id : undefined); if (!on) setCopied(undefined); }}
                  actions={actionsFor(c, i)}
                />
              ))}
            </div>
          ) : filter !== "all" || (route.view === "new" && filtered && counts.new > 0) ? (
            <EmptyState title="No posts match these filters." icon="search"
              actions={filter !== "all" ? <Button onClick={() => setFilter("all")}>Show all</Button> : <Button onClick={() => setEditingPreferences(true)}>Edit preferences</Button>}>
              {filter !== "all" ? "Try another post filter." : "Select more sources or lower the minimum match score."}
            </EmptyState>
          ) : (
            <FeedEmpty state={state} view={route.view} productName={product.name} lastChecked={product.lastChecked} onAction={(t) => toast({ text: t })} />
          )}
        </div>
      </main>
    </div>
  );
}

function TopBar({ product, onProduct }: { product: Product; onProduct: (id: string) => void }) {
  const id = useId();
  const systemDark = useMedia("(prefers-color-scheme: dark)");
  const choice = readTheme();
  const dark = choice === "dark" || (choice === "system" && systemDark);
  const toggleTheme = () => {
    const next = dark ? "light" : "dark";
    const [path, query] = location.hash.split("?");
    const params = new URLSearchParams(query);
    if (params.has("theme")) {
      params.set("theme", next);
      history.replaceState(history.state, "", path + "?" + params);
    }
    applyTheme(next, window.self === window.top);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };
  return (
    <header className="topbar">
      <span className="logo" role="img" aria-label="earsburning" />
      <nav className="topnav" aria-label="Sections">
        <a href="#/app/discover" aria-current="page" className="topnav-item hit" onClick={(e) => e.preventDefault()}>Discover</a>
      </nav>
      <span className="product-pick">
        <label htmlFor={id} className="visually-hidden">Product</label>
        <select id={id} className="product-select" value={product.id} onChange={(e) => onProduct(e.target.value)}>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name}{p.setupComplete ? "" : " (setup incomplete)"}</option>)}
        </select>
        <Icon name="chevronDown" size={12} />
      </span>
      <IconButton icon={dark ? "themeLight" : "themeDark"} label={dark ? "Switch to light theme" : "Switch to dark theme"}
        tooltipPlacement="bottom" onClick={toggleTheme} />
    </header>
  );
}

/* The empty states that must never be confused (ST1, UX20). */
function FeedEmpty({ state, view, productName, lastChecked, onAction }: { state: Route["queue"]; view: View; productName: string; lastChecked: string; onAction: (t: string) => void }) {
  const outside = (what: string) => () => onAction(`${what} isn't part of this prototype.`);
  if (state === "setup")
    return <EmptyState title="Tell us what your product supports before we look for posts." icon="settings" actions={<Button variant="primary" onClick={outside("Product setup")}>Complete setup</Button>}>We only show posts your product facts can answer.</EmptyState>;
  if (state === "no-source")
    return <EmptyState title="Your product is saved. No source is available yet." icon="lock" actions={<Button onClick={outside("Source availability")}>View source availability</Button>}>Nothing is being checked for {productName}.</EmptyState>;
  if (view === "new" && state === "no-matches")
    return <EmptyState title="No suitable posts found in the sources checked." icon="search" actions={<Button onClick={outside("Product facts")}>Review product facts</Button>}>Example check of Reddit and Hacker News (Ask HN) at {lastChecked}.</EmptyState>;
  if (view === "new")
    return <EmptyState title="You're caught up." mascot>No new posts for {productName}. Last checked {lastChecked}.</EmptyState>;
  return <EmptyState title="Nothing done yet." icon="clock">Posts you reply to or skip appear here.</EmptyState>;
}
