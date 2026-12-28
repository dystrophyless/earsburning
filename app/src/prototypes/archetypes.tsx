import { useState, type ReactNode } from "react";
import {
  AppShell,
  Badge,
  Button,
  Card,
  ChoiceMenu,
  FeedbackProvider,
  LinkProvider,
  Notice,
  PageHeader,
  Tabs,
  TextAreaField,
  TextField,
  ThemeSwitch,
  Tray,
  TrayFoot,
  TrayHead,
  type AppSection,
} from "@ds";
import type { PrototypeModule } from "./types";
import "./archetypes.css";

const SAMPLE_ACCOUNT = { email: "founder@example.com", name: "Alex Founder", plan: "Starter" };
const SAMPLE_PRODUCTS = [{ id: "p1", name: "Your scheduling app" }];

function ShellFrame({ active, narrow = false, children }: { active: AppSection; narrow?: boolean; children: ReactNode }) {
  return (
    <FeedbackProvider>
      <LinkProvider render={({ href, children: label, ...rest }) => <a href={href} onClick={(e) => e.preventDefault()} {...rest}>{label}</a>}>
        <AppShell
          current={active}
          account={SAMPLE_ACCOUNT}
          products={SAMPLE_PRODUCTS}
          productId="p1"
          onProductChange={() => {}}
          onSignOut={() => {}}
        >
          <div className={narrow ? "page page-narrow" : "page"}>{children}</div>
        </AppShell>
      </LinkProvider>
    </FeedbackProvider>
  );
}

function DashboardArchetype() {
  const [range, setRange] = useState("7d");
  const [source, setSource] = useState("all");

  const bars = [
    { label: "Reddit", count: 48, share: 56, cls: "arch-bar-fill" },
    { label: "Hacker News", count: 26, share: 30, cls: "arch-bar-fill arch-bar-fill--info" },
    { label: "LinkedIn", count: 12, share: 14, cls: "arch-bar-fill arch-bar-fill--muted" },
  ];

  return (
    <ShellFrame active="signals">
      <PageHeader
        title="Discovery overview"
        lead="Last 7 days across connected public sources."
        actions={<Button variant="secondary">Manage sources</Button>}
      />

      <Notice tone="info" icon="info" title="Reddit check finished 12 minutes ago.">
        Next scheduled check runs in 48 minutes.
      </Notice>

      <Tray>
        <TrayHead>
          <span className="t-title">Summary</span>
          <span className="t-meta tnum">Updated 12:40</span>
        </TrayHead>
        <div className="arch-kpi-grid">
          <Card className="arch-kpi-card">
            <span className="t-meta">Warm conversations</span>
            <span className="arch-kpi-value">18</span>
            <Badge tone="active" dot>Still active</Badge>
          </Card>
          <Card className="arch-kpi-card">
            <span className="t-meta">Replies copied</span>
            <span className="arch-kpi-value">7</span>
            <Badge tone="success">Up from 4 last week</Badge>
          </Card>
          <Card className="arch-kpi-card">
            <span className="t-meta">Average fit score</span>
            <span className="arch-kpi-value">78%</span>
            <Badge tone="info">Checked by rules</Badge>
          </Card>
        </div>
      </Tray>

      <div className="arch-toolbar">
        <Tabs
          idPrefix="arch-dash-range"
          label="Time window"
          value={range}
          onChange={setRange}
          items={[
            { id: "24h", label: "24 hours", count: 6 },
            { id: "7d", label: "7 days", count: 86 },
            { id: "30d", label: "30 days", count: 312 },
          ]}
        />
        <ChoiceMenu
          label="Source"
          value={source}
          onChange={setSource}
          options={[
            { id: "all", label: "All sources" },
            { id: "reddit", label: "Reddit" },
            { id: "hn", label: "Hacker News" },
          ]}
        />
      </div>

      <Tray>
        <TrayHead>
          <span className="t-title">Mentions by source</span>
          <span className="t-meta tnum">86 total</span>
        </TrayHead>
        <Card className="arch-bar-list">
          {bars.map((b) => (
            <div className="arch-bar-row" key={b.label}>
              <div className="arch-bar-meta">
                <span>{b.label}</span>
                <span className="t-meta tnum">{b.count} ({b.share}%)</span>
              </div>
              <div className="arch-bar-track">
                <div className={b.cls} style={{ width: `${b.share}%` }} />
              </div>
            </div>
          ))}
        </Card>
      </Tray>
    </ShellFrame>
  );
}

