// Contract and behavioral checks for the custom PhoneSignalSummary component.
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
const componentCss = stripComments(read("../src/styles/phone-signal-summary.css"));
const uiIndex = read("../src/ui/index.ts");

let vite;
let PhoneSignalSummary;

before(async () => {
  vite = await createServer({
    root: rootDir,
    logLevel: "silent",
    appType: "custom",
    server: { middlewareMode: true, ws: false, hmr: false },
  });
  ({ PhoneSignalSummary } = await vite.ssrLoadModule("/src/ui/PhoneSignalSummary.tsx"));
});

after(async () => {
  await vite?.close();
});

const renderSummary = (props) => renderToStaticMarkup(createElement(PhoneSignalSummary, props));

test("index.css imports phone-signal-summary.css before action-groups.css and ui/index.ts exports PhoneSignalSummary", () => {
  const imports = [...indexCss.matchAll(/@import\s+["']([^"']+)["']\s*;/g)].map((m) => m[1]);
  const pssIndex = imports.indexOf("./phone-signal-summary.css");
  assert.ok(pssIndex >= 0, "index.css must import ./phone-signal-summary.css");
  assert.ok(pssIndex < imports.indexOf("./action-groups.css"), "phone-signal-summary.css must precede action-groups.css");
  assert.match(uiIndex, /\bexport\s*\{[^}]*\bPhoneSignalSummary\b[^}]*\}\s*from\s*["']\.\/PhoneSignalSummary["']/);
});

