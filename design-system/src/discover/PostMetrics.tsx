import { ArrowUp, Gauge, MessageCircle } from "lucide-react";
import { Icon } from "../ui/Icon";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";
import { fitHint, fitOf, matchLabel } from "./fit";
import { platformName } from "./platforms";

export const day = 24 * 60;

export function ageLabel(minutes: number) {
  const [value, unit] = minutes < 60 ? [minutes, "minute"] :
    minutes < day ? [Math.floor(minutes / 60), "hour"] : [Math.floor(minutes / day), "day"];
  return `${value} ${unit}${value === 1 ? "" : "s"} ago`;
}

export { matchBand } from "./fit";

export function Match({ c }: { c: Pick<Conversation, "match" | "requirements" | "illustrative"> }) {
  const match = fitOf(c);
  const hint = fitHint(match) + (c.illustrative ? " Illustrative example." : "");
  return <Hint className={`metric match match-${match.band ?? "unchecked"}`} text={hint}>
    <Gauge size={16} strokeWidth={1.75} aria-hidden="true" />{matchLabel(match)}
  </Hint>;
}

export function PostMetrics({ c }: { c: Pick<Conversation, "metrics" | "platform" | "illustrative"> }) {
  const { minutes, reactions, responses } = c.metrics;
  const note = c.illustrative ? " in this example" : "";
  const counted = reactions !== undefined && responses !== undefined;
  const name = platformName(c.platform);
  const social = name === "Threads" || name === "Bluesky" || name === "X";
  const reaction = social ? "like" : name === "Reddit" || name === "Stack Exchange" || name === "Lemmy" ? "vote" : "point";
  const response = social ? (responses === 1 ? "reply" : "replies") : (responses === 1 ? "comment" : "comments");
  if (!counted) return <>{minutes < day && <Hint className="metric recent" text="Posted within the last 24 hours."><Icon name="clock" />Recent post</Hint>}</>;
  const counts = `${reactions} ${reaction}${reactions === 1 ? "" : "s"} and ${responses} ${response}`;
  return <>
    {minutes < day && <Hint className="metric recent" text="Posted within the last 24 hours."><Icon name="clock" />Recent post</Hint>}
    {counted && reactions + responses >= 50 && <Hint className="metric popular" text={`At least 50 reactions and responses combined${note}.`}><Icon name="popular" />Popular</Hint>}
    <Hint className="metric engagement" text={`${counts} on ${name}${c.illustrative ? " (illustrative)" : ""}.`}>
      <span className="visually-hidden">{counts}</span>
      <span aria-hidden="true">{social ? <Icon name="like" /> : <ArrowUp size={16} />}{reactions}</span>
      <span aria-hidden="true"><MessageCircle size={14} />{responses}</span>
    </Hint>
  </>;
}
