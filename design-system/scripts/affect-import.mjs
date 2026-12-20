import { existsSync, mkdirSync, readFileSync, renameSync, rmdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import {
  AffectError, LOCK_PATH, PINNED, REGISTRY, STYLESHEET, check, componentPath, itemUrl,
  parseItem, readLock, renderStylesheet, requestItem, sha256, sourcePath, transform,
} from "./affect-registry.mjs";

function prepare(item, raw, retrieved) {
  let json;
  try {
    json = JSON.parse(raw);
  } catch {
    throw new AffectError("invalid", item, "Invalid JSON response");
  }
  const content = parseItem(json, item);
  const upstreamPath = json.files[0].path;
  if (typeof upstreamPath !== "string" || !upstreamPath.trim()) {
    throw new AffectError("invalid", item, "Expected files[0].path");
  }
  const { tsx, css } = transform(item, content);
  const entry = {
    name: item, style: "classic", url: itemUrl(item), upstreamPath,
    upstreamSha256: sha256(content), componentPath: componentPath(item),
    componentSha256: sha256(tsx), cssSha256: sha256(css), retrieved, license: "MIT",
  };
  return { entry, raw, tsx, css };
}

function prepareRecorded(root, entry) {
  let raw;
  try {
    raw = readFileSync(join(root, sourcePath(entry.name)));
  } catch (error) {
    throw new AffectError("invalid", entry.name, error.message);
  }
  const result = prepare(entry.name, raw, entry.retrieved);
  if (entry.upstreamSha256 !== result.entry.upstreamSha256) {
    throw new AffectError("invalid", entry.name, "Recorded source hash mismatch");
  }
  return result;
}

function publish(root, staging, outputs) {
  const createdDirectories = [];
  function ensureDirectory(dir) {
    if (existsSync(dir)) return;
    ensureDirectory(dirname(dir));
    mkdirSync(dir);
    createdDirectories.push(dir);
  }

  const published = [];
  let label = "output";
  try {
    const pending = outputs.map(({ path, text, item }, index) => {
      label = item;
      const target = join(root, path);
      const next = join(staging, `${index}.next`);
      const backup = existsSync(target) ? join(staging, `${index}.old`) : undefined;
      if (backup) writeFileSync(backup, readFileSync(target));
      writeFileSync(next, text);
      return { target, next, backup, item };
    });
    for (const file of pending) {
      label = file.item;
      ensureDirectory(dirname(file.target));
      renameSync(file.next, file.target);
      published.push(file);
    }
  } catch (error) {
    for (const { target, backup } of published.reverse()) {
      if (backup) renameSync(backup, target);
      else rmSync(target);
    }
    for (const dir of createdDirectories.reverse()) rmdirSync(dir);
    throw new AffectError("invalid", label, error.message);
  }
}

async function importItems(root, args, fetchImpl, fromSource = false) {
  const names = args.length ? [...new Set(args)] : PINNED;
  for (const item of names) {
    if (!PINNED.includes(item)) throw new AffectError("invalid", item, "Unknown pinned item");
  }

  const retrieved = new Date().toISOString().slice(0, 10);
  const selected = new Map();
  for (const item of fromSource ? [] : names) {
    const response = await requestItem(item, fetchImpl);
    let raw;
    try {
      raw = Buffer.from(await response.arrayBuffer());
    } catch (error) {
      throw new AffectError("network", item, `Could not read response: ${error.message}`);
    }
    selected.set(item, prepare(item, raw, retrieved));
  }

  const staging = join(root, ".affect-import");
  mkdirSync(staging);
  try {
    const retained = new Map();
    if (fromSource) {
      const lock = new Map(readLock(root).items.map((entry) => [entry.name, entry]));
      for (const item of PINNED) {
        const entry = lock.get(item);
        if (!entry) throw new AffectError("invalid", item, "Missing registry lock entry");
        const result = prepareRecorded(root, entry);
        selected.set(item, {
          ...result,
          entry: { ...entry, componentSha256: result.entry.componentSha256, cssSha256: result.entry.cssSha256 },
        });
      }
    } else if (names.length < PINNED.length && existsSync(join(root, LOCK_PATH))) {
      for (const entry of readLock(root).items) {
        if (selected.has(entry.name)) continue;
        const previous = prepareRecorded(root, entry);
        if (entry.cssSha256 !== previous.entry.cssSha256) {
          throw new AffectError("invalid", entry.name, "Recorded source hash mismatch");
        }
        retained.set(entry.name, { ...previous, entry });
      }
    }

    const outputs = [];
    const items = [];
    const parts = [];
    for (const item of PINNED) {
      const result = selected.get(item) ?? retained.get(item);
      if (!result) continue;
      items.push(result.entry);
      parts.push({ item, sha256: result.entry.upstreamSha256, css: result.css });
      if (selected.has(item)) {
        if (!fromSource) outputs.push({ item, path: sourcePath(item), text: result.raw });
        outputs.push({ item, path: componentPath(item), text: result.tsx });
      }
    }
    outputs.push({ item: "stylesheet", path: STYLESHEET, text: renderStylesheet(parts) });
    const lock = { registry: REGISTRY, stylesheet: STYLESHEET, items };
    outputs.push({ item: "lock", path: LOCK_PATH, text: JSON.stringify(lock, null, 2) + "\n" });
    publish(root, staging, outputs);
    console.log(`${fromSource ? "Regenerated" : "Imported"} ${selected.size} affectUI Classic components`);
  } finally {
    rmSync(staging, { recursive: true });
  }
}

export async function runImport(root, args, fetchImpl = globalThis.fetch) {
  if (args.length === 1 && args[0] === "--check") {
    const problems = check(root);
    for (const problem of problems) console.error(problem);
    return problems.length ? 1 : 0;
  }
  try {
    if (args.length === 1 && args[0] === "--from-source") {
      await importItems(root, [], fetchImpl, true);
    } else {
      await importItems(root, args[0] === "import" ? args.slice(1) : args, fetchImpl);
    }
    return 0;
  } catch (error) {
    console.error(`Could not import: ${error.item ?? "registry"}: ${error.message}`);
    return 2;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = fileURLToPath(new URL("../", import.meta.url));
  process.exitCode = await runImport(root, process.argv.slice(2));
}
