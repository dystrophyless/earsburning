// Contract and behavioral checks for the custom MoodColumn component.
import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const rootDir = fileURLToPath(new URL("../", import.meta.url));
const read = (rel) => readFileSync(new URL(rel, import.meta.url), "utf8");
const stripComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, "");

const indexCss = stripComments(read("../src/styles/index.css"));
const moodColumnCss = stripComments(read("../src/styles/mood-column.css"));
const uiIndex = read("../src/ui/index.ts");

let vite;
let MoodColumn;

before(async () => {
  vite = await createServer({
    root: rootDir,
    logLevel: "silent",
    appType: "custom",
    server: { middlewareMode: true, ws: false, hmr: false },
  });
  ({ MoodColumn } = await vite.ssrLoadModule("/src/ui/MoodColumn.tsx"));
});

after(async () => {
  await vite?.close();
});

const renderColumn = (props) => renderToStaticMarkup(createElement(MoodColumn, props));

test("index.css imports mood-column.css before action-groups.css and ui/index.ts exports MoodColumn", () => {
  const imports = [...indexCss.matchAll(/@import\s+["']([^"']+)["']\s*;/g)].map((m) => m[1]);
  const mcIndex = imports.indexOf("./mood-column.css");
  assert.ok(mcIndex >= 0, "index.css must import ./mood-column.css");
  assert.ok(mcIndex < imports.indexOf("./action-groups.css"), "mood-column.css must precede action-groups.css");
  assert.match(uiIndex, /\bexport\s*\{[^}]*\bMoodColumn\b[^}]*\}\s*from\s*["']\.\/MoodColumn["']/);
});

