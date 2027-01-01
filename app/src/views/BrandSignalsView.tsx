import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import {
  AppLink,
  Button,
  buttonClass,
  EmptyState,
  MoodColumn,
  Notice,
  PhoneSignalSummary,
  PostCard,
  ShareBand,
  Skeleton,
  Tabs,
  useFeedback,
} from "@ds";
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
/** Widths that show one product at a time. */
const COMPACT = "(max-width: 1159.98px)";

const useCompact = () => useSyncExternalStore(
  (onChange) => {
    const query = window.matchMedia(COMPACT);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  },
  () => window.matchMedia(COMPACT).matches,
);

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

/**
 * Lets a vertical mouse wheel move the product row sideways (the page scrolls once the row is at its end)
 * and brings a pill focused from the keyboard fully into view.
 */
function scrollPillRow(root: HTMLDivElement | null) {
  const row = root?.querySelector<HTMLElement>(".phone-signal-summary-pills");
  if (!row) return;
  const onWheel = (event: WheelEvent) => {
    if (event.ctrlKey || event.shiftKey || Math.abs(event.deltaX) >= Math.abs(event.deltaY)) return;
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? row.clientWidth : 1;
    const next = Math.max(0, Math.min(row.scrollWidth - row.clientWidth, row.scrollLeft + event.deltaY * unit));
    if (Math.abs(next - row.scrollLeft) < 1) return;
    event.preventDefault();
    row.scrollLeft = next;
  };
  const onFocus = (event: FocusEvent) => {
    const pill = event.target as HTMLElement;
    if (pill.matches(":focus-visible")) pill.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  row.addEventListener("wheel", onWheel, { passive: false });
  row.addEventListener("focusin", onFocus);
  return () => {
    row.removeEventListener("wheel", onWheel);
    row.removeEventListener("focusin", onFocus);
  };
}

interface SelectOptions {
  scrollOnMood?: boolean;
}

interface Choice {
  sel: Selection;
  onSelect: (s: Selection, options?: SelectOptions) => void;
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
    <Button onClick={() => reset(NONE, bare ? ".phone-signal-summary-pills button[data-pill-all]" : ".feed-tools .choice-trigger", bare ? "phone-pills" : "feed")}>
      Show competitor mentions
    </Button>
  );
  const scope = !chosen ? "your competitors" : chosen.own ? "you" : chosen.name;
  return (
    <section className="signals-mentions" ref={section} aria-labelledby="signals-feed">
      <h2 className="t-title" id="signals-feed">Mentions</h2>
      <div className={totals.lowerBound ? "feed-controls is-capped" : "feed-controls"}>
        {tabs && (
          <Tabs idPrefix="tone" label="Mention mood" value={mood} onChange={(next) => onSelect({ product, mood: next }, { scrollOnMood: next !== "all" })} items={[
            { id: "all", label: "All", count: totals.count },
            ...MOODS.map((m) => ({ id: m, label: LABEL[m], count: totals.moods[m] })),
          ]} />
        )}
        {data.products.some((p) => p.count > 0) && <div className="feed-tools">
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
        </div>}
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
              actions={<Button onClick={() => reset({ product, mood: "all" }, bare ? ".feed-tools .choice-trigger" : "#tone-tab-all")}>Show all moods</Button>} />
          )}
        </div>
      </div>
    </section>
  );
}

const BandSkeleton = () => (
  <div className="an-skel an-bandskel" aria-hidden="true"><Skeleton width="46%" height={28} /><Skeleton height={120} /></div>
);
const MoodSkeleton = () => (
  <div className="mood-column an-skel" aria-hidden="true">{[0, 1, 2, 3].map((i) => <Skeleton key={i} height={52} />)}</div>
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

const PhoneSkeleton = () => (
  <div className="ph" aria-hidden="true">
    <div className="bs-pillskel">{[0, 1, 2].map((i) => <Skeleton key={i} height={44} />)}</div>
    <div className="bs-oneskel">
      <Skeleton width="60%" height={18} />
      <Skeleton width="45%" height={44} />
      <Skeleton height={12} />
      <Skeleton height={56} />
    </div>
    <FeedSkeleton />
  </div>
);

export function BrandSignalsView(props: BrandSignalsViewProps) {
  const [selected, setSel] = useState<Selection>(props.initialSelection ?? NONE);
  const [scrollSeq, setScrollSeq] = useState(0);
  const compact = useCompact();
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
        {compact ? <PhoneSkeleton /> : <div className="an-page"><BandSkeleton /><MoodSkeleton /><FeedSkeleton /></div>}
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
    body = compact && any ? (
      <div className={`ph mood-${sel.mood}`} ref={scrollPillRow}>
        <PhoneSignalSummary
          products={props.products}
          allCompetitors={props.allCompetitors}
          selectedProduct={sel.product}
          selectedMood={sel.mood}
          onSelect={(next) => onSelect(next, { scrollOnMood: next.product === sel.product && next.mood !== "all" })}
        />
        <Feed data={props} sel={sel} onSelect={onSelect} bare scrollSeq={scrollSeq} />
      </div>
    ) : (
      <div className={any ? "an-page" : "an-page is-empty"}>
        <ShareBand
          products={props.products}
          selectedProduct={sel.product}
          selectedMood={sel.mood}
          headingId="an-title"
          onSelect={(product) => onSelect({ product, mood: "all" })}
        />
        {any && (
          <MoodColumn
            products={props.products}
            selectedProduct={sel.product}
            selectedMood={sel.mood}
            headingId="md-title"
            initialOpen={props.initialOthersOpen ?? false}
            onSelect={(next) => onSelect(next, { scrollOnMood: next.mood !== "all" })}
          />
        )}
        <Feed data={props} sel={sel} onSelect={onSelect} scrollSeq={scrollSeq} />
      </div>
    );
  }

  return (
    <div className="feed signals">
      <header className="feed-head">
        <div className="signals-head">
          <h1 className="t-h3">Brand Signals</h1>
          {props.status !== "no-product" && props.status !== "error" && (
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