function TableArchetype() {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [sort, setSort] = useState("newest");

  const rows = [
    { id: "run-402", source: "Reddit · r/saas", status: "Done", tone: "success" as const, found: "14 posts", duration: "4.2s", time: "12:40" },
    { id: "run-401", source: "Hacker News · Ask HN", status: "Done", tone: "success" as const, found: "6 posts", duration: "1.8s", time: "11:40" },
    { id: "run-400", source: "Reddit · r/startups", status: "Partial", tone: "quiet" as const, found: "3 posts", duration: "12.4s", time: "10:40" },
    { id: "run-399", source: "X · search", status: "Failed", tone: "error" as const, found: "0 posts", duration: "8.1s", time: "09:40" },
  ];

  return (
    <ShellFrame active="settings">
      <PageHeader
        title="Collection logs"
        lead="Recent source checks and sync outcomes."
        actions={<Button variant="primary">Run check now</Button>}
      />

      <div className="arch-toolbar">
        <div className="arch-search">
          <TextField label="Filter logs" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by source or run ID" />
        </div>
        <div className="arch-toolbar-group">
          <Tabs
            idPrefix="arch-table-status"
            label="Status filter"
            value={status}
            onChange={setStatus}
            items={[
              { id: "all", label: "All", count: 4 },
              { id: "ok", label: "Done", count: 2 },
              { id: "warn", label: "Issues", count: 2 },
            ]}
          />
          <ChoiceMenu
            label="Sort"
            value={sort}
            onChange={setSort}
            options={[
              { id: "newest", label: "Newest first" },
              { id: "duration", label: "Slowest first" },
            ]}
          />
        </div>
      </div>

      <Tray>
        <TrayHead>
          <span className="t-title">Recent runs</span>
          <span className="t-meta tnum">Showing 4 of 128 runs</span>
        </TrayHead>

        <Card className="arch-table-desktop">
          <div className="arch-table-wrap">
            <table className="arch-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Source</th>
                  <th>Status</th>
                  <th>Found</th>
                  <th>Duration</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="tnum">{r.id}</td>
                    <td>{r.source}</td>
                    <td><Badge tone={r.tone}>{r.status}</Badge></td>
                    <td className="tnum">{r.found}</td>
                    <td className="tnum">{r.duration}</td>
                    <td className="t-meta tnum">{r.time}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <div className="arch-table-mobile">
          {rows.map((r) => (
            <Card key={r.id} className="arch-mobile-row">
              <div className="arch-bar-meta">
                <strong className="t-title">{r.source}</strong>
                <Badge tone={r.tone}>{r.status}</Badge>
              </div>
              <span className="t-meta tnum">{r.id} · {r.found} · {r.duration} · {r.time}</span>
            </Card>
          ))}
        </div>

        <TrayFoot>
          <span className="t-meta tnum">Page 1 of 32</span>
          <div className="arch-actions">
            <Button variant="secondary" size="sm" disabled>Previous</Button>
            <Button variant="secondary" size="sm">Next</Button>
          </div>
        </TrayFoot>
      </Tray>
    </ShellFrame>
  );
}

function SettingsArchetype() {
  const [name, setName] = useState("Your scheduling app");
  const [notes, setNotes] = useState("Calm LinkedIn and X scheduler for solo founders and small teams.");
  const [theme, setTheme] = useState<"light" | "dark" | "system">("light");

  return (
    <ShellFrame active="settings" narrow>
      <PageHeader title="Workspace settings" lead="Manage your product summary and reading preferences." />

      <Tray>
        <TrayHead>
          <span className="t-title">Product details</span>
          <span className="t-meta">Used when drafting replies</span>
        </TrayHead>
        <Card className="arch-form-body">
          <TextField label="Product name" value={name} onChange={(e) => setName(e.target.value)} hint="Shown in the sidebar switcher." />
          <TextAreaField label="Short summary" value={notes} onChange={(e) => setNotes(e.target.value)} hint="Two plain sentences about who it helps." />
        </Card>
        <TrayFoot>
          <span className="t-meta">All changes saved</span>
          <Button variant="primary">Save changes</Button>
        </TrayFoot>
      </Tray>

      <Tray>
        <TrayHead>
          <span className="t-title">Appearance</span>
          <span className="t-meta">Saved on this device</span>
        </TrayHead>
        <Card className="arch-form-body">
          <ThemeSwitch value={theme} onChange={setTheme} />
        </Card>
      </Tray>
    </ShellFrame>
  );
}

