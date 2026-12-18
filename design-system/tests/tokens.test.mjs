// Fails when tokens.css drifts from the DESIGN.md front matter.
import { test } from "node:test";
import assert from "node:assert/strict";
import { frontMatterBlock, typography, cssVar, tokensCss } from "./helpers.mjs";

test("every DESIGN.md colour has the same value in tokens.css", () => {
  const colors = frontMatterBlock("colors");
  assert.ok(Object.keys(colors).length > 50);
  for (const [name, value] of Object.entries(colors)) {
    assert.equal(cssVar(`c-${name}`)?.toUpperCase(), value.toUpperCase(), `--c-${name}`);
  }
});

test("radii and spacing match DESIGN.md", () => {
  for (const [name, value] of Object.entries(frontMatterBlock("rounded"))) {
    if (name === "icon") continue; // applied by the platform, not by CSS
    assert.equal(cssVar(`radius-${name}`), value, `--radius-${name}`);
  }
  for (const [name, value] of Object.entries(frontMatterBlock("spacing"))) {
    assert.equal(cssVar(`space-${name}`), value, `--space-${name}`);
  }
});

test("type sizes and line heights match DESIGN.md", () => {
  for (const [name, style] of Object.entries(typography())) {
    if (!style.fontSize) continue; // wordmark lives in the logo outlines
    assert.equal(cssVar(`type-${name}-size`), style.fontSize, `--type-${name}-size`);
    assert.equal(cssVar(`type-${name}-line`), style.lineHeight, `--type-${name}-line`);
  }
});

test("every semantic colour is defined for both themes", () => {
  const [light, dark] = tokensCss.split(':root[data-theme="dark"]');
  const semantic = [...dark.matchAll(/\n\s+--([\w-]+):/g)].map((m) => m[1]);
  assert.ok(semantic.length >= 35);
  for (const name of semantic) {
    assert.match(light, new RegExp(`\\n\\s+--${name}:`), `--${name} missing in light theme`);
  }
});
