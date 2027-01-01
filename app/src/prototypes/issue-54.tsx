import { useLayoutEffect, useState, type ComponentProps, type MouseEvent } from "react";
import { AppShell, FeedbackProvider } from "@ds";
import { applyTheme, type ThemeChoice } from "@ds/theme";
import { BrandSignalsView, type BrandSignalsViewProps } from "../views/BrandSignalsView";
import { build, estimated, longNames, lowerBound, many, noChange, noChangeForOne, POSTS, YOU } from "./issue-54.mocks";
import type { PrototypeModule } from "./types";

type ViewProps = ComponentProps<typeof BrandSignalsView>;
const nothing = () => {};
const ready = (data = build(), more: Partial<ViewProps> = {}): ViewProps =>
  ({ status: "ready", ...data, onRetry: nothing, onManageCompetitors: nothing, ...more }) as BrandSignalsViewProps;

function Screen({ view, theme }: { view: ViewProps; theme: ThemeChoice }) {
  const [current, setCurrent] = useState(view);
  useLayoutEffect(() => {
    applyTheme(theme);
    return () => applyTheme("light");
  }, [theme]);
  // Links stay inside the prototype.
  const stay = (e: MouseEvent) => { if ((e.target as Element).closest("a")) e.preventDefault(); };
  return (
    <FeedbackProvider>
      <div onClickCapture={stay}>
        <AppShell current="signals" products={[{ id: "p", name: YOU }]} account={{ email: "founder@example.com" }}>
          <BrandSignalsView {...current} onRetry={() => setCurrent(ready())} />
        </AppShell>
      </div>
    </FeedbackProvider>
  );
}

const views: Record<string, () => ViewProps> = {
  default: () => ready(),
  loading: () => ({ status: "loading", onRetry: nothing }),
  empty: () => ready(build([])),
  error: () => ({ status: "error", onRetry: nothing }),
  unavailable: () => ({ status: "unavailable", onRetry: nothing, onManageCompetitors: nothing }),
  stale: () => ready(build(), { status: "ready", stale: true }),
  "no-product": () => ({ status: "no-product", onRetry: nothing }),
  "no-competitors": () => ready(build(POSTS, [])),
  you: () => ready(build(), { initialSelection: { product: YOU, mood: "all" } }),
  "mood-filter": () => ready(build(), { initialSelection: { product: "Typefully", mood: "negative" } }),
  "mood-empty": () => ready(build(), { initialSelection: { product: YOU, mood: "negative" } }),
  zero: () => ready(build(POSTS.filter((p) => p.matched[0] !== YOU)), { initialSelection: { product: YOU, mood: "all" } }),
  "no-change": () => ready(noChange()),
  "no-change-one": () => ready(noChangeForOne(), { initialSelection: { product: "Buffer", mood: "all" } }),
  "lower-bound": () => ready(lowerBound(), { initialSelection: { product: "Buffer", mood: "all" } }),
  many: () => ready(many()),
  "many-others": () => ready(many(), { initialOthersOpen: true }),
  long: () => ready(longNames()),
  estimated: () => ready(estimated()),
};

/** Every state in light, and the main ones in dark as "<state>-dark". */
const DARK = ["default", "loading", "empty", "error", "stale", "no-competitors", "you", "lower-bound", "many-others", "mood-filter"];

export const screens: PrototypeModule["screens"] = {
  S1: {
    title: "S1 Brand Signals",
    states: Object.fromEntries([
      ...Object.entries(views).map(([key, view]) => [key, () => <Screen key={key} view={view()} theme="light" />]),
      ...DARK.map((key) => [`${key}-dark`, () => <Screen key={key} view={views[key]()} theme="dark" />]),
    ]),
  },
};
