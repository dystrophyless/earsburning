import { Fragment, useId, type CSSProperties } from "react";

export type ShareBandMood = "positive" | "neutral" | "negative";
export type ShareBandMoodFilter = "all" | ShareBandMood;
export type ShareBandMoodCounts = Record<ShareBandMood, number>;

export interface ShareBandItem {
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
  moods: ShareBandMoodCounts;
  /** Percent of the mentions of all listed products, 0 to 100. */
  share: number;
}

export interface ShareBandProps {
  /** The founder's product and competitors. */
  products: ShareBandItem[];
  /** Currently selected product name, or "" / undefined for none. */
  selectedProduct?: string;
  /** Currently active mood filter; when non-"all", clicking the selected product keeps it selected so the caller can reset the mood. */
  selectedMood?: ShareBandMoodFilter;
  /** Called with the clicked product name, or "" when deselecting the active product. */
  onSelect: (product: string) => void;
  /** Optional heading element id. Defaults to a unique generated id. */
  headingId?: string;
  /** Optional extra class name on the root section. */
  className?: string;
}

const MOODS: ShareBandMood[] = ["positive", "neutral", "negative"];
const MOOD_LABEL: Record<ShareBandMood, string> = {
  positive: "Positive",
  neutral: "Neutral",
  negative: "Negative",
};

const displayName = (item: ShareBandItem) => (item.own ? "You" : item.name);
const formatPercent = (share: number) => (share > 0 && share < 0.5 ? "<1%" : `${Math.round(share)}%`);
const formatCount = (item: { count: number; lowerBound: boolean }) => `${item.count}${item.lowerBound ? "+" : ""}`;
const formatNoun = (item: { count: number; lowerBound: boolean }) => `mention${item.count === 1 && !item.lowerBound ? "" : "s"}`;
const formatChange = (delta: number) => (delta === 0 ? "same" : `${Math.abs(delta)} ${delta > 0 ? "more" : "fewer"}`);

/** Biggest first; the founder's product wins a tie. */
const rankProducts = (products: ShareBandItem[]) =>
  [...products].sort((a, b) => b.count - a.count || Number(b.own) - Number(a.own));

/** You and the three biggest competitors; the rest are grouped as "others". */
function splitProducts(rows: ShareBandItem[]) {
  if (rows.length <= 5) return { main: rows, rest: [] as ShareBandItem[] };
  const topRivals = rows.filter((r) => !r.own).slice(0, 3);
  return {
    main: rows.filter((r) => r.own || topRivals.includes(r)),
    rest: rows.filter((r) => !r.own && !topRivals.includes(r)),
  };
}

function MoodBar({ moods }: { moods: ShareBandMoodCounts }) {
  return (
    <span className="share-band-moodbar" aria-hidden="true">
      {MOODS.map((mood) => moods[mood] > 0 && (
        <i key={mood} className={`is-${mood}`} style={{ flexGrow: moods[mood] }} />
      ))}
    </span>
  );
}

/**
 * Desktop share-of-mentions band: proportional product blocks with keyboard
 * selection, optional inline mood bars below 1160 px, overflow grouping into
 * "others", and empty/lower-bound messaging.
 */
export function ShareBand({
  products,
  selectedProduct = "",
  selectedMood = "all",
  onSelect,
  headingId,
  className,
}: ShareBandProps) {
  const generatedId = useId();
  const titleId = headingId ?? generatedId;
  const { main, rest } = splitProducts(rankProducts(products));
  const total = products.reduce((sum, item) => sum + item.count, 0);
  const capped = products.some((item) => item.lowerBound);
  const compared = products.some((item) => item.change !== undefined);
  const others = {
    count: rest.reduce((sum, item) => sum + item.count, 0),
    lowerBound: rest.some((item) => item.lowerBound),
    share: rest.reduce((sum, item) => sum + item.share, 0),
    moods: Object.fromEntries(
      MOODS.map((mood) => [mood, rest.reduce((sum, item) => sum + item.moods[mood], 0)]),
    ) as ShareBandMoodCounts,
  };
  const partStyle = (count: number) => ({ "--sb-part": count || 1 }) as CSSProperties;
  const rootClass = className ? `share-band ${className}` : "share-band";

  return (
    <section className={rootClass} aria-labelledby={titleId}>
      <h2 className="share-band-title" id={titleId}>
        {!total ? "A quiet month for everyone" : capped ? "Share of counted mentions" : "Share of mentions"}
      </h2>
      <p className="share-band-period t-meta">
        {total && compared ? "Last 30 days, compared with the 30 before" : "Last 30 days"}
      </p>
      {total > 0 && (
        <div className="share-band-band">
          {main.map((item) => {
            const active = selectedProduct === item.name;
            const label = displayName(item);
            return (
              <div
                key={item.name}
                className={`share-band-part${item.own ? " is-you" : ""}`}
                style={partStyle(item.count)}
              >
                <button
                  type="button"
                  className="share-band-hit"
                  aria-pressed={active}
                  onClick={() => onSelect(active && selectedMood === "all" ? "" : item.name)}
                >
                  <span className="share-band-block">
                    <span className="share-band-name" title={label}>{label}</span>
                    <span className="share-band-pct">{formatPercent(item.share)}</span>
                  </span>
                  <MoodBar moods={item.moods} />
                  <span className="share-band-notes t-meta">
                    <span className="share-band-count">{formatCount(item)} {formatNoun(item)}</span>
                    {item.change !== undefined && (
                      <span className="share-band-change">{formatChange(item.change)}</span>
                    )}
                  </span>
                  {" "}
                  <span className="share-band-moods t-meta">
                    {MOODS.map((mood, index) => {
                      const count = item.moods[mood];
                      return (
                        <Fragment key={mood}>
                          {index > 0 && " "}
                          <span className={`is-${mood}${count > 0 ? " is-nonzero" : ""}`}>
                            {count} {mood}{index < MOODS.length - 1 ? "," : ""}
                          </span>
                        </Fragment>
                      );
                    })}
                  </span>
                </button>
              </div>
            );
          })}
          {others.count > 0 && (
            <div className="share-band-part is-others" style={partStyle(others.count)}>
              <div className="share-band-hit">
                <span className="share-band-block">
                  <span className="share-band-name">{rest.length} others</span>
                  <span className="share-band-pct">{formatPercent(others.share)}</span>
                </span>
                <MoodBar moods={others.moods} />
                <span className="share-band-notes t-meta">
                  <span className="share-band-count">{formatCount(others)} {formatNoun(others)}</span>
                </span>
              </div>
            </div>
          )}
        </div>
      )}
      {total > 0 && (
        <p className="share-band-key t-meta" aria-hidden="true">
          {MOODS.map((mood) => (
            <span key={mood} className={`is-${mood}`}>{MOOD_LABEL[mood]}</span>
          ))}
        </p>
      )}
      {capped && (
        <p className="share-band-limit t-meta">Some results are limited. Actual numbers may be higher.</p>
      )}
    </section>
  );
}
