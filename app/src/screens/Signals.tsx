import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AppLink, Button, buttonClass, Card, EmptyState, IconButton, Notice, MARK_COLORS, PostCard, Skeleton, Tabs, TextField, Tray, TrayHead, useFeedback } from "@ds";
import { ChoiceMenu, Hint } from "@ds/ui/ChoiceMenu";
import { api, ApiError, type SignalCount, type SignalPost, type Signals, type Tone } from "../api";
import { minutesSince } from "../feed-model";

const PENDING_POLL = 3000;
const READY_POLL = 5 * 60000;
const ALL = "";
const SHOWN = 3;
const MAX = 15;
const TONE_LABEL: Record<Tone, string> = { positive: "Positive", neutral: "Neutral", negative: "Negative" };
type ToneFilter = "all" | Tone;
type MentionSort = "latest" | "oldest";

type Load = { status: "loading" } | { status: "no-product" } | { status: "error"; message: string } | { status: "ok"; data: Signals };

/** Brand Signals: mentions of the founder's product next to its competitors, then posts that name a competitor. */
export function SignalsScreen() {
  const { toast } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [filter, setFilter] = useState<string>(ALL);
  const [tone, setTone] = useState<ToneFilter>("all");
  const [sort, setSort] = useState<MentionSort>("latest");
  const [managing, setManaging] = useState(false);

  const fetchSignals = useCallback(async () => {
    try {
      setLoad({ status: "ok", data: await api.signals() });
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setLoad({ status: "no-product" });
      else if (!(e instanceof ApiError && (e.status === 401 || e.status === 403)))
        setLoad((l) => (l.status === "ok" ? l : { status: "error", message: e instanceof Error ? e.message : String(e) }));
    }
  }, []);

  useEffect(() => { void fetchSignals(); }, [fetchSignals]);
  const data = load.status === "ok" ? load.data : undefined;
  const busy = data?.state === "pending" || data?.refreshing;
  useEffect(() => {
    if (!data) return;
    const timer = window.setTimeout(() => void fetchSignals(), busy ? PENDING_POLL : READY_POLL);
    return () => window.clearTimeout(timer);
  }, [data, busy, fetchSignals]);

  const head = (
    <header className="feed-head">
      <div className="signals-head">
        <h1 className="t-h3">Brand Signals</h1>
        {data && <Button variant="ghost" onClick={() => setManaging(true)}>Manage competitors</Button>}
      </div>
      {data?.state === "stale" && (
        <Notice tone="neutral" icon="alert" title="Sources couldn't be reached.">Showing results from the last successful check.</Notice>
      )}
    </header>
  );

  let body;
  if (load.status === "loading" || data?.state === "pending") {
    body = (
      <div className="feed-loading">
        <p className="t-meta" role="status">Looking for mentions…</p>
        <div className="signals-compare-skeleton" aria-hidden="true"><Skeleton width="30%" /><Skeleton /><Skeleton width="85%" /><Skeleton width="60%" /></div>
        {[0, 1].map((i) => (
          <div className="post post-skeleton" key={i} aria-hidden="true">
            <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
          </div>
        ))}
      </div>
    );
  } else if (load.status === "no-product") {
    body = (
      <EmptyState title="Set up your product first." icon="settings"
        actions={<AppLink className={buttonClass({ variant: "primary" })} href="/product">Set up product</AppLink>}>
        Brand Signals compares your product with its competitors.
      </EmptyState>
    );
  } else if (load.status === "error" || !data) {
    body = (
      <EmptyState title="Couldn't load Brand Signals." icon="alert" actions={<Button onClick={() => void fetchSignals()}>Try again</Button>}>
        {load.status === "error" ? load.message : ""}
      </EmptyState>
    );
  } else if (data.state === "unavailable") {
    body = (
      <EmptyState title="Sources couldn't be reached." icon="alert" actions={<Button onClick={() => void fetchSignals()}>Check again</Button>}>
        We'll try again in 15 minutes.
      </EmptyState>
    );
  } else if (data.competitors.length === 0) {
    body = (
      <EmptyState title="Who should we compare you with?" icon="search"
        actions={<Button variant="primary" onClick={() => setManaging(true)}>Add competitors</Button>}>
        Add the products buyers compare with {data.brand}.
      </EmptyState>
    );
  } else {
    body = (
      <div className="signals-body">
        <MentionComparison counts={data.counts} competitors={data.competitors} />
        <Mentions data={data} filter={data.competitors.includes(filter) ? filter : ALL} onFilter={setFilter}
          tone={tone} onTone={setTone} sort={sort} onSort={setSort} />
      </div>
    );
  }

  return (
    <div className="feed signals">
      {head}
      {body}
      {managing && data && (
        <CompetitorsDialog brand={data.brand} value={data.competitors} onClose={() => setManaging(false)}
          onSave={async (next) => {
            await api.saveCompetitors(next);
            if (!next.includes(filter)) setFilter(ALL);
            toast({ text: "Competitors saved. Looking for mentions…" });
            await fetchSignals();
          }} />
      )}
    </div>
  );
}

