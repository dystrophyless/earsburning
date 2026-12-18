/*
 * Illustrative data for the reference screens. No source is connected and
 * nothing here describes real people, posts or product facts.
 */
import type { Activity } from "../ui";

import type { MatchSummary, Requirement } from "./fit";
export type { Fit, Requirement } from "./fit";

export type View = "new" | "done";

/** The card's verdict. Derived from the requirements unless a deal-breaker decides it. */
export type Verdict = "fits" | "partial" | "no-fit";

/** Whether the thread still accepts replies. earsburning never posts; the founder replies in the thread. */
export type Replies = { kind: "open" } | { kind: "closed"; reason: string } | { kind: "unknown"; reason: string };

export type Outcome = { kind: "replied"; at: string } | { kind: "skipped" } | { kind: "closed"; reason: string };

export interface Conversation {
  id: string;
  productId: string;
  title: string;
  /** Display name or API spelling ("reddit", "x", "stackexchange"); see platformName. */
  platform: "Reddit" | "Hacker News" | "Threads" | "Bluesky" | "X" | (string & {});
  community: string;
  /** Unset when the source does not report an author. */
  author?: string;
  metrics: {
    /** Age of the post in minutes. */
    minutes: number;
    /** Votes, points or likes, when the source reports them. */
    reactions?: number;
    /** Comments or replies, when the source reports them. */
    responses?: number;
  };
  /** Sample data: hints say so. Real posts leave it unset. */
  illustrative?: boolean;
  url: string;
  activity?: Activity;
  activityFact?: string;
  /** Why this conversation is in the queue now (UX7, UX10). */
  /** What changed since the last look; `need` names the requirement it is about. */
  reason?: { kind: "new" | "changed" | "returned"; text: string; need?: string };
  /** The published match summary for a feed post. */
  match?: MatchSummary;
  /** Sample requirements for the reference screens. */
  requirements?: Requirement[];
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
    illustrative: true,
    metrics: { minutes: 12, reactions: 18, responses: 69 },
    productId: "product-a",
    title: "Need a scheduler that handles 15 client accounts without per-seat pricing",
    platform: "Reddit",
    community: "r/socialmedia",
    author: "u/studio_north",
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
    illustrative: true,
    metrics: { minutes: 60, reactions: 4, responses: 8 },
    productId: "product-a",
    title: "Scheduling tool that also has an Instagram DM inbox?",
    platform: "Threads",
    community: "Threads",
    author: "@bakery_ops",
    url: "https://www.threads.com/@bakery_ops/post/example3",
    activity: "active",
    activityFact: "3 new replies today",
    reason: { kind: "returned", text: "Back for another look: Instagram DMs are now required.", need: "an Instagram DM inbox" },
    requirements: [
      { need: "scheduling Instagram posts", short: "Instagram posts", fit: "supported", evidence: facts("Publishes to Instagram business accounts") },
      { need: "an Instagram DM inbox", short: "DM inbox", fit: "unsupported", must: true, evidence: facts("No direct-message inbox"), reason: "Asks for an Instagram DM inbox; you schedule posts but have no DM inbox." },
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
    illustrative: true,
    metrics: { minutes: 5760, reactions: 10, responses: 22 },
    productId: "product-a",
    title: "Alternative to our scheduler that doesn't charge per channel?",
    platform: "Reddit",
    community: "r/marketing",
    author: "u/quietcoffee",
    url: "https://www.reddit.com/r/marketing/comments/example2",
    activity: "quiet",
    activityFact: "Last reply 4 days ago",
    reason: { kind: "new", text: "New request that matches what your scheduling app supports." },
    requirements: [
      { need: "a flat price for all channels", short: "Flat price", fit: "supported", evidence: pricing("Plans are priced per workspace") },
      { need: "five channels", short: "Five channels", fit: "supported", evidence: pricing("Pro plan connects up to 20 accounts") },
      { need: "a monthly plan", short: "Monthly plan", fit: "supported", evidence: pricing("Every plan is billed monthly") },
      { need: "Bluesky (a bonus)", short: "Bluesky", fit: "unsupported", must: false, evidence: facts("Bluesky is unavailable"), reason: "The buyer would like Bluesky support, which your product does not offer." },
    ],
    replies: { kind: "open" },
    post: [
      "We post to five channels and pay for each one. Looking for something with a flat price. Bluesky support would be a bonus.",
    ],
    view: "new",
  },
  {
    id: "c4",
    illustrative: true,
    metrics: { minutes: 1440, reactions: 41, responses: 16 },
    productId: "product-a",
    title: "Ask HN: What do small agencies use to schedule posts in several languages?",
    platform: "Hacker News",
    community: "Ask HN",
    author: "mehrsprachig",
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
    illustrative: true,
    metrics: { minutes: 46080, reactions: 2, responses: 3 },
    productId: "product-a",
    title: "Recommend a scheduling API with webhooks for our app",
    platform: "Bluesky",
    community: "Bluesky",
    author: "@devon-k.bsky.social",
    url: "https://bsky.app/profile/devon-k.bsky.social/post/example6",
    activity: "active",
    activityFact: "New reply today",
    reason: { kind: "new", text: "New request about a scheduling API." },
    requirements: [
      { need: "a public API", short: "Public API", fit: "supported", evidence: facts("REST API on all plans") },
      { need: "webhooks on publish", short: "Webhooks", fit: "unknown" },
    ],
    replies: { kind: "unknown", reason: "We couldn't confirm that this post still accepts replies." },
    post: ["We need to schedule posts from our own app. A REST API is a must; webhooks when a post goes out would save us polling."],
    view: "new",
  },
  {
    id: "c7",
    illustrative: true,
    metrics: { minutes: 17280, reactions: 8, responses: 6 },
    productId: "product-a",
    title: "How do you handle last-minute edits after a client approves a post?",
    platform: "X",
    community: "X",
    author: "@agency_ops",
    url: "https://x.com/agency_ops/status/0000000000",
    post: ["Our agency needs a shared calendar. Should an edit reopen the approval request or simply notify the client?"],
    lang: "en",
    reason: { kind: "new", text: "Agency looking for approval workflows." },
    activity: "active",
    activityFact: "6 replies",
    replies: { kind: "open" },
    view: "new",
  },
  {
    id: "c5",
    illustrative: true,
    metrics: { minutes: 8640, reactions: 9, responses: 12 },
    productId: "product-a",
    title: "Tool for getting client approval on posts?",
    platform: "Reddit",
    community: "r/agency",
    author: "u/two_desks",
    url: "https://www.reddit.com/r/agency/comments/example5",
    activity: "closed",
    activityFact: "Replies closed 2 days ago",
    reason: { kind: "changed", text: "Replies are closed." },
    requirements: [{ need: "client approval", short: "Client approval", fit: "supported", evidence: facts("Client approval links") }],
    replies: { kind: "closed", reason: "Replies are closed on this discussion." },
    post: ["How do you get clients to approve posts without a 40-message email thread?"],
    view: "new",
  },
  {
    id: "h1",
    illustrative: true,
    metrics: { minutes: 7200, reactions: 13, responses: 5 },
    productId: "product-a",
    title: "Looking for a calm social scheduler for a solo consultant",
    platform: "Reddit",
    community: "r/consulting",
    author: "u/solo_mira",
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
    illustrative: true,
    metrics: { minutes: 10080, reactions: 1, responses: 4 },
    productId: "product-a",
    title: "Free scheduler for one Instagram account",
    platform: "Reddit",
    community: "r/Instagram",
    author: "u/plantshop",
    url: "https://www.reddit.com/r/Instagram/comments/example8",
    activity: "closed",
    activityFact: "Buyer chose a tool on day 2",
    reason: { kind: "new", text: "Closed quietly." },
    requirements: [{ need: "a free plan", short: "Free plan", fit: "unsupported", must: true, evidence: pricing("No free plan"), reason: "Asks for a free plan; you have paid plans only." }],
    replies: { kind: "closed", reason: "The buyer chose another tool." },
    post: ["Need something free for one account, just scheduling."],
    view: "done",
    outcome: { kind: "closed", reason: "Buyer chose another tool on day 2" },
  },
  {
    id: "b1",
    illustrative: true,
    metrics: { minutes: 40, reactions: 7, responses: 11 },
    productId: "product-b",
    title: "Help desk with a shared inbox for three agents",
    platform: "Reddit",
    community: "r/CustomerSuccess",
    author: "u/supportlead",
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
  { source: "Reddit (illustrative)", state: "Checked", when: "Today 10:42" },
  { source: "Hacker News (Ask HN)", state: "Couldn't check", when: "Last success yesterday 16:20" },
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
