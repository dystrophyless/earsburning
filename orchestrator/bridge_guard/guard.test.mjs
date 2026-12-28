import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import path from "node:path";
import { PassThrough } from "node:stream";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { createSupervisor, defaultCheckoutDir } from "./guard.js";

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function fakeChild({ onEnd, onKill } = {}) {
  const child = new EventEmitter();
  child.stdin = new PassThrough();
  child.stdout = new PassThrough();
  child.stderr = new PassThrough();
  child.heartbeats = "";
  child.stdinEnded = false;
  child.killed = 0;

  child.stdin.on("data", (chunk) => {
    child.heartbeats += String(chunk);
  });
  child.stdin.on("finish", () => {
    child.stdinEnded = true;
    onEnd?.(child);
  });
  child.kill = () => {
    child.killed += 1;
    onKill?.(child);
    return true;
  };
  child.finish = (code, signal = null) => {
    child.stdout.end();
    child.stderr.end();
    child.emit("exit", code, signal);
    child.emit("close", code, signal);
  };
  return child;
}

function harness(initialSettings = { botToken: "tok-secret-123", ownerId: "42" }, extra = {}) {
  let settings = initialSettings;
  const listeners = new Set();
  const notices = [];
  const spawns = [];
  const children = [];
  const spawnFactory = extra.spawnFactory ?? (() => fakeChild({ onEnd: (child) => child.finish(0) }));

  const supervisor = createSupervisor({
    getSettings: async () => settings,
    onSettingsChange: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    needsConfiguration: (message) => notices.push(message),
    spawnProcess: (command, args, options) => {
      const child = spawnFactory(spawns.length);
      spawns.push({ command, args, options });
      children.push(child);
      return child;
    },
    env: { PATH: "/usr/bin" },
    heartbeatMs: extra.heartbeatMs ?? 20,
    stopTimeoutMs: extra.stopTimeoutMs ?? 40,
    ...extra.options,
  });

  return {
    supervisor,
    notices,
    spawns,
    children,
    listenerCount: () => listeners.size,
    updateSettings(next) {
      settings = next;
      for (const listener of [...listeners]) listener(next);
    },
  };
}

