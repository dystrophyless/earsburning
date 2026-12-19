import { fileURLToPath } from "node:url";
import { defineConfig, mergeConfig } from "vite";
import base from "./vite.config.ts";

export default mergeConfig(
  base,
  defineConfig({
    build: {
      outDir: "dist-prototype",
      rollupOptions: { input: fileURLToPath(new URL("./prototype.html", import.meta.url)) },
    },
  }),
);
