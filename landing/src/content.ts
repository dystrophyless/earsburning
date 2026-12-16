import tierTable from "./tiers.json";

export type TierSlug = "starter" | "pro" | "business";
export interface Tier {
  name: string;
  price: number;
  scope: string[];
}

// One authoritative tier table, shared with landing/server.py (eng-review 2.2).
export const TIERS = tierTable as Record<TierSlug, Tier>;
export const TIER_SLUGS = Object.keys(TIERS) as TierSlug[];

export const priceLabel = (tier: Tier) => `$${tier.price}/month`;

// Personal link id, syntax as checked by landing/server.py (P_PATTERN).
export const PARTICIPANT_PATTERN = /^[A-Za-z0-9_-]{8,64}$/;
export const withParticipant = (path: string, participant?: string) =>
  participant ? `${path}?p=${encodeURIComponent(participant)}` : path;

export const DISCLOSURE = "Early access is planned. Nothing is charged.";

export const LINKS = {
  study: "https://github.com/dystrophyless/earsburning/blob/3377b06b3e80001e227767bf27d72bdec74263d2/docs/product/publishing-alerts/README.md",
  evidence:
    "https://github.com/dystrophyless/earsburning/blob/3377b06b3e80001e227767bf27d72bdec74263d2/docs/product/publishing-alerts/README.md#product-evidence",
  originalPost:
    "https://www.reddit.com/r/digital_marketing/comments/1y9544m/reasonably_priced_social_media_scheduling_platform/",
  replay:
    "https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md",
  promptC:
    "https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/protocol.md#ce--replay-daily-at-0900-utc",
};

export const PREPARED_EXAMPLE =
  "I make Post Bridge, so I’m biased. Five venues on three networks is 15 accounts, which our $39/month plan covers. How many posts per venue do you plan each week? That tells you whether it fits before you spend anything.";
