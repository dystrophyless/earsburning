import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles/index.css";
import "./styles/catalog.css";
import { Catalog } from "./catalog/Catalog";
import { DiscoverApp } from "./discover/DiscoverApp";
import { AppDemo } from "./app/AppDemo";
import { applyTheme, readTheme } from "./theme";

applyTheme(readTheme());
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applyTheme(readTheme()));

const isApp = () => location.hash.startsWith("#/app/");
const isAccount = () => location.hash.startsWith("#/app/account");

function Root() {
  const [app, setApp] = useState(isApp);
  const [account, setAccount] = useState(isAccount);
  useEffect(() => {
    const on = () => { applyTheme(readTheme()); setApp(isApp()); setAccount(isAccount()); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    if (app && !isAccount()) document.title = "Discover · earsburning reference screen";
  }, [app]);
  return account ? <AppDemo /> : app ? <DiscoverApp /> : <Catalog />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
