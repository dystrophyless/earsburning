import assert from "node:assert/strict";
import test from "node:test";

import { apply, createGuard, decide } from "./guard.js";

const wait = () => new Promise((resolve) => setTimeout(resolve, 5));

function fakeKv() {
  const kv = {
    value: undefined,
    writes: 0,
    failing: false,
    async get() {
      await wait();
      return structuredClone(kv.value);
    },
    async set(key, value) {
      await wait();
      if (kv.failing) throw new Error("disk full");
      kv.value = structuredClone(value);
      kv.writes += 1;
    },
  };
  return kv;
}

const ctx = (threadId, extra = {}) => ({
  threadId,
  title: "",
  projectId: "proj",
  parentThreadId: null,
  senderThreadId: null,
  initiator: "agent",
  permissionMode: "auto",
  environmentPath: null,
  ...extra,
});
const child = (threadId, extra) => ctx(threadId, { parentThreadId: "root", ...extra });
const userTyped = (threadId) => ctx(threadId, { initiator: "user" });

async function setup(limit = 2) {
  const kv = fakeKv();
  const guard = createGuard(kv);
  await guard.rpc("begin", { token: "t1", limit, project: "proj" });
  await guard.rpc("bind", {
    token: "t1", work: "w-1", thread: "root", issue: 7,
    worktree: "D:\\Repo\\.worktrees\\issue-7",
  });
  return { kv, guard };
}

const action = async (guard, context) => (await guard.dispatch(context)).action;
const statusOf = (guard) => guard.rpc("status", { token: "t1" });
const end = (guard, cancelled, released) =>
  guard.rpc("end", { token: "t1", cancelled, released });

test("concurrent first dispatches at the last slot allow exactly one", async () => {
  const { guard } = await setup(1);
  const results = await Promise.all([action(guard, child("a")), action(guard, child("b"))]);
  assert.deepEqual(results.sort(), ["proceed", "reject"]);
  const state = await statusOf(guard);
  assert.equal(state.counted, 1);
  assert.equal(state.limitHit, true);
  assert.deepEqual(state.rejected, [{ thread: "b", reason: "limit" }]);
});

test("the slot is saved before the decision resolves", async () => {
  const { kv, guard } = await setup();
  await guard.dispatch(child("a"));
  assert.deepEqual(kv.value.requests.t1.counted, ["a"]);
});

test("a failed write rejects a tree thread and the queue keeps working", async () => {
  const { kv, guard } = await setup();
  kv.failing = true;
  assert.equal(await action(guard, child("a")), "reject");
  assert.equal(await action(guard, userTyped("other")), "proceed");
  await assert.rejects(guard.rpc("begin", { token: "t2", limit: 1, project: "proj" }));
  kv.failing = false;
  assert.equal(await action(guard, child("a")), "proceed");
});

test("a failed read rejects known tree threads only", async () => {
  const { kv, guard } = await setup();
  kv.get = async () => { throw new Error("locked"); };
  assert.equal(await action(guard, child("a")), "reject");
  assert.equal(await action(guard, userTyped("other")), "proceed");
});

test("an end running beside a dispatch is not overwritten", async () => {
  const { kv, guard } = await setup();
  await Promise.all([guard.dispatch(child("a")), end(guard, true, false)]);
  assert.equal(kv.value.requests.t1.cancelled, true);
  assert.deepEqual(kv.value.requests.t1.counted, ["a"]);
});

test("a thread is counted once", async () => {
  const { kv, guard } = await setup(1);
  await guard.dispatch(child("a"));
  const writes = kv.writes;
  assert.equal(await action(guard, child("a")), "proceed");
  assert.equal(await action(guard, ctx("a", { initiator: "system" })), "proceed");
  assert.equal(kv.writes, writes);
  assert.equal((await statusOf(guard)).counted, 1);
});

test("threads are attributed by parent, sender, title and worktree", async () => {
  const { guard } = await setup(10);
  await guard.dispatch(child("a"));
  await guard.dispatch(ctx("b", { senderThreadId: "a" }));
  await guard.dispatch(ctx("c", { title: "#7 Dev" }));
  await guard.dispatch(ctx("d", { environmentPath: "d:/repo/.worktrees/issue-7/" }));
  await guard.dispatch(ctx("next", { title: "#7 orchestrator [eb-w-1-abcd]", initiator: "user" }));
  await guard.dispatch(ctx("chat", { title: "phone request [eb-bridge-t1]", initiator: "user" }));
  const state = await statusOf(guard);
  assert.equal(state.counted, 4);
  assert.deepEqual(state.threads.sort(), ["a", "b", "c", "chat", "d", "next", "root"]);
});

test("unrelated threads proceed without a write", async () => {
  const { kv, guard } = await setup();
  const writes = kv.writes;
  for (const context of [
    userTyped("x"),
    ctx("x", { title: "#70 Dev" }),
    ctx("x", { title: "notes on #7 ", initiator: "user", permissionMode: "full" }),
    ctx("x", { initiator: "user", environmentPath: "D:/Repo/.worktrees/issue-70" }),
    ctx("x", { parentThreadId: "elsewhere", senderThreadId: "elsewhere" }),
  ]) {
    assert.equal(await action(guard, context), "proceed");
  }
  assert.equal(kv.writes, writes);
});

