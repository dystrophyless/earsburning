import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button, Icon, IconButton, Notice, TextField, useFeedback } from "../ui";
import type { FormFailure } from "./Auth";
import { FormError, toFailure } from "./form";
import {
  factKinds, MAX_PHRASES, normalizeProduct, PHRASE_MAX, PRODUCT_NAME_MAX, productPayload, validateProduct,
  type FactKind, type ProductDraft, type ProductFact, type ProductSave,
} from "./validate";

const today = () => new Date().toISOString().slice(0, 10);
const newId = () => Math.random().toString(36).slice(2, 10);
const emptyFact = (kind: FactKind = "supported"): ProductFact => ({ id: newId(), kind, text: "", source: "", checked: today() });
const blank: ProductDraft = { name: "", phrases: [""], facts: [] };

export interface ProductFormProps {
  initial?: ProductDraft;
  /** Save the trimmed product. Resolve on success; throw (ideally a FormFailure) on failure. Without facts editing, `facts` is absent. */
  onSave: (product: ProductSave) => Promise<void>;
  /** Called when the form gains or loses unsaved changes, e.g. to warn before switching products. */
  onDirtyChange?: (dirty: boolean) => void;
  maxPhrases?: number;
  /**
   * Replaces the facts section, e.g. a notice while facts cannot be saved
   * yet. When set, the form neither shows nor sends facts.
   */
  factsSlot?: ReactNode;
  /** When the product was last saved, shown next to the Save button. */
  savedAt?: string;
}

/**
 * The account's one product: a name, up to ten search phrases and dated
 * product facts with a source each. The fit check compares buyers'
 * requirements with these facts; a capability without a fact stays unknown.
 */
