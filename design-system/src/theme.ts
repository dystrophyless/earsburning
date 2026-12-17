export type ThemeChoice = "light" | "dark" | "system";
const KEY = "eb-ds:theme";

export function readTheme(): ThemeChoice {
  const fromUrl = new URLSearchParams(location.hash.split("?")[1] ?? "").get("theme");
  const v = fromUrl ?? localStorage.getItem(KEY);
  return v === "light" || v === "dark" ? v : "system";
}

export function applyTheme(choice: ThemeChoice, persist = false) {
  const dark = choice === "dark" || (choice === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  if (persist) localStorage.setItem(KEY, choice);
}
