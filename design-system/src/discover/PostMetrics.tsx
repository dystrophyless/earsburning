import { Icon } from "../ui";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";

export const recent = (c: Conversation) => c.metrics.minutes < 1440;
export const ranked = (c: Conversation) => c.metrics.rank !== undefined;

export function Match({ c }: { c: Conversation }) {
  const score = c.metrics.match;
  return <Hint className={"metric match " + (score >= 85 ? "positive" : "")}
    text={`Illustrative ${score}% relevance to this project. It does not predict a reply or sale.`}>
    <Icon name="target" />{score}% Match
  </Hint>;
}

export function PostMetrics({ c }: { c: Conversation }) {
  const m = c.metrics;
  return <>
    {m.own && <Hint className="metric" text="Posted by this project’s example account."><Icon name="account" />Own account</Hint>}
    {recent(c) && <Hint className="metric fresh" text="Posted within the last 24 hours."><Icon name="flame" />Recent Post</Hint>}
    {ranked(c) && <Hint className="metric positive" text="This example appears among the first ten Google results for a relevant search."><Icon name="globe" />Top-Ranked</Hint>}
    <Hint className="metric" text={`${m.votes} votes and ${m.comments} comments on ${c.platform} in this example.`}>
      <Icon name="vote" />{m.votes} <Icon name="comment" />{m.comments}
    </Hint>
    {m.rank !== undefined && <Hint className="metric" text="Example Google position for a search related to your project."><Icon name="award" />Google: #{m.rank}</Hint>}
    {m.traffic && <Hint className="metric" text="Illustrative monthly visits from organic search to this thread."><Icon name="traffic" />~{m.traffic} visits/mo</Hint>}
    {!ranked(c) && <Hint className="metric intent" text={`What the author is asking for, inferred from the post on ${c.community}.`}><Icon name="tag" />{m.intent}</Hint>}
  </>;
}
