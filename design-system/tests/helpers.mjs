import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));

export const designMd = readFileSync(here("../../DESIGN.md"), "utf8");
export const tokensCss = readFileSync(here("../src/styles/tokens.css"), "utf8");

/** Read one flat block (colors, rounded, spacing) from the DESIGN.md front matter. */
export function frontMatterBlock(name) {
  const front = designMd.split(/^---$/m)[1];
  const lines = front.split(/\r?\n/);
  const start = lines.findIndex((l) => l === `${name}:`);
  if (start < 0) throw new Error(`No ${name} block in DESIGN.md`);
  const out = {};
  for (const line of lines.slice(start + 1)) {
    const m = line.match(/^  ([\w-]+):\s*"?([^"]+?)"?\s*$/);
    if (!m) break;
    out[m[1]] = m[2];
  }
  return out;
}

/** Nested typography block: { body: { fontSize: "0.875rem", ... } } */
export function typography() {
  const front = designMd.split(/^---$/m)[1];
  const lines = front.split(/\r?\n/);
  const start = lines.findIndex((l) => l === "typography:");
  const out = {};
  let current;
  for (const line of lines.slice(start + 1)) {
    const style = line.match(/^  ([\w-]+):\s*$/);
    const prop = line.match(/^    (\w+):\s*(.+)$/);
    if (style) out[(current = style[1])] = {};
    else if (prop && current) out[current][prop[1]] = prop[2].trim();
    else break;
  }
  return out;
}

export function cssVar(name) {
  const m = tokensCss.match(new RegExp(`--${name}:\\s*([^;]+);`));
  return m ? m[1].trim() : undefined;
}

function channel(v) {
  const c = v / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}
export function luminance(hex) {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}
export function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}
