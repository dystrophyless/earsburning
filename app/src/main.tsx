import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@ds/styles/index.css";
import "./app.css";
import { applyTheme, readTheme } from "@ds/theme";
import { App } from "./App";

applyTheme(readTheme());
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applyTheme(readTheme()));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
