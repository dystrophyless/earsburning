import { HugeiconsIcon } from "@hugeicons/react";
import { BlueskyIcon, GlobeIcon, NewTwitterIcon } from "@hugeicons/core-free-icons";

const socialMarks = { Bluesky: BlueskyIcon, X: NewTwitterIcon };

/*
 * Official platform marks from Simple Icons 16.41.0 (CC0 1.0), used only to
 * name the source of a post. Hacker News uses the Y Combinator mark it shows
 * as its own icon. Threads uses its official mark in the text colour, as the
 * brand is black on light and white on dark. Bluesky and X use Hugeicons.
 */
const marks: Record<string, { key: string; color: string; d: string }> = {
  "Reddit": { key: "reddit", color: "#FF4500", d: "M12 0C5.373 0 0 5.373 0 12c0 3.314 1.343 6.314 3.515 8.485l-2.286 2.286C.775 23.225 1.097 24 1.738 24H12c6.627 0 12-5.373 12-12S18.627 0 12 0Zm4.388 3.199c1.104 0 1.999.895 1.999 1.999 0 1.105-.895 2-1.999 2-.946 0-1.739-.657-1.947-1.539v.002c-1.147.162-2.032 1.15-2.032 2.341v.007c1.776.067 3.4.567 4.686 1.363.473-.363 1.064-.58 1.707-.58 1.547 0 2.802 1.254 2.802 2.802 0 1.117-.655 2.081-1.601 2.531-.088 3.256-3.637 5.876-7.997 5.876-4.361 0-7.905-2.617-7.998-5.87-.954-.447-1.614-1.415-1.614-2.538 0-1.548 1.255-2.802 2.803-2.802.645 0 1.239.218 1.712.585 1.275-.79 2.881-1.291 4.64-1.365v-.01c0-1.663 1.263-3.034 2.88-3.207.188-.911.993-1.595 1.959-1.595Zm-8.085 8.376c-.784 0-1.459.78-1.506 1.797-.047 1.016.64 1.429 1.426 1.429.786 0 1.371-.369 1.418-1.385.047-1.017-.553-1.841-1.338-1.841Zm7.406 0c-.786 0-1.385.824-1.338 1.841.047 1.017.634 1.385 1.418 1.385.785 0 1.473-.413 1.426-1.429-.046-1.017-.721-1.797-1.506-1.797Zm-3.703 4.013c-.974 0-1.907.048-2.77.135-.147.015-.241.168-.183.305.483 1.154 1.622 1.964 2.953 1.964 1.33 0 2.47-.81 2.953-1.964.057-.137-.037-.29-.184-.305-.863-.087-1.795-.135-2.769-.135Z" },
  "Threads": { key: "threads", color: "currentColor", d: "M18.263 11.097c-.03-3.486-1.92-5.586-5.111-5.586-2.13 0-3.922.963-4.863 2.499l2.062 1.438c.535-.843 1.272-1.543 2.628-1.543 1.528 0 2.318.85 2.544 2.431a15 15 0 0 0-2.236-.173c-4.125 0-6.068 1.867-6.068 4.336s1.943 3.99 4.804 3.99c3.139 0 5.013-2.115 5.781-4.735.798.361 1.348 1.204 1.348 2.47 0 3.387-3.907 5.232-7.22 5.232-4.885 0-8.077-3.207-8.077-8.424 0-6.392 4.223-10.487 9.9-10.487 3.808 0 5.69 1.671 6.97 3.914l2.108-1.475C21.44 2.078 18.331 0 13.663 0 6.227 0 1.168 5.277 1.168 12.934c0 7 4.953 11.066 10.856 11.066 4.878 0 9.809-2.846 9.809-7.716 0-2.545-1.46-4.231-3.569-5.187m-6.33 4.855c-1.077 0-2.026-.512-2.026-1.453 0-1.483 1.822-1.934 3.606-1.934.678 0 1.34.045 1.927.173-.422 1.927-1.671 3.215-3.508 3.214Z" },
  "Hacker News": { key: "hn", color: "#F0652F", d: "M0 24V0h24v24H0zM6.951 5.896l4.112 7.708v5.064h1.583v-4.972l4.148-7.799h-1.749l-2.457 4.875c-.372.745-.688 1.434-.688 1.434s-.297-.708-.651-1.434L8.831 5.896h-1.88z" },
};

const aliases: Record<string, string> = {
  reddit: "Reddit", "hacker news": "Hacker News", hackernews: "Hacker News", hn: "Hacker News",
  threads: "Threads", bluesky: "Bluesky", x: "X", twitter: "X",
  stackexchange: "Stack Exchange", "stack exchange": "Stack Exchange", stackoverflow: "Stack Exchange", lemmy: "Lemmy",
};

/** The display name for a platform as the API or the fixtures spell it, e.g. "reddit" → "Reddit". */
export function platformName(platform: string): string {
  return aliases[platform.trim().toLowerCase()] ?? platform;
}

/**
 * A 16 px platform logo before the source name; decorative, the name follows
 * as text. Accepts API spellings ("reddit", "x", "stackexchange"). Platforms
 * without an approved mark (Stack Exchange, Lemmy, anything new) get a
 * neutral globe.
 */
export function PlatformLogo({ platform: raw }: { platform: string }) {
  const platform = platformName(raw);
  if (Object.hasOwn(socialMarks, platform)) {
    return <HugeiconsIcon className="platform-logo social-mark" icon={socialMarks[platform as keyof typeof socialMarks]}
      size={16} strokeWidth={1.5} aria-hidden="true" focusable="false" />;
  }
  const m = marks[platform];
  if (!m) return <HugeiconsIcon className="platform-logo platform-unknown" icon={GlobeIcon} size={16} strokeWidth={1.5} aria-hidden="true" focusable="false" />;
  return (
    <svg className={`platform-logo platform-${m.key}`} viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false" style={{ color: m.color }}>
      <path fill="currentColor" d={m.d} />
    </svg>
  );
}
