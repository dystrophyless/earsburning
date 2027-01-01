// Contract and behavioral checks for the custom ShareBand component.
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
const shareBandCss = stripComments(read("../src/styles/share-band.css"));
const uiIndex = read("../src/ui/index.ts");

let vite;
let ShareBand;

before(async () => {
  vite = await createServer({
    root: rootDir,
    logLevel: "silent",
    appType: "custom",
    server: { middlewareMode: true, ws: false, hmr: false },
  });
  ({ ShareBand } = await vite.ssrLoadModule("/src/ui/ShareBand.tsx"));
});

after(async () => {
  await vite?.close();
});

const renderBand = (props) => renderToStaticMarkup(createElement(ShareBand, props));

test("index.css imports share-band.css before action-groups.css and ui/index.ts exports ShareBand", () => {
  const imports = [...indexCss.matchAll(/@import\s+["']([^"']+)["']\s*;/g)].map((m) => m[1]);
  const sbIndex = imports.indexOf("./share-band.css");
  assert.ok(sbIndex >= 0, "index.css must import ./share-band.css");
  assert.ok(sbIndex < imports.indexOf("./action-groups.css"), "share-band.css must precede action-groups.css");
  assert.match(uiIndex, /\bexport\s*\{[^}]*\bShareBand\b[^}]*\}\s*from\s*["']\.\/ShareBand["']/);
});

