import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/discover.css";
import "./styles/catalog.css";
import { Catalog } from "./catalog/Catalog";
import { DiscoverApp } from "./discover/DiscoverApp";
import { applyTheme, readTheme } from "./theme";

applyTheme(readTheme());
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applyTheme(readTheme()));

const isApp = () => location.hash.startsWith("#/app/");

function Root() {
  const [app, setApp] = useState(isApp);
  useEffect(() => {
    const on = () => { applyTheme(readTheme()); setApp(isApp()); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    if (app) document.title = "Discover · EarsBurning reference screen";
  }, [app]);
  return app ? <DiscoverApp /> : <Catalog />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