/** Your product first, then competitors by count with bars proportional to share. */
function MentionComparison({ counts, competitors }: { counts: SignalCount[]; competitors: string[] }) {
  const [all, setAll] = useState(false);
  const brand = counts.find((c) => c.brand);
  const rivals = counts.filter((c) => !c.brand).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  const shown = all ? rivals : rivals.slice(0, SHOWN);
  const capped = counts.some((c) => c.capped);
  const hasMentions = counts.some((c) => c.count > 0);
  const row = (c: SignalCount) => (
    <li key={c.name} className={`signals-row${c.brand ? " is-brand" : ""}`}>
      <span className="signals-name t-body">
        <span className={`signals-dot${c.brand ? "" : ` bar-${colorOf(competitors, c.name)}`}`} aria-hidden="true" />
        <span>{c.name}{c.brand && <><wbr /><span className="signals-owner t-meta"> (you)</span></>}</span>
      </span>
      <span className="signals-num tnum">{c.count}{c.capped ? "+" : ""}<span className="visually-hidden"> mentions</span></span>
      <span className="signals-num tnum">{hasMentions ? `${c.share.toFixed(1)}%` : "—"}<span className="visually-hidden"> share</span></span>
      <span className="signals-bar" aria-hidden="true">
        <span className={c.brand ? undefined : `bar-${colorOf(competitors, c.name)}`} style={{ width: `${c.share}%` }} />
      </span>
    </li>
  );
  return (
    <Tray aria-labelledby="signals-share">
      <TrayHead>
        <h2 className="t-title" id="signals-share">Share of voice</h2>
        <span className="t-meta signals-period">Last 30 days</span>
      </TrayHead>
      <Card>
        <div className="signals-row signals-cols t-meta" aria-hidden="true">
          <span>Product</span><span className="signals-num">Mentions</span>
          <span className="signals-num">{capped ? "Share of counted" : "Share"}</span>
        </div>
        <ul className="signals-rows">
          {brand && row(brand)}
          {shown.map(row)}
        </ul>
        {rivals.length > SHOWN && (
          <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>
            {all ? "Show fewer competitors" : `Show all ${rivals.length} competitors`}
          </Button>
        )}
        {capped && <p className="t-meta signals-note">Some results are limited. Actual counts may be higher.</p>}
      </Card>
    </Tray>
  );
}