test("spawns supervised bridge directly in checkout with settings env", async () => {
  const h = harness({ botToken: "tok-secret-123", ownerId: "42" }, {
    spawnFactory: () => fakeChild(),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  assert.equal(h.spawns.length, 1);
  const spawn = h.spawns[0];
  assert.equal(spawn.command, "python");
  assert.deepEqual(spawn.args, ["-B", "-m", "orchestrator", "bridge", "run", "--supervised"]);
  assert.equal(spawn.options.detached, false);
  assert.deepEqual(spawn.options.stdio, ["pipe", "pipe", "pipe"]);
  const expectedCwd = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
  assert.equal(spawn.options.cwd, expectedCwd);
  assert.equal(defaultCheckoutDir(), expectedCwd);
  assert.equal(spawn.options.env.EB_TELEGRAM_BOT_TOKEN, "tok-secret-123");
  assert.equal(spawn.options.env.EB_TELEGRAM_OWNER_ID, "42");
  assert.equal(spawn.options.env.PATH, "/usr/bin");

  controller.abort();
  h.children[0].finish(0);
  await run;
  assert.equal(h.listenerCount(), 0);
});

test("sends periodic newline heartbeats while running", async () => {
  const h = harness(undefined, {
    heartbeatMs: 15,
    spawnFactory: () => fakeChild(),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(65);
  assert.ok(h.children[0].heartbeats.length >= 2);
  assert.match(h.children[0].heartbeats, /^\n+$/);

  controller.abort();
  h.children[0].finish(0);
  await run;
});

test("clean abort closes stdin and does not kill a cooperative child", async () => {
  const h = harness(undefined, {
    stopTimeoutMs: 100,
    spawnFactory: () => fakeChild({ onEnd: (child) => setTimeout(() => child.finish(0), 5) }),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  controller.abort();
  await run;
  assert.equal(h.children[0].stdinEnded, true);
  assert.equal(h.children[0].killed, 0);
  assert.deepEqual(h.notices, []);
});

test("abort kills child after timeout when stdin close is ignored", async () => {
  const h = harness(undefined, {
    stopTimeoutMs: 25,
    spawnFactory: () => fakeChild({ onKill: (child) => child.finish(null, "SIGTERM") }),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  controller.abort();
  await run;
  assert.equal(h.children[0].stdinEnded, true);
  assert.equal(h.children[0].killed, 1);
});

test("crash throws using last check failed line across split chunks", async () => {
  const h = harness(undefined, { spawnFactory: () => fakeChild() });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  const child = h.children[0];
  child.stdout.write("bridge: check failed: first_problem\n");
  child.stderr.write("ordinary log\nbridge: check ");
  child.stderr.write("failed: bb_connection\r\n");
  child.finish(1);

  await assert.rejects(run, { message: "Telegram is not connected: bb_connection" });
  assert.deepEqual(h.notices, []);
  assert.equal(h.listenerCount(), 0);
});

test("exit without check failed line throws exit code message", async () => {
  const h = harness(undefined, { spawnFactory: () => fakeChild() });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  h.children[0].finish(1);

  await assert.rejects(run, { message: "Telegram is not connected: exit code 1" });
});

test("exit 2 reports needsConfiguration and waits until settings change", async () => {
  let secondReady = false;
  const h = harness({ botToken: "bad-tok", ownerId: "42" }, {
    spawnFactory: (index) => fakeChild({
      onEnd: (child) => child.finish(0),
      ...(index === 1 ? { onKill: (child) => child.finish(null, "SIGTERM") } : {}),
    }),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  h.children[0].stderr.write("bridge: check failed: bot_token\n");
  h.children[0].finish(2);

  await delay(30);
  assert.deepEqual(h.notices, ["Telegram is not connected: bot_token"]);
  assert.equal(h.spawns.length, 1);

  h.updateSettings({ botToken: "good-tok", ownerId: "42" });
  await delay(20);
  secondReady = h.spawns.length === 2;
  assert.equal(secondReady, true);
  assert.equal(h.spawns[1].options.env.EB_TELEGRAM_BOT_TOKEN, "good-tok");

  controller.abort();
  await run;
});

test("missing setting reports needsConfiguration and starts when configured", async () => {
  const h = harness({ botToken: "", ownerId: "42" }, { spawnFactory: () => fakeChild() });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(20);
  assert.equal(h.spawns.length, 0);
  assert.deepEqual(h.notices, ["Telegram is not connected: missing botToken"]);

  h.updateSettings({ botToken: "new-tok", ownerId: "42" });
  await delay(20);
  assert.equal(h.spawns.length, 1);
  assert.equal(h.spawns[0].options.env.EB_TELEGRAM_BOT_TOKEN, "new-tok");

  controller.abort();
  h.children[0].finish(0);
  await run;
});

test("settings change while running stops old child and restarts with new env", async () => {
  const h = harness({ botToken: "old-tok", ownerId: "1" }, {
    spawnFactory: () => fakeChild({ onEnd: (child) => child.finish(0) }),
  });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  assert.equal(h.spawns.length, 1);
  h.updateSettings({ botToken: "new-tok", ownerId: "2" });

  await delay(20);
  assert.equal(h.children[0].stdinEnded, true);
  assert.equal(h.spawns.length, 2);
  assert.equal(h.spawns[1].options.env.EB_TELEGRAM_BOT_TOKEN, "new-tok");
  assert.equal(h.spawns[1].options.env.EB_TELEGRAM_OWNER_ID, "2");

  controller.abort();
  await run;
});

test("token never appears in needsConfiguration or thrown error messages", async () => {
  const token = "123456:ABC-SECRET-TOKEN";
  const h = harness({ botToken: token, ownerId: "42" }, { spawnFactory: () => fakeChild() });
  const controller = new AbortController();
  const run = h.supervisor.start(controller.signal);

  await delay(10);
  h.children[0].stderr.write(`bridge: check failed: rejected ${token}\n`);
  h.children[0].finish(2);

  await delay(20);
  assert.equal(h.notices.length, 1);
  assert.equal(h.notices[0].includes(token), false);
  assert.match(h.notices[0], /^Telegram is not connected:/);

  h.updateSettings({ botToken: token, ownerId: "43" });
  await delay(20);
  h.children[1].stdout.write(`bridge: check failed: crash ${token}`);
  h.children[1].finish(1);

  await assert.rejects(run, (error) => {
    assert.equal(error.message.includes(token), false);
    assert.match(error.message, /^Telegram is not connected:/);
    return true;
  });
});

test("already aborted signal exits without spawning", async () => {
  const h = harness();
  const controller = new AbortController();
  controller.abort();

  await h.supervisor.start(controller.signal);
  assert.equal(h.spawns.length, 0);
  assert.deepEqual(h.notices, []);
  assert.equal(h.listenerCount(), 0);
});
