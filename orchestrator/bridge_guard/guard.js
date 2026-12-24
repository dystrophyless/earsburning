// Limits the threads of one phone request. Pure state changes plus a
// serialized wrapper around the key-value store.

const KEY = "state";
const KEPT_TOMBSTONES = 20;
const KEPT_REJECTED = 100;

const PROCEED = Object.freeze({ action: "proceed" });
const MESSAGES = {
  cancelled: "This phone request has ended. No further messages are accepted.",
  mode: "Phone work runs only with automatic permission review.",
  limit: "The role thread limit for this phone request is reached.",
  error: "The phone request guard could not check this message.",
};

const reject = (reason) => ({ action: "reject", message: MESSAGES[reason] });
const emptyState = () => ({ requests: {}, tombstones: [] });

function requireText(value, name) {
  if (typeof value !== "string" || value === "") throw new Error(`invalid ${name}`);
  return value;
}

function begin(state, { token, limit, project }) {
  if (!Number.isInteger(limit) || limit < 1) throw new Error("invalid limit");
  requireText(project, "project");
  state.requests[token] ??= {
    token, limit, project, work: null, thread: null, issue: null, worktree: null,
    roots: [], counted: [], rejected: [], limitHit: false,
    cancelled: false, released: false,
  };
}

function addOnce(list, value) {
  if (!list.includes(value)) list.push(value);
}

function bind(state, payload) {
  const request = state.requests[payload.token];
  if (!request) throw new Error("unknown token");
  // A cancelled tree never gains a new root.
  if (request.cancelled) return;
  for (const field of ["work", "thread", "issue", "worktree"]) {
    request[field] = payload[field] || request[field];
  }
  if (request.thread) addOnce(request.roots, request.thread);
}

function treeThreads(request) {
  const rejected = request.rejected.map((entry) => entry.thread);
  return [...new Set([...request.roots, ...request.counted, ...rejected])];
}

function status(state, { token }) {
  const request = state.requests[token];
  if (!request) return { counted: 0, limitHit: false, threads: [], rejected: [] };
  return {
    counted: request.counted.length,
    limitHit: request.limitHit,
    threads: treeThreads(request),
    rejected: request.rejected.map((entry) => ({ ...entry })),
  };
}

function keepTombstone(state, token) {
  if (!state.tombstones.includes(token)) state.tombstones.push(token);
  while (state.tombstones.length > KEPT_TOMBSTONES) {
    delete state.requests[state.tombstones.shift()];
  }
}

function end(state, { token, cancelled, released }) {
  if (typeof cancelled !== "boolean") throw new Error("invalid cancelled");
  const request = state.requests[token];
  if (!request) return;
  if (!cancelled) {
    delete state.requests[token];
    state.tombstones = state.tombstones.filter((other) => other !== token);
    return;
  }
  request.cancelled = true;
  request.released = released === true;
  keepTombstone(state, token);
}

const METHODS = { begin, bind, status, end };

export function apply(state, method, payload) {
  if (!Object.hasOwn(METHODS, method)) throw new Error("unknown method");
  requireText(payload?.token, "token");
  if (method === "status") {
    return { state, result: status(state ?? emptyState(), payload) };
  }
  const next = structuredClone(state ?? emptyState());
  METHODS[method](next, payload);
  return { state: next, result: { ok: true } };
}

function normalizePath(path) {
  const slashed = path.replaceAll("\\", "/").replace(/\/+$/, "");
  return /^[a-z]:/i.test(slashed) ? slashed.toLowerCase() : slashed;
}

function titleTagged(request, ctx) {
  const title = ctx.title ?? "";
  if (title.includes(`[eb-bridge-${request.token}]`)) return true;
  return Boolean(request.work) && title.includes(`[eb-${request.work}-`);
}

