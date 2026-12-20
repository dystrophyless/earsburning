import { ArrowUp, Gauge, MessageCircle } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";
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

function MatchHint({ text, children, className }: { text: string; children: ReactNode; className: string }) {
  const id = useId();
  const [point, setPoint] = useState<{left: number; top: number; transform: string}>();
  const show = (node: HTMLElement) => {
    const r = node.getBoundingClientRect();
    setPoint({ left: Math.max(128, Math.min(innerWidth - 128, r.left + r.width / 2)), top: r.top > 152 ? r.top - 8 : r.bottom + 8, transform: r.top > 152 ? 'translate(-50%, -100%)' : 'translateX(-50%)' });
  };
  useEffect(() => {
    if (!point) return;
    const hide = () => setPoint(undefined);
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") hide(); };
    window.addEventListener("scroll", hide, true);
    window.addEventListener("keydown", escape);
    return () => { window.removeEventListener("scroll", hide, true); window.removeEventListener("keydown", escape); };
  }, [point]);
  return <span className={"hint " + className} tabIndex={0} aria-describedby={id}
    onMouseEnter={e => show(e.currentTarget)} onFocus={e => show(e.currentTarget)}
    onMouseLeave={() => setPoint(undefined)} onBlur={() => setPoint(undefined)}>
    {children}
    <span id={id} hidden={!point} role="tooltip" style={point}>{text}</span>
  </span>;
}

export function Match({ c }: { c: Pick<Conversation, "match" | "requirements" | "illustrative"> }) {
  const match = fitOf(c);
  const hint = fitHint(match) + (c.illustrative ? " Illustrative example." : "");
  return <MatchHint className={`metric match match-${match.band ?? "unchecked"}`} text={hint}>
    <Gauge size={16} strokeWidth={1.75} aria-hidden="true" />{matchLabel(match)}
  </MatchHint>;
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
