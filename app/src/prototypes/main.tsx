import { Component, StrictMode, type ErrorInfo, type ReactElement, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "@ds/styles/index.css";
import "../app.css";
import { applyTheme } from "@ds/theme";
import type { PrototypeModule } from "./types";

declare global {
  interface Window {
    __EB_PROTOTYPES__?: Record<string, Record<string, string[]>>;
  }
}

const modules = import.meta.glob<PrototypeModule>(["./issue-*.tsx", "./example.tsx", "./archetypes.tsx"], { eager: true });
const features: Record<string, PrototypeModule["screens"]> = {};
for (const [path, mod] of Object.entries(modules)) {
  features[path.replace(/^\.\//, "").replace(/\.tsx$/, "")] = mod.screens;
}

window.__EB_PROTOTYPES__ = Object.fromEntries(
  Object.entries(features).map(([f, screens]) => [
    f,
    Object.fromEntries(Object.entries(screens).map(([id, s]) => [id, Object.keys(s.states)])),
  ]),
);

applyTheme("light");

function Failure({ message }: { message: string }) {
  return (
    <p role="alert" data-prototype-error>
      {message}
    </p>
  );
}

class Boundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) {
    return { error: e instanceof Error ? e.message : String(e) };
  }
  componentDidCatch(_e: Error, _info: ErrorInfo) {}
  render() {
    return this.state.error === null ? this.props.children : <Failure message={`Render failed: ${this.state.error}`} />;
  }
}

function Index() {
  return (
    <main data-prototype-ready className="page">
      <h1>Prototypes</h1>
      {Object.keys(features).length === 0 && <p>No prototype modules found.</p>}
      {Object.entries(features).map(([f, screens]) => (
        <section key={f}>
          <h2>{f}</h2>
          <ul>
            {Object.entries(screens).flatMap(([id, s]) =>
              Object.keys(s.states).map((st) => (
                <li key={`${id}/${st}`}>
                  <a href={`?feature=${encodeURIComponent(f)}&screen=${encodeURIComponent(id)}&state=${encodeURIComponent(st)}`}>
                    {s.title} · {st}
                  </a>
                </li>
              )),
            )}
          </ul>
        </section>
      ))}
    </main>
  );
}

function Ready({ children }: { children: ReactNode }) {
  return <div data-prototype-ready>{children}</div>;
}

/** Runs the state callback during render, so a throw reaches the boundary. */
function Rendered({ render }: { render: () => ReactElement }) {
  return render();
}

function View() {
  const q = new URLSearchParams(location.search);
  const feature = q.get("feature");
  const screen = q.get("screen");
  if (!screen) return <Index />;
  const mod = feature !== null && Object.hasOwn(features, feature) ? features[feature] : undefined;
  if (!mod) return <Failure message={`Unknown feature: ${feature ?? "(none)"}`} />;
  const def = Object.hasOwn(mod, screen) ? mod[screen] : undefined;
  if (!def) return <Failure message={`Unknown screen: ${screen}`} />;
  const state = q.get("state") ?? Object.keys(def.states)[0];
  const render = Object.hasOwn(def.states, state) ? def.states[state] : undefined;
  if (!render) return <Failure message={`Unknown state: ${state}`} />;
  return (
    <Boundary>
      <Ready>
        <Rendered render={render} />
      </Ready>
    </Boundary>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <View />
  </StrictMode>,
);
