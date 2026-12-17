/*
 * Illustrative data for the reference screens. No source is connected and
 * nothing here describes real people, posts or product facts.
 */
import type { Activity } from "../ui";

export type Fit = "supported" | "unsupported" | "unknown";

export interface Requirement {
  /** What the buyer needs, in their terms. */
  need: string;
  /** Two or three words for the signal row on the card. */
  short?: string;
  fit: Fit;
  /** The product fact that decides it, with where the fact comes from. */
  evidence?: { fact: string; source: string; checked: string };
}

export type View = "new" | "saved" | "done";

/** The card's verdict. Derived from the requirements unless a deal-breaker decides it. */
export type Verdict = "fits" | "partial" | "no-fit";

/** Whether the thread still accepts replies. EarsBurning never posts; the founder replies in the thread. */
export type Replies = { kind: "open" } | { kind: "closed"; reason: string } | { kind: "unknown"; reason: string };

export type Outcome = { kind: "replied"; at: string } | { kind: "skipped" } | { kind: "closed"; reason: string };

export interface Conversation {
  id: string;
  productId: string;
  title: string;
  platform: string;
  community: string;
  author: string;
  posted: string;
  /** Illustrative prototype data only. No live ranking, traffic or account integration. */
  metrics: {
    match: number;
    minutes: number;
    votes: number;
    comments: number;
    intent: string;
    own?: boolean;
    rank?: number;
    traffic?: string;
  };
  url: string;
  activity: Activity;
  activityFact: string;
  /** Why this conversation is in the queue now (UX7, UX10). */
  /** What changed since the last look; `need` names the requirement it is about. */
  reason: { kind: "new" | "changed" | "returned"; text: string; need?: string };
  requirements: Requirement[];
  /** Set when the buyer called an uncovered need a deal-breaker. */
  verdict?: Verdict;
  replies: Replies;
  post: string[];
  lang?: string;
  view: View;
  /** Done entries: why it left the feed. */
  outcome?: Outcome;
}

export interface Product {
  id: string;
  name: string;
  lastChecked: string;
  setupComplete: boolean;
}

export const products: Product[] = [
  { id: "product-a", name: "Your scheduling app", lastChecked: "10:42", setupComplete: true },
  { id: "product-b", name: "Your support inbox", lastChecked: "09:15", setupComplete: true },
  { id: "product-c", name: "Your invoicing app", lastChecked: "—", setupComplete: false },
];

const pricing = (fact: string) => ({ fact, source: "Pricing page", checked: "2 Dec" });
const facts = (fact: string) => ({ fact, source: "Your product facts", checked: "1 Dec" });

