import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";

export const recent = (c: Conversation) => c.metrics.minutes < 1440;

export function Match({ c }: { c: Conversation }) {
  const score = c.metrics.match;
  return <Hint className="metric match"
    text={`Illustrative ${score}% relevance to this project. It does not predict a reply or sale.`}>
    <span>{score}% relevant</span>
    <span className="match-track" aria-hidden="true"><span style={{ width: score + "%" }} /></span>
  </Hint>;
}

export function PostMetrics({ c }: { c: Conversation }) {
  const m = c.metrics;
  return <>
    <Hint className="metric intent" text={`What the author is asking for, inferred from the post on ${c.community}.`}>{m.intent}</Hint>
    {m.own && <Hint className="metric" text="Posted by this project's example account.">By you</Hint>}
    {recent(c) && <Hint className="metric" text="Posted within the last 24 hours.">Under 24h</Hint>}
    <Hint className="metric" text={`Example engagement on ${c.platform}.`}>
      {m.votes} {m.votes === 1 ? "vote" : "votes"} / {m.comments} {m.comments === 1 ? "comment" : "comments"}
    </Hint>
  </>;
}
