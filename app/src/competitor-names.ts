/**
 * Competitor name rules for onboarding. They apply the same checks as
 * `signals.clean_names` in discover/signals.py, so a list accepted here is
 * never rejected or thinned out by the server or Brand Signals.
 * Plain types only: Node 22.18+ imports this file with type stripping.
 */

/** Mirrors NAME_MAX in discover/signals.py. */
export const COMPETITOR_NAME_MAX = 80;
/** Mirrors MAX_COMPETITORS in discover/signals.py. */
export const COMPETITORS_MAX = 15;

// Exactly the characters Python's str.split() treats as whitespace (not JavaScript's \s).
const SPACES = new Set<string>([
  "\t", "\n", "\v", "\f", "\r", "\x1c", "\x1d", "\x1e", "\x1f", " ", "\x85", "\xa0", "\u1680",
  "\u2000", "\u2001", "\u2002", "\u2003", "\u2004", "\u2005", "\u2006", "\u2007", "\u2008", "\u2009", "\u200a",
  "\u2028", "\u2029", "\u202f", "\u205f", "\u3000",
]);

/** Trim and collapse whitespace runs to one space, like " ".join(text.split()). */
export function tidyName(text: string): string {
  const words: string[] = [];
  let word = "";
  for (const ch of text) {
    if (SPACES.has(ch)) {
      if (word) words.push(word);
      word = "";
    } else {
      word += ch;
    }
  }
  if (word) words.push(word);
  return words.join(" ");
}

/**
 * Case-insensitive comparison key. Two names that Python casefold() treats as equal
 * always give the same key; a few rare pairs may be stricter (e.g. dotless i and i).
 */
export function foldName(text: string): string {
  return tidyName(text).toLowerCase().toUpperCase().toLowerCase();
}

/** Length in code points, like Python len(). */
export function nameLength(text: string): number {
  return Array.from(text).length;
}

/** The first rule a typed name breaks, or null when it can be added. `selected` holds the chosen names. */
export function competitorNameError(raw: string, product: string, selected: readonly string[]): string | null {
  const name = tidyName(raw);
  const key = foldName(name);
  if (!name) return "Enter a competitor name.";
  if (nameLength(name) > COMPETITOR_NAME_MAX) return `Use at most ${COMPETITOR_NAME_MAX} characters.`;
  if (key === foldName(product)) return "That's your product. Enter a competitor's name.";
  if (selected.some((c) => foldName(c) === key)) return `${name} is already selected.`;
  if (selected.length >= COMPETITORS_MAX) return `You can track at most ${COMPETITORS_MAX} competitors. Remove one to add another.`;
  return null;
}