export const conversations: Conversation[] = [
  {
    id: "c1",
    metrics: { match: 98, minutes: 12, votes: 18, comments: 69, intent: "Looking for a scheduler" },
    productId: "product-a",
    title: "Need a scheduler that handles 15 client accounts without per-seat pricing",
    platform: "Reddit",
    community: "r/socialmedia",
    author: "u/studio_north",
    posted: "12 min ago",
    url: "https://www.reddit.com/r/socialmedia/comments/example1",
    activity: "active",
    activityFact: "New reply today",
    reason: { kind: "changed", text: "The buyer confirmed a budget under $50 a month.", need: "budget under $50 a month" },
    requirements: [
      { need: "15 client accounts", short: "15 clients", fit: "supported", evidence: pricing("Pro plan connects up to 20 accounts") },
      { need: "one calendar across all clients", short: "One calendar", fit: "supported", evidence: facts("One calendar shows every connected account") },
      { need: "client approval before posting", short: "Client approval", fit: "supported", evidence: facts("Client approval links") },
      { need: "no per-seat pricing", short: "No per-seat fees", fit: "supported", evidence: pricing("Plans are priced per workspace, not per seat") },
      { need: "budget under $50 a month", short: "Under $50/mo", fit: "supported", evidence: pricing("Pro plan is $39 a month") },
      { need: "a first comment on Instagram (nice to have)", short: "First comment", fit: "unknown" },
    ],
    replies: { kind: "open" },
    post: [
      "We're a two-person studio managing social for 15 small clients. Our current tool charges per seat and per channel, and the bill doubled when we added two clients last month.",
      "Must have: one calendar across all clients, client approval before posting, and no per-seat pricing. Nice to have: a first-comment option on Instagram.",
      "Edit: budget is under $50 a month. We'd switch this week if something fits.",
    ],
    view: "new",
  },
  {
    id: "c3",
    metrics: { match: 72, minutes: 120, votes: 4, comments: 8, intent: "Comparing tools" },
    productId: "product-a",
    title: "Scheduling tool that also has an Instagram DM inbox?",
    platform: "Indie Hackers",
    community: "Tools and services",
    author: "u/bakery_ops",
    posted: "2 hours ago",
    url: "https://www.indiehackers.com/post/example3",
    activity: "active",
    activityFact: "3 new replies today",
    reason: { kind: "returned", text: "Back for another look: Instagram DMs are now required.", need: "an Instagram DM inbox" },
    requirements: [
      { need: "scheduling Instagram posts", short: "Instagram posts", fit: "supported", evidence: facts("Publishes to Instagram business accounts") },
      { need: "an Instagram DM inbox", short: "DM inbox", fit: "unsupported", evidence: facts("No direct-message inbox") },
    ],
    verdict: "no-fit",
    replies: { kind: "open" },
    post: [
      "Running socials for our bakery. I schedule posts fine, but answering DMs across two phones is chaos.",
      "Update: really what I need is one place for scheduling AND the Instagram DM inbox. If it can't do DMs it's not worth switching.",
    ],
    view: "new",
  },
  {
    id: "c2",
    metrics: { match: 95, minutes: 5760, votes: 10, comments: 22, intent: "Seeking an alternative", rank: 3, traffic: "700" },
    productId: "product-a",
    title: "Alternative to our scheduler that doesn't charge per channel?",
    platform: "Reddit",
    community: "r/marketing",
    author: "u/quietcoffee",
    posted: "4 days ago",
    url: "https://www.reddit.com/r/marketing/comments/example2",
    activity: "quiet",
    activityFact: "Last reply 4 days ago",
    reason: { kind: "new", text: "New request that matches what your scheduling app supports." },
    requirements: [
      { need: "a flat price for all channels", short: "Flat price", fit: "supported", evidence: pricing("Plans are priced per workspace") },
      { need: "Bluesky", short: "Bluesky", fit: "unknown" },
    ],
    replies: { kind: "open" },
    post: [
      "We post to five channels and pay for each one. Looking for something with a flat price. Bluesky support would be a bonus.",
    ],
    view: "new",
  },
  {
    id: "c4",
    metrics: { match: 87, minutes: 1440, votes: 41, comments: 16, intent: "Asking for recommendations", rank: 1, traffic: "2.5k" },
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
      { need: "posts in several languages", short: "Multilingual posts", fit: "supported", evidence: facts("One post can hold several language versions") },
      { need: "approval by each client", short: "Client approval", fit: "supported", evidence: facts("Client approval links") },
    ],
    replies: { kind: "open" },
    lang: "en",
    post: [
      "We run social accounts for clients in Germany, Poland, Ukraine and Japan. Every post exists in up to four languages and each client signs off on their own version.",
      "Zum Beispiel: „Größere Änderungen müssen vom Kunden freigegeben werden, bevor sie veröffentlicht werden.“ Przykład: „Każda wersja językowa ma osobny termin zatwierdzenia.“",
      "Приклад: «Кожна мовна версія публікується лише після підтвердження клієнта». 例：「各言語版はクライアントの承認後にのみ公開されます。」",
      "Our current process lives in a spreadsheet: https://docs.example.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-agency-multilingual-calendar/edit#gid=0",
    ],
    view: "new",
  },
  {
    id: "c6",
    metrics: { match: 32, minutes: 180, votes: 2, comments: 3, intent: "Seeking an API" },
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
      { need: "a public API", short: "Public API", fit: "supported", evidence: facts("REST API on all plans") },
      { need: "webhooks on publish", short: "Webhooks", fit: "unknown" },
    ],
    replies: { kind: "unknown", reason: "We couldn't confirm that this question still accepts answers." },
    post: ["We need to schedule posts from our own app. A REST API is a must; webhooks when a post goes out would save us polling."],
    view: "new",
  },
  {
    id: "own1",
    metrics: { match: 89, minutes: 65, votes: 8, comments: 6, intent: "Requesting feedback", own: true },
    productId: "product-a",
    title: "How do you handle last-minute edits after a client approves a post?",
    platform: "Reddit",
    community: "r/agency",
    author: "u/scheduler_team",
    posted: "1 hour ago",
    url: "https://www.reddit.com/r/agency/",
    post: ["We’re building a shared calendar for agencies. Should an edit reopen the approval request or simply notify the client?"],
    lang: "en",
    requirements: [],
    reason: { kind: "new", text: "A post from your account." },
    activity: "active",
    activityFact: "6 replies",
    replies: { kind: "open" },
    view: "new",
  },
  {
    id: "c5",
    metrics: { match: 93, minutes: 8640, votes: 9, comments: 12, intent: "Looking for an approval tool", rank: 6 },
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
    requirements: [{ need: "client approval", short: "Client approval", fit: "supported", evidence: facts("Client approval links") }],
    replies: { kind: "closed", reason: "Replies are closed on this discussion." },
    post: ["How do you get clients to approve posts without a 40-message email thread?"],
    view: "saved",
  },
  {
    id: "h1",
    metrics: { match: 91, minutes: 7200, votes: 13, comments: 5, intent: "Looking for a scheduler" },
    productId: "product-a",
    title: "Looking for a calm social scheduler for a solo consultant",
    platform: "Reddit",
    community: "r/consulting",
    author: "u/solo_mira",
    posted: "5 days ago",
    url: "https://www.reddit.com/r/consulting/comments/example7",
    activity: "quiet",
    activityFact: "Last reply 3 days ago",
    reason: { kind: "new", text: "New request." },
    requirements: [{ need: "one account", short: "One account", fit: "supported", evidence: pricing("Starter connects 3 accounts") }],
    replies: { kind: "open" },
    post: ["Solo consultant here with one account. I want something simple that doesn't nag me with analytics."],
    view: "done",
    outcome: { kind: "replied", at: "Mon 14:05" },
  },
  {
    id: "h2",
    metrics: { match: 42, minutes: 10080, votes: 1, comments: 4, intent: "Seeking a free plan" },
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
    requirements: [{ need: "a free plan", short: "Free plan", fit: "unsupported", evidence: pricing("No free plan") }],
    replies: { kind: "closed", reason: "The buyer chose another tool." },
    post: ["Need something free for one account, just scheduling."],
    view: "done",
    outcome: { kind: "closed", reason: "Buyer chose another tool on day 2" },
  },
  {
    id: "b1",
    metrics: { match: 96, minutes: 40, votes: 7, comments: 11, intent: "Comparing help desks" },
    productId: "product-b",
    title: "Help desk with a shared inbox for three agents",
    platform: "Reddit",
    community: "r/CustomerSuccess",
    author: "u/supportlead",
    posted: "40 min ago",
    url: "https://www.reddit.com/r/CustomerSuccess/comments/example9",
    activity: "active",
    activityFact: "New reply today",
    reason: { kind: "new", text: "New request that matches what your support inbox supports." },
    requirements: [
      { need: "a shared inbox", short: "Shared inbox", fit: "supported", evidence: facts("Shared inbox on all plans") },
      { need: "three agents", short: "3 agents", fit: "supported", evidence: pricing("Team plan includes 5 agents") },
    ],
    replies: { kind: "open" },
    post: ["Three of us answer support email from one Gmail account. What's a sane next step?"],
    view: "new",
  },
];