function linkedToIssue(request, ctx) {
  // A cancelled tree is matched by lineage only, so the computer can resume the Issue.
  // The initiator says nothing here: bb reports "user" for agent spawns too.
  if (request.cancelled) return false;
  // Issue numbers repeat between projects, so a title links only inside this one.
  if (request.issue && ctx.projectId === request.project
    && (ctx.title ?? "").startsWith(`#${request.issue} `)) return true;
  return Boolean(request.worktree && ctx.environmentPath)
    && normalizePath(request.worktree) === normalizePath(ctx.environmentPath);
}

// Strongest link first: a root, a thread already seen, then the two ways a new
// thread joins a tree.
const LINKS = [
  ["root", (request, ctx) => request.roots.includes(ctx.threadId) || titleTagged(request, ctx)],
  ["member", (request, ctx) => treeThreads(request).includes(ctx.threadId)],
  ["member", (request, ctx) => {
    const tree = treeThreads(request);
    return tree.includes(ctx.parentThreadId) || tree.includes(ctx.senderThreadId);
  }],
  ["member", linkedToIssue],
];

function findTree(state, ctx) {
  const requests = Object.values(state?.requests ?? {})
    .sort((a, b) => Number(a.cancelled) - Number(b.cancelled));
  for (const [role, matches] of LINKS) {
    const request = requests.find((candidate) => matches(candidate, ctx));
    if (request) return { token: request.token, role };
  }
  return null;
}

function userTypedToRecordedRoot(request, ctx) {
  return request.released && request.roots.includes(ctx.threadId)
    && ctx.initiator === "user" && !ctx.parentThreadId && !ctx.senderThreadId;
}

function noteRejected(request, thread, reason) {
  request.rejected = request.rejected.filter((entry) => entry.thread !== thread);
  request.rejected.push({ thread, reason });
  request.rejected.splice(0, request.rejected.length - KEPT_REJECTED);
}

function refusal(request, role, ctx) {
  if (request.cancelled) return "cancelled";
  if (ctx.permissionMode !== "auto") return "mode";
  const isNew = role === "member" && !request.counted.includes(ctx.threadId);
  return isNew && request.counted.length >= request.limit ? "limit" : null;
}

// Changes the request in place and returns the decision.
function judge(request, role, ctx) {
  if (request.cancelled && userTypedToRecordedRoot(request, ctx)) return PROCEED;
  if (role === "root" && !request.cancelled) addOnce(request.roots, ctx.threadId);
  const reason = refusal(request, role, ctx);
  if (reason) {
    noteRejected(request, ctx.threadId, reason);
    if (reason === "limit") request.limitHit = true;
    return reject(reason);
  }
  if (role === "member") addOnce(request.counted, ctx.threadId);
  request.rejected = request.rejected.filter((entry) => entry.thread !== ctx.threadId);
  return PROCEED;
}

// Returns the given state object itself when nothing changed.
export function decide(state, ctx) {
  const found = findTree(state, ctx);
  if (!found) return { state, decision: PROCEED };
  const next = structuredClone(state);
  const decision = judge(next.requests[found.token], found.role, ctx);
  const changed = JSON.stringify(next) !== JSON.stringify(state);
  return { state: changed ? next : state, decision };
}

export function createGuard(kv) {
  let tail = Promise.resolve();
  // Last state known to be stored; it identifies tree threads when KV fails.
  let known = emptyState();

  const enqueue = (job) => {
    const result = tail.then(job);
    tail = result.catch(() => {});
    return result;
  };
  const read = async () => {
    known = (await kv.get(KEY)) ?? emptyState();
    return known;
  };
  const write = async (next, previous) => {
    if (next === previous) return;
    await kv.set(KEY, next);
    known = next;
  };

  return {
    /** @returns {Promise<{action: "proceed"} | {action: "reject", message: string}>} */
    dispatch: (ctx) => enqueue(async () => {
      try {
        const state = await read();
        const { state: next, decision } = decide(state, ctx);
        await write(next, state);
        return decision;
      } catch {
        return findTree(known, ctx) ? reject("error") : PROCEED;
      }
    }),
    rpc: (method, payload) => enqueue(async () => {
      const state = await read();
      const { state: next, result } = apply(state, method, payload);
      await write(next, state);
      return result;
    }),
  };
}
