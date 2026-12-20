import { useSyncExternalStore } from "react";

/* Client routes; the server returns index.html for each (discover/__main__.py ROUTES). */
export type Path = "/" | "/login" | "/signup" | "/verify" | "/onboarding" | "/feed" | "/feed/drafts" | "/signals" | "/product" | "/billing" | "/billing/plans" | "/settings";
export const paths: readonly Path[] = ["/", "/login", "/signup", "/verify", "/onboarding", "/feed", "/feed/drafts", "/signals", "/product", "/billing", "/billing/plans", "/settings"];
type Route = Path | `${Path}?${string}`;

const EVENT = "eb:navigate";

/** Returns true to stop an in-app navigation, e.g. to ask about unsaved edits first. */
type LeaveGuard = (to: Path) => boolean;
let guard: LeaveGuard | null = null;

/** Install a guard for in-app links while a screen has unsaved edits; pass null to remove it. */
export function setLeaveGuard(next: LeaveGuard | null) {
  guard = next;
}

export function currentPath(): Path {
  const p = location.pathname as Path;
  return paths.includes(p) ? p : "/";
}

export function navigate(to: Route, { replace = false, force = false } = {}) {
  if (to === location.pathname + location.search) return;
  const path = to.split("?", 1)[0] as Path;
  if (!force && guard?.(path)) return;
  if (replace) history.replaceState(null, "", to);
  else history.pushState(null, "", to);
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(on: () => void) {
  window.addEventListener("popstate", on);
  window.addEventListener(EVENT, on);
  return () => {
    window.removeEventListener("popstate", on);
    window.removeEventListener(EVENT, on);
  };
}

export function usePath(): Path {
  return useSyncExternalStore(subscribe, currentPath);
}

export function useSearch(): string {
  return useSyncExternalStore(subscribe, () => location.search);
}

/** Follow an in-app link without a page load; modified clicks keep the browser's behaviour. */
export function followLink(event: { button: number; metaKey: boolean; ctrlKey: boolean; shiftKey: boolean; altKey: boolean; preventDefault: () => void }, to: string) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (!paths.includes(to.split("?", 1)[0] as Path)) return;
  event.preventDefault();
  navigate(to as Route);
}
