import { useEffect, useState } from "react";
import { defaultScenario, type Scenario, type View } from "./fixtures";

/*
 * The reference screen keeps the product, the view and the demo scenario in
 * the URL hash: #/app/discover?product=product-a&view=new&queue=ready
 * `open` names a post whose editor starts open (used by the catalog previews).
 */
export interface Route extends Scenario {
  product: string;
  view: View;
  open?: string;
  /** Storage namespace, so side-by-side previews do not share drafts. */
  ns: string;
}

const views: View[] = ["new", "saved", "done"];

export function parseRoute(hash = location.hash): Route {
  const q = new URLSearchParams(hash.split("?")[1] ?? "");
  const pick = <T extends string>(name: string, fallback: T) => (q.get(name) as T) || fallback;
  const view = pick<View>("view", "new");
  return {
    product: pick("product", "product-a"),
    view: views.includes(view) ? view : "new",
    open: q.get("open") || undefined,
    ns: pick("ns", "main"),
    queue: pick("queue", defaultScenario.queue),
    generate: pick("generate", defaultScenario.generate),
    seed: pick("seed", defaultScenario.seed),
  };
}

export function hrefFor(route: Route, patch: Partial<Route> = {}): string {
  const next = { ...route, ...patch };
  const q = new URLSearchParams();
  q.set("product", next.product);
  q.set("view", next.view);
  if (next.open) q.set("open", next.open);
  if (next.ns !== "main") q.set("ns", next.ns);
  for (const k of ["queue", "generate", "seed"] as const) {
    if (next[k] !== defaultScenario[k]) q.set(k, next[k]);
  }
  const theme = new URLSearchParams(location.hash.split("?")[1] ?? "").get("theme");
  if (theme) q.set("theme", theme);
  return `#/app/discover?${q.toString()}`;
}

export function go(route: Route, patch: Partial<Route>, { replace = false } = {}) {
  const href = hrefFor(route, patch);
  if (replace) history.replaceState(history.state, "", href);
  else history.pushState(null, "", href);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

export function useRoute(): Route {
  const [route, setRoute] = useState(parseRoute);
  useEffect(() => {
    const on = () => setRoute(parseRoute());
    window.addEventListener("hashchange", on);
    window.addEventListener("popstate", on);
    return () => {
      window.removeEventListener("hashchange", on);
      window.removeEventListener("popstate", on);
    };
  }, []);
  return route;
}

export function useMedia(query: string) {
  const [match, setMatch] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const m = matchMedia(query);
    const on = () => setMatch(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [query]);
  return match;
}
