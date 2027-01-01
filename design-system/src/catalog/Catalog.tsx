import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import registryLock from "../../affect/registry.lock.json";
import {
  ActivityBadge, Badge, Button, Card, ChoiceMenu, EmptyState, FeedbackProvider, Hint, Icon, IconButton, Notice,
  PasswordField, Skeleton, Tabs, TextAreaField, TextField, ThemeSwitch, Tray, TrayFoot, TrayHead, useFeedback,
} from "../ui";
import { SelectField } from "../ui/ChoiceMenu";
import { ShareBand } from "../ui/ShareBand";
import { MoodColumn } from "../ui/MoodColumn";
import { PhoneSignalSummary } from "../ui/PhoneSignalSummary";
import { MenuButton, ProfileMenuButton, type MenuItem } from "../app/Menu";
import { factKinds, type FactKind } from "../app/validate";
import { AppAccountParts, AppScreensPage } from "./AppPages";
import { draftKey, emptyDraft } from "../discover/composer";
import { FeedPost } from "../discover/FeedPost";
import { conversations, queueStates, type Scenario } from "../discover/fixtures";
import { ActivityLine, CoverageNotice, RequirementList } from "../discover/parts";
import { resetDemo } from "../discover/store";
import { applyTheme, readTheme, type ThemeChoice } from "../theme";

const pages = [
  { id: "foundations", label: "Foundations" },
  { id: "components", label: "Components" },
  { id: "discover-parts", label: "Discover parts" },
  { id: "screens", label: "Discover screens" },
  { id: "app-parts", label: "App parts" },
  { id: "app-screens", label: "App screens" },
] as const;
type PageId = (typeof pages)[number]["id"];
const invoiceStatusId = "invoice-status";
const invoiceStatusHref = `#${invoiceStatusId}`;

