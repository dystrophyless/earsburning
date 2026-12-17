/*
 * Illustrative data for the reference screens. No source is connected and
 * nothing here describes real people, posts or product facts.
 */
import type { Activity } from "../ui";
import type { Availability, PostedResult } from "./composer";

export type Fit = "supported" | "unsupported" | "unknown";

export interface Requirement {
  /** What the buyer needs, in their terms. */
  need: string;
  fit: Fit;
  /** The product fact that decides it, with where the fact comes from. */
  evidence?: { fact: string; source: string; checked: string };
}

export type Tab = "review" | "saved" | "history";

export interface Conversation {
  id: string;
  productId: string;
  title: string;
  platform: string;
  community: string;
  author: string;
  posted: string;
  url: string;
  activity: Activity;
  activityFact: string;
  /** Why this conversation is in the queue now (UX7, UX10). */
  reason: { kind: "new" | "changed" | "returned"; text: string };
  requirements: Requirement[];
  availability: Availability;
  /** Where a reply would go. */
  target: string;
  post: string[];
  lang?: string;
  tab: Tab;
  /** History entries: why it left the queue. */
  outcome?: { kind: "posted"; result: PostedResult } | { kind: "closed"; reason: string };
}

export interface Product {
  id: string;
  name: string;
  /** Posting identity per platform. */
  accounts: Record<string, string>;
  lastChecked: string;
  setupComplete: boolean;
}

export const products: Product[] = [
  { id: "product-a", name: "Product A", accounts: { Reddit: "u/founder", "Hacker News": "founder_a", "Stack Exchange": "founder-a", "Indie Hackers": "founder-a" }, lastChecked: "10:42", setupComplete: true },
  { id: "product-b", name: "Product B", accounts: { Reddit: "u/productb_team" }, lastChecked: "09:15", setupComplete: true },
  { id: "product-c", name: "Product C", accounts: {}, lastChecked: "—", setupComplete: false },
];

const pricing = (fact: string) => ({ fact, source: "Pricing page", checked: "2 Dec" });
const facts = (fact: string) => ({ fact, source: "Your product facts", checked: "1 Dec" });