function Mentions({ data, filter, onFilter, tone, onTone, sort, onSort }: {
  data: Signals; filter: string; onFilter: (f: string) => void; tone: ToneFilter; onTone: (t: ToneFilter) => void;
  sort: MentionSort; onSort: (s: MentionSort) => void;
}) {
  const section = useRef<HTMLElement>(null);
  const byName = useMemo(() => {
    const unique = new Map(data.items.map((post) => [post.id, post]));
    return [...unique.values()].filter((post) => filter === ALL || post.matched.includes(filter));
  }, [data.items, filter]);
  const count = (t: Tone) => byName.filter((p) => p.tone === t).length;
  const posts = byName.filter((p) => tone === "all" || p.tone === tone).sort((a, b) => {
    const chronological = Date.parse(a.posted) - Date.parse(b.posted);
    return (sort === "oldest" ? chronological : -chronological) || a.id.localeCompare(b.id);
  });
  const scope = filter === ALL ? (data.competitors.length === 1 ? data.competitors[0] : "your competitors") : filter;
  const marks = marksFor(data.competitors, filter === ALL ? data.competitors : [filter]);
  return (
    <section className="signals-mentions" ref={section} aria-labelledby="signals-feed">
      <h2 className="t-title" id="signals-feed">Competitor mentions</h2>
      <div className="feed-controls">
        <Tabs idPrefix="tone" label="Mention tone" value={tone} onChange={onTone} items={[
          { id: "all", label: "All", count: byName.length },
          { id: "positive", label: "Positive", count: count("positive") },
          { id: "neutral", label: "Neutral", count: count("neutral") },
          { id: "negative", label: "Negative", count: count("negative") },
        ]} />
        <div className="feed-tools">
          {data.competitors.length > 1 && (
            <ChoiceMenu bounded label="Filter by competitor" value={filter} onChange={onFilter} options={[
              { id: ALL, label: "All competitors" },
              ...[...data.competitors].sort((a, b) => a.localeCompare(b)).map((c) => ({ id: c, label: c })),
            ]} />
          )}
          <ChoiceMenu bounded label="Sort mentions" value={sort} onChange={onSort} options={[
            { id: "latest", label: "Latest first" }, { id: "oldest", label: "Oldest first" },
          ]} />
        </div>
      </div>
      <div className="signals-results">
        {data.partial && <p className="t-meta signals-scope">Filters and sorting apply to the latest {data.items.length} posts.</p>}
        <div id="tone-panel" role="tabpanel" aria-labelledby={`tone-tab-${tone}`} tabIndex={posts.length ? undefined : 0}>
          {posts.length ? (
            <div className="posts">{posts.map((p) => <MentionPost key={p.id} p={p} marks={marks} />)}</div>
          ) : !data.items.length ? (
            <EmptyState headingLevel={3} title={`No competitor mentions in the last ${data.window_days} days.`} />
          ) : !byName.length ? (
            <EmptyState headingLevel={3} title={`No mentions of ${filter} in these results.`}
              actions={<Button onClick={() => {
                onFilter(ALL);
                section.current?.querySelector<HTMLButtonElement>(".feed-tools .choice-trigger")?.focus();
              }}>Show all competitors</Button>} />
          ) : tone !== "all" && (
            <EmptyState headingLevel={3} title={`No ${TONE_LABEL[tone].toLowerCase()} mentions of ${scope}.`}
              actions={<Button onClick={() => {
                onTone("all");
                section.current?.querySelector<HTMLButtonElement>("#tone-tab-all")?.focus();
              }}>Show all tones</Button>} />
          )}
        </div>
      </div>
    </section>
  );
}

/** A competitor keeps its colour by its place in the list, in the bars and in highlighted names. */
const colorOf = (competitors: string[], name: string) => Math.max(0, competitors.indexOf(name)) % MARK_COLORS;
const marksFor = (competitors: string[], names: string[]) => names.map((name) => ({ name, color: colorOf(competitors, name) }));

function MentionPost({ p, marks }: { p: SignalPost; marks: { name: string; color: number }[] }) {
  const c = {
    id: p.id, title: p.title, platform: p.platform, community: p.community, author: p.author, url: p.url,
    post: p.excerpt ? [p.excerpt] : [],
    metrics: { minutes: minutesSince(p.posted), reactions: p.reactions, responses: p.responses },
  };
  const how = p.tone_by === "ai" ? "Judged by AI" : "Estimated from wording";
  const badge = (
    <Hint className={`metric tone tone-${p.tone}`} text={`${how}: ${TONE_LABEL[p.tone].toLowerCase()} about ${p.matched[0]}.`}>
      {p.matched.length > 1 ? `${TONE_LABEL[p.tone]} · ${p.matched[0]}` : TONE_LABEL[p.tone]}
    </Hint>
  );
  return <PostCard c={c} badge={badge} marks={marks} />;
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
