export type ThemeChoice = "light" | "dark" | "system";
const KEY = "eb-ds:theme";

const urlTheme = () => new URLSearchParams(location.hash.split("?")[1] ?? "").get("theme");
let lastUrl: string | null = null;
let chosen: ThemeChoice | null = null;

/**
 * The `theme` URL parameter wins only when it is new (at load, or when a link
 * sets a different value). A choice the user made in this session is never
 * overridden by a parameter that links merely carry along.
 */
export function readTheme(): ThemeChoice {
  const fromUrl = urlTheme();
  const changed = fromUrl !== lastUrl;
  lastUrl = fromUrl;
  const v = fromUrl && (changed || !chosen) ? fromUrl : chosen ?? localStorage.getItem(KEY);
  if (fromUrl && changed) chosen = null;
  return v === "light" || v === "dark" ? v : "system";
}

export function applyTheme(choice: ThemeChoice, persist = false) {
  const dark = choice === "dark" || (choice === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  if (persist) { localStorage.setItem(KEY, choice); chosen = choice; }
}
