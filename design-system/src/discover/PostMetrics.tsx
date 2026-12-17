import { Icon } from "../ui/Icon";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";

export const recent = (c: Conversation) => c.metrics.minutes < 1440;

export function Match({ c }: { c: Conversation }) {
  const score = c.metrics.match;
  const band = score > 80 ? "strong" : score >= 50 ? "moderate" : "weak";
  const label = { strong: "Strong match", moderate: "Moderate match", weak: "Weak match" }[band];
  return <Hint className={`metric match match-${band}`}
    text={`${label}. This example measures relevance to your project. It does not predict a reply or sale.`}>
    <Icon name="relevance" />{score}% match
  </Hint>;
}

export function PostMetrics({ c }: { c: Conversation }) {
  const m = c.metrics;
  return <>
    <Hint className="metric intent" text={`What the author is asking for, inferred from the post on ${c.community}.`}><Icon name="intent" />{m.intent}</Hint>
    {m.own && <Hint className="metric own" text="Posted by this project's example account."><Icon name="author" />By you</Hint>}
    {recent(c) && <Hint className="metric" text="Posted within the last 24 hours."><Icon name="clock" />Under 24h</Hint>}
    <Hint className="metric" text={`Example engagement on ${c.platform}.`}>
      <Icon name="votes" />{m.votes} {m.votes === 1 ? "vote" : "votes"} / <Icon name="comment" />{m.comments} {m.comments === 1 ? "comment" : "comments"}
    </Hint>
  </>;
}