test("share-band.css uses only semantic color tokens, named custom properties, 44px target minimum, and focus-visible styling", () => {
  // No raw color literals anywhere in the stylesheet.
  assert.doesNotMatch(shareBandCss, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(shareBandCss, /\b(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\s*\(/i);
  // No Layer-1 palette tokens.
  const vars = [...shareBandCss.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]);
  for (const name of vars) {
    assert.ok(!name.startsWith("--c-"), `Layer-1 token forbidden in component CSS: ${name}`);
  }
  // Named component custom properties for un-tokenized sizes and type values.
  for (const prop of [
    "--sb-section-size",
    "--sb-section-line",
    "--sb-section-track",
    "--sb-pct-line",
    "--sb-block",
    "--sb-part-min",
    "--sb-gap",
    "--sb-bar",
    "--sb-key-gap",
  ]) {
    assert.match(shareBandCss, new RegExp(`${prop}:`), `missing custom property ${prop}`);
  }
  // Accessibility invariants.
  assert.match(shareBandCss, /min-height:\s*var\(--target-min\)/);
  assert.match(shareBandCss, /button\.share-band-hit:focus-visible/);
  assert.match(shareBandCss, /overflow-x:\s*auto/);
  assert.match(shareBandCss, /--sb-section-size:\s*var\(--type-section-size\)/);
  assert.match(shareBandCss, /--sb-section-line:\s*var\(--type-section-line\)/);
  assert.match(shareBandCss, /--sb-section-track:\s*var\(--type-section-track\)/);
  assert.match(shareBandCss, /\.share-band-band[\s\S]*?max-width:\s*none/);
  assert.match(shareBandCss, /\.share-band-part\.is-others\s+\.share-band-block[\s\S]*?box-shadow:\s*inset 0 0 0 1px var\(--field-border\)/);
  assert.match(shareBandCss, /@media\s*\(max-width:\s*1159\.98px\)[\s\S]*?\.share-band-moods[\s\S]*?column-gap:\s*var\(--space-sm\)/);
  assert.match(shareBandCss, /\.share-band-moods\s+\.is-positive\.is-nonzero[\s\S]*?color:\s*var\(--success\)/);
  assert.match(shareBandCss, /\.share-band-moods\s+\.is-negative\.is-nonzero[\s\S]*?color:\s*var\(--error\)/);
  // Inline mood bars and key appear only below the 1160 px breakpoint.
  assert.match(shareBandCss, /@media\s*\(max-width:\s*1159\.98px\)/);
});

test("ShareBand ranks ties in favor of own product and formats counts, percents, changes, and pressed state", () => {
  const html = renderBand({
    headingId: "an-title",
    selectedProduct: "YouApp",
    onSelect: () => {},
    products: [
      { name: "Rival", own: false, count: 10, lowerBound: false, change: 3, share: 47.6, moods: { positive: 5, neutral: 3, negative: 2 } },
      { name: "YouApp", own: true, count: 10, lowerBound: false, change: 0, share: 47.6, moods: { positive: 6, neutral: 4, negative: 0 } },
      { name: "Tiny", own: false, count: 1, lowerBound: false, change: -2, share: 0.4, moods: { positive: 0, neutral: 1, negative: 0 } },
    ],
  });
  assert.match(html, /aria-labelledby="an-title"/);
  assert.match(html, /<h2[^>]*id="an-title"[^>]*>Share of mentions<\/h2>/);
  assert.match(html, /Last 30 days, compared with the 30 before/);

  const youPos = html.indexOf('class="share-band-part is-you"');
  const rivalPos = html.indexOf(">Rival<");
  assert.ok(youPos > 0 && rivalPos > youPos, "own product should win a count tie and appear first");
  assert.match(html, /aria-pressed="true"[^>]*>.*?<span class="share-band-name" title="You">You<\/span>/s);
  assert.match(html, /10 mentions/);
  assert.match(html, /1 mention</);
  assert.match(html, /&lt;1%/);
  assert.match(html, />same</);
  assert.match(html, />3 more</);
  assert.match(html, />2 fewer</);
  assert.match(
    html,
    / <span class="share-band-moods t-meta"><span class="is-positive is-nonzero">6 positive,<\/span> <span class="is-neutral is-nonzero">4 neutral,<\/span> <span class="is-negative">0 negative<\/span><\/span>/,
  );
  assert.match(
    html,
    /<span class="share-band-moods t-meta"><span class="is-positive">0 positive,<\/span> <span class="is-neutral is-nonzero">1 neutral,<\/span> <span class="is-negative">0 negative<\/span><\/span>/,
  );
});

test("ShareBand omits comparison copy when unavailable and keeps per-product absence blank", () => {
  const none = renderBand({
    onSelect: () => {},
    products: [
      { name: "YouApp", own: true, count: 4, lowerBound: false, share: 50, moods: { positive: 2, neutral: 2, negative: 0 } },
      { name: "Rival", own: false, count: 4, lowerBound: false, share: 50, moods: { positive: 1, neutral: 2, negative: 1 } },
    ],
  });
  assert.match(none, /<p class="share-band-period t-meta">Last 30 days<\/p>/);
  assert.doesNotMatch(none, /compared with/);
  assert.doesNotMatch(none, /share-band-change/);

  const partial = renderBand({
    onSelect: () => {},
    products: [
      { name: "YouApp", own: true, count: 4, lowerBound: false, change: 1, share: 50, moods: { positive: 2, neutral: 2, negative: 0 } },
      { name: "Rival", own: false, count: 4, lowerBound: false, share: 50, moods: { positive: 1, neutral: 2, negative: 1 } },
    ],
  });
  assert.match(partial, /Last 30 days, compared with the 30 before/);
  assert.equal((partial.match(/share-band-change/g) ?? []).length, 1);
});

test("ShareBand groups overflow competitors into non-interactive others and marks lower bounds", () => {
  const html = renderBand({
    onSelect: () => {},
    products: [
      { name: "A", own: false, count: 20, lowerBound: false, share: 40, moods: { positive: 10, neutral: 5, negative: 5 } },
      { name: "B", own: false, count: 12, lowerBound: false, share: 24, moods: { positive: 6, neutral: 4, negative: 2 } },
      { name: "C", own: false, count: 8, lowerBound: false, share: 16, moods: { positive: 4, neutral: 2, negative: 2 } },
      { name: "YouApp", own: true, count: 5, lowerBound: false, share: 10, moods: { positive: 3, neutral: 2, negative: 0 } },
      { name: "D", own: false, count: 3, lowerBound: true, share: 6, moods: { positive: 1, neutral: 1, negative: 1 } },
      { name: "E", own: false, count: 2, lowerBound: false, share: 4, moods: { positive: 1, neutral: 0, negative: 1 } },
    ],
  });
  assert.match(html, />Share of counted mentions</);
  assert.match(html, /Some results are limited\. Actual numbers may be higher\./);
  assert.equal((html.match(/<button\b/g) ?? []).length, 4, "main should contain You plus top 3 competitors");
  assert.match(html, /<div class="share-band-part is-others"[^>]*><div class="share-band-hit">/);
  assert.match(html, />2 others</);
  assert.match(html, />10%</);
  assert.match(html, />5\+ mentions</);
});

test("ShareBand omits the others block when grouped competitors have zero mentions", () => {
  const html = renderBand({
    onSelect: () => {},
    products: [
      { name: "A", own: false, count: 10, lowerBound: false, share: 50, moods: { positive: 5, neutral: 3, negative: 2 } },
      { name: "B", own: false, count: 6, lowerBound: false, share: 30, moods: { positive: 3, neutral: 2, negative: 1 } },
      { name: "C", own: false, count: 2, lowerBound: false, share: 10, moods: { positive: 1, neutral: 1, negative: 0 } },
      { name: "YouApp", own: true, count: 2, lowerBound: false, share: 10, moods: { positive: 2, neutral: 0, negative: 0 } },
      { name: "D", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
      { name: "E", own: false, count: 0, lowerBound: false, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
    ],
  });
  assert.doesNotMatch(html, /is-others/);
  assert.doesNotMatch(html, /others/);
});

test("ShareBand renders the quiet-month empty state without band or key when total is zero", () => {
  const html = renderBand({
    onSelect: () => {},
    products: [
      { name: "YouApp", own: true, count: 0, lowerBound: false, change: -3, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
      { name: "Rival", own: false, count: 0, lowerBound: false, change: -1, share: 0, moods: { positive: 0, neutral: 0, negative: 0 } },
    ],
  });
  assert.match(html, />A quiet month for everyone</);
  assert.match(html, /<p class="share-band-period t-meta">Last 30 days<\/p>/);
  assert.doesNotMatch(html, /share-band-band/);
  assert.doesNotMatch(html, /share-band-key/);
  assert.doesNotMatch(html, /share-band-limit/);
});
