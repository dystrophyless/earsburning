import { useId, useState } from "react";

export type MoodColumnMood = "positive" | "neutral" | "negative";
export type MoodColumnMoodFilter = "all" | MoodColumnMood;
export type MoodColumnMoodCounts = Record<MoodColumnMood, number>;

export interface MoodColumnItem {
  name: string;
  /** The founder's own product. */
  own: boolean;
  /** Total mentions counted for this product. */
  count: number;
  /** The source had more posts than were checked. */
  lowerBound: boolean;
  /** Difference from the previous 30 days; absent when the comparison is not available. */
  change?: number;
  /** Adds up to `count`. */
  moods: MoodColumnMoodCounts;
  /** Percent of the mentions of all listed products, 0 to 100. */
  share: number;
}

export interface MoodColumnProps {
  /** The founder's product and competitors. */
  products: MoodColumnItem[];
  /** Currently selected product name, or "" / undefined for none. */
  selectedProduct?: string;
  /** Currently selected mood filter, or "all" / undefined for none. */
  selectedMood?: MoodColumnMoodFilter;
  /** Called with `{ product, mood }` when a mood word is clicked, or `{ product: "", mood: "all" }` when deselecting the active word. */
  onSelect: (selection: { product: string; mood: MoodColumnMoodFilter }) => void;
  /** Initial expanded state for grouped "others" rows. Defaults to false. */
  initialOpen?: boolean;
  /** Optional heading element id. Defaults to a unique generated id. */
  headingId?: string;
  /** Optional extra class name on the root section. */
  className?: string;
}

const MOODS: MoodColumnMood[] = ["positive", "neutral", "negative"];

const displayName = (item: MoodColumnItem) => (item.own ? "You" : item.name);
const formatPercent = (share: number) => (share > 0 && share < 0.5 ? "<1%" : `${Math.round(share)}%`);
const formatCount = (item: { count: number; lowerBound: boolean }) => `${item.count}${item.lowerBound ? "+" : ""}`;
const formatNoun = (item: { count: number; lowerBound: boolean }) => `mention${item.count === 1 && !item.lowerBound ? "" : "s"}`;
const formatChange = (delta: number) => (delta === 0 ? "same" : `${Math.abs(delta)} ${delta > 0 ? "more" : "fewer"}`);

/** Biggest first; the founder's product wins a tie. */
const rankProducts = (products: MoodColumnItem[]) =>
  [...products].sort((a, b) => b.count - a.count || Number(b.own) - Number(a.own));

/** You and the three biggest competitors; the rest are grouped as "others". */
function splitProducts(rows: MoodColumnItem[]) {
  if (rows.length <= 5) return { main: rows, rest: [] as MoodColumnItem[] };
  const topRivals = rows.filter((r) => !r.own).slice(0, 3);
  return {
    main: rows.filter((r) => r.own || topRivals.includes(r)),
    rest: rows.filter((r) => !r.own && !topRivals.includes(r)),
  };
}

function MoodBar({ moods }: { moods: MoodColumnMoodCounts }) {
  return (
    <span className="mood-column-bar" aria-hidden="true">
      {MOODS.map((mood) => moods[mood] > 0 && (
        <i key={mood} className={`is-${mood}`} style={{ flexGrow: moods[mood] }} />
      ))}
    </span>
  );
}

function Words({
  item,
  selectedProduct,
  selectedMood,
  onSelect,
}: {
  item: MoodColumnItem;
  selectedProduct: string;
  selectedMood: MoodColumnMoodFilter;
  onSelect: MoodColumnProps["onSelect"];
}) {
  const target = item.own ? "you" : item.name;
  return (
    <p className="mood-column-words">
      {MOODS.map((mood) => {
        const count = item.moods[mood];
        const cls = `mood-column-word is-${mood}${count ? "" : " is-none"}`;
        const active = selectedProduct === item.name && selectedMood === mood;
        return !count ? (
          <span key={mood} className={cls}><b>{count}</b> {mood}</span>
        ) : (
          <button
            key={mood}
            type="button"
            className={cls}
            aria-pressed={active}
            aria-label={`Show ${count} ${mood} about ${target}`}
            onClick={() => onSelect(active ? { product: "", mood: "all" } : { product: item.name, mood })}
          >
            <b>{count}</b> {mood}
          </button>
        );
      })}
    </p>
  );
}

/**
 * Desktop side column showing mood per product with equal-length mood bars,
 * clickable mood counts that open matching posts, and an expandable "others"
 * list for overflow competitors.
 */
export function MoodColumn({
  products,
  selectedProduct = "",
  selectedMood = "all",
  onSelect,
  initialOpen = false,
  headingId,
  className,
}: MoodColumnProps) {
  const generatedId = useId();
  const titleId = headingId ?? generatedId;
  const [open, setOpen] = useState(initialOpen);
  const { main, rest } = splitProducts(rankProducts(products));
  const rootClass = [
    "mood-column",
    open && "is-open",
    rest.length > 0 && "has-others",
    className,
  ].filter(Boolean).join(" ");

  const renderRow = (item: MoodColumnItem, other: boolean) => {
    const label = displayName(item);
    return (
      <div
        key={item.name}
        className={`mood-column-row${item.own ? " is-you" : ""}${other ? " is-other" : ""}`}
      >
        <p className="mood-column-name" title={label}>{label}</p>
        {other && (
          <p className="mood-column-facts t-meta">
            {formatPercent(item.share)} · {formatCount(item)} {formatNoun(item)}
            {item.change !== undefined && ` · ${formatChange(item.change)}`}
          </p>
        )}
        {(item.count > 0 || !other) && <MoodBar moods={item.moods} />}
        {item.count > 0 ? (
          <Words
            item={item}
            selectedProduct={selectedProduct}
            selectedMood={selectedMood}
            onSelect={onSelect}
          />
        ) : (
          !other && <p className="t-meta">No mentions yet</p>
        )}
      </div>
    );
  };

  return (
    <section className={rootClass} aria-labelledby={titleId}>
      <h2 className="mood-column-title t-title" id={titleId}>How people feel</h2>
      {main.map((item) => renderRow(item, false))}
      {open && rest.map((item) => renderRow(item, true))}
      {rest.length > 0 && (
        <button
          type="button"
          className="mood-column-more"
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
        >
          {open ? "Show fewer" : `Show ${rest.length} others`}
        </button>
      )}
    </section>
  );
}
