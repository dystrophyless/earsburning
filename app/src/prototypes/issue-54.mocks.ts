import type { Mood, MentionTotals, ProductSignals, SignalMention } from "../views/BrandSignalsView";

/** Invented sample data. Every number is computed from these posts. */
export const YOU = "Quillcast";
export const RIVALS = ["Buffer", "Typefully", "Hypefury"];
const LAST_MONTH: Record<string, number> = { Quillcast: 5, Buffer: 15, Typefully: 14, Hypefury: 7 };
const ALL_LAST_MONTH = 36;

const SOURCE: Record<string, [string, string]> = {
  h: ["Hacker News", "Hacker News"], s: ["Reddit", "r/SaaS"], m: ["Reddit", "r/socialmedia"], e: ["Reddit", "r/Entrepreneur"],
  i: ["Reddit", "r/indiehackers"], x: ["X", "X"], l: ["LinkedIn", "LinkedIn"], b: ["Bluesky", "Bluesky"], t: ["Threads", "Threads"],
};
const MOOD: Record<string, Mood> = { "+": "positive", "0": "neutral", "-": "negative" };
const NAME: Record<string, string> = { B: "Buffer", T: "Typefully", H: "Hypefury", Q: YOU };

/** product | days ago | hours ago today, or hour | source | mood | points | comments | title | text */
const RAW = `
B|0|2|s|-|64|41|Buffer just doubled our bill. What are small teams using now?|We have three channels and one person posting. The new Buffer price makes no sense for us, and I only need a queue and drafts.
T|0|5|h|0|42|19|Ask HN: Lightweight LinkedIn and X scheduler without per-seat pricing?|We tried Typefully and liked the editor. It gets expensive once a second person needs access.
B|0|7|x|-|18|9|Third time this week Buffer skipped a scheduled post|No error, no email. I found out because a customer asked where the announcement was.
B|0|9|m|0|12|14|Buffer or native scheduling for a two-person agency?|Clients want approvals. Buffer has them on the higher plan, native tools do not have them at all.
Q|0|11|i|+|27|8|Moved my launch posts to Quillcast and stopped dreading Mondays|Drafts sit next to the calendar and that is all I wanted.
T|1|10|x|+|33|6|Typefully works well for threads, wish it handled company pages too|Really like the clean editor. Managing our LinkedIn company page still takes a separate tab.
B|1|13|e|-|51|37|Cancelled Buffer after four years|Support took six days to answer a billing question. I exported everything and left the same evening.
H|1|18|s|0|9|11|Is Hypefury still worth it if you mostly post on LinkedIn?|Everything I read about it is about X. Curious if anyone uses it the other way round.
Q|2|9|m|0|8|5|Anyone tried Quillcast for approvals?|Saw it mentioned next to the big ones. Looking for a first-hand opinion before I ask the team to switch.
B|2|15|l|0|22|7|How we plan a month of posts in Buffer in one hour|A walkthrough of our tags, queues and the Friday review.
T|3|11|b|-|14|10|Typefully analytics have been empty since the update|Numbers show for two days and then disappear. Is it only my account?
Q|3|16|h|+|36|12|Show HN: I compared nine scheduling tools for solo founders|Quillcast had the least setup. Buffer had the most integrations.
B|4|12|s|-|29|22|Buffer free plan now stops at three channels, right?|I had five connected before. Two of them went quiet and I had to guess why.
H|5|14|x|-|17|13|Hypefury reposted an old promo during our outage|Auto-repost is on by default. Please check your settings.
Q|6|10|x|+|11|3|Quillcast's plain text drafts are underrated|No templates shouting at me.
T|6|17|i|+|24|9|What I use to write in public: Typefully and a timer|Twenty minutes each morning, then I close the tab.
B|8|9|m|0|15|18|Buffer, Later or Metricool for a small museum?|We post four times a week and nobody here is a marketer.
Q|9|13|s|0|6|4|Quillcast vs a spreadsheet, honestly|The spreadsheet is free. I still lost a week of posts to it.
H|10|10|e|+|19|6|Hypefury paid for itself in one launch|The scheduled follow-ups under popular posts brought most of our signups.
T|10|15|x|0|7|2|Switching from Typefully to plain notes for a month|An experiment. I will report back.
B|12|8|h|-|88|64|Buffer's new pricing punishes small teams|Per-channel pricing sounds fair until you add up a normal founder's accounts.
B|12|10|s|-|73|58|Buffer price change: what are you moving to?|Ours goes from 18 to 60 dollars a month in January.
B|12|12|x|-|41|20|So long, Buffer|It was good while it was simple.
B|12|14|m|-|35|31|Client asked me to justify the Buffer increase and I couldn't|Nothing changed in what we use.
B|12|18|l|0|28|16|Thoughts on the Buffer pricing discussion|They have to make money too. The announcement could have been clearer.
Q|12|19|s|+|16|7|Alternatives thread: Quillcast deserves a mention|Flat price, small team behind it, answers emails.
T|13|9|s|0|21|17|Typefully as a Buffer replacement?|After the price news I am testing it with two accounts.
B|13|11|e|-|26|19|Exporting from Buffer is harder than it should be|You get a file without the images.
B|13|16|b|0|10|5|List of Buffer alternatives, updated|Added four that people sent me yesterday.
T|14|12|m|+|18|6|Typefully's shared drafts saved our newsletter launch|Two of us edited the same post without a call.
B|15|10|i|+|13|4|Still happy with Buffer, for what it's worth|One channel, simple queue, never failed me.
H|16|15|m|0|5|3|Hypefury alternatives that do carousels?|The rest of it fits us well.
Q|17|9|b|0|4|2|Trying Quillcast this week|Will write up what breaks.
T|17|13|x|+|29|8|Typefully keyboard shortcuts are the best in this category|I have not touched the mouse in days.
B|18|14|s|0|11|9|Does Buffer support first comments on LinkedIn yet?|The help page and the app disagree.
T|19|11|h|0|31|24|Ask HN: How do you schedule posts from Markdown files?|Typefully has an API. Has anyone built on it?
H|20|10|x|+|12|4|Hypefury's evergreen queue is a quiet win|Good posts come back without me thinking about it.
B|20|16|m|0|9|12|Buffer approvals: worth the higher plan?|Three people, two clients.
T|21|9|i|-|15|11|Typefully raised the price of the plan I'm on|Not by much. It would have been nice to hear it from them.
Q|22|12|i|0|7|6|Quillcast or Typefully for a first-time founder?|I write slowly and need somewhere to keep half-finished things.
B|23|10|e|+|20|5|Buffer's calendar view finally makes sense to my co-founder|That alone was worth the setup.
T|23|15|l|0|14|3|Our writing setup: Notion to Typefully|Draft in one place, polish in the other.
H|24|13|s|-|8|10|Hypefury support is slow this month|Four days for a login problem.
B|25|9|x|0|6|2|Buffer has a start page builder?|I only noticed today.
T|26|11|m|+|17|5|Typefully previews look exactly like the real post|No more surprises with line breaks.
B|27|12|h|0|23|15|Self-hosting something like Buffer|Mostly a learning project.
H|27|17|i|0|4|2|Hypefury and LinkedIn carousels, one month in|Works, with a few manual steps.
T|28|10|s|0|10|8|Typefully for a team of five?|We would need roles and a shared calendar.
B|28|14|l|+|19|4|Why our nonprofit stays on Buffer|The discount and the simple reports for our board.
B|29|11|s|0|12|13|Buffer or Hootsuite in 2027?|One of them has to go before the renewal.
`;

