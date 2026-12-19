import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { LOCK_PATH, REGISTRY, sha256, STYLESHEET, versions } from "../scripts/affect-registry.mjs";

globalThis.fetch = () => { throw new Error("Network is disabled in affect tests"); };

const lock = {
  registry: REGISTRY, stylesheet: STYLESHEET,
  items: [
    { name: "text-field", upstreamSha256: sha256("text-field upstream") },
    { name: "badge", upstreamSha256: sha256("badge upstream") },
  ],
};

test("versions compares decoded content hashes and sends only an anonymous registry GET", async () => {
  const urls = [];
  const fetchFixture = async (url, { method, credentials, headers }) => {
    assert.equal(method, "GET");
    assert.equal(credentials, "omit");
    assert.equal(headers, undefined);
    urls.push(url);
    const content = url.endsWith("/badge.json") ? "changed" : "text-field upstream";
    return Response.json({ files: [{ content }] });
  };
  assert.deepEqual(await versions(lock, fetchFixture), { current: ["text-field"], changed: ["badge"], errors: [] });
  assert.deepEqual(urls, [REGISTRY + "/text-field.json", REGISTRY + "/badge.json"]);
});

const offline = 'globalThis.fetch = () => { throw new Error("Network is disabled in affect tests"); };';
const runFixture = offline + `
  const { runVersions } = await import('./scripts/affect-versions.mjs');
  const outcome = process.argv[1];
  const fetchFixture = async (url) => {
    if (url.endsWith('/text-field.json')) return Response.json({ files: [{ content: 'text-field upstream' }] });
    switch (outcome) {
      case 'reject': throw new Error('offline fixture');
      case '404': return new Response('', { status: 404 });
      case 'non-json': return new Response('<html>error</html>');
      case 'no-files': return Response.json({});
      case 'changed': return Response.json({ files: [{ content: 'badge updated' }] });
      default: return Response.json({ files: [{ content: 'badge upstream' }] });
    }
  };
  process.exitCode = await runVersions(process.cwd(), fetchFixture);
`;

function snapshot(root) {
  return readdirSync(root, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name))
    .sort()
    .map((path) => [path, readFileSync(path)]);
}

test("version CLI exits distinctly and leaves the temporary design-system files byte-identical", async (t) => {
  const root = mkdtempSync(join(tmpdir(), "affect-versions-test-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, "scripts"));
  mkdirSync(join(root, "affect", "source"), { recursive: true });
  mkdirSync(join(root, "src", "styles"), { recursive: true });
  for (const script of ["affect-versions.mjs", "affect-registry.mjs"]) {
    copyFileSync(new URL("../scripts/" + script, import.meta.url), join(root, "scripts", script));
  }
  writeFileSync(join(root, LOCK_PATH), JSON.stringify(lock));
  writeFileSync(join(root, "affect/source/badge.json"), '{ "files": [{ "content": "badge upstream" }] }');
  writeFileSync(join(root, STYLESHEET), "/* fixture stylesheet */\n");
  const before = snapshot(root);
  const cases = [
    ["current", 0, /^All 2 components are current$/m],
    ["changed", 1, /^Updates available: badge$/m],
    ["reject", 2, /^Could not check: badge: offline fixture$/m],
    ["404", 2, /^Could not check: badge: HTTP 404$/m],
    ["non-json", 2, /^Could not check: badge: Invalid JSON response$/m],
    ["no-files", 2, /^Could not check: badge: Expected non-empty files\[0\]\.content$/m],
  ];
  for (const [outcome, code, message] of cases) {
    await t.test(outcome, () => {
      // Run the CLI entry function with injected responses in a separate Node process.
      const result = spawnSync(process.execPath, ["--input-type=module", "--eval", runFixture, "--", outcome], {
        cwd: root, encoding: "utf8", timeout: 10_000,
      });
      const output = result.stdout + result.stderr;
      assert.ifError(result.error);
      assert.equal(result.status, code, output);
      assert.match(output, message);
      if (code === 2) assert.doesNotMatch(output, /current/);
      assert.deepEqual(snapshot(root), before);
    });
  }

  await t.test("direct command entry point fails with fetch disabled", () => {
    const preload = "data:text/javascript," + encodeURIComponent(offline);
    const result = spawnSync(process.execPath, ["--import", preload, "scripts/affect-versions.mjs"], {
      cwd: root, encoding: "utf8", timeout: 10_000,
    });
    assert.ifError(result.error);
    assert.equal(result.status, 2, result.stderr);
    assert.match(result.stderr, /Could not check: text-field: Network is disabled/);
    assert.doesNotMatch(result.stdout + result.stderr, /current/);
    assert.deepEqual(snapshot(root), before);
  });
});
