import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";
import { AppLink, Button, buttonClass, EmptyState, Notice, PostCard, Skeleton, Tabs, useFeedback } from "@ds";
import { ChoiceMenu, Hint } from "@ds/ui/ChoiceMenu";
import "./brand-signals.css";

export type Mood = "positive" | "neutral" | "negative";
export type MoodFilter = "all" | Mood;
export type MoodCounts = Record<Mood, number>;

export interface MentionTotals {
  count: number;
  /** The source had more posts than were checked. */
  lowerBound: boolean;
  /** Difference from the previous 30 days; absent when the comparison is not available. */
  change?: number;
  /** Adds up to `count`. */
  moods: MoodCounts;
}

export interface ProductSignals extends MentionTotals {
  name: string;
  /** The founder's own product. */
  own: boolean;
  /** Percent of the mentions of all listed products, 0 to 100. */
  share: number;
}

export interface SignalMention {
  id: string;
  title: string;
  platform: string;
  community: string;
  author?: string;
  url: string;
  minutes: number;
  reactions?: number;
  responses?: number;
  /** Listed products the post names. */
  matched: string[];
  /** One entry per matched product. */
  about: Record<string, { mood: Mood; by: "ai" | "rules"; excerpt?: string }>;
}

export interface Selection {
  /** A product name, or "" for all competitors. */
  product: string;
  mood: MoodFilter;
}

export type BrandSignalsViewProps = {
  onManageCompetitors?: () => void;
  onRetry: () => void;
  initialSelection?: Selection;
  initialOthersOpen?: boolean;
} & (
  | { status: "loading" }
  | { status: "no-product" }
  | { status: "error"; message?: string }
  | { status: "unavailable" }
  | {
      status: "ready";
      /** The founder's product name. */
      brand: string;
      /** The last refresh failed and these are older results. */
      stale?: boolean;
      /** The founder's product and competitors, competitors in the founder's list order. */
      products: ProductSignals[];
      /** Different posts that name at least one competitor. */
      allCompetitors: MentionTotals;
      posts: SignalMention[];
    }
);

type Ready = Extract<BrandSignalsViewProps, { status: "ready" }>;

const ALL = "";
const NONE: Selection = { product: ALL, mood: "all" };
const MOODS: Mood[] = ["positive", "neutral", "negative"];
const LABEL: Record<Mood, string> = { positive: "Positive", neutral: "Neutral", negative: "Negative" };
const PHONE = "(max-width: 599.98px)";

const usePhone = () => useSyncExternalStore(
  (onChange) => {
    const query = window.matchMedia(PHONE);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  },
  () => window.matchMedia(PHONE).matches,
);

const title = (p: ProductSignals) => (p.own ? "You" : p.name);
const percent = (share: number) => (share > 0 && share < 0.5 ? "<1%" : `${Math.round(share)}%`);
const number = (s: { count: number; lowerBound: boolean }) => `${s.count}${s.lowerBound ? "+" : ""}`;
const noun = (s: { count: number; lowerBound: boolean }) => `mention${s.count === 1 && !s.lowerBound ? "" : "s"}`;
const change = (n: number) => (n === 0 ? "same" : `${Math.abs(n)} ${n > 0 ? "more" : "fewer"}`);
const monthChange = (n: number) => (n === 0 ? "Same as last month" : `${change(n)} than last month`);
/** Biggest first; the founder's product wins a tie. */
const ranked = (products: ProductSignals[]) => [...products].sort((a, b) => b.count - a.count || Number(b.own) - Number(a.own));
/** You and the three biggest competitors; the rest are "others". */
const split = (rows: ProductSignals[]) => {
  if (rows.length <= 5) return { main: rows, rest: [] as ProductSignals[] };
  const big = rows.filter((r) => !r.own).slice(0, 3);
  return { main: rows.filter((r) => r.own || big.includes(r)), rest: rows.filter((r) => !r.own && !big.includes(r)) };
};

/** The product whose mood and passage a post shows. */
const viewedProduct = (post: SignalMention, chosen: ProductSignals | undefined, rivals: ProductSignals[]) =>
  chosen?.name ?? rivals.find((r) => post.matched.includes(r.name))?.name;

