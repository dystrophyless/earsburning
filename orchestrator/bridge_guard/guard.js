// Supervises the local Telegram bridge process with no SDK import.

import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BRIDGE_ARGS = Object.freeze(["-B", "-m", "orchestrator", "bridge", "run", "--supervised"]);
const CHECK_FAILED_PREFIX = "bridge: check failed:";
const DEFAULT_HEARTBEAT_MS = 10_000;
const DEFAULT_STOP_TIMEOUT_MS = 3_000;

export function defaultCheckoutDir() {
  return path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
}

function redact(text, secret) {
  if (!secret || !text.includes(secret)) return text;
  return text.replaceAll(secret, "[redacted]");
}

function formatError(name, secret) {
  const safe = redact(String(name ?? ""), secret).trim() || "unknown error";
  return `Telegram is not connected: ${safe}`;
}

function missingSettings(botToken, ownerId) {
  const missing = [];
  if (!botToken) missing.push("botToken");
  if (!ownerId) missing.push("ownerId");
  return missing.length ? `missing ${missing.join(" and ")}` : null;
}

function createLineReader(onLine) {
  let buffer = "";
  return {
    push(chunk) {
      buffer += String(chunk);
      let index = buffer.indexOf("\n");
      while (index !== -1) {
        onLine(buffer.slice(0, index).replace(/\r$/, ""));
        buffer = buffer.slice(index + 1);
        index = buffer.indexOf("\n");
      }
    },
    flush() {
      if (!buffer) return;
      onLine(buffer.replace(/\r$/, ""));
      buffer = "";
    },
  };
}

function safeEndStdin(child) {
  try {
    if (child.stdin && !child.stdin.destroyed && !child.stdin.writableEnded) {
      child.stdin.end();
    }
  } catch {
    // Child may have closed stdin already.
  }
}

function safeKill(child, isExited) {
  if (isExited()) return;
  try {
    child.kill();
  } catch {
    // Child may have exited before kill ran.
  }
}

function writeHeartbeat(child) {
  try {
    if (child.stdin && !child.stdin.destroyed && !child.stdin.writableEnded) {
      child.stdin.write("\n");
    }
  } catch {
    // Child close handling reports the failure.
  }
}

function attachStreamReaders(child, onLine) {
  const readers = [];
  for (const stream of [child.stdout, child.stderr]) {
    if (!stream) continue;
    const reader = createLineReader(onLine);
    readers.push(reader);
    stream.on("data", (chunk) => reader.push(chunk));
    stream.on("error", () => {});
  }
  child.stdin?.on("error", () => {});
  return () => {
    for (const reader of readers) reader.flush();
  };
}

function exitName(code, signalName, lastCheckFailed) {
  if (lastCheckFailed) return lastCheckFailed;
  if (signalName) return `signal ${signalName}`;
  if (code === 2) return "configuration rejected (exit 2)";
  return `exit code ${code ?? "unknown"}`;
}

