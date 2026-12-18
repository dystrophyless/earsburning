import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const designSystem = fileURLToPath(new URL("../design-system/src", import.meta.url));
/** The Python server (python -m discover --auth) that `npm run dev` forwards API calls to. */
const api = process.env.EB_API ?? "http://127.0.0.1:8767";

export default defineConfig({
  plugins: [react()],
  // Design-system sources live next to the app; their bare imports resolve from app/node_modules.
  resolve: {
    alias: { "@ds": designSystem },
    dedupe: ["react", "react-dom", "lucide-react", "@hugeicons/react", "@hugeicons/core-free-icons"],
  },
  publicDir: fileURLToPath(new URL("../design-system/public", import.meta.url)),
  build: { outDir: "dist", emptyOutDir: true, assetsInlineLimit: 0 },
  server: {
    host: "127.0.0.1", port: 5190, strictPort: true,
    fs: { allow: [".", designSystem, fileURLToPath(new URL("../design-system/public", import.meta.url))] },
    proxy: { "/api": { target: api, changeOrigin: true } },
  },
});