function matchingPosts(data: Ready, sel: Selection) {
  const rivals = data.products.filter((p) => !p.own);
  const chosen = data.products.find((p) => p.name === sel.product);
  return data.posts.flatMap((post) => {
    const name = viewedProduct(post, chosen, rivals);
    const about = name && post.matched.includes(name) ? post.about[name] : undefined;
    return name && about && (sel.mood === "all" || about.mood === sel.mood) ? [{ post, name, about }] : [];
  });
}

function formatAnnouncement(data: Ready, sel: Selection) {
  const chosen = data.products.find((p) => p.name === sel.product);
  const totals = chosen ?? data.allCompetitors;
  const count = matchingPosts(data, sel).length;
  const lb = sel.mood === "all" && totals.lowerBound ? "+" : "";
  const who = !chosen ? "your competitors" : chosen.own ? "you" : chosen.name;
  const word = `mention${count === 1 && !lb ? "" : "s"}`;
  if (sel.mood === "all") return `Showing ${count}${lb} ${word} of ${who}, all moods.`;
  return `Showing ${count} ${sel.mood} ${word} of ${who}.`;
}

function scrollPostIntoView(section: HTMLElement | null) {
  const target = section?.querySelector<HTMLElement>(".post") ?? section?.querySelector<HTMLElement>(".signals-results");
  if (!target) return;
  const rect = target.getBoundingClientRect();
  const topBar = document.querySelector<HTMLElement>(".shell-top");
  const bottomBar = document.querySelector<HTMLElement>(".shell-bottom");
  const topSafe = topBar && getComputedStyle(topBar).display !== "none" ? topBar.getBoundingClientRect().bottom + 8 : 24;
  const bottomSafe = bottomBar && getComputedStyle(bottomBar).display !== "none" ? bottomBar.getBoundingClientRect().height + 8 : 24;
  if (rect.top >= topSafe && rect.top <= window.innerHeight - bottomSafe - Math.min(rect.height, 120)) return;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
}

interface SelectOptions {
  scrollOnMood?: boolean;
}

interface Choice {
  sel: Selection;
  onSelect: (s: Selection, options?: SelectOptions) => void;
}

const MoodBar = ({ moods }: { moods: MoodCounts }) => (
  <span className="md-bar" aria-hidden="true">
    {MOODS.map((m) => moods[m] > 0 && <i key={m} className={`is-${m}`} style={{ flexGrow: moods[m] }} />)}
  </span>
);

/** Share of mentions: the whole conversation is one band. */
function Band({ products, sel, onSelect }: { products: ProductSignals[] } & Choice) {
  const { main, rest } = split(ranked(products));
  const total = products.reduce((n, p) => n + p.count, 0);
  const capped = products.some((p) => p.lowerBound);
  const compared = products.some((p) => p.change !== undefined);
  const others = {
    count: rest.reduce((n, p) => n + p.count, 0),
    lowerBound: rest.some((p) => p.lowerBound),
    share: rest.reduce((n, p) => n + p.share, 0),
    moods: Object.fromEntries(MOODS.map((m) => [m, rest.reduce((n, p) => n + p.moods[m], 0)])) as MoodCounts,
  };
  const part = (n: number) => ({ "--part": n || 1 }) as CSSProperties;
  return (
    <section className="an" aria-labelledby="an-title">
      <h2 className="an-title" id="an-title">
        {!total ? "A quiet month for everyone" : capped ? "Share of counted mentions" : "Share of mentions"}
      </h2>
      <p className="an-period t-meta">{total && compared ? "Last 30 days, compared with the 30 before" : "Last 30 days"}</p>
      {total > 0 && (
        <div className="an-band">
          {main.map((p) => {
            const on = sel.product === p.name;
            return (
              <div key={p.name} className={`an-part${p.own ? " is-you" : ""}`} style={part(p.count)}>
                <button type="button" className="an-hit" aria-pressed={on}
                  onClick={() => onSelect(on && sel.mood === "all" ? NONE : { product: p.name, mood: "all" })}>
                  <span className="an-block"><span className="an-name" title={title(p)}>{title(p)}</span><span className="an-pct">{percent(p.share)}</span></span>
                  <MoodBar moods={p.moods} />
                  <span className="an-notes t-meta">
                    <span className="an-count">{number(p)} {noun(p)}</span>
                    {p.change !== undefined && <span className="an-change">{change(p.change)}</span>}
                  </span>
                  <span className="visually-hidden">{MOODS.map((m) => `, ${p.moods[m]} ${m}`).join("")}</span>
                </button>
              </div>
            );
          })}
          {others.count > 0 && (
            <div className="an-part is-others" style={part(others.count)}>
              <div className="an-hit">
                <span className="an-block"><span className="an-name">{rest.length} others</span><span className="an-pct">{percent(others.share)}</span></span>
                <MoodBar moods={others.moods} />
                <span className="an-notes t-meta"><span className="an-count">{number(others)} {noun(others)}</span></span>
              </div>
            </div>
          )}
        </div>
      )}
      {total > 0 && (
        <p className="an-key t-meta" aria-hidden="true">{MOODS.map((m) => <span key={m} className={`is-${m}`}>{LABEL[m]}</span>)}</p>
      )}
      {capped && <p className="an-limit t-meta">Some results are limited. Actual numbers may be higher.</p>}
    </section>
  );
}