function runChild({
  spawnProcess,
  command,
  args,
  cwd,
  env,
  botToken,
  ownerId,
  heartbeatMs,
  stopTimeoutMs,
  stopSignal,
}) {
  return new Promise((resolve) => {
    let lastCheckFailed = null;
    let exited = false;
    let settled = false;
    let killTimer = null;
    let heartbeat = null;
    let stopping = false;

    const clearTimers = () => {
      if (heartbeat !== null) {
        clearInterval(heartbeat);
        heartbeat = null;
      }
      if (killTimer !== null) {
        clearTimeout(killTimer);
        killTimer = null;
      }
    };

    const childEnv = {
      ...env,
      EB_TELEGRAM_BOT_TOKEN: botToken,
      EB_TELEGRAM_OWNER_ID: ownerId,
    };

    let child;
    try {
      child = spawnProcess(command, [...args], {
        cwd,
        env: childEnv,
        detached: false,
        stdio: ["pipe", "pipe", "pipe"],
        windowsHide: true,
      });
    } catch (error) {
      resolve({ code: null, name: error?.code || error?.message || "spawn failed" });
      return;
    }

    const flushStreams = attachStreamReaders(child, (line) => {
      if (line.startsWith(CHECK_FAILED_PREFIX)) {
        lastCheckFailed = line.slice(CHECK_FAILED_PREFIX.length).trim();
      }
    });

    const stop = () => {
      if (stopping || exited) return;
      stopping = true;
      if (heartbeat !== null) {
        clearInterval(heartbeat);
        heartbeat = null;
      }
      safeEndStdin(child);
      killTimer = setTimeout(() => safeKill(child, () => exited), stopTimeoutMs);
    };

    const finish = (result) => {
      if (settled) return;
      settled = true;
      clearTimers();
      stopSignal.removeEventListener("abort", stop);
      resolve(result);
    };

    heartbeat = setInterval(() => writeHeartbeat(child), heartbeatMs);
    stopSignal.addEventListener("abort", stop, { once: true });
    if (stopSignal.aborted) stop();

    child.once("exit", () => {
      exited = true;
      clearTimers();
    });
    child.once("error", (error) => {
      exited = true;
      flushStreams();
      finish({
        code: null,
        name: lastCheckFailed || error?.code || error?.message || "spawn failed",
      });
    });
    child.once("close", (code, signalName) => {
      exited = true;
      flushStreams();
      finish({
        code,
        name: exitName(code, signalName, lastCheckFailed),
      });
    });
  });
}

export function createSupervisor({
  getSettings,
  onSettingsChange,
  needsConfiguration,
  spawnProcess = spawn,
  cwd = defaultCheckoutDir(),
  command = "python",
  args = BRIDGE_ARGS,
  env = process.env,
  heartbeatMs = DEFAULT_HEARTBEAT_MS,
  stopTimeoutMs = DEFAULT_STOP_TIMEOUT_MS,
}) {
  async function start(signal) {
    let version = 0;
    let wake = null;
    let activeStop = null;

    const notifyChange = () => {
      version += 1;
      activeStop?.abort();
      const resolveWait = wake;
      wake = null;
      resolveWait?.();
    };

    const waitForChangeOrAbort = () =>
      new Promise((resolve) => {
        if (signal.aborted) {
          resolve();
          return;
        }
        const done = () => {
          signal.removeEventListener("abort", done);
          if (wake === done) wake = null;
          resolve();
        };
        wake = done;
        signal.addEventListener("abort", done, { once: true });
      });

    const unsubscribe = onSettingsChange?.(notifyChange);
    try {
      while (!signal.aborted) {
        const startVersion = version;
        const raw = (await getSettings()) ?? {};
        if (signal.aborted) return;
        if (version !== startVersion) continue;

        const botToken = String(raw.botToken ?? "").trim();
        const ownerId = String(raw.ownerId ?? "").trim();
        const missing = missingSettings(botToken, ownerId);
        if (missing) {
          needsConfiguration(formatError(missing, botToken));
          if (version === startVersion) await waitForChangeOrAbort();
          continue;
        }

        const runController = new AbortController();
        const onAbort = () => runController.abort();
        activeStop = runController;
        signal.addEventListener("abort", onAbort, { once: true });
        if (signal.aborted) runController.abort();

        let outcome;
        try {
          outcome = await runChild({
            spawnProcess,
            command,
            args,
            cwd,
            env,
            botToken,
            ownerId,
            heartbeatMs,
            stopTimeoutMs,
            stopSignal: runController.signal,
          });
        } finally {
          signal.removeEventListener("abort", onAbort);
          if (activeStop === runController) activeStop = null;
        }

        if (signal.aborted) return;
        if (version !== startVersion) continue;
        if (outcome.code === 2) {
          needsConfiguration(formatError(outcome.name, botToken));
          if (version === startVersion) await waitForChangeOrAbort();
          continue;
        }
        throw new Error(formatError(outcome.name, botToken));
      }
    } finally {
      if (typeof unsubscribe === "function") unsubscribe();
    }
  }

  return { start };
}
