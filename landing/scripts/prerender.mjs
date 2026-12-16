// Writes one static HTML file per page into dist/ from the built template.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(root, "dist");
const template = readFileSync(join(dist, "index.html"), "utf8");
const { renderAll } = await import(pathToFileURL(join(root, "dist-ssr", "entry-server.js")).href);

const escapeHtml = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

for (const page of renderAll()) {
  let head = `<title>${escapeHtml(page.title)}</title>`;
  if (page.description) head += `\n  <meta name="description" content="${escapeHtml(page.description)}">`;
  const html = template
    .replace("<!--app-head-->", head)
    .replace("<!--app-page-->", page.page)
    .replace("<!--app-html-->", page.html);
  const out = join(dist, page.file);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, html);
  console.log(`prerendered ${page.file}`);
}
rmSync(join(root, "dist-ssr"), { recursive: true, force: true });
