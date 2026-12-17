import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { Button, EmptyState, FeedbackProvider, Skeleton, Tabs, useFeedback } from "../ui";
import { draftKey, emptyDraft, type Availability, type Draft } from "./composer";
import { ConversationDetail, type DetailActions } from "./Detail";
import {
  conversations,
  coverage,
  initialPostingSwitches,
  products,
  sampleDraft,
  type Conversation,
  type Tab,
} from "./fixtures";
import { ConversationRow, CoverageNotice } from "./parts";
import { go, hrefFor, useMedia, useRoute, type Route } from "./route";
import { AppShell } from "./Shell";
import { usePlacements, useDrafts, type Placement } from "./store";

const now = () => new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const uid = () => Math.random().toString(36).slice(2, 10);

/** Where the list was when the founder opened a conversation on a narrow screen (A2). */
const listMemory: { tab?: Tab; id?: string; scroll: number; fromList: boolean } = { scroll: 0, fromList: false };

export function DiscoverApp() {
  return (
    <FeedbackProvider>
      <Discover />
    </FeedbackProvider>
  );
}

function Discover() {
  const route = useRoute();
  const wide = useMedia("(min-width: 1200px)");
  const split = useMedia("(min-width: 900px)");
  const { announce, toast } = useFeedback();
  const { drafts, dispatch, replace, get } = useDrafts(route.ns);
  const { placements, place } = usePlacements(route.ns);
  const [switches, setSwitches] = useState(initialPostingSwitches);
  const [switchBusy, setSwitchBusy] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const product = products.find((p) => p.id === route.product) ?? products[0];
  const queueState = product.setupComplete ? route.queue : "setup";

  const items = useMemo(
    () =>
      conversations
        .filter((c) => c.productId === product.id)
        .map((c) => ({ ...c, tab: placements[c.id]?.tab ?? c.tab, outcome: placements[c.id] ? placements[c.id].outcome : c.outcome })),
    [product.id, placements],
  );
  const inTab = (tab: Tab) => {
    if (tab === "review" && (queueState === "caught-up" || queueState === "no-matches" || queueState === "no-source" || queueState === "setup")) return [];
    if (queueState === "setup" || queueState === "no-source") return [];
    return items.filter((c) => c.tab === tab);
  };
  const visible = inTab(route.tab);
  const selected = items.find((c) => c.id === route.c);

  const availabilityOf = useCallback(
    (c: Conversation): Availability => {
      if (c.availability.kind !== "available") return c.availability;
      const on = switches[c.productId]?.[c.platform];
      if (on === false) return { kind: "posting-off", reason: `Posting on ${c.platform} is turned off for ${product.name}.` };
      return c.availability;
    },
    [switches, product.name],
  );
  const keyOf = (c: Conversation) => draftKey(c.productId, c.id, product.accounts[c.platform] ?? "none");

  // Seed a draft state for the catalog previews (?seed=...), once per load.
  const seeded = useRef(false);
  useEffect(() => {
    if (seeded.current || route.seed === "none") return;
    seeded.current = true;
    const c1 = conversations[0];
    const k = draftKey(c1.productId, c1.id, products[0].accounts[c1.platform]);
    const base: Draft = { ...emptyDraft(k), text: sampleDraft, revision: 1, savedAt: now() };
    const seeds: Record<string, Draft> = {
      typed: base,
      consent: { ...base, text: "I'm the founder of Product A — ", status: "consent", pending: sampleDraft },
      rejected: { ...base, status: "rejected", message: { tone: "error", text: "The community rejected the reply because it contains a link. Your reply is still here." } },
      unknown: { ...base, status: "unknown" },
      posted: { ...base, status: "posted", posted: { url: `${c1.url}/reply`, at: now(), account: "u/founder", target: c1.community } },
    };
    if (seeds[route.seed]) replace(k, seeds[route.seed]);
  }, [route.seed, replace]);

  // Desktop: keep a selection when the tab has items (Discover opens on work, UX1).
  useEffect(() => {
    if (!split || route.c || queueState === "loading") return;
    if (visible[0]) go(route, { c: visible[0].id }, { replace: true });
  }, [split, route, visible, queueState]);

  // Narrow: returning to the list restores tab, scroll and focus (A2, UX29).
  useLayoutEffect(() => {
    if (split || route.c || listMemory.id === undefined) return;
    window.scrollTo(0, listMemory.scroll);
    const row = listRef.current?.querySelector<HTMLAnchorElement>(`[data-id="${listMemory.id}"]`);
    row?.focus({ preventScroll: true });
    listMemory.id = undefined;
  }, [split, route.c]);

  // Narrow: opening a conversation moves focus to its title.
  useEffect(() => {
    if (!split && route.c) {
      window.scrollTo(0, 0);
      headingRef.current?.focus({ preventScroll: true });
    }
  }, [split, route.c]);

  // Simulated service: every result carries the key and request id it answers.
  const simulate = useCallback((ms: number, fn: () => void) => window.setTimeout(fn, ms), []);

  const actionsFor = (c: Conversation): DetailActions => {
    const key = keyOf(c);
    const account = product.accounts[c.platform];
    const availability = availabilityOf(c);
    const leave = (placement: Placement | undefined, message: string, undoTo: Placement | undefined) => {
      const index = visible.findIndex((v) => v.id === c.id);
      const next = visible[index + 1] ?? visible[index - 1];
      place(c.id, placement);
      toast({ text: message, action: { label: "Undo", run: () => { place(c.id, undoTo); announce("Undone."); } } });
      if (split) go(route, { c: next?.id }, { replace: true });
      else back();
    };
    const previous = placements[c.id];
    return {
      edit: (text) => {
        dispatch(key, { type: "edit", text });
        window.clearTimeout(saveTimers.current[key]);
        saveTimers.current[key] = window.setTimeout(() => dispatch(key, { type: "saved", at: now() }), 600);
      },
      generate: () => {
        const requestId = uid();
        dispatch(key, { type: "generate", requestId });
        announce("Generating a draft. You can keep typing.");
        simulate(1400, () => {
          if (route.generate === "success") {
            const typed = get(key).text.trim();
            dispatch(key, { type: "generated", requestId, text: sampleDraft });
            announce(typed ? "A draft is ready. Choose whether to replace your text." : "Draft added. Nothing is sent until you press Post reply.");
          } else {
            const reason = route.generate === "withheld" ? "We couldn't create a reply supported by your product facts." : "We couldn't generate a draft.";
            dispatch(key, { type: "generate-failed", requestId, reason });
            announce(`${reason} Your text is unchanged.`);
          }
        });
      },
      stop: () => { dispatch(key, { type: "stop-generating" }); announce("Stopped."); },
      accept: () => { dispatch(key, { type: "accept-draft" }); announce("Your text was replaced with the draft."); },
      keep: () => { dispatch(key, { type: "keep-mine" }); announce("Draft discarded. Your text is unchanged."); },
      post: () => {
        const requestId = uid();
        dispatch(key, { type: "post", requestId, availability });
        announce("Posting…");
        simulate(1200, () => {
          if (route.post === "success") {
            const result = { url: `${c.url}/reply`, at: now(), account, target: c.community };
            dispatch(key, { type: "post-succeeded", requestId, result });
            place(c.id, { tab: "history", outcome: { kind: "posted", result } });
            announce(`Posted as ${account}.`);
          } else if (route.post === "reject") {
            dispatch(key, { type: "post-rejected", requestId, reason: "The community rejected the reply because it contains a link." });
          } else {
            dispatch(key, { type: "post-unknown", requestId });
          }
        });
      },
      check: () => {
        const requestId = uid();
        dispatch(key, { type: "check", requestId });
        announce("Checking whether your reply was posted.");
        simulate(1200, () => {
          if (route.check === "found") {
            const result = { url: `${c.url}/reply`, at: now(), account, target: c.community };
            dispatch(key, { type: "check-found", requestId, result });
            place(c.id, { tab: "history", outcome: { kind: "posted", result } });
            announce(`Your reply was posted as ${account}.`);
          } else {
            dispatch(key, { type: "check-absent", requestId });
            announce("Your reply was not posted. You can post it again.");
          }
        });
      },
      save: () => leave({ tab: "saved" }, "Saved for later.", previous),
      unsave: () => leave({ tab: "review" }, "Moved back to To review.", previous),
      close: () => leave({ tab: "history", outcome: { kind: "closed", reason: "Closed by you" } }, "Closed. You'll find it in History.", previous),
      reopen: () => leave({ tab: "review" }, "Moved back to To review.", previous),
      setPosting: (on) => {
        setSwitchBusy(true);
        simulate(700, () => {
          setSwitches((s) => ({ ...s, [c.productId]: { ...s[c.productId], [c.platform]: on } }));
          setSwitchBusy(false);
          announce(`Posting on ${c.platform} is ${on ? "on" : "off"} for ${product.name}.`);
        });
      },
    };
  };
  const saveTimers = useRef<Record<string, number>>({});

  function back() {
    if (listMemory.fromList) {
      listMemory.fromList = false;
      history.back();
    } else {
      go(route, { c: undefined });
    }
  }

  const openRow = (c: Conversation) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    if (split) {
      go(route, { c: c.id }, { replace: true });
    } else {
      listMemory.id = c.id;
      listMemory.tab = route.tab;
      listMemory.scroll = window.scrollY;
      listMemory.fromList = true;
      go(route, { c: c.id });
    }
  };

  // Up and Down move between rows; Enter opens (native link).
  const onListKey = (e: KeyboardEvent<HTMLUListElement>) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = [...(listRef.current?.querySelectorAll<HTMLAnchorElement>(".conversation-row") ?? [])];
    const i = rows.indexOf(document.activeElement as HTMLAnchorElement);
    if (i < 0) return;
    e.preventDefault();
    rows[Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))]?.focus();
  };

  const counts = { review: inTab("review").length, saved: inTab("saved").length, history: inTab("history").length };
  const showDetail = split || !!route.c;
  const showList = split || !route.c;

  const detail = selected ? (
    <ConversationDetail
      key={selected.id}
      c={selected}
      product={product}
      tab={selected.tab}
      outcome={selected.outcome}
      availability={availabilityOf(selected)}
      postingOn={switches[selected.productId]?.[selected.platform] !== false}
      showSwitch={initialPostingSwitches[selected.productId]?.[selected.platform] === false || switches[selected.productId]?.[selected.platform] === false}
      switchBusy={switchBusy}
      draft={drafts[keyOf(selected)] ?? emptyDraft(keyOf(selected))}
      actions={actionsFor(selected)}
      headingRef={headingRef}
      onBack={split ? undefined : back}
    />
  ) : queueState === "loading" ? (
    <div className="detail-skeleton" aria-hidden="true">
      <Skeleton width="70%" height={18} /><Skeleton width="40%" /><Skeleton height={120} /><Skeleton height={160} />
    </div>
  ) : visible.length ? (
    <EmptyState title="Choose a conversation to review." icon="search" />
  ) : null;

  return (
    <AppShell products={products} product={product} wide={wide} reviewCount={counts.review} onProduct={(id) => go(route, { product: id, c: undefined, tab: "review" })}>
      {showList && (
        <header className="workspace-head">
          <h1 className="t-h3">Discover</h1>
          <p className="t-meta tnum">
            {product.name} · {queueState === "outage" ? `Last successful check ${product.lastChecked}` : queueState === "setup" ? "Not set up yet" : `Last checked ${product.lastChecked}`}
          </p>
          {(queueState === "partial" || queueState === "outage") && (
            <CoverageNotice kind={queueState} lastSuccess={product.lastChecked} sources={queueState === "outage" ? coverage.map((s) => ({ ...s, state: "Couldn't check", when: `Last success ${product.lastChecked}` })) : coverage} />
          )}
        </header>
      )}
      <div className={split ? "panes" : "panes panes-single"}>
        {showList && (
          <section className="queue" aria-label="Conversations">
            {queueState !== "setup" && queueState !== "no-source" && (
              <div className="queue-tabs">
                <Tabs
                  idPrefix="queue"
                  label="Discover views"
                  value={route.tab}
                  onChange={(tab) => go(route, { tab, c: split ? inTab(tab)[0]?.id : undefined }, { replace: true })}
                  items={[
                    { id: "review", label: "To review", count: counts.review },
                    { id: "saved", label: "Saved", count: counts.saved },
                    { id: "history", label: "History" },
                  ]}
                />
              </div>
            )}
            <div id="queue-panel" role={queueState !== "setup" && queueState !== "no-source" ? "tabpanel" : undefined} aria-labelledby={queueState !== "setup" && queueState !== "no-source" ? `queue-tab-${route.tab}` : undefined}>
              {queueState === "loading" ? (
                <div className="queue-loading">
                  <p className="t-meta" role="status">Checking your sources…</p>
                  {[0, 1, 2, 3].map((i) => (
                    <div className="row-skeleton" key={i}><Skeleton width="85%" height={14} /><Skeleton width="50%" /><Skeleton width="35%" /></div>
                  ))}
                </div>
              ) : visible.length ? (
                <ul className="rows" ref={listRef} onKeyDown={onListKey}>
                  {visible.map((c) => (
                    <ConversationRow key={c.id} c={c} href={hrefFor(route, { c: c.id })} selected={split && c.id === route.c} onOpen={openRow(c)} />
                  ))}
                </ul>
              ) : (
                <QueueEmpty state={queueState} tab={route.tab} productName={product.name} lastChecked={product.lastChecked} onAction={(t) => toast({ text: t })} />
              )}
            </div>
          </section>
        )}
        {showDetail && <section className="detail-pane" aria-label="Conversation">{detail}</section>}
      </div>
    </AppShell>
  );
}