test("mood-column.css uses only semantic color tokens, named custom properties, 44px hit targets, and focus-visible styling", () => {
  // No raw color literals anywhere in the stylesheet.
  assert.doesNotMatch(moodColumnCss, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(moodColumnCss, /\b(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\s*\(/i);
  // No Layer-1 palette tokens.
  const vars = [...moodColumnCss.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]);
  for (const name of vars) {
    assert.ok(!name.startsWith("--c-"), `Layer-1 token forbidden in component CSS: ${name}`);
  }
  // Named component custom properties for un-tokenized sizes and type values.
  for (const prop of [
    "--mc-section-size",
    "--mc-section-line",
    "--mc-section-track",
    "--mc-aside",
    "--mc-bar",
    "--mc-words-row-gap",
    "--mc-hit-y",
    "--mc-hit-x",
    "--mc-neutral-opacity",
  ]) {
    assert.match(moodColumnCss, new RegExp(`${prop}:`), `missing custom property ${prop}`);
  }
  // Accessibility invariants: 44px hit targets via ::before and focus-visible rings.
  assert.match(moodColumnCss, /button\.mood-column-word::before[\s\S]*var\(--target-min\)/);
  assert.match(moodColumnCss, /\.mood-column-more::before[\s\S]*var\(--target-min\)/);
  assert.match(moodColumnCss, /\.mood-column-more::after[\s\S]*?rotate\(45deg\)/);
  assert.match(moodColumnCss, /\.mood-column-more\[aria-expanded="true"\]::after[\s\S]*?rotate\(225deg\)/);
  assert.match(moodColumnCss, /button\.mood-column-word:focus-visible/);
  assert.match(moodColumnCss, /\.mood-column-more:focus-visible/);
  assert.match(moodColumnCss, /text-overflow:\s*ellipsis/);
});

test("MoodColumn ranks ties in favor of own product, renders mood bar segments, and wires word accessibility", () => {
  const html = renderColumn({
    headingId: "md-title",
    selectedProduct: "YouApp",
    selectedMood: "positive",
    onSelect: () => {},
    products: [
      { name: "Rival", own: false, count: 10, lowerBound: false, change: 3, share: 50, moods: { positive: 5, neutral: 3, negative: 2 } },
      { name: "YouApp", own: true, count: 10, lowerBound: false, change: 0, share: 50, moods: { positive: 6, neutral: 4, negative: 0 } },
    ],
  });
  assert.match(html, /aria-labelledby="md-title"/);
  assert.match(html, /<h2[^>]*id="md-title"[^>]*>How people feel<\/h2>/);

  const youPos = html.indexOf('class="mood-column-row is-you"');
  const rivalPos = html.indexOf(">Rival<");
  assert.ok(youPos > 0 && rivalPos > youPos, "own product should win a count tie and appear first");

  // Active word uses aria-pressed="true"; other clickable words use aria-pressed="false".
  assert.match(html, /aria-pressed="true"[^>]*aria-label="Show 6 positive about you"/);
  assert.match(html, /aria-pressed="false"[^>]*aria-label="Show 4 neutral about you"/);
  assert.match(html, /aria-pressed="false"[^>]*aria-label="Show 2 negative about Rival"/);

  // Zero-count word is a non-interactive span, never a button.
  assert.match(html, /<span class="mood-column-word is-negative is-none"><b>0<\/b> negative<\/span>/);

  // Equal-length mood bar segments use flex-grow proportional to mood counts and omit zero segments.
  assert.match(html, /<i class="is-positive" style="flex-grow:6"><\/i><i class="is-neutral" style="flex-grow:4"><\/i>/);
  assert.doesNotMatch(html, /has-others/);
  assert.doesNotMatch(html, /mood-column-more/);
});

test("MoodColumn renders empty tray bar and 'No mentions yet' for zero-mention main rows", () => {
  const html = renderColumn({
    onSelect: () => {},
    products: [
      { name: "YouApp", own: true, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
      { name: "Rival", own: false, count: 4, lowerBound: false, share: 100, moods: { positive: 2, neutral: 2, negative: 0 } },
    ],
  });
  assert.match(html, /class="mood-column-row is-you"[^>]*>.*?<span class="mood-column-bar" aria-hidden="true"><\/span><p class="t-meta">No mentions yet<\/p>/s);
});

test("MoodColumn collapses overflow competitors behind 'Show N others' and expands with facts when initialOpen", () => {
  const products = [
    { name: "A", own: false, count: 20, lowerBound: false, share: 40, moods: { positive: 10, neutral: 5, negative: 5 } },
    { name: "B", own: false, count: 12, lowerBound: false, share: 24, moods: { positive: 6, neutral: 4, negative: 2 } },
    { name: "C", own: false, count: 8, lowerBound: false, share: 16, moods: { positive: 4, neutral: 2, negative: 2 } },
    { name: "YouApp", own: true, count: 5, lowerBound: false, share: 10, moods: { positive: 3, neutral: 2, negative: 0 } },
    { name: "D", own: false, count: 3, lowerBound: true, change: 2, share: 6, moods: { positive: 1, neutral: 1, negative: 1 } },
    { name: "E", own: false, count: 1, lowerBound: false, change: 0, share: 0.4, moods: { positive: 0, neutral: 1, negative: 0 } },
    { name: "F", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
  ];

  const collapsed = renderColumn({ products, onSelect: () => {} });
  assert.match(collapsed, /class="mood-column has-others"/);
  assert.doesNotMatch(collapsed, /is-open/);
  assert.doesNotMatch(collapsed, /is-other/);
  assert.match(collapsed, /aria-expanded="false">Show 3 others<\/button>/);

  const expanded = renderColumn({ products, initialOpen: true, onSelect: () => {} });
  assert.match(expanded, /class="mood-column is-open has-others"/);
  assert.match(expanded, /aria-expanded="true">Show fewer<\/button>/);
  assert.equal((expanded.match(/mood-column-row is-other/g) ?? []).length, 3);
  assert.match(expanded, /6% · 3\+ mentions · 2 more/);
  assert.match(expanded, /&lt;1% · 1 mention · same/);
  // Zero-count other row omits both bar and words (and "No mentions yet").
  assert.match(
    expanded,
    /<p class="mood-column-name" title="F">F<\/p><p class="mood-column-facts t-meta">0% · 0 mentions<\/p><\/div>/,
  );
});
