import { useEffect, useRef, useState } from "react";
import { Gauge } from "lucide-react";
import { Button, IconButton } from "../ui";
import type { Conversation, Product } from "./fixtures";
import { PlatformLogo } from "./platforms";
import { matchBand } from "./PostMetrics";

type Source = Conversation["platform"];
const sources: Source[] = ["Reddit", "Hacker News", "Threads", "Bluesky", "X"];
export interface Preferences { minimum: number; sources: Source[] }
/** A new project starts at 70% (Good match); an explicit Any (0%) is kept once saved. */
export const DEFAULT_MINIMUM = 70;
export const defaults: Preferences = { minimum: DEFAULT_MINIMUM, sources };

export function readPreferences(ns: string, id: string): Preferences {
  try {
    const stored = localStorage.getItem(`discover-preferences:${ns}:${id}`);
    const saved = stored ? JSON.parse(stored) : { minimum: JSON.parse(localStorage.getItem("discover-minimum:" + ns) ?? "{}")[id] };
    const selected = sources.filter(source => saved.sources?.includes(source));
    return {
      minimum: Number.isInteger(saved.minimum) && saved.minimum >= 0 && saved.minimum <= 100 ? saved.minimum : DEFAULT_MINIMUM,
      sources: selected.length ? selected : sources,
    };
  } catch { return defaults; }
}

export function matches(c: Conversation, prefs: Preferences) {
  return prefs.sources.includes(c.platform) && c.metrics.match >= prefs.minimum;
}

export function FeedPreferences({ product, inbox, value, onSave, onClose }: {
  product: Product; inbox: Conversation[]; value: Preferences;
  onSave: (next: Preferences) => void; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [score, setScore] = useState(String(value.minimum));
  const [selected, setSelected] = useState(value.sources);
  const minimum = Number(score);
  const valid = /^\d{1,3}$/.test(score) && minimum <= 100;
  const all = selected.length === sources.length;
  const next = { minimum, sources: selected };
  const { band, label } = matchBand(minimum);
  const count = inbox.filter(c => matches(c, next)).length;

  useEffect(() => { dialog.current?.showModal(); }, []);
  return (
    <dialog ref={dialog} aria-labelledby="settings-title" className="project-settings" onClose={onClose}>
      <form method="dialog" onSubmit={e => {
        if (!valid || !selected.length) { e.preventDefault(); return; }
        onSave(next);
      }}>
        <header>
          <div><h2 id="settings-title" className="t-h3">Feed preferences</h2><p className="t-meta">{product.name}</p></div>
          <IconButton icon="close" label="Close preferences" tooltipPlacement="bottom" onClick={() => dialog.current?.close()} />
        </header>
        <fieldset className="source-set">
          <legend>Sources</legend>
          {/* A bulk action, separate from the sources: it adds the missing ones and never clears a choice. */}
          <button type="button" className="select-all" aria-disabled={all}
            onClick={() => { if (!all) setSelected(sources); }}>
            {all ? "All selected" : "Select all"}
          </button>
          <div className="source-options">
            {sources.map(source => (
              <label key={source}>
                <input type="checkbox" checked={selected.includes(source)} onChange={e =>
                  setSelected(e.target.checked ? sources.filter(s => s === source || selected.includes(s)) : selected.filter(s => s !== source))} />
                <PlatformLogo platform={source} />{source}
              </label>
            ))}
          </div>
          <p className="t-meta">Sample posts only. Threads, Bluesky and X are planned.</p>
        </fieldset>
        <fieldset>
          <legend>Minimum match score</legend>
          <div className="score-row">
            <label className="score-field">
              <input inputMode="numeric" aria-label="Minimum match score" aria-invalid={!valid}
                value={score} onChange={e => setScore(e.target.value)} onFocus={e => e.target.select()} />%
            </label>
            <div className="score-presets" role="group" aria-label="Score presets">
              {[0, 50, 70, 85, 95].map(n => (
                <button key={n} className="hit" type="button" aria-pressed={valid && minimum === n}
                  onClick={() => setScore(String(n))}>{n ? n + "%" : "Any"}</button>
              ))}
            </div>
          </div>
          {/* One fixed-height line: switching Any, 50%, 70%… swaps its contents without moving the dialog. */}
          <div className="score-result">
            {valid
              ? <span className={`metric match match-${minimum > 0 ? band : "any"}`}><Gauge size={16} aria-hidden="true" />{minimum > 0 ? label : "Any match"}</span>
              : <span className="metric match match-any" aria-hidden="true">—</span>}
            <span className="settings-preview" role="status">
              {!valid ? "Enter a whole number from 0 to 100." : !selected.length ? "Choose at least one source." :
                <><strong>{count} of {inbox.length}</strong> posts match</>}
            </span>
          </div>
        </fieldset>
        <div className="settings-actions">
          <Button variant="ghost" onClick={() => { setScore(String(DEFAULT_MINIMUM)); setSelected(sources); }}>Reset</Button>
          <Button variant="ghost" onClick={() => dialog.current?.close()}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!valid || !selected.length}>Save changes</Button>
        </div>
      </form>
    </dialog>
  );
}
