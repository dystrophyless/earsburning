import { useEffect, useId, useRef, useState } from "react";
import { Gauge } from "lucide-react";
import { Button, IconButton } from "@ds";
import { TextField as AffectTextField } from "@ds/ui/affect/text-field";
import { PlatformLogo, platformName } from "@ds/discover/platforms";
import { matchBand } from "@ds/discover/PostMetrics";
import type { FieldPreviewState } from "./ClassicAuthViews";
import "./classic-look.css";

export type FeedPreferencesSamplePost = {
  source: string;
  score: number;
};

export type FeedPreferencesClassicViewProps = {
  productName: string;
  sources: string[];
  selectedSources: string[];
  minimumScore: string;
  samplePosts: FeedPreferencesSamplePost[];
  focusedSource?: string;
  scorePreviewState?: FieldPreviewState;
  onSave?: (next: { minimum: number; sources: string[] }) => void;
  onClose?: () => void;
};

const PRESETS = [0, 50, 70, 85, 95];

export function FeedPreferencesClassicView({
  productName,
  sources,
  selectedSources: initialSelected,
  minimumScore: initialScore,
  samplePosts,
  focusedSource,
  scorePreviewState = "rest",
  onSave,
  onClose,
}: FeedPreferencesClassicViewProps) {
  const [selected, setSelected] = useState<string[]>(initialSelected);
  const [score, setScore] = useState(initialScore);
  const scoreRef = useRef<HTMLInputElement>(null);
  const scoreErrorId = `${useId()}-score-error`;

  const minimum = Number(score);
  const valid = /^\d{1,3}$/.test(score) && minimum <= 100;
  const all = selected.length === sources.length;
  const { band, label } = matchBand(valid ? minimum : 70);
  const totalPosts = samplePosts.length;
  const matchingPosts = samplePosts.filter((post) => {
    const postPlatform = platformName(post.source);
    return selected.some((source) => platformName(source) === postPlatform) && post.score >= minimum;
  }).length;

  useEffect(() => {
    if (!focusedSource) return;
    const target = document.querySelector<HTMLInputElement>(`[data-source-checkbox="${focusedSource}"]`);
    target?.focus({ preventScroll: true });
  }, [focusedSource]);

  const toggleSource = (source: string, checked: boolean) => {
    setSelected((prev) =>
      checked ? sources.filter((s) => s === source || prev.includes(s)) : prev.filter((s) => s !== source),
    );
  };

  return (
    <div className="eb-classic classic-pref-wrap">
      <div className="project-settings classic-pref-dialog" role="dialog" aria-labelledby="pref-title">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!valid || !selected.length) return;
            onSave?.({ minimum, sources: selected });
          }}
        >
          <header>
            <div>
              <h2 id="pref-title" className="t-h3">
                Feed preferences
              </h2>
              <p className="t-meta">{productName}</p>
            </div>
            <IconButton icon="close" label="Close preferences" tooltipPlacement="bottom" onClick={onClose} />
          </header>

          <fieldset className="source-set">
            <legend>Sources</legend>
            <button
              type="button"
              className="select-all"
              aria-disabled={all}
              onClick={() => {
                if (!all) setSelected(sources);
              }}
            >
              {all ? "All selected" : "Select all"}
            </button>
            <div className="source-options">
              {sources.map((source) => {
                const isFocused = focusedSource === source;
                return (
                  <label
                    key={source}
                    data-preview-state={isFocused ? "checkbox-focus" : undefined}
                  >
                    <input
                      type="checkbox"
                      data-source-checkbox={source}
                      checked={selected.includes(source)}
                      onChange={(e) => toggleSource(source, e.target.checked)}
                    />
                    <PlatformLogo platform={source} />
                    {platformName(source)}
                  </label>
                );
              })}
            </div>
            <p className="t-meta">Sample posts only. Threads, Bluesky and X are planned.</p>
          </fieldset>

          <fieldset className="score-set">
            <legend>Minimum match score</legend>
            <span className="settings-preview" role="status">
              {valid && selected.length > 0 && (
                <>
                  <strong>
                    {matchingPosts} of {totalPosts}
                  </strong>
                  <span>
                    {" "}
                    posts<span> match</span>
                  </span>
                </>
              )}
            </span>
            <div className="score-row">
              <div data-preview-state={scorePreviewState !== "rest" ? scorePreviewState : undefined}>
                <AffectTextField
                  ref={scoreRef}
                  className="classic-score-tf"
                  inputMode="numeric"
                  aria-label="Minimum match score"
                  aria-invalid={!valid}
                  aria-describedby={!valid ? scoreErrorId : undefined}
                  suffix="%"
                  value={score}
                  onChange={(e) => setScore(e.target.value)}
                  onFocus={(e) => e.currentTarget.select()}
                  data-testid="pref-min-score"
                />
              </div>
              <div className="score-presets" role="group" aria-label="Score presets">
                {PRESETS.map((n) => (
                  <button
                    key={n}
                    className="hit"
                    type="button"
                    aria-pressed={valid && minimum === n}
                    onClick={() => setScore(String(n))}
                  >
                    {n ? `${n}%` : "Any"}
                  </button>
                ))}
              </div>
              <div className="score-result" role="status">
                {!valid ? (
                  <span id={scoreErrorId}>Use whole numbers, 0 to 100.</span>
                ) : !selected.length ? (
                  <span>Select a source.</span>
                ) : (
                  <span className={`metric match match-${minimum > 0 ? band : "any"}`}>
                    <Gauge size={16} aria-hidden="true" />
                    {minimum > 0 ? label : "Any match"}
                  </span>
                )}
              </div>
            </div>
          </fieldset>

          <div className="settings-actions">
            <Button
              variant="ghost"
              onClick={() => {
                setScore("70");
                setSelected(sources);
              }}
            >
              Reset
            </Button>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={!valid || !selected.length} data-testid="pref-save">
              Save changes
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
