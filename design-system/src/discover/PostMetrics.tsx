import { ArrowUp, Gauge, MessageCircle } from "lucide-react";
import { Icon } from "../ui/Icon";
import { Hint } from "../ui/ChoiceMenu";
import type { Conversation } from "./fixtures";
import { fitHint, fitOf } from "./fit";
import { platformName } from "./platforms";

export const day = 24 * 60;

export function ageLabel(minutes: number) {
  const [value, unit] = minutes < 60 ? [minutes, "minute"] :
    minutes < day ? [Math.floor(minutes / 60), "hour"] : [Math.floor(minutes / day), "day"];
  return `${value} ${unit}${value === 1 ? "" : "s"} ago`;
}

export { matchBand } from "./fit";

/**
 * "N% match": the share of the buyer's requirements your product facts
 * confirm, capped at Weak when one does not fit. The tooltip gives the main
 * reason. Before the fit check runs the badge says so in neutral colours.
 */
export function Match({ c }: { c: Pick<Conversation, "requirements" | "illustrative"> }) {
  const fit = fitOf(c.requirements);
  const hint = fitHint(fit) + (c.illustrative ? " Illustrative example." : "");
  if (fit.kind !== "scored") {
    return <Hint className="metric match match-unchecked" text={hint}>
      <Gauge size={16} strokeWidth={1.75} aria-hidden="true" />{fit.kind === "unchecked" ? "Not checked yet" : "No requirements"}
    </Hint>;
  }
  return <Hint className={`metric match match-${fit.band}`} text={hint}>
    <Gauge size={16} strokeWidth={1.75} aria-hidden="true" />{fit.score}% match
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
