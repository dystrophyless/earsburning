import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { check, componentPath, itemUrl, LOCK_PATH, PINNED } from "../scripts/affect-registry.mjs";

const root = new URL("../", import.meta.url);

function read(path) {
  return readFileSync(new URL(path, root), "utf8");
}

test("the vendored Classic components and stylesheet match the recorded registry source offline", (t) => {
  const fetch = t.mock.method(globalThis, "fetch", () => {
    throw new Error("The affectUI port check must run offline");
  });

  assert.deepEqual(check(fileURLToPath(root)), []);
  assert.equal(fetch.mock.callCount(), 0);
});

test("ported components have no embedded style elements or precedence attributes", () => {
  for (const item of PINNED) {
    const path = componentPath(item);
    assert.doesNotMatch(read(path), /<style|\bprecedence\s*=/, path);
  }
});

test("the lock records each pinned Classic item and its MIT license", () => {
  const { items } = JSON.parse(read(LOCK_PATH));
  assert.deepEqual(items.map(({ name }) => name), PINNED);

  for (const { name, style, url, upstreamSha256, retrieved, license } of items) {
    assert.equal(style, "classic", name);
    assert.equal(url, itemUrl(name), name);
    assert.match(upstreamSha256, /^[0-9a-f]{64}$/, name);
    assert.match(retrieved, /^\d{4}-\d{2}-\d{2}$/, name);
    assert.equal(new Date(retrieved).toISOString().slice(0, 10), retrieved, name);
    assert.equal(license, "MIT", name);
  }

  assert.match(read("affect/LICENSE-affectui.txt"), /\bMIT License\b/);
});

test("the design-system test and build scripts leave registry requests opt-in", () => {
  const { scripts } = JSON.parse(read("package.json"));
  for (const name of ["test", "build"]) {
    assert.doesNotMatch(scripts[name], /\baffect:(?:import|versions)\b|\baffect-(?:import|versions)\.mjs\b/, name);
  }
});
