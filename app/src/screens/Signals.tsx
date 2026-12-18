import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ageLabel, Badge, Button, EmptyState, IconButton, Notice, PageHeader, Skeleton, TextField, useFeedback } from "@ds";
import { ChoiceMenu } from "@ds/ui/ChoiceMenu";
import { api, ApiError, type Signals } from "../api";
import { minutesSince } from "../feed-model";

const PENDING_POLL = 3000;
const READY_POLL = 5 * 60000;
const ALL = "__all";

type Load = { status: "loading" } | { status: "no-product" } | { status: "error"; message: string } | { status: "ok"; data: Signals };

/** Brand Signals: mentions of the founder's product next to its competitors, and competitor posts. */
export function SignalsScreen() {
  const { toast } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [filter, setFilter] = useState<string>(ALL);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState<string>();
  const [saving, setSaving] = useState(false);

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

  const save = async (next: string[]) => {
    setSaving(true);
    try {
      await api.saveCompetitors(next);
      setError(undefined);
      setAdding("");
      if (!next.includes(filter)) setFilter(ALL);
      await fetchSignals();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setSaving(false);
    }
  };

  const add = (e: FormEvent) => {
    e.preventDefault();
    if (!data) return;
    const name = adding.trim().replace(/\s+/g, " ");
    if (!name) return setError("Enter a competitor name.");
    if (data.competitors.some((c) => c.toLowerCase() === name.toLowerCase())) return setError(`${name} is already listed.`);
    void save([...data.competitors, name]).then((ok) => ok && toast({ text: `Added ${name}. Searching for mentions…` }));
  };

  const remove = (name: string) => {
    if (!data) return;
    void save(data.competitors.filter((c) => c !== name)).then((ok) => ok && toast({ text: `Removed ${name}.` }));
  };

  if (load.status === "loading") {
    return <div className="page"><PageHeader title="Brand Signals" /><div aria-busy="true"><Skeleton width="60%" /><Skeleton /><Skeleton width="80%" /></div></div>;
  }
  if (load.status === "no-product") {
    return (
      <div className="page"><PageHeader title="Brand Signals" />
        <EmptyState title="Set up your product first." icon="settings">Brand Signals compares your product with its competitors.</EmptyState>
      </div>
    );
  }
  if (load.status === "error" || !data) {
    return (
      <div className="page"><PageHeader title="Brand Signals" />
        <EmptyState title="Couldn't load Brand Signals." icon="alert" actions={<Button onClick={() => void fetchSignals()}>Try again</Button>}>
          {load.status === "error" ? load.message : ""}
        </EmptyState>
      </div>
    );
  }

  const top = Math.max(1, ...data.counts.map((c) => c.count));
  const posts = filter === ALL ? data.items : data.items.filter((p) => p.matched.includes(filter));

  return (
    <div className="page signals">
      <PageHeader title="Brand Signals"
        lead={`How often ${data.brand} is mentioned next to its competitors on Hacker News in the last ${data.window_days} days.`} />

      {data.state === "stale" && (
        <Notice tone="neutral" icon="alert" title="Hacker News couldn't be checked.">These numbers are from the last successful check.</Notice>
      )}

      <section className="signals-section" aria-labelledby="signals-share">
        <h2 className="t-h3" id="signals-share">Share of voice</h2>
        {data.state === "pending" ? (
          <p className="t-meta" role="status">Counting mentions…</p>
        ) : data.state === "unavailable" ? (
          <EmptyState title="Hacker News couldn't be checked." icon="alert" actions={<Button onClick={() => void fetchSignals()}>Check again</Button>}>
            We'll try again in 15 minutes.
          </EmptyState>
        ) : (
          <ul className="signals-bars">
            {[...data.counts].sort((a, b) => b.count - a.count).map((c) => (
              <li key={c.name} className={`signals-bar${c.brand ? " is-brand" : ""}`}>
                <span className="signals-name">{c.name}{c.brand && <> <Badge tone="info">You</Badge></>}</span>
                <span className="signals-track" aria-hidden="true"><span style={{ width: `${(100 * c.count) / top}%` }} /></span>
                <span className="signals-value tnum">
                  {c.count}{c.capped ? "+" : ""} · {c.share}%
                  <span className="visually-hidden"> {c.count === 1 ? "mention" : "mentions"}, share of voice</span>
                </span>
              </li>
            ))}
          </ul>
        )}
        {data.competitors.length === 0 && data.state !== "pending" && (
          <p className="t-meta">Add competitors below to compare.</p>
        )}
      </section>

      <section className="signals-section" aria-labelledby="signals-competitors">
        <h2 className="t-h3" id="signals-competitors">Competitors</h2>
        <p className="t-meta">Drafted from your product during setup. Add or remove any.</p>
        {data.competitors.length > 0 && (
          <ul className="signals-chips">
            {data.competitors.map((c) => (
              <li key={c} className="signals-chip">
                {c}
                <IconButton icon="close" label={`Remove ${c}`} size="xs" disabled={saving} onClick={() => remove(c)} />
              </li>
            ))}
          </ul>
        )}
        {data.competitors.length < 15 && (
          <form className="signals-add" onSubmit={add}>
            <TextField label="Add a competitor" placeholder="Buffer" value={adding} maxLength={80} error={error}
              onChange={(e) => { setAdding(e.target.value); setError(undefined); }} />
            <Button type="submit" disabled={saving}>Add</Button>
          </form>
        )}
      </section>

      <section className="signals-section" aria-labelledby="signals-feed">
        <div className="signals-feed-head">
          <h2 className="t-h3" id="signals-feed">Competitor mentions</h2>
          {data.competitors.length > 1 && (
            <ChoiceMenu label="Competitor" value={filter} onChange={setFilter}
              options={[{ id: ALL, label: "All competitors" }, ...data.competitors.map((c) => ({ id: c, label: c }))]} />
          )}
        </div>
        {data.state === "pending" ? (
          <p className="t-meta" role="status">Looking for posts…</p>
        ) : posts.length ? (
          <ul className="signals-posts">
            {posts.map((p) => (
              <li key={p.id} className="signals-post">
                <p className="t-meta">{p.platform} · {p.community} · {ageLabel(minutesSince(p.posted))}</p>
                <a className="link signals-post-title" href={p.url} target="_blank" rel="noopener noreferrer">{p.title}</a>
                {p.excerpt && <p className="signals-excerpt">{p.excerpt}</p>}
                <p className="signals-matched">{p.matched.map((m) => <Badge key={m} tone="neutral">{m}</Badge>)}</p>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No competitor mentions yet." icon="search">
            {data.competitors.length ? `No posts named ${filter === ALL ? "your competitors" : filter} in the last ${data.window_days} days.` : "Add a competitor to see posts that mention it."}
          </EmptyState>
        )}
      </section>
    </div>
  );
}