/** Mood in words. Each word opens those posts. */
function Words({ p, sel, onSelect }: { p: ProductSignals } & Choice) {
  return (
    <p className="md-words">
      {MOODS.map((m) => {
        const n = p.moods[m];
        const cls = `md-word is-${m}${n ? "" : " is-none"}`;
        const on = sel.product === p.name && sel.mood === m;
        return !n ? <span key={m} className={cls}><b>{n}</b> {m}</span> : (
          <button key={m} type="button" className={cls} aria-pressed={on} aria-label={`Show ${n} ${m} about ${p.own ? "you" : p.name}`}
            onClick={() => onSelect(on ? NONE : { product: p.name, mood: m }, { scrollOnMood: !on })}><b>{n}</b> {m}</button>
        );
      })}
    </p>
  );
}

/** How people feel: one line per product, bars all the same length, so moods compare directly. */
function Moods({ products, sel, onSelect, initialOpen }: { products: ProductSignals[]; initialOpen: boolean } & Choice) {
  const [open, setOpen] = useState(initialOpen);
  const { main, rest } = split(ranked(products));
  const row = (p: ProductSignals, other: boolean) => (
    <div className={`md-row${p.own ? " is-you" : ""}${other ? " is-other" : ""}`} key={p.name}>
      <p className="an-name" title={title(p)}>{title(p)}</p>
      {other && (
        <p className="md-facts t-meta">
          {percent(p.share)} · {number(p)} {noun(p)}{p.change !== undefined && ` · ${change(p.change)}`}
        </p>
      )}
      {(p.count > 0 || !other) && <MoodBar moods={p.moods} />}
      {p.count > 0 ? <Words p={p} sel={sel} onSelect={onSelect} /> : !other && <p className="t-meta">No mentions yet</p>}
    </div>
  );
  return (
    <section className={`md${open ? " is-open" : ""}${rest.length ? " has-others" : ""}`} aria-labelledby="md-title">
      <h2 className="t-title" id="md-title">How people feel</h2>
      {main.map((p) => row(p, false))}
      {open && rest.map((p) => row(p, true))}
      {rest.length > 0 && (
        <button type="button" className="md-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Show fewer" : `Show ${rest.length} others`}
        </button>
      )}
    </section>
  );
}