export const conversations: Conversation[] = [
  {
    id: "c1",
    productId: "product-a",
    title: "Need a scheduler that handles 15 client accounts without per-seat pricing",
    platform: "Reddit",
    community: "r/socialmedia",
    author: "u/studio_north",
    posted: "12 min ago",
    url: "https://www.reddit.com/r/socialmedia/comments/example1",
    activity: "active",
    activityFact: "New reply today",
    reason: { kind: "changed", text: "The buyer confirmed a budget under $50 a month." },
    requirements: [
      { need: "15 client accounts", fit: "supported", evidence: pricing("Pro plan connects up to 20 accounts") },
      { need: "Budget under $50 a month", fit: "supported", evidence: pricing("Pro plan is $39 a month") },
      { need: "About 60 posts a week", fit: "unknown" },
    ],
    availability: { kind: "available" },
    target: "r/socialmedia · original discussion",
    post: [
      "We're a two-person studio managing social for 15 small clients. Our current tool charges per seat and per channel, and the bill doubled when we added two clients last month.",
      "Must have: one calendar across all clients, client approval before posting, and no per-seat pricing. Nice to have: a first-comment option on Instagram.",
      "Edit: budget is under $50 a month. We'd switch this week if something fits.",
    ],
    tab: "review",
  },
  {
    id: "c3",
    productId: "product-a",
    title: "Scheduling tool that also has an Instagram DM inbox?",
    platform: "Indie Hackers",
    community: "Tools and services",
    author: "u/bakery_ops",
    posted: "2 hours ago",
    url: "https://www.indiehackers.com/post/example3",
    activity: "active",
    activityFact: "3 new replies today",
    reason: { kind: "returned", text: "Back for another look: the buyer now also needs an Instagram DM inbox." },
    requirements: [
      { need: "Instagram posting", fit: "supported", evidence: facts("Publishes to Instagram business accounts") },
      { need: "Instagram DM inbox", fit: "unsupported", evidence: facts("No direct-message inbox") },
      { need: "Two team members", fit: "supported", evidence: pricing("Starter includes 2 members") },
    ],
    availability: { kind: "available" },
    target: "Indie Hackers · original post",
    post: [
      "Running socials for our bakery. I schedule posts fine, but answering DMs across two phones is chaos.",
      "Update: really what I need is one place for scheduling AND the Instagram DM inbox. If it can't do DMs it's not worth switching.",
    ],
    tab: "review",
  },
  {
    id: "c2",
    productId: "product-a",
    title: "Alternative to our scheduler that doesn't charge per channel?",
    platform: "Reddit",
    community: "r/marketing",
    author: "u/quietcoffee",
    posted: "4 days ago",
    url: "https://www.reddit.com/r/marketing/comments/example2",
    activity: "quiet",
    activityFact: "Last reply 4 days ago",
    reason: { kind: "new", text: "New request that matches what Product A supports." },
    requirements: [
      { need: "Flat price for all channels", fit: "supported", evidence: pricing("Plans are priced per workspace") },
      { need: "Bluesky", fit: "unknown" },
    ],
    availability: { kind: "available" },
    target: "r/marketing · original discussion",
    post: [
      "We post to five channels and pay for each one. Looking for something with a flat price. Bluesky support would be a bonus.",
    ],
    tab: "review",
  },
  {
    id: "c4",
    productId: "product-a",
    title: "Ask HN: What do small agencies use to schedule posts in several languages?",
    platform: "Hacker News",
    community: "Ask HN",
    author: "mehrsprachig",
    posted: "yesterday",
    url: "https://news.ycombinator.com/item?id=00000000",
    activity: "quiet",
    activityFact: "Last reply yesterday",
    reason: { kind: "new", text: "New request that mentions multilingual scheduling." },
    requirements: [
      { need: "Posts in several languages", fit: "supported", evidence: facts("One post can hold several language versions") },
      { need: "Approval by the client", fit: "supported", evidence: facts("Client approval links") },
    ],
    availability: { kind: "view-only", reason: "EarsBurning can't post on Hacker News. Open the original to reply there." },
    target: "Ask HN · original discussion",
    lang: "en",
    post: [
      "We run social accounts for clients in Germany, Poland, Ukraine and Japan. Every post exists in up to four languages and each client signs off on their own version.",
      "Zum Beispiel: „Größere Änderungen müssen vom Kunden freigegeben werden, bevor sie veröffentlicht werden.“ Przykład: „Każda wersja językowa ma osobny termin zatwierdzenia.“",
      "Приклад: «Кожна мовна версія публікується лише після підтвердження клієнта». 例：「各言語版はクライアントの承認後にのみ公開されます。」",
      "Our current process lives in a spreadsheet: https://docs.example.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-agency-multilingual-calendar/edit#gid=0",
    ],
    tab: "review",
  },
  {
    id: "c6",
    productId: "product-a",
    title: "Recommend a scheduling API with webhooks for our app",
    platform: "Stack Exchange",
    community: "Software Recommendations",
    author: "devon_k",
    posted: "3 hours ago",
    url: "https://softwarerecs.stackexchange.com/questions/00000",
    activity: "active",
    activityFact: "New answer today",
    reason: { kind: "new", text: "New request about a scheduling API." },
    requirements: [
      { need: "Public API", fit: "supported", evidence: facts("REST API on all plans") },
      { need: "Webhooks on publish", fit: "unknown" },
    ],
    availability: { kind: "availability-unknown", reason: "We couldn't confirm that this question still accepts answers. Posting stays off until we can." },
    target: "Software Recommendations · question",
    post: ["We need to schedule posts from our own app. A REST API is a must; webhooks when a post goes out would save us polling."],
    tab: "review",
  },
  {
    id: "c5",
    productId: "product-a",
    title: "Tool for getting client approval on posts?",
    platform: "Reddit",
    community: "r/agency",
    author: "u/two_desks",
    posted: "6 days ago",
    url: "https://www.reddit.com/r/agency/comments/example5",
    activity: "closed",
    activityFact: "Replies closed 2 days ago",
    reason: { kind: "changed", text: "Replies were closed after you saved this." },
    requirements: [{ need: "Client approval", fit: "supported", evidence: facts("Client approval links") }],
    availability: { kind: "view-only", reason: "Replies are closed on this discussion. You can still read it." },
    target: "r/agency · original discussion",
    post: ["How do you get clients to approve posts without a 40-message email thread?"],
    tab: "saved",
  },
  {
    id: "h1",
    productId: "product-a",
    title: "Looking for a calm social scheduler for a solo consultant",
    platform: "Reddit",
    community: "r/consulting",
    author: "u/solo_mira",
    posted: "5 days ago",
    url: "https://www.reddit.com/r/consulting/comments/example7",
    activity: "quiet",
    activityFact: "Last reply 3 days ago",
    reason: { kind: "new", text: "You replied." },
    requirements: [{ need: "One account", fit: "supported", evidence: pricing("Starter connects 3 accounts") }],
    availability: { kind: "available" },
    target: "r/consulting · original discussion",
    post: ["Solo consultant here. I want something simple that doesn't nag me with analytics."],
    tab: "history",
    outcome: {
      kind: "posted",
      result: { url: "https://www.reddit.com/r/consulting/comments/example7/reply", at: "Mon 14:05", account: "u/founder", target: "r/consulting" },
    },
  },
  {
    id: "h2",
    productId: "product-a",
    title: "Free scheduler for one Instagram account",
    platform: "Reddit",
    community: "r/Instagram",
    author: "u/plantshop",
    posted: "1 week ago",
    url: "https://www.reddit.com/r/Instagram/comments/example8",
    activity: "closed",
    activityFact: "Buyer chose a tool on day 2",
    reason: { kind: "new", text: "Closed quietly." },
    requirements: [{ need: "Free plan", fit: "unsupported", evidence: pricing("No free plan") }],
    availability: { kind: "view-only", reason: "This conversation is closed." },
    target: "r/Instagram · original discussion",
    post: ["Need something free for one account, just scheduling."],
    tab: "history",
    outcome: { kind: "closed", reason: "Buyer chose another tool on day 2" },
  },
  {
    id: "b1",
    productId: "product-b",
    title: "Help desk with a shared inbox for three agents",
    platform: "Reddit",
    community: "r/CustomerSuccess",
    author: "u/supportlead",
    posted: "40 min ago",
    url: "https://www.reddit.com/r/CustomerSuccess/comments/example9",
    activity: "active",
    activityFact: "New reply today",
    reason: { kind: "new", text: "New request that matches what Product B supports." },
    requirements: [
      { need: "Shared inbox", fit: "supported", evidence: facts("Shared inbox on all plans") },
      { need: "Three agents", fit: "supported", evidence: pricing("Team plan includes 5 agents") },
    ],
    availability: { kind: "available" },
    target: "r/CustomerSuccess · original discussion",
    post: ["Three of us answer support email from one Gmail account. What's a sane next step?"],
    tab: "review",
  },
];

