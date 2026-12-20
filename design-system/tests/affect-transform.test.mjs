import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { runImport } from "../scripts/affect-import.mjs";
import { AffectError, check, PINNED, renderStylesheet, sha256, transform } from "../scripts/affect-registry.mjs";

globalThis.fetch = () => { throw new Error("Network is disabled in affect tests"); };

const style = '    <style href="ui-fixture" precedence="default">{css}</style>\n';
const css = "\n.fixture { color: inherit; }\n";
const constant = "const css = /* css */ `" + css + "`;\n";
const component = "export const Fixture = () => (\n  <>\n" +
  "    {/* A comment belonging to the span. */}\n    <span />\n  </>\n);\n";
const source = component.replace("  <>\n", "  <>\n    {/* React hoists this style. */}\n" + style) + constant;

test("transform removes a style and its comment while preserving the other TSX bytes", () => {
  assert.deepEqual(transform("text-field", source), { tsx: component, css });
});

test("transform removes both styles and preserves CRLF in the TSX", () => {
  const double = source.replace("    <span />\n", "    <span />\n" + style).replaceAll("\n", "\r\n");
  assert.deepEqual(transform("skeleton", double), { tsx: component.replaceAll("\n", "\r\n"), css });
});

test("transform rejects missing, duplicate and unexpected embedding", () => {
  for (const input of [source.replace(constant, ""), source + constant, component + constant,
    'const css = "another value";\n' + source,
    source.replace("<span />", "<style>{other}</style>")]) {
    assert.throws(() => transform("badge", input), { constructor: AffectError, kind: "transform", item: "badge" });
  }
});

test("renderStylesheet writes one section per item in input order", () => {
  const parts = ["text-field", "skeleton"].map((item) => ({ item, sha256: sha256(item), css: `.${item} {}` }));
  const result = renderStylesheet(parts);
  assert.match(result, /^\/\* Generated .* Do not edit\. \*\//);
  const sections = [...result.matchAll(/^\/\* affectUI Classic: ([\w-]+) \(([0-9a-f]+)\) \*\/\n(.*)$/gm)];
  assert.deepEqual(sections.map(([, item, sha256, css]) => ({ item, sha256, css })), parts);
});

test("transform and renderStylesheet end with exactly one newline", () => {
  const paddedCss = css.trimEnd() + " \t\n\n  \n";
  const paddedSource = source.replace(constant, " \t\n\n  \nconst css = /* css */ `" + paddedCss + "`;\n\n ");
  assert.deepEqual(transform("badge", paddedSource), { tsx: component, css });

  const sheet = renderStylesheet([{ item: "badge", sha256: sha256(paddedSource), css: paddedCss }]);
  assert.ok(sheet.endsWith("\n.fixture { color: inherit; }\n"));
});

test("fixture import stages all items before writing and produces a verifiable offline bundle", async (t) => {
  const root = mkdtempSync(join(tmpdir(), "affect-import-test-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const raws = new Map(PINNED.map((item) => [item, JSON.stringify({
    files: [{ path: `registry/classic/${item}.tsx`, content: source }],
  }, null, 4) + "\n"]));
  const itemFromUrl = (url) => new URL(url).pathname.split("/").at(-1).replace(/\.json$/, "");
  const fetchFixture = async (url) => new Response(raws.get(itemFromUrl(url)));

  const report = t.mock.method(console, "error", () => {});
  t.mock.method(console, "log", () => {});
  assert.equal(await runImport(root, [], (url) => itemFromUrl(url) === "badge"
    ? Promise.resolve(new Response("{}")) : fetchFixture(url)), 2);
  assert.match(report.mock.calls[0].arguments[0], /Could not import: badge: .*files/);
  assert.deepEqual(readdirSync(root), []);

  mkdirSync(join(root, "src"));
  const blockedStyles = join(root, "src/styles");
  writeFileSync(blockedStyles, "fixture blocks the stylesheet directory");
  assert.equal(await runImport(root, [], fetchFixture), 2);
  assert.match(report.mock.calls[1].arguments[0], /Could not import: stylesheet:/);
  assert.deepEqual(readdirSync(root), ["src"]);
  assert.deepEqual(readdirSync(join(root, "src")), ["styles"]);
  assert.equal(readFileSync(blockedStyles, "utf8"), "fixture blocks the stylesheet directory");
  rmSync(blockedStyles);

  assert.equal(await runImport(root, [], fetchFixture), 0);
  assert.equal(await runImport(root, ["--check"]), 0);
  const lockPath = join(root, "affect/registry.lock.json");
  const previous = JSON.parse(readFileSync(lockPath, "utf8"));
  assert.deepEqual(previous.items.map(({ name }) => name), PINNED);
  assert.equal(readFileSync(join(root, "affect/source/text-field.json"), "utf8"), raws.get("text-field"));

  raws.set("badge", JSON.stringify({
    files: [{ path: "registry/classic/badge.tsx", content: source.replace("color: inherit", "color: currentColor") }],
  }));
  assert.equal(await runImport(root, ["badge"], fetchFixture), 0);
  assert.deepEqual(check(root), []);
  const updated = JSON.parse(readFileSync(lockPath, "utf8"));
  assert.deepEqual(updated.items.slice(0, -1), previous.items.slice(0, -1));
  assert.notEqual(updated.items.at(-1).upstreamSha256, previous.items.at(-1).upstreamSha256);

  const badgeSource = join(root, "affect/source/badge.json");
  const badgeComponent = join(root, "src/ui/affect/badge.tsx");
  const pristineLock = readFileSync(lockPath);
  const pristineSource = readFileSync(badgeSource);
  writeFileSync(badgeComponent, "stale generated output\n");
  writeFileSync(badgeSource, raws.get("text-field"));
  assert.equal(await runImport(root, ["--from-source"]), 2);
  assert.match(report.mock.calls.at(-1).arguments[0], /Could not import: badge: Recorded source hash mismatch/);
  assert.deepEqual(readFileSync(lockPath), pristineLock);
  assert.equal(readFileSync(badgeComponent, "utf8"), "stale generated output\n");

  writeFileSync(badgeSource, pristineSource);
  assert.equal(await runImport(root, ["--from-source"]), 0);
  assert.deepEqual(check(root), []);
  assert.deepEqual(readFileSync(lockPath), pristineLock);
  assert.deepEqual(readFileSync(badgeSource), pristineSource);

  writeFileSync(join(root, "src/ui/affect/text-field.tsx"), '<style precedence="default" />\n');
  writeFileSync(join(root, "src/styles/affect-registry.css"), "");
  const problems = check(root).join("\n");
  assert.match(problems, /text-field\.tsx: inline style/);
  assert.match(problems, /text-field\.tsx: differs from transformed source/);
  assert.match(problems, /text-field: missing stylesheet section/);
  assert.equal(await runImport(root, ["--check"]), 1);
});