function Feed({ data, sel, onSelect, bare = false, scrollSeq = 0 }: { data: Ready; bare?: boolean; scrollSeq?: number } & Choice) {
  const { product, mood } = sel;
  const [sort, setSort] = useState<"latest" | "oldest">("latest");
  const section = useRef<HTMLElement>(null);
  const rivals = data.products.filter((p) => !p.own);
  const own = data.products.find((p) => p.own);
  const chosen = data.products.find((p) => p.name === product);
  const totals = chosen ?? data.allCompetitors;
  const posts = matchingPosts(data, sel)
    .sort((a, b) => (sort === "latest" ? 1 : -1) * (a.post.minutes - b.post.minutes) || a.post.id.localeCompare(b.post.id));
  useEffect(() => {
    if (scrollSeq > 0) scrollPostIntoView(section.current);
  }, [scrollSeq]);
  const tabs = totals.count > 0 && !bare;
  const reset = (next: Selection, focus: string, scope: "feed" | "phone-pills" = "feed") => {
    onSelect(next);
    window.requestAnimationFrame(() => {
      const root = scope === "phone-pills" ? section.current?.closest(".ph") : section.current;
      root?.querySelector<HTMLButtonElement>(focus)?.focus();
    });
  };
  const showCompetitors = data.allCompetitors.count > 0 && (
    <Button onClick={() => reset(NONE, bare ? ".ph-pills button[data-pill-all]" : ".feed-tools .choice-trigger", bare ? "phone-pills" : "feed")}>
      Show competitor mentions
    </Button>
  );
  const scope = !chosen ? "your competitors" : chosen.own ? "you" : chosen.name;
  return (
    <section className="signals-mentions" ref={section} aria-labelledby="signals-feed">
      <h2 className="t-title" id="signals-feed">Mentions</h2>
      <div className="feed-controls">
        {tabs && (
          <Tabs idPrefix="tone" label="Mention tone" value={mood} onChange={(next) => onSelect({ product, mood: next }, { scrollOnMood: next !== "all" })} items={[
            { id: "all", label: "All", count: totals.count },
            ...MOODS.map((m) => ({ id: m, label: LABEL[m], count: totals.moods[m] })),
          ]} />
        )}
        <div className="feed-tools">
          {!bare && (
            <ChoiceMenu bounded label="Filter by product" value={product} onChange={(next) => onSelect({ product: next, mood })}
              options={[
                { id: ALL, label: "All competitors" },
                ...(own ? [{ id: own.name, label: "Your product" }] : []),
                ...rivals.map((r) => r.name).sort((a, b) => a.localeCompare(b)).map((name) => ({ id: name, label: name })),
              ]} />
          )}
          <ChoiceMenu bounded label="Sort mentions" value={sort} onChange={setSort}
            options={[{ id: "latest", label: "Latest first" }, { id: "oldest", label: "Oldest first" }]} />
        </div>
      </div>
      <div className="signals-results">
        <div id="tone-panel" {...(tabs ? { role: "tabpanel", "aria-labelledby": `tone-tab-${mood}` } : {})}>
          {posts.length ? (
            <div className="posts">
              {posts.map(({ post, name, about }) => {
                const how = about.by === "ai" ? "Judged by AI" : "Estimated from wording";
                return (
                  <PostCard key={post.id}
                    c={{
                      id: post.id, title: post.title, platform: post.platform, community: post.community, author: post.author, url: post.url,
                      post: about.excerpt ? [about.excerpt] : [],
                      metrics: { minutes: post.minutes, reactions: post.reactions, responses: post.responses },
                    }}
                    badge={
                      <Hint className={`metric tone tone-${about.mood}`} text={`${how}: ${about.mood} about ${name === own?.name ? "you" : name}.`}>
                        {!chosen && post.matched.length > 1 ? `${LABEL[about.mood]} · ${name}` : LABEL[about.mood]}
                      </Hint>
                    } />
                );
              })}
            </div>
          ) : totals.count === 0 ? (
            !chosen ? <EmptyState headingLevel={3} title="No competitor mentions in the last 30 days." />
              : chosen.own ? <EmptyState headingLevel={3} title="Nobody has mentioned you in the last 30 days." actions={showCompetitors} />
              : <EmptyState headingLevel={3} title={`No mentions of ${chosen.name} in the last 30 days.`} actions={showCompetitors} />
          ) : (
            <EmptyState headingLevel={3} title={`No ${mood === "all" ? "" : `${mood} `}mentions of ${scope}.`}
              actions={<Button onClick={() => reset({ product, mood: "all" }, bare ? ".feed-tools .choice-trigger" : "#tone-tab-all")}>Show all tones</Button>} />
          )}
        </div>
      </div>
    </section>
  );
}