/** Per-product posting switches (the emergency stop, UX21). Off by default here to show the state. */
export const initialPostingSwitches: Record<string, Record<string, boolean>> = {
  "product-a": { Reddit: true, "Stack Exchange": true, "Indie Hackers": false },
  "product-b": { Reddit: true },
};

export const coverage = [
  { source: "Reddit", state: "Checked", when: "Today 10:42" },
  { source: "Hacker News", state: "Checked", when: "Today 10:40" },
  { source: "Stack Exchange", state: "Couldn't check", when: "Last success yesterday 16:20" },
];

export type QueueState = "ready" | "loading" | "caught-up" | "setup" | "no-source" | "no-matches" | "outage" | "partial";
export type PostOutcome = "success" | "reject" | "unknown";
export type GenerateOutcome = "success" | "fail" | "withheld";
export type CheckOutcome = "found" | "absent";
export type Seed = "none" | "typed" | "consent" | "rejected" | "unknown" | "posted";

export interface Scenario {
  queue: QueueState;
  post: PostOutcome;
  generate: GenerateOutcome;
  check: CheckOutcome;
  seed: Seed;
}

export const defaultScenario: Scenario = { queue: "ready", post: "success", generate: "success", check: "found", seed: "none" };

export const queueStates: { id: QueueState; label: string }[] = [
  { id: "ready", label: "Conversations to review" },
  { id: "partial", label: "Partial coverage" },
  { id: "loading", label: "Loading" },
  { id: "caught-up", label: "Caught up" },
  { id: "setup", label: "Setup incomplete" },
  { id: "no-source", label: "No cleared source" },
  { id: "no-matches", label: "No suitable requests" },
  { id: "outage", label: "Interrupted check" },
];

export const sampleDraft =
  "We built Product A for exactly this: one calendar across clients, approval links, and a flat price — Pro is $39 for up to 20 accounts. I'm the founder, happy to answer questions here.";