test("a spawn without parent or sender is linked by title or worktree and limited", async () => {
  // bb reports every `bb thread spawn` as initiator "user" with no sender.
  const links = [{ title: "#7 Dev" }, { environmentPath: "D:/Repo/.worktrees/issue-7" }];
  for (const [first, second] of [links, [...links].reverse()]) {
    const { guard } = await setup(1);
    const spawn = (threadId, link) => ctx(threadId, { initiator: "user", ...link });
    assert.equal(await action(guard, spawn("a", first)), "proceed");
    assert.equal(await action(guard, spawn("b", second)), "reject");
    const state = await statusOf(guard);
    assert.equal(state.counted, 1);
    assert.equal(state.limitHit, true);
    assert.deepEqual(state.rejected, [{ thread: "b", reason: "limit" }]);
  }
});

test("an Issue title links a chat only inside the bound project", async () => {
  const { guard } = await setup(1);
  const chat = (threadId, extra) =>
    ctx(threadId, { title: "#7 Dev", initiator: "user", ...extra });
  assert.equal(await action(guard, chat("a")), "proceed");
  for (const projectId of ["other", null, undefined]) {
    const elsewhere = chat(`in-${projectId}`, { projectId, permissionMode: "full" });
    assert.equal(await action(guard, elsewhere), "proceed");
    assert.equal(await action(guard, { ...elsewhere, permissionMode: "auto" }), "proceed");
  }
  assert.equal(await action(guard, chat("b")), "reject");
  const state = await statusOf(guard);
  assert.deepEqual(state.threads.sort(), ["a", "b", "root"]);
});

test("a tree thread without automatic review is rejected", async () => {
  const { guard } = await setup();
  assert.equal(await action(guard, child("a", { permissionMode: "full" })), "reject");
  assert.equal(await action(guard, ctx("root", { permissionMode: "accept-edits" })), "reject");
  const state = await statusOf(guard);
  assert.equal(state.counted, 0);
  assert.equal(state.rejected[0].reason, "mode");
});

test("a cancelled tree rejects everything, then only the user in an old chat", async () => {
  const { guard } = await setup();
  await guard.dispatch(child("a"));
  await end(guard, true, false);
  assert.equal(await action(guard, userTyped("root")), "reject");
  assert.equal(await action(guard, child("a")), "reject");

  await end(guard, true, true);
  assert.equal(await action(guard, userTyped("root")), "proceed");
  assert.equal(await action(guard, ctx("root", { initiator: "system" })), "reject");
  assert.equal(await action(guard, userTyped("a")), "reject");
  const replacement = ctx("late", { title: "#7 orchestrator [eb-w-1-ffff]", initiator: "user" });
  assert.equal(await action(guard, replacement), "reject");
  assert.equal(await action(guard, replacement), "reject");
  assert.equal((await statusOf(guard)).rejected.at(-1).reason, "cancelled");
});

test("a cancelled Issue can be resumed on the computer, but not by the old tree", async () => {
  const { guard } = await setup();
  await guard.dispatch(child("a"));
  const resumed = (threadId) => ctx(threadId, {
    title: "#7 Dev",
    parentThreadId: "computer",
    senderThreadId: "computer",
    environmentPath: "D:/Repo/.worktrees/issue-7",
  });
  const late = ctx("late", { title: "#7 orchestrator [eb-w-1-ffff]", initiator: "system" });

  for (const released of [false, true]) {
    await end(guard, true, released);
    assert.equal(await action(guard, userTyped("computer")), "proceed");
    assert.equal(await action(guard, resumed(`role-${released}`)), "proceed");
    assert.equal(await action(guard, late), "reject");
    for (const parentThreadId of ["root", "a", "late"]) {
      const descendant = { ...resumed(`from-${parentThreadId}`), parentThreadId };
      assert.equal(await action(guard, descendant), "reject");
    }
    assert.equal(await action(guard, ctx("sent", { senderThreadId: "a" })), "reject");
  }
});

test("ending deletes a finished request and keeps twenty tombstones", () => {
  let state;
  const run = (method, payload) => ({ state } = apply(state, method, payload));
  run("begin", { token: "done", limit: 1, project: "proj" });
  run("end", { token: "done", cancelled: false, released: false });
  assert.deepEqual(state.requests, {});
  for (let n = 0; n < 21; n += 1) {
    run("begin", { token: `c${n}`, limit: 1, project: "proj" });
    run("end", { token: `c${n}`, cancelled: true, released: true });
  }
  assert.equal(Object.keys(state.requests).length, 20);
  assert.equal(state.requests.c0, undefined);
  assert.deepEqual(run("end", { token: "nope", cancelled: true, released: false }).result, { ok: true });
});

test("apply and decide leave their input state unchanged", () => {
  const { state } = apply(undefined, "begin", { token: "t1", limit: 1, project: "proj" });
  const before = structuredClone(state);
  apply(state, "end", { token: "t1", cancelled: true, released: false });
  decide(state, ctx("chat", { title: "[eb-bridge-t1]" }));
  assert.deepEqual(state, before);
  assert.throws(() => apply(state, "begin", { token: "t2", limit: 0, project: "proj" }));
  for (const project of [undefined, "", 7]) {
    assert.throws(() => apply(state, "begin", { token: "t2", limit: 1, project }));
  }
  assert.throws(() => apply(state, "toString", { token: "t1" }));
});