/** Phone: one product at a time. Its number and mood lead, the mood is the filter. */
function Phone({ data, sel, onSelect, scrollSeq }: { data: Ready; scrollSeq: number } & Choice) {
  const { product, mood } = sel;
  const pillsRef = useRef<HTMLDivElement>(null);
  const rows = ranked(data.products);
  const chosen = data.products.find((p) => p.name === product);
  const now = chosen ?? data.allCompetitors;
  const who = !chosen ? "your competitors" : chosen.own ? "you" : chosen.name;
  const capped = data.products.some((p) => p.lowerBound);
  useLayoutEffect(() => {
    const row = pillsRef.current;
    if (!row) return;
    const ensureVisible = () => {
      const active = row.querySelector<HTMLButtonElement>('[aria-pressed="true"]');
      if (!active) return;
      const rr = row.getBoundingClientRect();
      const ar = active.getBoundingClientRect();
      if (ar.left >= rr.left && ar.right <= rr.right) return;
      const targetLeft = row.scrollLeft + (ar.left - rr.left) - (rr.width - ar.width) / 2;
      row.scrollTo({ left: Math.max(0, Math.min(row.scrollWidth - row.clientWidth, targetLeft)), behavior: "auto" });
    };
    ensureVisible();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(ensureVisible) : undefined;
    ro?.observe(row);
    return () => ro?.disconnect();
  }, [product, data.products.length]);
  const pill = (id: string, text: string, share?: string): ReactNode => (
    <button key={id} type="button" aria-pressed={product === id} data-pill-all={id === ALL ? "" : undefined}
      onClick={() => onSelect({ product: id, mood: "all" })}>
      <span>{text}</span>{share !== undefined && <b>{share}</b>}
    </button>
  );
  return (
    <div className="ph">
      <div className="ph-pills" ref={pillsRef} role="group" aria-label={capped ? "Product, with its share of counted mentions" : "Product, with its share of mentions"}>
        {pill(ALL, "All competitors")}
        {[...rows.filter((p) => p.own), ...rows.filter((p) => !p.own)].map((p) => pill(p.name, title(p), percent(p.share)))}
      </div>
      <section className="ph-one" aria-label={`Mentions of ${who}`}>
        <p className="ph-period t-meta">{now.change !== undefined ? "Last 30 days, compared with the 30 before" : "Last 30 days"}</p>
        <p className="ph-big">{number(now)}</p>
        <div>
          <p className="ph-lead">{noun(now)} of {who}</p>
          {now.change !== undefined && <p className="ph-sub">{monthChange(now.change)}</p>}
        </div>
        {now.count > 0 && (
          <>
            <span className="ph-moodbar" aria-hidden="true">
              {MOODS.map((m) => now.moods[m] > 0 && <i key={m} className={`is-${m}${mood !== "all" && mood !== m ? " is-dim" : ""}`} style={{ flexGrow: now.moods[m] }} />)}
            </span>
            <div className="ph-moods" role="group" aria-label="Filter by mood">
              {MOODS.map((m) => (
                <button key={m} type="button" className={`is-${m}`} disabled={!now.moods[m]} aria-pressed={mood === m}
                  onClick={() => onSelect({ product, mood: mood === m ? "all" : m }, { scrollOnMood: mood !== m })}><b>{now.moods[m]}</b>{LABEL[m]}</button>
              ))}
            </div>
          </>
        )}
        {capped && <p className="ph-limit ph-sub">Some results are limited. Shares are of counted mentions.</p>}
      </section>
      <Feed data={data} sel={sel} onSelect={onSelect} bare scrollSeq={scrollSeq} />
    </div>
  );
}

