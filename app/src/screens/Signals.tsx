import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Button, IconButton, Notice, TextField, useFeedback } from "@ds";
import { api, ApiError, type SignalPost, type SignalProduct, type Signals, type SignalTotals } from "../api";
import { minutesSince } from "../feed-model";
import {
  BrandSignalsView,
  type BrandSignalsViewProps,
  type MentionTotals,
  type ProductSignals,
  type SignalMention,
} from "../views/BrandSignalsView";

const PENDING_POLL = 3000;
const READY_POLL = 5 * 60000;
const MAX = 15;

type Load =
  | { status: "loading" }
  | { status: "no-product" }
  | { status: "error"; message: string }
  | { status: "ok"; data: Signals; pollFailed: boolean; message?: string };

function toTotals(t: SignalTotals): MentionTotals {
  return {
    count: t.count,
    lowerBound: t.capped,
    ...(t.change !== undefined ? { change: t.change } : {}),
    moods: t.moods,
  };
}

function toProduct(p: SignalProduct): ProductSignals {
  return {
    ...toTotals(p),
    name: p.name,
    own: p.own,
    share: p.share,
  };
}

function toMention(p: SignalPost): SignalMention {
  return {
    id: p.id,
    title: p.title,
    platform: p.platform,
    community: p.community,
    author: p.author,
    url: p.url,
    minutes: minutesSince(p.posted),
    reactions: p.reactions,
    responses: p.responses,
    matched: p.matched,
    about: p.about,
  };
}

/** Brand Signals: mentions of the founder's product next to its competitors, with mood and change. */
export function SignalsScreen() {
  const { toast } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [managing, setManaging] = useState(false);
  // The list the server confirmed on save, until a newer GET returns results for it.
  const [savedCompetitors, setSavedCompetitors] = useState<string[]>();
  const requestIdRef = useRef(0);

  const fetchSignals = useCallback(async () => {
    const id = ++requestIdRef.current;
    try {
      const data = await api.signals();
      if (id !== requestIdRef.current) return;
      setSavedCompetitors(undefined);
      setLoad({ status: "ok", data, pollFailed: false });
    } catch (e) {
      if (id !== requestIdRef.current) return;
      if (e instanceof ApiError && e.status === 404) setLoad({ status: "no-product" });
      else if (!(e instanceof ApiError && (e.status === 401 || e.status === 403))) {
        const message = e instanceof Error ? e.message : String(e);
        setLoad((l) => (l.status === "ok"
          ? { ...l, pollFailed: true, message }
          : { status: "error", message }));
      }
    }
  }, []);

  useEffect(() => {
    void fetchSignals();
    return () => { requestIdRef.current += 1; };
  }, [fetchSignals]);

  const data = load.status === "ok" ? load.data : undefined;
  const busy = data?.state === "pending" || data?.refreshing;
  useEffect(() => {
    if (!data) return;
    const timer = window.setTimeout(() => void fetchSignals(), busy ? PENDING_POLL : READY_POLL);
    return () => window.clearTimeout(timer);
  }, [load, data, busy, fetchSignals]);

  const mapped = useMemo(() => {
    if (!data) return undefined;
    return {
      brand: data.brand,
      products: data.products.map(toProduct),
      allCompetitors: toTotals(data.all_competitors),
      posts: data.posts.map(toMention),
    };
  }, [data]);

  const onRetry = useCallback(() => { void fetchSignals(); }, [fetchSignals]);
  const onManageCompetitors = useMemo(
    () => (data ? () => setManaging(true) : undefined),
    [data],
  );

  let viewProps: BrandSignalsViewProps;
  if (load.status === "loading") {
    viewProps = { status: "loading", onRetry, onManageCompetitors };
  } else if (load.status === "no-product") {
    viewProps = { status: "no-product", onRetry };
  } else if (load.status === "error") {
    viewProps = { status: "error", message: load.message, onRetry };
  } else if (load.data.state === "pending") {
    viewProps = load.pollFailed
      ? { status: "error", message: load.message, onRetry }
      : { status: "loading", onRetry, onManageCompetitors };
  } else if (load.data.state === "unavailable") {
    viewProps = { status: "unavailable", onRetry, onManageCompetitors };
  } else {
    viewProps = {
      status: "ready",
      stale: load.data.state === "stale" || load.pollFailed,
      brand: mapped!.brand,
      products: mapped!.products,
      allCompetitors: mapped!.allCompetitors,
      posts: mapped!.posts,
      onRetry,
      onManageCompetitors,
    };
  }

  return (
    <>
      <BrandSignalsView {...viewProps} />
      {managing && data && (
        <CompetitorsDialog brand={data.brand} value={savedCompetitors ?? data.competitors} onClose={() => setManaging(false)}
          onSave={async (next) => {
            const { competitors } = await api.saveCompetitors(next);
            setSavedCompetitors(competitors);
            toast({ text: "Competitors saved. Looking for mentions…" });
            await fetchSignals();
          }} />
      )}
    </>
  );
}

