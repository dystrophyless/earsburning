import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  ActivityBadge, Badge, Button, Card, EmptyState, FeedbackProvider, Icon, IconButton, Notice, Skeleton, Switch, Tabs,
  TextAreaField, Tray, TrayFoot, TrayHead, useFeedback,
} from "../ui";
import { emptyDraft, type Draft } from "../discover/composer";
import { conversations, products, queueStates, type Scenario } from "../discover/fixtures";
import { ConversationRow, CoverageNotice, PostingFact, PostingIdentity, RequirementStrip, SubmissionResult } from "../discover/parts";
import { resetDemo } from "../discover/store";
import { applyTheme, readTheme, type ThemeChoice } from "../theme";

const pages = [
  { id: "foundations", label: "Foundations" },
  { id: "components", label: "Components" },
  { id: "discover-parts", label: "Discover parts" },
  { id: "screens", label: "Discover screens" },
] as const;
type PageId = (typeof pages)[number]["id"];

const pageFromHash = (): PageId => {
  const id = location.hash.replace(/^#\//, "").split("?")[0];
  return (pages.find((p) => p.id === id)?.id ?? "screens") as PageId;
};

export function Catalog() {
  const [page, setPage] = useState(pageFromHash);
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    const on = () => { setPage(pageFromHash()); main.current?.focus(); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => { applyTheme(theme, true); }, [theme]);
  useEffect(() => { document.title = `${pages.find((p) => p.id === page)?.label} · EarsBurning design system`; }, [page]);

  return (
    <FeedbackProvider>
      <a className="skip" href="#catalog-main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>Skip to content</a>
      <div className="catalog">
        <header className="catalog-head">
          <span className="logo" role="img" aria-label="earsburning" />
          <span className="t-title">Design system</span>
          <ThemeToggle value={theme} onChange={setTheme} />
        </header>
        <nav className="catalog-nav" aria-label="Catalog">
          <ul>
            {pages.map((p) => (
              <li key={p.id}>
                <a className="catalog-link hit" href={`#/${p.id}`} aria-current={p.id === page ? "page" : undefined}>{p.label}</a>
              </li>
            ))}
          </ul>
        </nav>
        <main className="catalog-main" id="catalog-main" ref={main} tabIndex={-1}>
          {page === "foundations" && <Foundations theme={theme} />}
          {page === "components" && <Components />}
          {page === "discover-parts" && <DiscoverParts />}
          {page === "screens" && <Screens theme={theme} />}
        </main>
      </div>
    </FeedbackProvider>
  );
}

function ThemeToggle({ value, onChange }: { value: ThemeChoice; onChange: (t: ThemeChoice) => void }) {
  const options: { id: ThemeChoice; label: string }[] = [
    { id: "light", label: "Light" },
    { id: "dark", label: "Dark" },
    { id: "system", label: "System" },
  ];
  return (
    <div className="tabs theme-toggle" role="group" aria-label="Theme">
      {options.map((o) => (
        <button key={o.id} type="button" className="tab hit" aria-pressed={o.id === value} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Page({ title, intro, children }: { title: string; intro: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="page-intro">
        <h1 className="t-h2">{title}</h1>
        <p className="t-body">{intro}</p>
      </div>
      {children}
    </>
  );
}

function Specimen({ title, use, children }: { title: string; use: ReactNode; children: ReactNode }) {
  const id = title.toLowerCase().replace(/[^a-z]+/g, "-");
  return (
    <section className="specimen" aria-labelledby={id}>
      <div className="specimen-head">
        <h2 className="t-h3" id={id}>{title}</h2>
        <p className="t-meta">{use}</p>
      </div>
      <div className="specimen-body">{children}</div>
    </section>
  );
}

const Row = ({ children, label }: { children: ReactNode; label?: string }) => (
  <div className="specimen-row">
    {label && <span className="specimen-label t-label">{label}</span>}
    <div className="specimen-items">{children}</div>
  </div>
);

/* ── Foundations ─────────────────────────────────────────────── */

const colorGroups: { title: string; note: string; tokens: string[] }[] = [
  { title: "Surfaces", note: "Gray tray around a white card. Depth comes from nesting, not shadows.", tokens: ["page", "subtle", "tray", "surface", "border", "field-border"] },
  { title: "Text", note: "Meta text passes 4.5:1 on the tray.", tokens: ["ink", "text", "text-muted", "placeholder"] },
  { title: "Keys", note: "Primary is near-black, never red.", tokens: ["primary", "on-primary", "secondary", "secondary-border"] },
  { title: "Meaning", note: "Red means a conversation is still active. Rose means failed.", tokens: ["brand", "brand-text", "brand-tint", "cooling", "cooling-tint", "closed", "closed-tint", "info", "info-tint", "success", "success-tint", "error", "error-tint", "focus", "link-visited"] },
];

function Foundations({ theme }: { theme: ThemeChoice }) {
  const [values, setValues] = useState<Record<string, string>>({});
  useLayoutEffect(() => {
    const cs = getComputedStyle(document.documentElement);
    const v: Record<string, string> = {};
    for (const g of colorGroups) for (const t of g.tokens) v[t] = resolveColor(cs.getPropertyValue(`--${t}`).trim());
    setValues(v);
  }, [theme]);
  return (
    <Page title="Foundations" intro={<>Tokens from <code>DESIGN.md</code>, rendered in the current theme. Components use only the semantic names below.</>}>
      {colorGroups.map((g) => (
        <Specimen key={g.title} title={g.title} use={g.note}>
          <ul className="swatches">
            {g.tokens.map((t) => (
              <li key={t} className="swatch">
                <span className="swatch-chip" style={{ background: `var(--${t})` }} />
                <span className="t-label">{t}</span>
                <span className="t-meta tnum">{values[t]}</span>
              </li>
            ))}
          </ul>
        </Specimen>
      ))}
      <Specimen title="Type" use="Inter only. Weight 500 for headings and labels, 400 for text. Nothing bold.">
        <div className="type-scale">
          {[
            ["t-h2", "H2 · 36/42", "Find the conversation"],
            ["t-h3", "H3 · 18/24", "Need a scheduler for 15 client accounts"],
            ["t-title", "Title · 15/22", "Conversation row title"],
            ["t-reading", "Reading · 16/24 (posts, composer)", "We're a two-person studio managing social for 15 small clients."],
            ["t-body", "Body · 14/20", "Results from the other sources are complete."],
            ["t-meta", "Meta · 13/18", "Reddit · r/socialmedia · 12 min ago"],
            ["t-label", "Label · 12.5/17.5", "Fit with Product A"],
          ].map(([cls, label, sample]) => (
            <div className="type-row" key={cls}>
              <span className="t-meta">{label}</span>
              <span className={cls}>{sample}</span>
            </div>
          ))}
        </div>
      </Specimen>
      <Specimen title="Shape and space" use="2 px grid. Inner radius = outer radius − gap: a 16 px card in a 20 px tray with 6 px padding.">
        <div className="radii">
          {["sm", "md", "lg", "card", "tray"].map((r) => (
            <span key={r} className="radius" style={{ borderRadius: `var(--radius-${r})` }}><span className="t-meta">{r}</span></span>
          ))}
        </div>
        <div className="spaces">
          {["2xs", "xs", "sm", "md", "lg", "xl", "2xl", "3xl"].map((s) => (
            <span key={s} className="space"><span className="space-bar" style={{ width: `var(--space-${s})` }} /><span className="t-meta">{s}</span></span>
          ))}
        </div>
      </Specimen>
      <Specimen title="Motion" use="Nothing moves on its own except loading. No pulse. Reduced motion turns everything off.">
        <table className="table">
          <thead><tr><th scope="col">Duration</th><th scope="col">Use</th></tr></thead>
          <tbody>
            <tr><td className="tnum">120 ms</td><td>Press and hover</td></tr>
            <tr><td className="tnum">160 ms</td><td>Controls</td></tr>
            <tr><td className="tnum">220 ms</td><td>Switches, popovers, drawer</td></tr>
            <tr><td className="tnum">320 ms</td><td>Toasts and dialogs</td></tr>
          </tbody>
        </table>
      </Specimen>
    </Page>
  );
}

function resolveColor(v: string) {
  const probe = document.createElement("span");
  probe.style.color = v;
  document.body.appendChild(probe);
  const rgb = getComputedStyle(probe).color;
  probe.remove();
  const m = rgb.match(/\d+(\.\d+)?/g);
  if (!m) return v;
  const [r, g, b, a] = m.map(Number);
  const hex = "#" + [r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("").toUpperCase();
  return a !== undefined && a < 1 ? `${hex} · ${Math.round(a * 100)}%` : hex;
}

/* ── Components ─────────────────────────────────────────────── */

function Components() {
  const { toast } = useFeedback();
  const [sw, setSw] = useState(true);
  const [tab, setTab] = useState<"review" | "saved" | "history">("review");
  const [text, setText] = useState("Happy to help — I built Product A for this.");
  return (
    <Page title="Components" intro="Only the variants the Discover scenario uses. Each specimen is the live component.">
      <Specimen title="Button" use="Matte keys, 12 px radius. Primary is near-black; one primary per area. Effective target is 44 px.">
        <Row label="Variants">
          <Button variant="primary">Post reply</Button>
          <Button>Generate reply</Button>
          <Button variant="ghost" icon="closeConversation">Close</Button>
          <Button variant="danger">Disconnect</Button>
        </Row>
        <Row label="Sizes">
          <Button size="lg" variant="primary">Large 44</Button>
          <Button variant="primary">Default 40</Button>
          <Button size="sm">Small 32</Button>
          <Button size="xs">X-small 28</Button>
        </Row>
        <Row label="States">
          <Button variant="primary" loading>Posting…</Button>
          <Button variant="primary" unavailable aria-describedby="why-unavailable">Post reply</Button>
          <span className="t-meta" id="why-unavailable">Write a reply first.</span>
        </Row>
        <Row label="Icon only">
          <IconButton icon="menu" label="Open navigation" />
          <IconButton icon="refresh" label="Check again" variant="secondary" />
        </Row>
      </Specimen>

      <Specimen title="Badge" use="Activity is time, not a score: always a badge plus a time fact. Burn red only for Still active.">
        <Row label="Activity">
          <ActivityBadge activity="active" fact="New reply today" />
          <ActivityBadge activity="quiet" fact="Last reply 4 days ago" />
          <ActivityBadge activity="closed" fact="Buyer chose a tool on day 2" />
        </Row>
        <Row label="System">
          <Badge tone="info">Changed since you last looked</Badge>
          <Badge tone="success">Posted</Badge>
          <Badge tone="error">Posting failed</Badge>
          <Badge tone="planned">Planned · stage 2</Badge>
          <Badge tone="neutral">New</Badge>
        </Row>
      </Specimen>

      <Specimen title="Tray and card" use="Content in the white card, actions on the gray tray head or foot.">
        <Tray as="div" className="specimen-tray">
          <TrayHead><span className="t-title">Need a scheduler for 15 accounts</span><ActivityBadge activity="active" fact="New reply today" /></TrayHead>
          <Card><p className="t-reading">The original post, at reading size, never truncated on the detail view.</p></Card>
          <TrayFoot><Button>Save</Button><Button variant="primary">Post reply</Button></TrayFoot>
        </Tray>
      </Specimen>

      <Specimen title="Text area" use="16/24, grows with the text, visible label, identity read before the field. Enter inserts a new line; it never posts.">
        <div className="specimen-stack">
          <TextAreaField label="Your reply" context={<PostingIdentity account="u/founder" target="r/socialmedia" />} value={text} onChange={(e) => setText(e.target.value)} status="Draft saved · 10:42" limit={10000} rows={3} />
          <TextAreaField label="Your reply" value="Check out our tool: https://example.com" readOnly={false} onChange={() => {}} error="The community doesn't allow links in replies. Your text is kept." rows={2} />
          <TextAreaField label="Your reply (locked while we check)" value="We built Product A for exactly this." readOnly rows={2} />
        </div>
      </Specimen>

      <Specimen title="Switch" use="Per-platform posting switch: the emergency stop. Text status next to it, pending state while saving.">
        <Switch checked={sw} onChange={setSw} label="Allow posting on Reddit" status={sw ? "On" : "Off"} />
        <Switch checked={false} onChange={() => {}} busy label="Allow posting on Indie Hackers" status="Saving…" />
      </Specimen>

      <Specimen title="Tabs" use="Segmented control on the tray. Arrow keys move between tabs.">
        <Tabs idPrefix="demo" label="Discover views" value={tab} onChange={setTab} items={[{ id: "review", label: "To review", count: 5 }, { id: "saved", label: "Saved", count: 1 }, { id: "history", label: "History" }]} />
        <p className="t-meta" id="demo-panel" role="tabpanel" aria-labelledby={`demo-tab-${tab}`}>Showing {tab}.</p>
      </Specimen>

      <Specimen title="Notice" use="Persistent, in place. Errors keep the user's text and say so.">
        <div className="specimen-stack">
          <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={<><Button size="sm" variant="primary">Replace my text</Button><Button size="sm">Keep my text</Button></>} />
          <Notice tone="success" title="Posted as u/founder">To r/socialmedia · 10:44</Notice>
          <Notice tone="neutral" icon="alert" title="1 source couldn't be checked.">Results from the other sources are complete.</Notice>
          <Notice tone="error" title="We couldn't complete the latest check.">Your last successful check was at 10:42.</Notice>
          <Notice tone="neutral" title="Closed: Buyer chose another tool">Nothing was posted.</Notice>
        </div>
      </Specimen>

      <Specimen title="Toast" use="Only for reversible actions (Save, Close) with Undo. Results that matter stay on the conversation.">
        <Button onClick={() => toast({ text: "Saved for later.", action: { label: "Undo", run: () => {} } })}>Show toast</Button>
      </Specimen>

      <Specimen title="Skeleton" use="Stable layout while loading, with a status line. The sheen stops under reduced motion.">
        <div className="specimen-stack narrow"><Skeleton width="80%" height={14} /><Skeleton width="50%" /><Skeleton width="35%" /></div>
      </Specimen>

      <Specimen title="Empty states" use="Five situations that must never look alike. The mascot appears only when nothing needs a decision.">
        <div className="empty-grid">
          <Card><EmptyState headingLevel={3} title="Tell us what your product supports before we check requests." icon="settings" actions={<Button variant="primary">Complete setup</Button>} /></Card>
          <Card><EmptyState headingLevel={3} title="Your product is saved. Discovery isn't available from these sources yet." icon="lock" actions={<Button>View source availability</Button>} /></Card>
          <Card><EmptyState headingLevel={3} title="No suitable requests found in the sources checked." icon="search" actions={<Button>Review product facts</Button>} /></Card>
          <Card><EmptyState headingLevel={3} title="We couldn't complete the latest check." icon="alert">Your last successful check was at 10:42.</EmptyState></Card>
          <Card><EmptyState headingLevel={3} title="You're caught up." mascot>You've reviewed every available conversation.</EmptyState></Card>
        </div>
      </Specimen>
    </Page>
  );
}

/* ── Discover parts ─────────────────────────────────────────── */

function DiscoverParts() {
  const c = conversations;
  const base: Draft = { ...emptyDraft("k"), text: "Reply" };
  const p = products[0];
  return (
    <Page title="Discover parts" intro="Components specific to reviewing a conversation. Activity, fit and posting are three separate facts.">
      <Specimen title="Conversation row" use="Flat rows, not cards. Selected row: soft fill and an ink edge. Title, source and time, then activity and a fit summary.">
        <ul className="rows specimen-rows">
          <ConversationRow c={c[0]} href="#/discover-parts" selected />
          <ConversationRow c={c[1]} href="#/discover-parts" />
          <ConversationRow c={{ ...c[7], outcome: { kind: "closed", reason: "Buyer chose another tool on day 2" } }} href="#/discover-parts" />
        </ul>
      </Specimen>
      <Specimen title="Requirement strip" use="What the buyer needs and whether your product facts support it. Unknown never becomes supported. Evidence opens in place.">
        <RequirementStrip requirements={c[1].requirements} productName={p.name} />
      </Specimen>
      <Specimen title="Posting fact" use="Whether EarsBurning can post here, with the reason when it can't. Independent of activity.">
        <div className="specimen-stack">
          <PostingFact availability={{ kind: "available" }} account="u/founder" target="r/socialmedia · original discussion" />
          <PostingFact availability={{ kind: "posting-off", reason: "Posting on Indie Hackers is turned off for Product A." }} target="" />
          <PostingFact availability={{ kind: "view-only", reason: "Replies are closed on this discussion. You can still read it." }} target="" />
          <PostingFact availability={{ kind: "availability-unknown", reason: "We couldn't confirm that this question still accepts answers." }} target="" />
        </div>
      </Specimen>
      <Specimen title="Posting identity" use="Account and destination, read before the field and repeated next to Post reply.">
        <PostingIdentity account="u/founder" target="r/socialmedia · original discussion" />
      </Specimen>
      <Specimen title="Source coverage" use="Zero results during an outage must not look like a quiet day.">
        <div className="specimen-stack">
          <CoverageNotice kind="partial" lastSuccess="10:42" sources={[{ source: "Reddit", state: "Checked", when: "Today 10:42" }, { source: "Stack Exchange", state: "Couldn't check", when: "Last success yesterday 16:20" }]} />
          <CoverageNotice kind="outage" lastSuccess="10:42" sources={[{ source: "Reddit", state: "Couldn't check", when: "Last success 10:42" }]} />
        </div>
      </Specimen>
      <Specimen title="Submission result" use="Durable on the conversation, never only a toast. Unknown blocks a repeat send until checked.">
        <div className="specimen-stack">
          <SubmissionResult draft={{ ...base, status: "posted", posted: { url: "https://example.com", at: "10:44", account: "u/founder", target: "r/socialmedia" } }} onCheck={() => {}} discussionUrl="https://example.com" />
          <SubmissionResult draft={{ ...base, status: "unknown" }} onCheck={() => {}} discussionUrl="https://example.com" />
          <SubmissionResult draft={{ ...base, status: "checking" }} onCheck={() => {}} discussionUrl="https://example.com" />
          <SubmissionResult draft={{ ...base, status: "rejected", message: { tone: "error", text: "The community rejected the reply because it contains a link. Your reply is still here." } }} onCheck={() => {}} discussionUrl="https://example.com" />
        </div>
      </Specimen>
    </Page>
  );
}

/* ── Screens ────────────────────────────────────────────────── */

const scenarioOptions: { key: keyof Scenario; label: string; options: { id: string; label: string }[] }[] = [
  { key: "queue", label: "Queue", options: queueStates },
  { key: "seed", label: "Composer on the first conversation", options: [
    { id: "none", label: "Empty" }, { id: "typed", label: "Typed text" }, { id: "consent", label: "Draft waiting for consent" },
    { id: "rejected", label: "Post rejected" }, { id: "unknown", label: "Post result unknown" }, { id: "posted", label: "Posted" },
  ] },
  { key: "post", label: "When you press Post reply", options: [{ id: "success", label: "It posts" }, { id: "reject", label: "It's rejected" }, { id: "unknown", label: "No answer (unknown)" }] },
  { key: "generate", label: "When you press Generate reply", options: [{ id: "success", label: "A draft arrives" }, { id: "fail", label: "It fails" }, { id: "withheld", label: "Withheld: unsupported claims" }] },
  { key: "check", label: "When you press Check again", options: [{ id: "found", label: "The reply exists" }, { id: "absent", label: "It wasn't posted" }] },
];

function Screens({ theme }: { theme: ThemeChoice }) {
  const [s, setS] = useState<Scenario>({ queue: "ready", seed: "none", post: "success", generate: "success", check: "found" });
  const [nonce, setNonce] = useState(0);
  const src = (ns: string) => {
    const q = new URLSearchParams({ product: "product-a", tab: "review", ns: `${ns}-${nonce}`, ...s, theme });
    if (ns === "mobile") q.delete("c");
    return `#/app/discover?${q.toString()}`;
  };
  const full = `${location.pathname}${src("full").replace(/ns=full-\d+&?/, "")}`;
  return (
    <Page title="Discover screens" intro="The key scenario on desktop and on a phone. Both previews are the working prototype; choose a state, then use them. Illustrative data — no source is connected.">
      <section className="scenario" aria-labelledby="scenario-title">
        <h2 className="t-h3" id="scenario-title">Scenario</h2>
        <div className="scenario-grid">
          {scenarioOptions.map((o) => (
            <label key={o.key} className="field">
              <span className="field-label">{o.label}</span>
              <span className="select-wrap">
                <select className="select" value={s[o.key]} onChange={(e) => { setS({ ...s, [o.key]: e.target.value }); setNonce((n) => n + 1); }}>
                  {o.options.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
                </select>
                <Icon name="chevronDown" />
              </span>
            </label>
          ))}
        </div>
        <div className="notice-actions">
          <a className="button button-primary hit" href={full} target="_blank" rel="noreferrer">Open full screen</a>
          <Button onClick={() => { resetDemo(); setNonce((n) => n + 1); }}>Reset the prototype</Button>
        </div>
      </section>
      <div className="frames">
        <Frame title="Discover on desktop, 1280 px" src={src("desktop")} width={1280} height={800} key={`d-${nonce}-${theme}`} />
        <Frame title="Discover on a phone, 390 px" src={src("mobile")} width={390} height={844} key={`m-${nonce}-${theme}`} />
      </div>
    </Page>
  );
}

function Frame({ title, src, width, height }: { title: string; src: string; width: number; height: number }) {
  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setScale(Math.min(1, el.clientWidth / width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [width]);
  return (
    <figure className="frame" style={{ maxWidth: width }}>
      <figcaption className="t-meta">{title}{scale < 1 ? ` · shown at ${Math.round(scale * 100)}%` : ""}</figcaption>
      <div className="frame-box" ref={box} style={{ height: height * scale }}>
        <iframe title={title} src={src} width={width} height={height} style={{ transform: `scale(${scale})` }} />
      </div>
    </figure>
  );
}