export const POSTS: SignalMention[] = RAW.trim().split("\n").map((line, i) => {
  const [b, d, h, src, mood, points, comments, title, excerpt] = line.split("|");
  const day = Number(d);
  const name = NAME[b];
  return {
    id: `p${i}`, title, platform: SOURCE[src][0], community: SOURCE[src][1], url: "https://example.com/thread",
    minutes: day === 0 ? Number(h) * 60 : day * 1440 + (12 - Number(h)) * 60,
    reactions: Number(points), responses: Number(comments),
    matched: [name], about: { [name]: { mood: MOOD[mood], by: "ai", excerpt } },
  };
});

const tally = (moods: Mood[]) => ({
  positive: moods.filter((m) => m === "positive").length,
  neutral: moods.filter((m) => m === "neutral").length,
  negative: moods.filter((m) => m === "negative").length,
});

export interface Data { brand: string; products: ProductSignals[]; allCompetitors: MentionTotals; posts: SignalMention[] }

export function build(posts: SignalMention[] = POSTS, rivals: string[] = RIVALS): Data {
  const names = [YOU, ...rivals];
  const own = names.map((name) => posts.filter((p) => p.matched.includes(name)));
  const total = own.reduce((n, list) => n + list.length, 0);
  const products = names.map((name, i): ProductSignals => ({
    name, own: name === YOU, count: own[i].length, lowerBound: false,
    share: total ? (own[i].length / total) * 100 : 0,
    change: own[i].length - (LAST_MONTH[name] ?? own[i].length),
    moods: tally(own[i].map((p) => p.about[name].mood)),
  }));
  const rivalMoods = posts.flatMap((p) => {
    const first = rivals.find((r) => p.matched.includes(r));
    return first ? [p.about[first].mood] : [];
  });
  return {
    brand: YOU, products, posts,
    allCompetitors: { count: rivalMoods.length, lowerBound: false, change: rivalMoods.length ? rivalMoods.length - ALL_LAST_MONTH : 0, moods: tally(rivalMoods) },
  };
}

