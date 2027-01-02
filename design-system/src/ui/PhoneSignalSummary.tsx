import { useEffect, useLayoutEffect, useRef } from "react";

export type PhoneSignalSummaryMood = "positive" | "neutral" | "negative";
export type PhoneSignalSummaryMoodFilter = "all" | PhoneSignalSummaryMood;
export type PhoneSignalSummaryMoodCounts = Record<PhoneSignalSummaryMood, number>;

export interface PhoneSignalSummaryTotals {
  /** Total mentions counted. */
  count: number;
  /** The source had more posts than were checked. */
  lowerBound: boolean;
  /** Difference from the previous 30 days; absent when the comparison is not available. */
  change?: number;
  /** Adds up to `count`. */
  moods: PhoneSignalSummaryMoodCounts;
}

export interface PhoneSignalSummaryItem extends PhoneSignalSummaryTotals {
  name: string;
  /** The founder's own product. */
  own: boolean;
  /** Percent of the mentions of all listed products, 0 to 100. */
  share: number;
}

export interface PhoneSignalSummarySelection {
  /** A product name, or "" for all competitors. */
  product: string;
  mood: PhoneSignalSummaryMoodFilter;
}

export interface PhoneSignalSummaryProps {
  /** The founder's product and competitors. */
  products: PhoneSignalSummaryItem[];
  /** Totals for all competitors combined (different posts naming at least one competitor). */
  allCompetitors: PhoneSignalSummaryTotals;
  /** Currently selected product name, or "" / undefined for all competitors. */
  selectedProduct?: string;
  /** Currently selected mood filter, or "all" / undefined for all moods. */
  selectedMood?: PhoneSignalSummaryMoodFilter;
  /** Called with `{ product, mood }` when a product pill or mood button is clicked. */
  onSelect: (selection: PhoneSignalSummarySelection) => void;
  /** Optional extra class name on the root container. */
  className?: string;
}

const ALL = "";
const MOODS: PhoneSignalSummaryMood[] = ["positive", "neutral", "negative"];
const MOOD_LABEL: Record<PhoneSignalSummaryMood, string> = {
  positive: "Positive",
  neutral: "Neutral",
  negative: "Negative",
};

const displayName = (item: PhoneSignalSummaryItem) => (item.own ? "You" : item.name);
const formatPercent = (share: number) => (share > 0 && share < 0.5 ? "<1%" : `${Math.round(share)}%`);
const formatCount = (totals: { count: number; lowerBound: boolean }) => `${totals.count}${totals.lowerBound ? "+" : ""}`;
const formatNoun = (totals: { count: number; lowerBound: boolean }) => `mention${totals.count === 1 && !totals.lowerBound ? "" : "s"}`;
const formatChange = (delta: number) => (delta === 0 ? "same" : `${Math.abs(delta)} ${delta > 0 ? "more" : "fewer"}`);
const formatMonthChange = (delta: number) => (delta === 0 ? "Same as last month" : `${formatChange(delta)} than last month`);

/** Biggest first; the founder's product wins a tie. */
const rankProducts = (products: PhoneSignalSummaryItem[]) =>
  [...products].sort((a, b) => b.count - a.count || Number(b.own) - Number(a.own));

/**
 * Lets a vertical mouse wheel move the product row sideways (the page scrolls once the row is at its end)
 * and brings a pill focused from the keyboard fully into view.
 */