/* The empty states that must never be confused (ST1, UX20). */
function QueueEmpty({ state, tab, productName, lastChecked, onAction }: { state: Route["queue"]; tab: Tab; productName: string; lastChecked: string; onAction: (t: string) => void }) {
  const outside = (what: string) => () => onAction(`${what} isn't part of this prototype.`);
  if (state === "setup")
    return <EmptyState title="Tell us what your product supports before we check requests." icon="settings" actions={<Button variant="primary" onClick={outside("Product setup")}>Complete setup</Button>}>We only suggest requests your product facts can support.</EmptyState>;
  if (state === "no-source")
    return <EmptyState title="Your product is saved. Discovery isn't available from these sources yet." icon="lock" actions={<Button onClick={outside("Source availability")}>View source availability</Button>}>No source is cleared for {productName}. Nothing is being checked.</EmptyState>;
  if (tab === "review" && state === "no-matches")
    return <EmptyState title="No suitable requests found in the sources checked." icon="search" actions={<Button onClick={outside("Product facts")}>Review product facts</Button>}>Checked Reddit, Hacker News and Stack Exchange at {lastChecked}.</EmptyState>;
  if (tab === "review")
    return <EmptyState title="You're caught up." mascot>You've reviewed every available conversation for {productName}. Last checked {lastChecked}.</EmptyState>;
  if (tab === "saved") return <EmptyState title="Nothing saved." icon="save">Save a conversation to come back to it later.</EmptyState>;
  return <EmptyState title="No history yet." icon="clock">Posted and closed conversations appear here.</EmptyState>;
}