function FeedArchetype() {
  const [folder, setFolder] = useState("inbox");
  const [windowTab, setWindowTab] = useState("all");
  const [sort, setSort] = useState("relevance");

  const posts = [
    {
      id: "p1",
      meta: "r/saas · u/studio_north · 2 hours ago",
      badge: { text: "88% match", tone: "success" as const },
      title: "Need a calm LinkedIn scheduler without per-seat agency pricing",
      body: "We manage three founder profiles and just want clean drafts and a simple queue without bloated analytics.",
      foot: "24 upvotes · 11 comments",
    },
    {
      id: "p2",
      meta: "Ask HN · mehrsprachig · 1 day ago",
      badge: { text: "Still active", tone: "active" as const },
      title: "What do small teams use to schedule posts across LinkedIn and X?",
      body: "Looking for something predictable that supports company pages and does not require a $99/mo team plan.",
      foot: "41 points · 16 comments",
    },
  ];

  return (
    <ShellFrame active="feed">
      <div className="arch-toolbar">
        <div className="arch-toolbar-group">
          <h1 className="page-title" style={{ margin: 0 }}>Discover</h1>
          <ChoiceMenu
            label="Folder"
            value={folder}
            onChange={setFolder}
            options={[
              { id: "inbox", label: "Inbox" },
              { id: "done", label: "Done" },
            ]}
          />
        </div>
        <div className="arch-toolbar-group">
          <Tabs
            idPrefix="arch-feed-window"
            label="Elapsed time"
            value={windowTab}
            onChange={setWindowTab}
            items={[
              { id: "all", label: "All", count: 2 },
              { id: "24h", label: "24 hours", count: 1 },
              { id: "7d", label: "7 days", count: 2 },
            ]}
          />
          <ChoiceMenu
            label="Sort"
            value={sort}
            onChange={setSort}
            options={[
              { id: "relevance", label: "Most relevant" },
              { id: "recent", label: "Most recent" },
            ]}
          />
        </div>
      </div>

      {posts.map((p) => (
        <Tray key={p.id}>
          <TrayHead>
            <span className="t-meta">{p.meta}</span>
            <Badge tone={p.badge.tone} dot={p.badge.tone === "active"}>{p.badge.text}</Badge>
          </TrayHead>
          <Card className="arch-feed-card">
            <h2 className="arch-feed-title">{p.title}</h2>
            <p className="arch-feed-body">{p.body}</p>
          </Card>
          <TrayFoot className="arch-feed-foot">
            <span className="t-meta tnum">{p.foot}</span>
            <div className="arch-actions">
              <Button variant="ghost" size="sm">Skip</Button>
              <Button variant="primary" size="sm">Reply</Button>
            </div>
          </TrayFoot>
        </Tray>
      ))}
    </ShellFrame>
  );
}