/** Hands some posts to another product, renaming them in the text too. */
function rename(p: SignalMention, to: string): SignalMention {
  const from = p.matched[0];
  const about = p.about[from];
  return {
    ...p, title: p.title.replaceAll(from, to), matched: [to],
    about: { [to]: { ...about, excerpt: about.excerpt?.replaceAll(from, to) } },
  };
}

/** Fifteen competitors: nine with mentions and six without. */
export function many(): Data {
  const small = ["Later", "Metricool", "Publer", "Hootsuite", "Postwise", "FeedHive"];
  let n = 0;
  const posts = POSTS.map((p) => {
    if (p.matched[0] === YOU || p.matched[0] === "Hypefury" || n++ % 3) return p;
    return rename(p, small[[0, 1, 2, 0, 3, 1, 4, 0, 5, 1, 2, 3][Math.floor(n / 3) % 12]]);
  });
  return build(posts, [...RIVALS, ...small, "SocialBee", "Sendible", "Zoho Social", "Loomly", "Planable", "Vista Social"]);
}

/** No comparison for one competitor, so none for "All competitors" either. */
export function noChangeForOne(): Data {
  const data = build();
  return {
    ...data,
    products: data.products.map((p) => (p.name === "Buffer" ? { ...p, change: undefined } : p)),
    allCompetitors: { ...data.allCompetitors, change: undefined },
  };
}

export function noChange(): Data {
  const data = build();
  return {
    ...data,
    products: data.products.map((p) => ({ ...p, change: undefined })),
    allCompetitors: { ...data.allCompetitors, change: undefined },
  };
}

export function lowerBound(): Data {
  const data = noChangeForOne();
  return {
    ...data,
    products: data.products.map((p) => (p.name === "Buffer" ? { ...p, lowerBound: true } : p)),
    allCompetitors: { ...data.allCompetitors, lowerBound: true },
  };
}

export const LONG_NAME = "Buffer Social Media Scheduling Suite for Small Marketing Teams";
export function longNames(): Data {
  const data = build(POSTS.map((p) => (p.matched[0] === "Buffer" ? rename(p, LONG_NAME) : p)), [LONG_NAME, "Typefully", "Hypefury"]);
  return { ...data, products: data.products.map((p) => (p.name === LONG_NAME ? { ...p, change: 7 } : p)) };
}

/** Moods estimated from wording, with posts that name two competitors. */
export function estimated(): Data {
  return build(POSTS.map((p) => {
    const name = p.matched[0];
    const both = name === "Typefully" && p.title.includes("Buffer");
    const about = { ...p.about[name], by: "rules" as const };
    return {
      ...p,
      matched: both ? ["Buffer", name] : p.matched,
      about: both ? { Buffer: { ...about, mood: "negative" as const }, [name]: about } : { [name]: about },
    };
  }));
}
