import { useEffect, useState } from "react";
import { defaultScenario, type Scenario, type Tab } from "./fixtures";

/*
 * The reference screen keeps everything that matters for Back and reload in
 * the URL hash: product, tab, selected conversation and the demo scenario.
 * #/app/discover?product=product-a&tab=review&c=c1&queue=ready
 */
export interface Route extends Scenario {
  product: string;
  tab: Tab;
  c?: string;
  /** Storage namespace, so side-by-side previews do not share drafts. */
  ns: string;
}

const tabs: Tab[] = ["review", "saved", "history"];

export function parseRoute(hash = location.hash): Route {
  const q = new URLSearchParams(hash.split("?")[1] ?? "");
  const pick = <T extends string>(name: string, fallback: T) => (q.get(name) as T) || fallback;
  const tab = pick<Tab>("tab", "review");
  return {
    product: pick("product", "product-a"),
    tab: tabs.includes(tab) ? tab : "review",
    c: q.get("c") || undefined,
    ns: pick("ns", "main"),
    queue: pick("queue", defaultScenario.queue),
    post: pick("post", defaultScenario.post),
    generate: pick("generate", defaultScenario.generate),
    check: pick("check", defaultScenario.check),
    seed: pick("seed", defaultScenario.seed),
  };
}

export function hrefFor(route: Route, patch: Partial<Route> = {}): string {
  const next = { ...route, ...patch };
  const q = new URLSearchParams();
  q.set("product", next.product);
  q.set("tab", next.tab);
  if (next.c) q.set("c", next.c);
  if (next.ns !== "main") q.set("ns", next.ns);
  for (const k of ["queue", "post", "generate", "check", "seed"] as const) {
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