const PHONE = "(max-width: 599.98px)";
const clean = (name: string) => name.trim().replace(/\s+/g, " ");

/**
 * Edit the whole competitor list and save it once. Feed preferences shell; text Remove actions
 * (no tooltips that could widen the dialog); typed text is never dropped on save.
 */
function CompetitorsDialog({ brand, value, onSave, onClose }: {
  brand: string; value: string[]; onSave: (next: string[]) => Promise<void>; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [names, setNames] = useState(value);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState<string>();
  const [saveError, setSaveError] = useState<string>();
  const [saving, setSaving] = useState(false);
  const full = names.length >= MAX;

  useEffect(() => {
    dialog.current?.showModal();
    // Desktop starts in the field; a phone keeps the keyboard closed until the founder asks for it.
    if (matchMedia(PHONE).matches) heading.current?.focus();
    else field.current?.focus();
  }, []);

  /** The list with the typed name added, or an error message. */
  const withTyped = (current: string[]): string[] | string => {
    const name = clean(adding);
    if (!name) return current;
    if (name.length > 80) return "Use 80 characters or fewer.";
    if (name.toLowerCase() === clean(brand).toLowerCase()) {
      return "Your product is already included in Brand Signals. Enter a competitor name.";
    }
    if (current.some((n) => n.toLowerCase() === name.toLowerCase())) return `${name} is already on your list.`;
    if (current.length >= MAX) return `${MAX} competitors added. Remove one to add another.`;
    return [...current, name];
  };

  const add = () => {
    const next = withTyped(names);
    if (typeof next === "string") return setError(next);
    setNames(next);
    setAdding("");
    setError(undefined);
    // The field locks at the limit, so move focus to the name just added.
    if (next.length >= MAX) window.setTimeout(() => list.current?.querySelector<HTMLButtonElement>("li:last-child button")?.focus(), 0);
    else field.current?.focus();
  };

  const remove = (index: number) => {
    const next = names.filter((_, i) => i !== index);
    setNames(next);
    setError(undefined);
    // Keep the keyboard user in the list: the next Remove, else the previous, else the field.
    window.setTimeout(() => {
      const buttons = list.current?.querySelectorAll<HTMLButtonElement>("button");
      const target = buttons?.[Math.min(index, (buttons?.length ?? 1) - 1)];
      (target ?? field.current)?.focus();
    }, 0);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next = withTyped(names);
    if (typeof next === "string") {
      setError(next);
      field.current?.focus();
      return;
    }
    if (next.join("\n") === value.join("\n")) return dialog.current?.close();
    setNames(next);
    setAdding("");
    setSaving(true);
    setSaveError(undefined);
    try {
      await onSave(next);
      dialog.current?.close();
    } catch (e) {
      setSaveError(e instanceof ApiError && e.status === 400
        ? e.message : "Couldn't save competitors. Your changes are still here. Try again.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <dialog ref={dialog} aria-labelledby="competitors-title" aria-describedby="competitors-lead"
      className="project-settings signals-dialog" onClose={onClose}>
      <form onSubmit={submit}>
        <header>
          <div className="signals-dialog-title">
            <h2 id="competitors-title" className="t-h3" ref={heading} tabIndex={-1}>Manage competitors</h2>
            <p className="t-meta" id="competitors-lead">Compare {brand} with up to {MAX} products.</p>
          </div>
          <IconButton icon="close" label="Close" tooltipPlacement="bottom" className="signals-close" onClick={() => dialog.current?.close()} />
        </header>

        <fieldset className="signals-edit" disabled={saving}>
          <div className="signals-add">
            <TextField ref={field} label="Competitor name" value={adding} maxLength={80} autoComplete="off"
              disabled={full} error={error} aria-describedby={full ? "competitors-full" : undefined}
              onChange={(e) => { setAdding(e.target.value); setError(undefined); }}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
            <Button onClick={add} disabled={full || !clean(adding)}>Add</Button>
            {full && <p className="t-meta signals-full" id="competitors-full">{MAX} competitors added. Remove one to add another.</p>}
          </div>

          <div className="signals-list-head">
            <span className="t-body">Competitors</span>
            <span className="t-meta tnum">{names.length} of {MAX}</span>
          </div>
          {names.length ? (
            <ul className="signals-names" ref={list}>
              {names.map((n, i) => (
                <li key={n}>
                  <span className="signals-names-text">{n}</span>
                  <Button variant="ghost" size="sm" aria-label={`Remove ${n}`} onClick={() => remove(i)}>Remove</Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="signals-names-empty t-meta">No competitors yet. Add a product above.</p>
          )}
        </fieldset>

        {saveError && (
          <Notice tone="error" role="alert">{saveError}</Notice>
        )}
        <div className="settings-actions">
          <Button variant="ghost" disabled={saving} onClick={() => dialog.current?.close()}>Cancel</Button>
          <Button type="submit" variant="primary" loading={saving}>{saving ? "Saving…" : "Save changes"}</Button>
        </div>
      </form>
    </dialog>
  );
}