function LandingArchetype() {
  const tiers = [
    {
      name: "Starter",
      price: "$19 / mo",
      pitch: "For one person monitoring one product.",
      rows: [
        ["Keywords or phrases", "10"],
        ["Competitors tracked", "3"],
        ["Tracked conversations", "25"],
        ["Inbox history", "30 days"],
        ["Testimonials", "20 on 1 site"],
        ["Inbox access", "Just you"],
        ["Notifications", "Email, Telegram"],
      ],
      cta: "Start 7-day trial",
      primary: false,
    },
    {
      name: "Pro",
      price: "$39 / mo",
      pitch: "A shared inbox for up to three people.",
      rows: [
        ["Keywords or phrases", "30"],
        ["Competitors tracked", "10"],
        ["Tracked conversations", "100"],
        ["Inbox history", "12 months"],
        ["Testimonials", "100 on 2 sites"],
        ["Inbox access", "Up to 3 people"],
        ["Notifications", "Email, Telegram, Slack, Discord, webhooks"],
      ],
      cta: "Choose Pro",
      primary: true,
    },
  ];

  return (
    <div className="arch-landing-page">
      <header className="arch-landing-nav-wrap">
        <div className="arch-landing-nav">
          <a href="#top" className="arch-wordmark" onClick={(e) => e.preventDefault()}>
            ears<span className="arch-wordmark-accent">burning</span>
          </a>
          <nav className="arch-landing-links" aria-label="Landing">
            <a href="#how" className="arch-nav-link" onClick={(e) => e.preventDefault()}>How it works</a>
            <a href="#pricing" className="arch-nav-link" onClick={(e) => e.preventDefault()}>Pricing</a>
          </nav>
          <div className="arch-actions">
            <Button variant="ghost" size="sm">Sign in</Button>
            <Button variant="primary" size="sm">Run free check</Button>
          </div>
        </div>
      </header>

      <main>
        <section className="arch-hero-section">
          <div className="arch-hero-copy">
            <p className="t-meta" style={{ margin: 0 }}>Public conversations, checked against your facts</p>
            <h1 className="arch-hero-title">Find people asking for a tool like yours, and answer in your own words.</h1>
            <p className="arch-hero-lead">
              earsburning watches Reddit and Hacker News, checks every buyer requirement against your saved product facts, and lets you reply calmly without automation spam.
            </p>
            <div className="arch-actions">
              <Button variant="primary" size="lg">Run free 20-post check</Button>
              <Button variant="secondary" size="lg">See pricing</Button>
            </div>
          </div>

          <Tray>
            <TrayHead>
              <span className="t-meta">Paraphrase of a public post · r/saas</span>
              <Badge tone="success">88% match</Badge>
            </TrayHead>
            <Card className="arch-feed-card">
              <h2 className="arch-feed-title">Need a calm LinkedIn scheduler without per-seat pricing</h2>
              <p className="arch-feed-body">
                We manage three founder profiles and just want clean drafts and company page support without paying $99/mo for an agency suite.
              </p>
            </Card>
            <TrayFoot>
              <Badge tone="active" dot>Still active · New reply today</Badge>
              <div className="arch-actions">
                <Button variant="ghost" size="sm">Skip</Button>
                <Button variant="primary" size="sm">Reply</Button>
              </div>
            </TrayFoot>
          </Tray>
        </section>

        <section className="arch-band" id="pricing">
          <div className="arch-band-inner">
            <div className="arch-band-head">
              <h2 className="arch-band-title">Simple monthly plans for one product</h2>
              <p className="t-meta" style={{ margin: 0 }}>Start with a 7-day trial. Cancel anytime with no lock-in.</p>
            </div>
            <div className="arch-compare-grid">
              {tiers.map((tier) => (
                <Tray key={tier.name}>
                  <TrayHead>
                    <span className="t-title">{tier.name}</span>
                    <span className="t-h3 tnum">{tier.price}</span>
                  </TrayHead>
                  <Card className="arch-form-body">
                    <p className="t-meta" style={{ margin: 0 }}>{tier.pitch}</p>
                    <ul className="arch-list-plain">
                      {tier.rows.map(([k, v]) => (
                        <li className="arch-list-row" key={k}>
                          <span className="t-meta">{k}</span>
                          <span className="tnum" style={{ textAlign: "right" }}>{v}</span>
                        </li>
                      ))}
                    </ul>
                  </Card>
                  <TrayFoot>
                    <span className="t-meta">Cancel anytime</span>
                    <Button variant={tier.primary ? "primary" : "secondary"}>{tier.cta}</Button>
                  </TrayFoot>
                </Tray>
              ))}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}

export const screens: PrototypeModule["screens"] = {
  dashboard: {
    title: "Archetype 1 · Dashboard and metrics",
    states: { default: () => <DashboardArchetype /> },
  },
  table: {
    title: "Archetype 2 · Log and data table",
    states: { default: () => <TableArchetype /> },
  },
  settings: {
    title: "Archetype 3 · Settings and forms",
    states: { default: () => <SettingsArchetype /> },
  },
  feed: {
    title: "Archetype 4 · List and feed",
    states: { default: () => <FeedArchetype /> },
  },
  landing: {
    title: "Archetype 5 · Detail and landing",
    states: { default: () => <LandingArchetype /> },
  },
};
