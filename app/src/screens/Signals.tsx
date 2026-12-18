import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AppLink, Badge, Button, buttonClass, Card, EmptyState, IconButton, Notice, MARK_COLORS, PostCard, Skeleton, Tabs, TextField, Tray, TrayHead, useFeedback } from "@ds";
import { ChoiceMenu, Hint } from "@ds/ui/ChoiceMenu";
import { api, ApiError, type SignalCount, type SignalPost, type Signals, type Tone } from "../api";
import { minutesSince } from "../feed-model";

const PENDING_POLL = 3000;
const READY_POLL = 5 * 60000;
const ALL = "__all";
const SHOWN = 3;
const MAX = 15;
const TONE_LABEL: Record<Tone, string> = { positive: "Positive", neutral: "Neutral", negative: "Negative" };
type ToneFilter = "all" | Tone;

type Load = { status: "loading" } | { status: "no-product" } | { status: "error"; message: string } | { status: "ok"; data: Signals };

/** Brand Signals: mentions of the founder's product next to its competitors, then posts that name a competitor. */
export function SignalsScreen() {
  const { toast } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [filter, setFilter] = useState<string>(ALL);
  const [tone, setTone] = useState<ToneFilter>("all");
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
        <Mentions data={data} filter={filter} onFilter={setFilter} tone={tone} onTone={setTone} />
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

/** Your product first, then competitors by count; thin neutral bars proportional to share. */
function MentionComparison({ counts, competitors }: { counts: SignalCount[]; competitors: string[] }) {
  const [all, setAll] = useState(false);
  const brand = counts.find((c) => c.brand);
  const rivals = counts.filter((c) => !c.brand).sort((a, b) => b.count - a.count);
  const shown = all ? rivals : rivals.slice(0, SHOWN);
  const capped = counts.some((c) => c.capped);
  const row = (c: SignalCount) => (
    <li key={c.name} className={`signals-row${c.brand ? " is-brand" : ""}`}>
      <span className="signals-name">
        {!c.brand && <span className={`signals-dot bar-${colorOf(competitors, c.name)}`} aria-hidden="true" />}
        {c.name}{c.brand && <Badge tone="neutral">Your product</Badge>}
      </span>
      <span className="signals-num tnum">{c.count}{c.capped ? "+" : ""}<span className="visually-hidden"> mentions</span></span>
      <span className="signals-num tnum">{c.share.toFixed(1)}%<span className="visually-hidden"> share</span></span>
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

function Mentions({ data, filter, onFilter, tone, onTone }: {
  data: Signals; filter: string; onFilter: (f: string) => void; tone: ToneFilter; onTone: (t: ToneFilter) => void;
}) {
  const byName = useMemo(() => (filter === ALL ? data.items : data.items.filter((p) => p.matched.includes(filter))), [data.items, filter]);
  const count = (t: Tone) => byName.filter((p) => p.tone === t).length;
  const posts = tone === "all" ? byName : byName.filter((p) => p.tone === tone);
  const scope = filter === ALL ? "your competitors" : filter;
  return (
    <section className="signals-mentions" aria-labelledby="signals-feed">
      <div className="signals-head">
        <h2 className="t-title" id="signals-feed">Competitor mentions</h2>
        {data.competitors.length > 1 && (
          <ChoiceMenu label="Competitor" value={filter} onChange={onFilter}
            options={[{ id: ALL, label: "All competitors" }, ...data.competitors.map((c) => ({ id: c, label: c }))]} />
        )}
      </div>
      {byName.length > 0 && (
        <div className="feed-controls"><Tabs idPrefix="tone" label="Mention tone" value={tone} onChange={onTone} items={[
          { id: "all", label: "All", count: byName.length },
          { id: "positive", label: "Positive", count: count("positive") },
          { id: "neutral", label: "Neutral", count: count("neutral") },
          { id: "negative", label: "Negative", count: count("negative") },
        ]} /></div>
      )}
      <div id="tone-panel">
      {posts.length ? (
        <div className="posts">{posts.map((p) => <MentionPost key={p.id} p={p} marks={marksFor(data.competitors, filter === ALL ? data.competitors : [filter])} />)}</div>
      ) : byName.length ? (
        <EmptyState title={`No ${TONE_LABEL[tone as Tone].toLowerCase()} mentions of ${scope}.`} icon="search"
          actions={<Button onClick={() => onTone("all")}>Show all mentions</Button>}>
          Try another tone.
        </EmptyState>
      ) : filter !== ALL ? (
        <EmptyState title={`No posts mentioning ${filter} in these results.`} icon="search"
          actions={<Button onClick={() => onFilter(ALL)}>Show all competitors</Button>}>
          {data.partial ? "Only the newest results were checked." : `Nothing in the last ${data.window_days} days.`}
        </EmptyState>
      ) : (
        <EmptyState title={`No competitor mentions in the last ${data.window_days} days.`} icon="search">
          We check again every 15 minutes.
        </EmptyState>
      )}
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
      {TONE_LABEL[p.tone]}
    </Hint>
  );
  return <PostCard c={c} badge={badge} marks={marks} />;
}

/** Edit the whole list, saved once, in the same dialog style as Feed preferences. */
function CompetitorsDialog({ brand, value, onSave, onClose }: {
  brand: string; value: string[]; onSave: (next: string[]) => Promise<void>; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [names, setNames] = useState(value);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState<string>();
  const [saving, setSaving] = useState(false);
  useEffect(() => { dialog.current?.showModal(); }, []);
  const changed = names.join("\n") !== value.join("\n");

  const add = () => {
    const name = adding.trim().replace(/\s+/g, " ");
    if (!name) return setError("Enter a competitor name.");
    if (names.some((n) => n.toLowerCase() === name.toLowerCase())) return setError(`${name} is already listed.`);
    setNames([...names, name]);
    setAdding("");
    setError(undefined);
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!changed) return dialog.current?.close();
    setSaving(true);
    try {
      await onSave(names);
      dialog.current?.close();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <dialog ref={dialog} aria-labelledby="competitors-title" className="project-settings signals-dialog" onClose={onClose}>
      <form onSubmit={submit}>
        <header>
          <div><h2 id="competitors-title" className="t-h3">Competitors</h2><p className="t-meta">{brand}</p></div>
          <IconButton icon="close" label="Close competitors" tooltipPlacement="bottom" onClick={() => dialog.current?.close()} />
        </header>
        <p className="t-meta">Drafted from your product during setup. Brand Signals counts mentions of each name.</p>
        {names.length > 0 && (
          <ul className="signals-names">
            {names.map((n) => (
              <li key={n}>
                <span>{n}</span>
                <IconButton icon="remove" label={`Remove ${n}`} size="sm" onClick={() => setNames(names.filter((x) => x !== n))} />
              </li>
            ))}
          </ul>
        )}
        {names.length < MAX && (
          <div className="signals-add">
            <TextField label="Competitor name" value={adding} maxLength={80} error={error}
              onChange={(e) => { setAdding(e.target.value); setError(undefined); }}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
            <Button onClick={add}>Add</Button>
          </div>
        )}
        <div className="settings-actions">
          <Button variant="ghost" onClick={() => dialog.current?.close()}>Cancel</Button>
          <Button type="submit" variant="primary" loading={saving} disabled={!changed}>Save changes</Button>
        </div>
      </form>
    </dialog>
  );
}