export function ProductForm({ initial = blank, onSave, onDirtyChange, maxPhrases = MAX_PHRASES, factsSlot, savedAt: savedInitially }: ProductFormProps) {
  const { announce } = useFeedback();
  const [draft, setDraft] = useState<ProductDraft>(() => ({ ...initial, phrases: initial.phrases.length ? initial.phrases : [""] }));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [state, setState] = useState<{ kind: "idle" | "pending" } | { kind: "saved"; at: string } | { kind: "failed"; failure: FormFailure }>(
    savedInitially ? { kind: "saved", at: savedInitially } : { kind: "idle" },
  );
  const [dirty, setDirtyState] = useState(false);
  const setDirty = (d: boolean) => { setDirtyState(d); onDirtyChange?.(d); };
  const latest = useRef(draft);
  latest.current = draft;
  const errorBox = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const focusNext = useRef<string | null>(null);
  const uid = useId();
  const pending = state.kind === "pending";
  const withFacts = factsSlot === undefined;

  useEffect(() => {
    if (!focusNext.current) return;
    focusField(focusNext.current);
    focusNext.current = null;
  });
  /** Sticky bars change height (an error, the phone tabs), so measure them after focus moves. */
  const keepClear = (el: Element | null) => {
    if (!(el instanceof HTMLElement) || el.closest(".form-actions-sticky")) return;
    const r = el.getBoundingClientRect();
    const bar = form.current?.querySelector(".form-actions-sticky")?.getBoundingClientRect();
    const top = document.querySelector(".shell-top")?.getBoundingClientRect().bottom ?? 0;
    if (bar && r.bottom > bar.top - 8) window.scrollBy(0, r.bottom - bar.top + 16);
    else if (r.top < top + 8) window.scrollBy(0, r.top - top - 16);
  };
  /** Focus a field and make sure it is not hidden under the sticky bars. */
  const focusField = (key: string) => {
    const el = form.current?.querySelector<HTMLElement>(`[data-key="${key}"]`);
    el?.focus({ preventScroll: true });
    el?.scrollIntoView({ block: "center" });
  };

  const update = (next: ProductDraft) => {
    setDraft(next);
    setDirty(true);
    if (state.kind === "saved") setState({ kind: "idle" });
  };
  const clearError = (key: string) => {
    if (errors[key] || (key.startsWith("phrase-") && errors.phrases)) setErrors((e) => {
      const n = { ...e }; delete n[key]; if (key.startsWith("phrase-")) delete n.phrases; return n;
    });
  };
  const setPhrase = (i: number, value: string) => {
    update({ ...draft, phrases: draft.phrases.map((p, j) => (j === i ? value : p)) });
    clearError(`phrase-${i}`);
  };
  const firstEmpty = draft.phrases.findIndex((p) => !p.trim());
  const addPhrase = () => {
    // An empty row is waiting: use it instead of adding another.
    if (firstEmpty >= 0) { focusField(`phrase-${firstEmpty}`); return; }
    if (draft.phrases.length >= maxPhrases) return;
    focusNext.current = `phrase-${draft.phrases.length}`;
    update({ ...draft, phrases: [...draft.phrases, ""] });
  };
  const removePhrase = (i: number) => {
    const phrases = draft.phrases.filter((_, j) => j !== i);
    focusNext.current = phrases.length ? `phrase-${Math.min(i, phrases.length - 1)}` : "add-phrase";
    update({ ...draft, phrases: phrases.length ? phrases : [""] });
    setErrors({});
    announce(`Phrase ${i + 1} removed.`);
  };
  const setFact = (id: string, patch: Partial<ProductFact>) => {
    update({ ...draft, facts: draft.facts.map((f) => (f.id === id ? { ...f, ...patch, checked: today() } : f)) });
    for (const k of Object.keys(patch)) clearError(`fact-${id}-${k}`);
  };
  const addFact = () => {
    const f = emptyFact();
    focusNext.current = `fact-${f.id}-kind`;
    update({ ...draft, facts: [...draft.facts, f] });
  };
  const removeFact = (id: string, n: number) => {
    const facts = draft.facts.filter((f) => f.id !== id);
    focusNext.current = facts.length ? `fact-${facts[Math.min(n, facts.length - 1)].id}-kind` : "add-fact";
    update({ ...draft, facts });
    announce(`Fact ${n + 1} removed.`);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    const subject = withFacts ? draft : { ...draft, facts: [] };
    const found = validateProduct(subject);
    setErrors(found);
    const keys = Object.keys(found);
    if (keys.length) {
      const order = ["name", ...draft.phrases.map((_, i) => `phrase-${i}`), "phrases", ...draft.facts.flatMap((f) => [`fact-${f.id}-text`, `fact-${f.id}-source`])];
      const first = order.find((k) => found[k]) ?? keys[0];
      focusField(first === "phrases" ? "phrase-0" : first);
      announce(`${keys.length} ${keys.length === 1 ? "field needs" : "fields need"} attention.`);
      return;
    }
    const payload = productPayload(draft, withFacts);
    const sent = JSON.stringify(normalizeProduct(draft));
    setState({ kind: "pending" });
    try {
      await onSave(payload);
      const at = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      setState({ kind: "saved", at });
      // Edits made while saving stay unsaved; only the version that was sent is confirmed.
      if (JSON.stringify(normalizeProduct(latest.current)) === sent) {
        const clean = normalizeProduct(latest.current);
        setDraft({ ...clean, phrases: clean.phrases.length ? clean.phrases : [""] });
        setDirty(false);
        announce("Product saved.");
      } else {
        announce(`Saved the version from ${at}. Newer changes are not saved yet.`);
      }
    } catch (err) {
      setState({ kind: "failed", failure: toFailure(err, "Couldn't save the product.") });
    }
  };

  const phraseCount = draft.phrases.filter((p) => p.trim()).length;
  return (
    <form ref={form} className="form product-form" noValidate onSubmit={submit} aria-busy={pending || undefined}
      onFocus={(e) => keepClear(e.target)}>
      {state.kind === "failed" && <div ref={errorBox} tabIndex={-1} className="form-error-anchor"><FormError title={state.failure.title}>{state.failure.text ?? "Your changes are still here."}</FormError></div>}

      <section className="tray settings-section" aria-labelledby={`${uid}-about`}>
        <div className="tray-head settings-section-head">
          <h2 className="t-title" id={`${uid}-about`}>Product details</h2>
        </div>
        <div className="card settings-card">
          <TextField label="Name" data-key="name" maxLength={PRODUCT_NAME_MAX + 20} autoComplete="off"
            value={draft.name} error={errors.name}
            onChange={(e) => { update({ ...draft, name: e.target.value }); clearError("name"); }} />
        </div>
      </section>

      <section className="tray settings-section" aria-labelledby={`${uid}-phrases`}>
        <div className="tray-head settings-section-head">
          <h2 className="t-title" id={`${uid}-phrases`}>Search phrases</h2>
          <p className="t-meta" id={`${uid}-phrases-hint`}>What a buyer would write when asking for a tool like yours, e.g. "schedule LinkedIn posts". Up to {maxPhrases}.</p>
        </div>
        <div className="card settings-card">
          {errors.phrases && <p className="field-error" id={`${uid}-phrases-error`}><Icon name="alert" size={12} />{errors.phrases}</p>}
          <ol className="phrase-list">
            {draft.phrases.map((p, i) => (
              <li key={i} className="phrase-row">
                <TextField label={`Phrase ${i + 1}`} data-key={`phrase-${i}`} autoComplete="off" maxLength={PHRASE_MAX + 20}
                  value={p} error={errors[`phrase-${i}`]}
                  aria-describedby={errors.phrases ? `${uid}-phrases-error` : undefined}
                  onChange={(e) => setPhrase(i, e.target.value)} />
                <IconButton icon="remove" label={`Remove phrase ${i + 1}`} size="sm" tooltipPlacement="end" className="row-remove"
                  unavailable={draft.phrases.length === 1 && !p} onClick={() => removePhrase(i)} />
              </li>
            ))}
          </ol>
          <div className="list-foot">
            <Button size="sm" icon="add" data-key="add-phrase" unavailable={draft.phrases.length >= maxPhrases && firstEmpty < 0}
              aria-describedby={`${uid}-phrase-count`} onClick={addPhrase}>Add phrase</Button>
            <span className="t-meta tnum" id={`${uid}-phrase-count`}>
              {phraseCount} of {maxPhrases}{phraseCount >= maxPhrases ? " · remove one to add another" : ""}
            </span>
          </div>
        </div>
      </section>

      {withFacts ? (
        <section className="tray settings-section" aria-labelledby={`${uid}-facts`}>
          <div className="tray-head settings-section-head">
            <h2 className="t-title" id={`${uid}-facts`}>Product facts</h2>
            <p className="t-meta">The match percentage counts only requirements these facts confirm. Anything without a fact stays unknown, never a fit.</p>
          </div>
          <div className="card settings-card">
            {draft.facts.length === 0 ? (
              <p className="t-body facts-empty">No facts yet. Add who it is for, what it does, what it supports and what it does not.</p>
            ) : (
              <ol className="fact-list">
                {draft.facts.map((f, n) => (
                  <li key={f.id} className="fact-row">
                    <fieldset className="fact-fields">
                      <legend className="visually-hidden">Fact {n + 1}</legend>
                      <div className="field fact-kind">
                        <label className="field-label" htmlFor={`${uid}-${f.id}-kind`}>Kind</label>
                        <span className="select-wrap">
                          <select id={`${uid}-${f.id}-kind`} className="select" data-key={`fact-${f.id}-kind`} value={f.kind}
                            onChange={(e) => setFact(f.id, { kind: e.target.value as FactKind })}>
                            {factKinds.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
                          </select>
                          <Icon name="chevronDown" />
                        </span>
                      </div>
                      <TextField className="fact-text" label="Fact" data-key={`fact-${f.id}-text`} autoComplete="off"
                        hint={factKinds.find((k) => k.id === f.kind)?.hint}
                        value={f.text} error={errors[`fact-${f.id}-text`]} onChange={(e) => setFact(f.id, { text: e.target.value })} />
                      <TextField className="fact-source" label="Source" data-key={`fact-${f.id}-source`} autoComplete="off"
                        hint="A page, a document or Founder."
                        value={f.source} error={errors[`fact-${f.id}-source`]} onChange={(e) => setFact(f.id, { source: e.target.value })} />
                    </fieldset>
                    <div className="fact-foot">
                      <span className="t-meta">Checked <time dateTime={f.checked}>{f.checked}</time></span>
                      <Button size="sm" variant="ghost" icon="remove" onClick={() => removeFact(f.id, n)}>Remove fact {n + 1}</Button>
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <div className="list-foot">
              <Button size="sm" icon="add" data-key="add-fact" onClick={addFact}>Add fact</Button>
            </div>
          </div>
        </section>
      ) : factsSlot}

      <div className="form-actions form-actions-sticky">
        <span className="t-meta form-status" role="status">
          {state.kind === "failed" ? (
            <>
              <span className="form-status-error">Couldn't save. Try again.</span>{" "}
              <button type="button" className="link-button hit" onClick={() => { errorBox.current?.focus({ preventScroll: true }); errorBox.current?.scrollIntoView({ block: "center" }); }}>See details</button>
            </>
          ) : state.kind === "saved" && !dirty ? `Saved ${state.at}` : dirty ? "Unsaved changes" : ""}
        </span>
        <Button type="submit" variant="primary" loading={pending}>{pending ? "Saving…" : "Save product"}</Button>
      </div>
    </form>
  );
}

/** Placeholder for the facts section while facts cannot be saved yet. Pass it as `factsSlot`. */
export function FactsUnavailable({ children }: { children?: ReactNode }) {
  return (
    <section className="tray settings-section" aria-label="Product facts">
      <div className="tray-head settings-section-head"><h2 className="t-title">Product facts</h2></div>
      <div className="card settings-card">
        <Notice tone="neutral" title="Facts can't be saved yet.">
          {children ?? "Until they can, every requirement in a post stays unknown and the match percentage is not shown."}
        </Notice>
      </div>
    </section>
  );
}