export function attachPillRowScroll(row: HTMLElement): () => void {
  const onWheel = (event: WheelEvent) => {
    if (event.ctrlKey || event.shiftKey || Math.abs(event.deltaX) >= Math.abs(event.deltaY)) return;
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? row.clientWidth : 1;
    const next = Math.max(0, Math.min(row.scrollWidth - row.clientWidth, row.scrollLeft + event.deltaY * unit));
    if (Math.abs(next - row.scrollLeft) < 1) return;
    event.preventDefault();
    row.scrollLeft = next;
  };
  const onFocus = (event: FocusEvent) => {
    const pill = event.target as HTMLElement | null;
    if (pill?.matches?.(":focus-visible")) pill.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  row.addEventListener("wheel", onWheel, { passive: false });
  row.addEventListener("focusin", onFocus);
  return () => {
    row.removeEventListener("wheel", onWheel);
    row.removeEventListener("focusin", onFocus);
  };
}

/**
 * Phone one-product-at-a-time signal summary: horizontally scrolling product
 * pills with share percentages, persistent period line, mention count and
 * month-over-month change, segmented mood bar, and mood filter buttons.
 */
export function PhoneSignalSummary({
  products,
  allCompetitors,
  selectedProduct = ALL,
  selectedMood = "all",
  onSelect,
  className,
}: PhoneSignalSummaryProps) {
  const pillsRef = useRef<HTMLDivElement>(null);
  const rows = rankProducts(products);
  const orderedProducts = [...rows.filter((item) => item.own), ...rows.filter((item) => !item.own)];
  const chosen = products.find((item) => item.name === selectedProduct);
  const activeProduct = chosen ? chosen.name : ALL;
  const current = chosen ?? allCompetitors;
  const who = !chosen ? "your competitors" : chosen.own ? "you" : chosen.name;
  const capped = products.some((item) => item.lowerBound);
  const pillsKey = orderedProducts
    .map((item) => `${item.name}:${item.own ? 1 : 0}:${formatPercent(item.share)}`)
    .join("|");
  const rootClass = className ? `phone-signal-summary ${className}` : "phone-signal-summary";

  useEffect(() => {
    const row = pillsRef.current;
    if (!row) return;
    return attachPillRowScroll(row);
  }, []);

  useLayoutEffect(() => {
    const row = pillsRef.current;
    if (!row) return;
    let cancelled = false;
    const ensureVisible = () => {
      if (cancelled) return;
      const active = row.querySelector<HTMLButtonElement>('[aria-pressed="true"]');
      if (!active) return;
      const rr = row.getBoundingClientRect();
      const ar = active.getBoundingClientRect();
      if (ar.left >= rr.left && ar.right <= rr.right) return;
      const targetLeft = row.scrollLeft + (ar.left - rr.left) - (rr.width - ar.width) / 2;
      const nextLeft = Math.max(0, Math.min(row.scrollWidth - row.clientWidth, targetLeft));
      if (row.scrollTo) {
        row.scrollTo({ left: nextLeft, behavior: "auto" });
      } else {
        row.scrollLeft = nextLeft;
      }
    };
    ensureVisible();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(ensureVisible) : undefined;
    ro?.observe(row);
    window.addEventListener("resize", ensureVisible);
    const fontsReady = typeof document !== "undefined" ? document.fonts?.ready : undefined;
    fontsReady?.then(ensureVisible);
    return () => {
      cancelled = true;
      ro?.disconnect();
      window.removeEventListener("resize", ensureVisible);
    };
  }, [activeProduct, pillsKey]);

  const renderPill = (id: string, text: string, share?: string) => (
    <button
      key={id}
      type="button"
      aria-pressed={activeProduct === id}
      data-pill-all={id === ALL ? "" : undefined}
      onClick={() => onSelect({ product: id, mood: "all" })}
    >
      <span title={text}>{text}</span>
      {share !== undefined && <b>{share}</b>}
    </button>
  );

  return (
    <div className={rootClass}>
      <div
        className="phone-signal-summary-pills"
        ref={pillsRef}
        role="group"
        aria-label={capped ? "Product, with its share of counted mentions" : "Product, with its share of mentions"}
      >
        {renderPill(ALL, "All competitors")}
        {orderedProducts.map((item) => renderPill(item.name, displayName(item), formatPercent(item.share)))}
      </div>
      <section className="phone-signal-summary-one" aria-label={`Mentions of ${who}`}>
        <p className="phone-signal-summary-period t-meta">
          {current.change !== undefined ? "Last 30 days, compared with the 30 before" : "Last 30 days"}
        </p>
        <p className="phone-signal-summary-big">{formatCount(current)}</p>
        <div>
          <p className="phone-signal-summary-lead">{formatNoun(current)} of {who}</p>
          {current.change !== undefined && (
            <p className="phone-signal-summary-sub">{formatMonthChange(current.change)}</p>
          )}
        </div>
        {current.count > 0 && (
          <>
            <span className="phone-signal-summary-moodbar" aria-hidden="true">
              {MOODS.map((mood) => current.moods[mood] > 0 && (
                <i
                  key={mood}
                  className={`is-${mood}${selectedMood !== "all" && selectedMood !== mood ? " is-dim" : ""}`}
                  style={{ flexGrow: current.moods[mood] }}
                />
              ))}
            </span>
            <div className="phone-signal-summary-moods" role="group" aria-label="Filter by mood">
              {MOODS.map((mood) => {
                const count = current.moods[mood];
                return (
                  <button
                    key={mood}
                    type="button"
                    className={`is-${mood}`}
                    disabled={!count && selectedMood !== mood}
                    aria-pressed={selectedMood === mood}
                    onClick={() => onSelect({ product: activeProduct, mood: selectedMood === mood ? "all" : mood })}
                  >
                    <b>{count}</b>
                    {MOOD_LABEL[mood]}
                  </button>
                );
              })}
            </div>
          </>
        )}
        {capped && (
          <p className="phone-signal-summary-limit phone-signal-summary-sub">
            Some results are limited. Shares are of counted mentions.
          </p>
        )}
      </section>
    </div>
  );
}
