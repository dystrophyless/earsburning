import { fileURLToPath, pathToFileURL } from "node:url";
import { readLock, versions } from "./affect-registry.mjs";

export async function runVersions(root, fetchImpl = globalThis.fetch) {
  let lock;
  try {
    lock = readLock(root);
  } catch (error) {
    console.error(`Could not check: ${error.item ?? "lock"}: ${error.message}`);
    return 2;
  }

  const { current, changed, errors } = await versions(lock, fetchImpl);
  if (errors.length) {
    for (const { item, reason } of errors) console.error(`Could not check: ${item}: ${reason}`);
    return 2;
  }
  if (changed.length) {
    console.log(`Updates available: ${changed.join(", ")}`);
    return 1;
  }
  console.log(`All ${current.length} components are current`);
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = await runVersions(fileURLToPath(new URL("../", import.meta.url)));
}