const BandSkeleton = () => (
  <div className="an-skel an-bandskel" aria-hidden="true"><Skeleton width="46%" height={28} /><Skeleton height={120} /></div>
);
const MoodSkeleton = () => (
  <div className="md an-skel" aria-hidden="true">{[0, 1, 2, 3].map((i) => <Skeleton key={i} height={52} />)}</div>
);
const FeedSkeleton = () => (
  <div className="bs-feedskel" aria-hidden="true">
    <Skeleton width="38%" height={28} />
    <div className="bs-controlskel"><Skeleton height={36} /></div>
    {[0, 1, 2].map((i) => (
      <div className="post post-skeleton" key={i}><Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" /></div>
    ))}
  </div>
);

export function BrandSignalsView(props: BrandSignalsViewProps) {
  const [selected, setSel] = useState<Selection>(props.initialSelection ?? NONE);
  const [scrollSeq, setScrollSeq] = useState(0);
  const phone = usePhone();
  const { announce } = useFeedback();

  const applySelection = (data: Ready, current: Selection, next: Selection, options?: SelectOptions) => {
    const changed = next.product !== current.product || next.mood !== current.mood;
    setSel(next);
    if (changed) announce(formatAnnouncement(data, next));
    if (options?.scrollOnMood && next.mood !== "all") setScrollSeq((n) => n + 1);
  };

  let body: ReactNode;
  if (props.status === "loading") {
    body = (
      <>
        <p className="visually-hidden" role="status">Looking for mentions…</p>
        <div className="an-page"><BandSkeleton /><MoodSkeleton /><FeedSkeleton /></div>
      </>
    );
  } else if (props.status === "no-product") {
    body = (
      <EmptyState title="Set up your product first." icon="settings"
        actions={<AppLink className={buttonClass({ variant: "primary" })} href="/product">Set up product</AppLink>}>
        Brand Signals compares your product with its competitors.
      </EmptyState>
    );
  } else if (props.status === "error") {
    body = (
      <EmptyState title="Couldn't load Brand Signals." icon="alert" actions={<Button onClick={props.onRetry}>Try again</Button>}>
        {props.message ?? "Try again in a moment."}
      </EmptyState>
    );
  } else if (props.status === "unavailable") {
    body = (
      <EmptyState title="Sources couldn't be reached." icon="alert" actions={<Button onClick={props.onRetry}>Check again</Button>}>
        We'll try again in 15 minutes.
      </EmptyState>
    );
  } else if (props.products.every((p) => p.own)) {
    body = (
      <EmptyState title="Who should we compare you with?" icon="search"
        actions={<Button variant="primary" onClick={props.onManageCompetitors}>Add competitors</Button>}>
        Add the products buyers compare with {props.brand}.
      </EmptyState>
    );
  } else {
    const sel = props.products.some((p) => p.name === selected.product) ? selected : { ...selected, product: ALL };
    const onSelect = (next: Selection, options?: SelectOptions) => applySelection(props, sel, next, options);
    const any = props.products.some((p) => p.count > 0);
    body = phone && any ? <Phone data={props} sel={sel} onSelect={onSelect} scrollSeq={scrollSeq} /> : (
      <div className={any ? "an-page" : "an-page is-empty"}>
        <Band products={props.products} sel={sel} onSelect={onSelect} />
        {any && <Moods products={props.products} sel={sel} onSelect={onSelect} initialOpen={props.initialOthersOpen ?? false} />}
        <Feed data={props} sel={sel} onSelect={onSelect} scrollSeq={scrollSeq} />
      </div>
    );
  }

  return (
    <div className="feed signals">
      <header className="feed-head">
        <div className="signals-head">
          <h1 className="t-h3">Brand Signals</h1>
          {props.status !== "no-product" && (
            <Button variant="ghost" unavailable={!props.onManageCompetitors} onClick={props.onManageCompetitors}>Manage competitors</Button>
          )}
        </div>
        {props.status === "ready" && props.stale && (
          <Notice tone="neutral" icon="alert" title="Sources couldn't be reached.">Showing results from the last successful check.</Notice>
        )}
      </header>
      {body}
    </div>
  );
}
