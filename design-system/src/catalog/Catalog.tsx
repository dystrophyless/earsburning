import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  ActivityBadge, Badge, Button, Card, EmptyState, FeedbackProvider, Icon, IconButton, Notice, Skeleton, Tabs,
  TextAreaField, Tray, TrayFoot, TrayHead, useFeedback,
} from "../ui";
import { draftKey, emptyDraft } from "../discover/composer";
import { FeedPost } from "../discover/FeedPost";
import { conversations, products, queueStates, type Scenario } from "../discover/fixtures";
import { ActivityLine, CoverageNotice, RequirementList } from "../discover/parts";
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
    <div className="segmented theme-toggle" role="group" aria-label="Theme">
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
            ["t-label", "Label · 12.5/17.5", "Fits: 15 clients"],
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
  const [tab, setTab] = useState<"review" | "saved" | "history">("review");
  const [text, setText] = useState("Happy to help — I built this scheduler for this.");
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

      <Specimen title="Badge" use="For the landing and settings. The Discover feed uses no badges: activity is a line of text with a red dot only while people are still talking.">
        <Row label="Feed activity">
          <ActivityLine activity="active" fact="New reply today" />
          <ActivityLine activity="quiet" fact="Last reply 4 days ago" />
        </Row>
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
          <TextAreaField label="Your comment" hint="You post it yourself in the thread on Reddit." value={text} onChange={(e) => setText(e.target.value)} status="Draft saved · 10:42" limit={10000} rows={3} />
          <TextAreaField label="Your reply" value="Check out our tool: https://example.com" readOnly={false} onChange={() => {}} error="The community doesn't allow links in replies. Your text is kept." rows={2} />
          <TextAreaField label="Your reply (locked while we check)" value="I built this scheduler for exactly this." readOnly rows={2} />
        </div>
      </Specimen>

      <Specimen title="Tabs" use="Plain text views with an ink underline. Arrow keys move between tabs.">
        <Tabs idPrefix="demo" label="Discover views" value={tab} onChange={setTab} items={[{ id: "review", label: "New", count: 5 }, { id: "saved", label: "Saved", count: 1 }, { id: "history", label: "Done", count: 2 }]} />
        <p className="t-meta" id="demo-panel" role="tabpanel" aria-labelledby={`demo-tab-${tab}`}>Showing {tab}.</p>
      </Specimen>

      <Specimen title="Notice" use="Persistent, in place. Errors keep the user's text and say so.">
        <div className="specimen-stack">
          <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={<><Button size="sm" variant="primary">Replace my text</Button><Button size="sm">Keep my text</Button></>} />
          <Notice tone="info" title="Copied.">Paste it in the thread on Reddit. When it's posted, mark this post as replied.</Notice>
          <Notice tone="error" title="Couldn't copy." actions={<Button size="sm">Select the text</Button>}>Your browser blocked copying. Select the text, copy it yourself and paste it in the thread. Your text is unchanged.</Notice>
          <Notice tone="neutral" icon="alert" title="1 source couldn't be checked.">Results from the other sources are complete.</Notice>
          <Notice tone="error" title="We couldn't complete the latest check.">Your last successful check was at 10:42.</Notice>
          <Notice tone="neutral" title="Closed: Buyer chose another tool">Nothing was posted.</Notice>
        </div>
      </Specimen>

      <Specimen title="Toast" use="Only for reversible moves (Skip, Save, Mark as replied) with Undo.">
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
  const p = products[0];
  const noop = () => {};
  const actions = { edit: noop, suggest: noop, stop: noop, accept: noop, keep: noop, copyAndOpen: noop, markReplied: noop, skip: noop, save: noop, unsave: noop, restore: noop };
  const key = draftKey("product-a", "c1", "you");
  return (
    <Page title="Discover parts" intro="The feed post and its pieces. Source and essence first, details on request, the editor under the post.">
      <Specimen title="Feed post" use="Platform logo and source with the match label, a semibold title, a two-line quote, then the signal row with Why it fits and Skip, Save, Reply. No percentage, no other badges.">
        <div className="specimen-stack">
          <FeedPost c={c[0]} product={p} draft={emptyDraft(key)} editorOpen={false} copy={undefined} onEditor={noop} actions={actions} />
        </div>
      </Specimen>
      <Specimen title="Feed post, reply open" use="Reply opens a threaded editor under the post with focus in the field; on a phone it is a full-screen sheet. × or Escape keeps the draft; the button then reads Continue reply. Draft is the main action while the field is empty, Copy & open once it has text.">
        <div className="specimen-stack">
          <FeedPost c={c[1]} product={p} draft={{ ...emptyDraft(key), text: "I built this scheduler — no DM inbox yet, so it may not fit.", savedAt: "10:42" }} editorOpen copy={undefined} onEditor={noop} actions={actions} />
        </div>
      </Specimen>
      <Specimen title="Requirements under Why it fits" use="Each need with the product fact behind it. Not known never becomes covered.">
        <div className="specimen-stack"><RequirementList requirements={c[1].requirements} /></div>
      </Specimen>
      <Specimen title="Source coverage" use="Zero posts during an outage must not look like a quiet day.">
        <div className="specimen-stack">
          <CoverageNotice kind="partial" lastSuccess="10:42" sources={[{ source: "Reddit", state: "Checked", when: "Today 10:42" }, { source: "Stack Exchange", state: "Couldn't check", when: "Last success yesterday 16:20" }]} />
          <CoverageNotice kind="outage" lastSuccess="10:42" sources={[{ source: "Reddit", state: "Couldn't check", when: "Last success 10:42" }]} />
        </div>
      </Specimen>
    </Page>
  );
}

/* ── Screens ────────────────────────────────────────────────── */

const scenarioOptions: { key: keyof Scenario; label: string; options: { id: string; label: string }[] }[] = [
  { key: "queue", label: "Feed", options: queueStates },
  { key: "seed", label: "Draft on the first post", options: [{ id: "none", label: "Empty" }, { id: "typed", label: "Typed text" }, { id: "consent", label: "Suggestion waiting for consent" }] },
  { key: "generate", label: "When you press Draft", options: [{ id: "success", label: "A draft arrives" }, { id: "fail", label: "It fails" }, { id: "withheld", label: "Withheld: unsupported claims" }] },
];

function Screens({ theme }: { theme: ThemeChoice }) {
  const [s, setS] = useState<Scenario>({ queue: "ready", seed: "none", generate: "success" });
  const [nonce, setNonce] = useState(0);
  const src = (ns: string) => {
    const q = new URLSearchParams({ product: "product-a", view: "new", ns: `${ns}-${nonce}`, ...s, theme });
    return `#/app/discover?${q.toString()}`;
  };
  const full = `${location.pathname}${src("full").replace(/ns=full-\d+&?/, "")}`;
  return (
    <Page title="Discover screens" intro="One feed of found posts on desktop and on a phone. Both previews are the working prototype: press Reply, write, close, skip or save. Illustrative data — no source is connected and nothing is posted.">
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
