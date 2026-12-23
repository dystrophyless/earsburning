// Static checks for the action-groups stylesheet (#341).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const stripComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, "");

const indexCss = stripComments(readFileSync(here("../src/styles/index.css"), "utf8"));
const actionGroupsCss = stripComments(readFileSync(here("../src/styles/action-groups.css"), "utf8"));

const GROUP_SELECTORS = [
  ".post-actions",
  ".reply-actions",
  ".notice-actions",
  ".tray-foot",
  ".settings-actions",
  ".form-actions",
  ".billing-actions",
  ".ui-est__action",
  ".page-head-actions",
  ".copy-popup .toast",
];

const ALLOWED_PROPS = new Set(["--action-h", "--action-touch", "min-height"]);
const ALLOWED_VARS = new Set([
  "--control-sm",
  "--control-md",
  "--target-min",
  "--action-h",
  "--action-touch",
]);

function parseBlocks(css) {
  const blocks = [];
  let buf = "";
  const stack = [];
  for (const ch of css) {
    if (ch === "{") {
      const prelude = buf.trim();
      const isMedia = prelude.startsWith("@media");
      const parentMedia = stack.at(-1)?.media ?? null;
      stack.push({ prelude, isMedia, media: isMedia ? prelude : parentMedia });
      buf = "";
    } else if (ch === "}") {
      const done = stack.pop();
      assert.ok(done, "unbalanced closing brace in CSS");
      if (!done.isMedia) {
        blocks.push({ selector: done.prelude, media: done.media, body: buf.trim() });
      }
      buf = "";
    } else {
      buf += ch;
    }
  }
  assert.equal(stack.length, 0, "unbalanced opening brace in CSS");
  assert.equal(buf.trim(), "", "unexpected trailing CSS outside rules");
  return blocks;
}

function parseDeclarations(css) {
  const out = [];
  for (const block of parseBlocks(css)) {
    const parts = block.body
      .split(";")
      .map((s) => s.trim())
      .filter(Boolean);
    for (const part of parts) {
      const colon = part.indexOf(":");
      assert.ok(colon > 0, `invalid declaration: ${part}`);
      const prop = part.slice(0, colon).trim();
      const value = part.slice(colon + 1).trim();
      out.push({ prop, value, media: block.media, selector: block.selector });
    }
  }
  return out;
}

test("index.css imports action-groups.css last", () => {
  const imports = [...indexCss.matchAll(/@import\s+["']([^"']+)["']\s*;/g)].map((m) => m[1]);
  assert.ok(imports.length > 0, "index.css must contain @import statements");
  assert.equal(imports.at(-1), "./action-groups.css");
  const withoutImports = indexCss.replace(/@import\s+["'][^"']+["']\s*;/g, "").trim();
  assert.equal(withoutImports, "", "index.css should only contain @import statements");
});

test("action-groups.css has no .eb-groups scope and declares only allowed properties", () => {
  assert.doesNotMatch(actionGroupsCss, /\.eb-groups\b/);
  const declarations = parseDeclarations(actionGroupsCss);
  assert.ok(declarations.length > 0, "action-groups.css must declare rules");
  for (const { prop } of declarations) {
    assert.ok(ALLOWED_PROPS.has(prop), `disallowed property: ${prop}`);
  }
  const seen = new Set(declarations.map((d) => d.prop));
  for (const expected of ALLOWED_PROPS) {
    assert.ok(seen.has(expected), `expected declaration missing: ${expected}`);
  }
});

test("action-groups.css uses only approved var() tokens", () => {
  const vars = [...actionGroupsCss.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]);
  assert.ok(vars.length > 0, "expected var() references");
  for (const token of vars) {
    assert.ok(ALLOWED_VARS.has(token), `disallowed var() token: ${token}`);
  }
});

test("action-groups.css includes all ten group selectors", () => {
  for (const selector of GROUP_SELECTORS) {
    assert.ok(
      actionGroupsCss.includes(selector),
      `missing group selector: ${selector}`,
    );
  }
});

test("--action-touch is defined only inside @media (pointer: coarse)", () => {
  const declarations = parseDeclarations(actionGroupsCss);
  const touchDefs = declarations.filter((d) => d.prop === "--action-touch");
  assert.ok(touchDefs.length > 0, "expected --action-touch declaration");
  for (const def of touchDefs) {
    assert.equal(def.media, "@media (pointer: coarse)");
  }
});
