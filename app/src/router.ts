import { useEffect, useState } from "react";

/* Client routes; the server returns index.html for each (discover/__main__.py ROUTES). */
export type Path = "/" | "/login" | "/signup" | "/verify" | "/onboarding" | "/feed" | "/signals" | "/product" | "/billing" | "/billing/plans" | "/settings";
export const paths: readonly Path[] = ["/", "/login", "/signup", "/verify", "/onboarding", "/feed", "/signals", "/product", "/billing", "/billing/plans", "/settings"];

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

export function navigate(to: Path, { replace = false, force = false } = {}) {
  if (to === location.pathname) return;
  if (!force && guard?.(to)) return;
  if (replace) history.replaceState(null, "", to);
  else history.pushState(null, "", to);
  window.dispatchEvent(new Event(EVENT));
}

export function usePath(): Path {
  const [path, setPath] = useState(currentPath);
  useEffect(() => {
    const on = () => setPath(currentPath());
    window.addEventListener("popstate", on);
    window.addEventListener(EVENT, on);
    return () => {
      window.removeEventListener("popstate", on);
      window.removeEventListener(EVENT, on);
    };
  }, []);
  return path;
}

/** Follow an in-app link without a page load; modified clicks keep the browser's behaviour. */
export function followLink(event: { button: number; metaKey: boolean; ctrlKey: boolean; shiftKey: boolean; altKey: boolean; preventDefault: () => void }, to: string) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (!paths.includes(to as Path)) return;
  event.preventDefault();
  navigate(to as Path);
}