test("phone-signal-summary.css uses only semantic color tokens, named custom properties, >=44px targets, and focus-visible styling", () => {
  // No raw color literals anywhere in the stylesheet.
  assert.doesNotMatch(componentCss, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(componentCss, /\b(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\s*\(/i);
  // No Layer-1 palette tokens.
  const vars = [...componentCss.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]);
  for (const name of vars) {
    assert.ok(!name.startsWith("--c-"), `Layer-1 token forbidden in component CSS: ${name}`);
  }
  // Named component custom properties for un-tokenized sizes and type values.
  for (const prop of [
    "--pss-number-size",
    "--pss-number-line",
    "--pss-number-track",
    "--pss-figure-size",
    "--pss-figure-line",
    "--pss-lead-line",
    "--pss-gap",
    "--pss-mood-button",
    "--pss-pill",
    "--pss-hit-x",
    "--pss-pill-max",
    "--pss-dim-opacity",
    "--pss-share-opacity",
  ]) {
    assert.match(componentCss, new RegExp(`${prop}:`), `missing custom property ${prop}`);
  }
  // Accessibility invariants: >=44px hit targets, focus-visible ring, reduced motion.
  assert.match(componentCss, /\.phone-signal-summary-pills button[\s\S]*min-height:\s*var\(--target-min\)/);
  assert.match(componentCss, /\.phone-signal-summary-moods button[\s\S]*min-height:\s*var\(--pss-mood-button\)/);
  assert.match(componentCss, /\.phone-signal-summary-moods\s+\[aria-pressed="true"\][\s\S]*?background:\s*var\(--tray\)[\s\S]*?box-shadow:\s*inset 0 0 0 2px var\(--ink\)/);
  assert.match(componentCss, /\.phone-signal-summary button:focus-visible/);
  assert.match(componentCss, /@media\s*\(prefers-reduced-motion:\s*reduce\)/);
});

test("PhoneSignalSummary orders pills as All competitors, You, then competitors ranked by count, and formats active mood filter", () => {
  const html = renderSummary({
    selectedProduct: "YouApp",
    selectedMood: "positive",
    onSelect: () => {},
    allCompetitors: { count: 24, lowerBound: false, change: 3, moods: { positive: 10, neutral: 8, negative: 6 } },
    products: [
      { name: "Small", own: false, count: 4, lowerBound: false, change: -1, share: 0.4, moods: { positive: 2, neutral: 2, negative: 0 } },
      { name: "YouApp", own: true, count: 10, lowerBound: false, change: 0, share: 29, moods: { positive: 7, neutral: 3, negative: 0 } },
      { name: "Big", own: false, count: 20, lowerBound: false, change: 5, share: 59, moods: { positive: 10, neutral: 6, negative: 4 } },
    ],
  });

  // Pill ordering: All competitors -> You -> Big -> Small.
  const allPos = html.indexOf("data-pill-all");
  const youPos = html.indexOf(">You<");
  const bigPos = html.indexOf(">Big<");
  const smallPos = html.indexOf(">Small<");
  assert.ok(allPos > 0 && youPos > allPos && bigPos > youPos && smallPos > bigPos);
  assert.match(html, /aria-label="Product, with its share of mentions"/);
  assert.match(html, /aria-pressed="true"[^>]*><span title="You">You<\/span><b>29%<\/b>/);
  assert.match(html, /&lt;1%/);

  // Summary text and mood bar dimming.
  assert.match(html, /aria-label="Mentions of you"/);
  assert.match(html, /Last 30 days, compared with the 30 before/);
  assert.match(html, /<p class="phone-signal-summary-big">10<\/p>/);
  assert.match(html, /<p class="phone-signal-summary-lead">mentions of you<\/p>/);
  assert.match(html, /<p class="phone-signal-summary-sub">Same as last month<\/p>/);
  assert.match(html, /<i class="is-positive" style="flex-grow:7"><\/i><i class="is-neutral is-dim" style="flex-grow:3"><\/i>/);

  // Mood filter buttons: positive pressed, neutral unpressed, negative disabled.
  assert.match(html, /class="is-positive" aria-pressed="true"><b>7<\/b>Positive<\/button>/);
  assert.match(html, /class="is-neutral" aria-pressed="false"><b>3<\/b>Neutral<\/button>/);
  assert.match(html, /class="is-negative" disabled="" aria-pressed="false"><b>0<\/b>Negative<\/button>/);
});

test("PhoneSignalSummary falls back to All competitors, marks lower bounds, and omits unavailable comparison", () => {
  const html = renderSummary({
    selectedProduct: "RemovedProduct",
    selectedMood: "all",
    onSelect: () => {},
    allCompetitors: { count: 1, lowerBound: false, moods: { positive: 1, neutral: 0, negative: 0 } },
    products: [
      { name: "YouApp", own: true, count: 5, lowerBound: false, change: 2, share: 83, moods: { positive: 4, neutral: 1, negative: 0 } },
      { name: "Rival", own: false, count: 1, lowerBound: true, share: 17, moods: { positive: 1, neutral: 0, negative: 0 } },
    ],
  });

  assert.match(html, /aria-label="Product, with its share of counted mentions"/);
  assert.match(html, /aria-pressed="true" data-pill-all=""/);
  assert.match(html, /aria-label="Mentions of your competitors"/);
  assert.match(html, /<p class="phone-signal-summary-period t-meta">Last 30 days<\/p>/);
  assert.doesNotMatch(html, /compared with/);
  assert.doesNotMatch(html, /than last month/);
  assert.match(html, /<p class="phone-signal-summary-lead">mention of your competitors<\/p>/);
  assert.match(html, /Some results are limited\. Shares are of counted mentions\./);
});

test("PhoneSignalSummary formats lower-bound count, pluralization, delta labels, and omits mood UI at zero count", () => {
  const lower = renderSummary({
    selectedProduct: "Rival",
    onSelect: () => {},
    allCompetitors: { count: 1, lowerBound: true, change: -4, moods: { positive: 1, neutral: 0, negative: 0 } },
    products: [
      { name: "YouApp", own: true, count: 2, lowerBound: false, share: 67, moods: { positive: 2, neutral: 0, negative: 0 } },
      { name: "Rival", own: false, count: 1, lowerBound: true, change: -4, share: 33, moods: { positive: 1, neutral: 0, negative: 0 } },
    ],
  });
  assert.match(lower, /<p class="phone-signal-summary-big">1\+<\/p>/);
  assert.match(lower, /<p class="phone-signal-summary-lead">mentions of Rival<\/p>/);
  assert.match(lower, /<p class="phone-signal-summary-sub">4 fewer than last month<\/p>/);

  const zero = renderSummary({
    selectedProduct: "YouApp",
    selectedMood: "positive",
    onSelect: () => {},
    allCompetitors: { count: 4, lowerBound: false, moods: { positive: 2, neutral: 2, negative: 0 } },
    products: [
      { name: "YouApp", own: true, count: 0, lowerBound: false, change: 0, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
      { name: "Rival", own: false, count: 4, lowerBound: false, share: 100, moods: { positive: 2, neutral: 2, negative: 0 } },
    ],
  });
  assert.match(zero, /<p class="phone-signal-summary-big">0<\/p>/);
  assert.match(zero, /<p class="phone-signal-summary-lead">mentions of you<\/p>/);
  assert.doesNotMatch(zero, /phone-signal-summary-moodbar/);
  assert.doesNotMatch(zero, /phone-signal-summary-moods/);

  const activeZero = renderSummary({
    selectedProduct: "YouApp",
    selectedMood: "negative",
    onSelect: () => {},
    allCompetitors: { count: 4, lowerBound: false, moods: { positive: 2, neutral: 2, negative: 0 } },
    products: [
      { name: "YouApp", own: true, count: 3, lowerBound: false, share: 43, moods: { positive: 3, neutral: 0, negative: 0 } },
      { name: "Rival", own: false, count: 4, lowerBound: false, share: 57, moods: { positive: 2, neutral: 2, negative: 0 } },
    ],
  });
  assert.match(activeZero, /class="is-positive" aria-pressed="false"><b>3<\/b>Positive<\/button>/);
  assert.match(activeZero, /class="is-neutral" disabled="" aria-pressed="false"><b>0<\/b>Neutral<\/button>/);
  assert.match(activeZero, /class="is-negative" aria-pressed="true"><b>0<\/b>Negative<\/button>/);
});