export const coverage = [
  { source: "Reddit", state: "Checked", when: "Today 10:42" },
  { source: "Hacker News", state: "Checked", when: "Today 10:40" },
  { source: "Stack Exchange", state: "Couldn't check", when: "Last success yesterday 16:20" },
];

export type QueueState = "ready" | "loading" | "caught-up" | "setup" | "no-source" | "no-matches" | "outage" | "partial";
export type GenerateOutcome = "success" | "fail" | "withheld";
export type Seed = "none" | "typed" | "consent";

export interface Scenario {
  queue: QueueState;
  generate: GenerateOutcome;
  seed: Seed;
}

export const defaultScenario: Scenario = { queue: "ready", generate: "success", seed: "none" };

export const queueStates: { id: QueueState; label: string }[] = [
  { id: "ready", label: "Posts to review" },
  { id: "partial", label: "Partial coverage" },
  { id: "loading", label: "Loading" },
  { id: "caught-up", label: "Caught up" },
  { id: "setup", label: "Setup incomplete" },
  { id: "no-source", label: "No cleared source" },
  { id: "no-matches", label: "No suitable requests" },
  { id: "outage", label: "Interrupted check" },
];

export const sampleDraft =
  "I built this scheduler for exactly this: one calendar across clients, approval links, and a flat price — Pro is $39 for up to 20 accounts. I'm the founder, happy to answer questions here.";
