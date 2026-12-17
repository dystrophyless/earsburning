import { ArrowUp, Gauge, MessageCircle } from "lucide-react";
import { Icon } from "../ui/Icon";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";

export const day = 24 * 60;

export function ageLabel(minutes: number) {
  const [value, unit] = minutes < 60 ? [minutes, "minute"] :
    minutes < day ? [Math.floor(minutes / 60), "hour"] : [Math.floor(minutes / day), "day"];
  return `${value} ${unit}${value === 1 ? "" : "s"} ago`;
}

export function matchBand(score: number) {
  const band = score > 80 ? "strong" : score >= 70 ? "good" : score >= 50 ? "moderate" : "weak";
  const label = { strong: "Strong match", good: "Good match", moderate: "Moderate match", weak: "Weak match" }[band];
  return { band, label };
}

export function Match({ c }: { c: Conversation }) {
  const score = c.metrics.match;
  const { band, label } = matchBand(score);
  return <Hint className={`metric match match-${band}`}
    text={`${label}. This example measures relevance to your project. It does not predict a reply or sale.`}>
    <Gauge size={16} strokeWidth={1.75} aria-hidden="true" />{score}% match
  </Hint>;
}

export function PostMetrics({ c }: { c: Conversation }) {
  const { minutes, reactions, responses } = c.metrics;
  const social = c.platform !== "Reddit" && c.platform !== "Hacker News";
  const reaction = social ? "like" : c.platform === "Reddit" ? "vote" : "point";
  const response = social ? (responses === 1 ? "reply" : "replies") : (responses === 1 ? "comment" : "comments");
  const counts = `${reactions} ${reaction}${reactions === 1 ? "" : "s"} and ${responses} ${response}`;
  return <>
    {minutes < day && <Hint className="metric recent" text="Posted within the last 24 hours."><Icon name="clock" />Recent post</Hint>}
    {reactions + responses >= 50 && <Hint className="metric popular" text="At least 50 reactions and responses combined in this example."><Icon name="popular" />Popular</Hint>}
    <Hint className="metric engagement" text={`${counts} on ${c.platform} (illustrative).`}>
      <span className="visually-hidden">{counts}</span>
      <span aria-hidden="true">{social ? <Icon name="like" /> : <ArrowUp size={16} />}{reactions}</span>
      <span aria-hidden="true"><MessageCircle size={14} />{responses}</span>
    </Hint>
  </>;
}