const pageFromHash = (): PageId => {
  if (location.hash === invoiceStatusHref) return "components";
  const id = location.hash.replace(/^#\//, "").split("?")[0];
  return (pages.find((p) => p.id === id)?.id ?? "screens") as PageId;
};

export function Catalog() {
  const [page, setPage] = useState(pageFromHash);
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    const on = () => {
      setPage(pageFromHash());
      if (location.hash !== invoiceStatusHref) main.current?.focus();
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => { applyTheme(theme, true); }, [theme]);
  useEffect(() => { document.title = `${pages.find((p) => p.id === page)?.label} · earsburning design system`; }, [page]);

  return (
    <FeedbackProvider>
      <a className="skip" href="#catalog-main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>Skip to content</a>
      <div className="catalog">
        <header className="catalog-head">
          <span className="logo" role="img" aria-label="earsburning" />
          <span className="t-title">Design system</span>
          <ThemeSwitch value={theme} onChange={setTheme} />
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
          {page === "components" && <Components theme={theme} onTheme={setTheme} />}
          {page === "discover-parts" && <DiscoverParts />}
          {page === "screens" && <Screens theme={theme} />}
          {page === "app-parts" && <AppParts theme={theme} onTheme={setTheme} />}
          {page === "app-screens" && <AppScreens theme={theme} />}
        </main>
      </div>
    </FeedbackProvider>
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

function Specimen({ title, use, children, registryItem }: {
  title: string;
  use?: ReactNode;
  children: ReactNode;
  registryItem?: (typeof registryLock.items)[number];
}) {
  const id = registryItem?.name ?? title.toLowerCase().replace(/[^a-z]+/g, "-");
  return (
    <section className="specimen" aria-labelledby={id} data-registry-item={registryItem?.name}>
      <div className="specimen-head">
        <h2 className="t-h3" id={id}>{title}</h2>
        {registryItem && (
          <p className="t-meta">
            <code>{registryItem.name}</code> · Retrieved <time dateTime={registryItem.retrieved}>{registryItem.retrieved}</time> · {registryItem.license} license
          </p>
        )}
        {use && <p className="t-meta">{use}</p>}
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
            ["t-meta", "Meta · 13/18", "Reddit · r/socialmedia · 12 minutes ago"],
            ["t-label", "Label · 12.5/17.5", "98% match"],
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
      <Specimen title="Motion" use="Loading placeholders are static. The email code shimmers while verifying. Reduced motion turns animations off.">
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

const registryItems = new Map(registryLock.items.map(item => [item.name, item]));

function RegistrySpecimen({ name, title, use, children }: { name: string; title: string; use?: ReactNode; children: ReactNode }) {
  const item = registryItems.get(name);
  if (!item) throw new Error(`Missing registry item: ${name}`);
  return <Specimen title={title} use={use} registryItem={item}>{children}</Specimen>;
}

const handBuilt = [
  ["Button", "Matte action variants cover loading and unavailable states."],
  ["Chip", "Selected values can be removed, and suggested values can be added."],
  ["Notice", "Inline messages pair explanatory text with an icon and optional actions."],
  ["Feedback", "Live announcements provide temporary feedback and actions such as Undo."],
  ["Tray", "Groups cards with shared header and footer actions."],
  ["Match", "The percentage and its in-place explanation show how the product meets the post's requirements."],
  ["Recent post", "A compact post detail explains how recently the post was published."],
  ["Popular", "A compact post detail explains the post's engagement."],
  ["Catalog tool selects", "Native selects choose scenarios and preview states in the catalog."],
];

function Components({ theme, onTheme }: { theme: ThemeChoice; onTheme: (theme: ThemeChoice) => void }) {
  const { toast } = useFeedback();
  const invoiceStatus = useRef<HTMLDivElement>(null);
  const [tab, setTab] = useState<"review" | "history">("review");
  const [kind, setKind] = useState<FactKind>("audience");
  const [text, setText] = useState("Happy to help — I built this scheduler for this.");
  useEffect(() => {
    if (location.hash === invoiceStatusHref) invoiceStatus.current?.focus();
  }, []);
  return (
    <Page title="Components" intro="Explore the live affectUI Classic controls and the hand-built components. Use the theme switch to view them in Light or Dark.">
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

      <RegistrySpecimen name="badge" title="Badge" use="Status labels use a static dot for Still active.">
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
          <Badge tone="planned">Planned</Badge>
          <Badge tone="neutral">New</Badge>
        </Row>
        <div id={invoiceStatusId} ref={invoiceStatus} tabIndex={-1} className="invoice-status">
          <Row label="Invoice status">
            <Badge tone="success">Paid</Badge>
            <Badge tone="neutral">Pending</Badge>
          </Row>
        </div>
      </RegistrySpecimen>

      <Specimen title="Tray and card" use="Content in the white card, actions on the gray tray head or foot.">
        <Tray as="div" className="specimen-tray">
          <TrayHead><span className="t-title">Need a scheduler for 15 accounts</span><ActivityBadge activity="active" fact="New reply today" /></TrayHead>
          <Card><p className="t-reading">The original post, at reading size, never truncated on the detail view.</p></Card>
          <TrayFoot><Button>Skip</Button><Button variant="primary">Post reply</Button></TrayFoot>
        </Tray>
      </Specimen>

      <RegistrySpecimen name="text-field" title="Text field and password"
        use="Hover or tab to the fields to see their interactive states. An error replaces the hint below the input.">
        <div className="specimen-stack narrow">
          <TextField label="Product name" hint="Use the name buyers know." />
          <TextField label="Email (filled)" type="email" defaultValue="founder@example.com" />
          <TextField label="Email (error)" type="email" defaultValue="founder@" hint="Use your work email."
            error="Enter an email like name@example.com." />
          <TextField label="Email (disabled)" type="email" defaultValue="founder@example.com" disabled />
          <PasswordField label="Password" hint="At least 8 characters." />
          <PasswordField label="Password (filled)" defaultValue="sample password" />
          <PasswordField label="Password (error)" defaultValue="short" hint="At least 8 characters."
            error="Use at least 8 characters." />
          <PasswordField label="Password (disabled)" defaultValue="sample password" disabled />
        </div>
      </RegistrySpecimen>

      <RegistrySpecimen name="text-area" title="Text area" use="The reply field grows with the text. Enter inserts a new line.">
        <div className="specimen-stack">
          <TextAreaField label="Your reply" hint="Write a reply to the post." rows={2} />
          <TextAreaField label="Your comment" hint="You post it yourself in the thread on Reddit." value={text} onChange={(e) => setText(e.target.value)} status="Draft saved · 10:42" limit={10000} rows={3} />
          <TextAreaField label="Your reply (error)" defaultValue="Check out our tool: https://example.com"
            hint="Write a reply to the post." error="The community doesn't allow links in replies. Your text is kept." rows={2} />
          <TextAreaField label="Your reply (locked while we check)" value="I built this scheduler for exactly this." readOnly rows={2} />
          <TextAreaField label="Your reply (disabled)" defaultValue="Replying is unavailable." disabled rows={2} />
        </div>
      </RegistrySpecimen>

      <RegistrySpecimen name="select" title="Select" use="Choose a fact kind with the mouse or keyboard.">
        <div className="specimen-stack narrow">
          <SelectField label="Fact kind" value={kind} options={factKinds} onChange={setKind} />
        </div>
      </RegistrySpecimen>

      <RegistrySpecimen name="segmented-control" title="Tabs" use="Arrow keys move between options.">
        <Row label="Tabs">
          <Tabs idPrefix="demo" label="Discover views" value={tab} onChange={setTab} items={[{ id: "review", label: "New", count: 5 }, { id: "history", label: "Done", count: 2 }]} />
          <p className="t-meta" id="demo-panel" role="tabpanel" aria-labelledby={`demo-tab-${tab}`}>Showing {tab}.</p>
        </Row>
      </RegistrySpecimen>

      <RegistrySpecimen name="toggle-group" title="Theme switch" use="Move with the arrow keys and choose a theme with Space or Enter.">
        <Row label="Theme">
          <ThemeSwitch label="Preview theme" value={theme} onChange={onTheme} icons />
        </Row>
      </RegistrySpecimen>

      <MenuSpecimens theme={theme} />

      <RegistrySpecimen name="tooltip" title="Tooltip and hint" use="Hover or focus a trigger to show the explanation. Escape closes it.">
        <Row>
          <IconButton icon="refresh" label="Check again" variant="secondary" />
          <Hint className="metric recent" text="Posted within the last 24 hours."><Icon name="clock" />Recent post</Hint>
          <Hint className="metric popular" text="At least 50 reactions and responses combined."><Icon name="popular" />Popular</Hint>
        </Row>
      </RegistrySpecimen>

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

      <Specimen title="Toast" use="Only for reversible moves (Skip, Mark as replied) with Undo.">
        <Button onClick={() => toast({ text: "Skipped.", action: { label: "Undo", run: () => {} } })}>Show toast</Button>
      </Specimen>

      <RegistrySpecimen name="skeleton" title="Skeleton" use="Static placeholders hold the layout while content loads.">
        <Row label="App start-up">
          <div className="specimen-stack skeleton-preview" aria-hidden="true">
            <Skeleton width="120px" height={20} /><Skeleton height={44} /><Skeleton width="70%" height={16} />
          </div>
        </Row>
        <Row label="Loading feed">
          <div className="specimen-stack skeleton-preview" aria-hidden="true">
            <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
          </div>
        </Row>
      </RegistrySpecimen>

      <RegistrySpecimen name="empty-state" title="Empty states">
        <div className="empty-grid">
          <Card><EmptyState headingLevel={3} title="Tell us what your product supports before we check requests." icon="settings" actions={<Button variant="primary">Complete setup</Button>} /></Card>
          <Card><EmptyState headingLevel={3} title="Your product is saved. Discovery isn't available from these sources yet." icon="lock" actions={<Button>View source availability</Button>} /></Card>
          <Card><EmptyState headingLevel={3} title="No suitable posts found in the sources checked." icon="search" actions={<Button>Review product facts</Button>}>Example check of Reddit and Hacker News (Ask HN).</EmptyState></Card>
          <Card><EmptyState headingLevel={3} title="We couldn't complete the latest check." icon="alert">Your last successful check was at 10:42.</EmptyState></Card>
          <Card><EmptyState headingLevel={3} title="You're caught up." icon="check">You've reviewed every available conversation.</EmptyState></Card>
        </div>
      </RegistrySpecimen>

      <Specimen title="Share band" use="Proportional share-of-mentions band with keyboard selection, grouped overflow and inline mood bars below 1160 px. Effective target is at least 44 px.">
        <ShareBand
          selectedProduct="Your product"
          onSelect={() => {}}
          products={[
            { name: "Buffer", own: false, count: 18, lowerBound: false, change: 4, share: 36, moods: { positive: 10, neutral: 5, negative: 3 } },
            { name: "Typefully", own: false, count: 14, lowerBound: false, change: -2, share: 28, moods: { positive: 6, neutral: 4, negative: 4 } },
            { name: "Your product", own: true, count: 10, lowerBound: false, change: 0, share: 20, moods: { positive: 7, neutral: 3, negative: 0 } },
            { name: "Hypefury", own: false, count: 8, lowerBound: false, change: 1, share: 16, moods: { positive: 3, neutral: 4, negative: 1 } },
          ]}
        />
        <ShareBand
          selectedProduct="Buffer"
          onSelect={() => {}}
          products={[
            { name: "Buffer", own: false, count: 22, lowerBound: true, share: 42, moods: { positive: 11, neutral: 7, negative: 4 } },
            { name: "Typefully", own: false, count: 10, lowerBound: false, change: -1, share: 19, moods: { positive: 4, neutral: 4, negative: 2 } },
            { name: "Your product", own: true, count: 8, lowerBound: false, change: 3, share: 15, moods: { positive: 6, neutral: 2, negative: 0 } },
            { name: "Hypefury", own: false, count: 6, lowerBound: false, change: 0, share: 12, moods: { positive: 3, neutral: 2, negative: 1 } },
            { name: "Metricool", own: false, count: 4, lowerBound: false, change: 1, share: 8, moods: { positive: 2, neutral: 1, negative: 1 } },
            { name: "Later", own: false, count: 2, lowerBound: false, change: -2, share: 4, moods: { positive: 1, neutral: 1, negative: 0 } },
          ]}
        />
        <ShareBand
          onSelect={() => {}}
          products={[
            { name: "Your product", own: true, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
            { name: "Buffer", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
          ]}
        />
      </Specimen>

      <Specimen title="Mood column" use="Desktop side column with mood per product, clickable words that open matching posts, and expandable others. Effective target is at least 44 px.">
        <MoodColumn
          selectedProduct="Typefully"
          selectedMood="negative"
          onSelect={() => {}}
          products={[
            { name: "Buffer", own: false, count: 18, lowerBound: false, change: 4, share: 36, moods: { positive: 10, neutral: 5, negative: 3 } },
            { name: "Typefully", own: false, count: 14, lowerBound: false, change: -2, share: 28, moods: { positive: 6, neutral: 4, negative: 4 } },
            { name: "Your product", own: true, count: 10, lowerBound: false, change: 0, share: 20, moods: { positive: 7, neutral: 3, negative: 0 } },
            { name: "Hypefury", own: false, count: 8, lowerBound: false, change: 1, share: 16, moods: { positive: 3, neutral: 4, negative: 1 } },
          ]}
        />
        <MoodColumn
          initialOpen
          onSelect={() => {}}
          products={[
            { name: "Buffer", own: false, count: 22, lowerBound: true, share: 42, moods: { positive: 11, neutral: 7, negative: 4 } },
            { name: "Typefully", own: false, count: 10, lowerBound: false, change: -1, share: 19, moods: { positive: 4, neutral: 4, negative: 2 } },
            { name: "Your product", own: true, count: 8, lowerBound: false, change: 3, share: 15, moods: { positive: 6, neutral: 2, negative: 0 } },
            { name: "Hypefury", own: false, count: 6, lowerBound: false, change: 0, share: 12, moods: { positive: 3, neutral: 2, negative: 1 } },
            { name: "Metricool", own: false, count: 4, lowerBound: false, change: 1, share: 8, moods: { positive: 2, neutral: 1, negative: 1 } },
            { name: "Later", own: false, count: 2, lowerBound: false, change: -2, share: 4, moods: { positive: 1, neutral: 1, negative: 0 } },
            { name: "Publer", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
          ]}
        />
        <MoodColumn
          onSelect={() => {}}
          products={[
            { name: "Your product", own: true, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
            { name: "Buffer", own: false, count: 4, lowerBound: false, share: 100, moods: { positive: 2, neutral: 2, negative: 0 } },
          ]}
        />
      </Specimen>

      <Specimen title="Phone signal summary" use="Phone one-product-at-a-time summary with scrollable product pills, share percentages, month change, segmented mood bar, and mood filter buttons. Effective target is at least 44 px.">
        <PhoneSignalSummary
          selectedProduct="Your product"
          selectedMood="positive"
          onSelect={() => {}}
          allCompetitors={{ count: 38, lowerBound: false, change: 3, moods: { positive: 18, neutral: 12, negative: 8 } }}
          products={[
            { name: "Buffer", own: false, count: 18, lowerBound: false, change: 4, share: 36, moods: { positive: 10, neutral: 5, negative: 3 } },
            { name: "Typefully", own: false, count: 14, lowerBound: false, change: -2, share: 28, moods: { positive: 6, neutral: 4, negative: 4 } },
            { name: "Your product", own: true, count: 10, lowerBound: false, change: 0, share: 20, moods: { positive: 7, neutral: 3, negative: 0 } },
            { name: "Hypefury", own: false, count: 8, lowerBound: false, change: 1, share: 16, moods: { positive: 3, neutral: 4, negative: 1 } },
          ]}
        />
        <PhoneSignalSummary
          selectedProduct="Buffer"
          selectedMood="all"
          onSelect={() => {}}
          allCompetitors={{ count: 40, lowerBound: true, moods: { positive: 19, neutral: 13, negative: 8 } }}
          products={[
            { name: "Buffer", own: false, count: 22, lowerBound: true, share: 42, moods: { positive: 11, neutral: 7, negative: 4 } },
            { name: "Typefully", own: false, count: 10, lowerBound: false, change: -1, share: 19, moods: { positive: 4, neutral: 4, negative: 2 } },
            { name: "Your product", own: true, count: 8, lowerBound: false, change: 3, share: 15, moods: { positive: 6, neutral: 2, negative: 0 } },
            { name: "Hypefury", own: false, count: 6, lowerBound: false, change: 0, share: 12, moods: { positive: 3, neutral: 2, negative: 1 } },
            { name: "Social Scheduling Analytics Platform With A Very Long Name", own: false, count: 4, lowerBound: false, change: 1, share: 8, moods: { positive: 2, neutral: 1, negative: 1 } },
            { name: "Publer", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
          ]}
        />
        <PhoneSignalSummary
          selectedProduct="Your product"
          onSelect={() => {}}
          allCompetitors={{ count: 4, lowerBound: false, moods: { positive: 2, neutral: 2, negative: 0 } }}
          products={[
            { name: "Your product", own: true, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
            { name: "Buffer", own: false, count: 4, lowerBound: false, share: 100, moods: { positive: 2, neutral: 2, negative: 0 } },
          ]}
        />
      </Specimen>

      <Specimen title="Hand-built">
        <dl className="hand-built-list">
          {handBuilt.map(([name, reason]) => (
            <div key={name}><dt>{name}</dt><dd>{reason}</dd></div>
          ))}
        </dl>
      </Specimen>
    </Page>
  );
}

const demoProducts = [
  { id: "scheduler", label: "Social scheduler", avatar: "S" },
  { id: "notes", label: "Meeting notes", avatar: "M" },
];
const demoFolders = [{ id: "inbox", label: "Inbox" }, { id: "done", label: "Done" }];
const demoAccount = { name: "Demo Founder", email: "founder@example.com" };

function MenuSpecimens({ theme }: { theme: ThemeChoice }) {
  const [products, setProducts] = useState(demoProducts);
  const [product, setProduct] = useState(demoProducts[0]);
  const [folder, setFolder] = useState("inbox");
  const demoScreen = (screen: "product" | "settings" | "sign-in") => `#/app/account?screen=${screen}&theme=${theme}`;
  const addProduct = () => {
    const number = products.length + 1;
    const added = { id: `product-${number}`, label: `Product ${number}`, avatar: "P" };
    setProducts([...products, added]);
    setProduct(added);
  };
  const productItems: MenuItem[] = [
    ...products.map(item => ({ id: item.id, label: item.label, checked: item.id === product.id, onSelect: () => setProduct(item) })),
    { id: "add", label: "Add product", icon: "add", divider: true, onSelect: addProduct },
    { id: "product", label: "Product settings", icon: "product", href: demoScreen("product") },
  ];
  const accountItems: MenuItem[] = [
    { id: "billing", label: "Billing", icon: "billing", href: invoiceStatusHref },
    { id: "settings", label: "Settings", icon: "settings", href: demoScreen("settings") },
    { id: "sign-out", label: "Sign out", icon: "signOut", onSelect: () => { location.hash = demoScreen("sign-in"); } },
  ];
  return (
    <>
      <RegistrySpecimen name="dropdown-menu" title="Dropdown menu">
        <Row label="Product switcher">
          <MenuButton label="Products" nameFromContent className="product-switch" items={productItems}>
            <span className="product-avatar" aria-hidden="true">{product.avatar}</span>
            <span className="product-switch-name">{product.label}</span>
            <span className="visually-hidden">, switch product</span>
            <Icon name="switcher" />
          </MenuButton>
        </Row>
        <Row label="Toolbar choice">
          <ChoiceMenu label="Folder" value={folder} onChange={setFolder} options={demoFolders} />
        </Row>
      </RegistrySpecimen>
      <RegistrySpecimen name="profile-menu" title="Profile menu" use="Opens above the sidebar row on desktop and below the top-bar avatar on narrow screens.">
        <div className="catalog-profile">
          <ProfileMenuButton label="Account menu" nameFromContent up account={demoAccount} items={accountItems}>
            <span className="profile-avatar" aria-hidden="true">DF</span>
            <span className="profile-text">
              <span className="profile-name">{demoAccount.name}</span>
              <span className="profile-meta t-meta">{demoAccount.email}</span>
            </span>
            <span className="visually-hidden">, account menu</span>
          </ProfileMenuButton>
          <ProfileMenuButton label="Account menu" nameFromContent account={demoAccount} items={accountItems}>
            <span className="profile-avatar">DF</span>
            <span className="visually-hidden">, account menu</span>
          </ProfileMenuButton>
        </div>
      </RegistrySpecimen>
    </>
  );
}

/* ── Discover parts ─────────────────────────────────────────── */

function DiscoverParts() {
  const c = conversations;
  const noop = () => {};
  const actions = { edit: noop, suggest: noop, stop: noop, accept: noop, keep: noop, copyAndOpen: noop, markReplied: noop, skip: noop, restore: noop };
  const key = draftKey("product-a", "c1", "you");
  return (
    <Page title="Discover parts" intro="The feed post and its pieces. Source and essence first, details on request, the editor under the post.">
      <Specimen title="Feed post" use="Illustrative Match and engagement badges. Hover or focus each detail and source logo for context.">
        <div className="specimen-stack">
          <FeedPost c={c[0]} draft={emptyDraft(key)} editorOpen={false} copy={undefined} onEditor={noop} actions={actions} />
        </div>
      </Specimen>
      <Specimen title="Feed post, reply open" use="Reply opens a threaded editor under the post with focus in the field; on a phone it is a full-screen sheet. × or Escape keeps the draft; the button then reads Continue reply. Draft is the main action while the field is empty, Copy & open once it has text.">
        <div className="specimen-stack">
          <FeedPost c={c[1]} draft={{ ...emptyDraft(key), text: "I built this scheduler — no DM inbox yet, so it may not fit.", savedAt: "10:42" }} editorOpen copy={undefined} onEditor={noop} actions={actions} />
        </div>
      </Specimen>
      <Specimen title="Product facts reference" use="Each need with the product fact behind it. Not known never becomes covered.">
        <div className="specimen-stack"><RequirementList requirements={c[1].requirements ?? []} /></div>
      </Specimen>
      <Specimen title="Source coverage" use="Zero posts during an outage must not look like a quiet day.">
        <div className="specimen-stack">
          <CoverageNotice kind="partial" lastSuccess="10:42" sources={[{ source: "Reddit", state: "Checked", when: "Today 10:42" }, { source: "Hacker News (Ask HN)", state: "Couldn't check", when: "Last success yesterday 16:20" }]} />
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
    <Page title="Discover screens" intro="One feed of found posts on desktop and on a phone. Both previews are the working prototype: press Reply, write, close or skip. Illustrative data — no source is connected and nothing is posted.">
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

/* ── Application frame ──────────────────────────────────────── */

function AppParts({ theme, onTheme }: { theme: ThemeChoice; onTheme: (t: ThemeChoice) => void }) {
  return (
    <Page title="App parts" intro="Fields, forms and sections for the signed-in application and the account screens. Import them from the package entry; see the README.">
      <AppAccountParts theme={theme} onTheme={onTheme} Specimen={Specimen} />
    </Page>
  );
}

function AppScreens({ theme }: { theme: ThemeChoice }) {
  return (
    <Page title="App screens" intro="Sign-in, account creation with an email code, and the signed-in frame with Feed, Product and Settings, on desktop and on a phone. Server calls are simulated.">
      <AppScreensPage theme={theme} Frame={Frame} />
    </Page>
  );
}
