import type { BbPluginApi } from "@get-bb/plugin-sdk";

import { createGuard } from "./guard.js";

// A hand-written Standard Schema keeps the plugin free of runtime dependencies.
// guard.js validates each payload itself.
const anyJson = {
  "~standard": {
    version: 1 as const,
    vendor: "earsburning",
    validate: (value: unknown) => ({ value }),
  },
};
const method = { input: anyJson, output: anyJson };
const contract = { begin: method, bind: method, status: method, end: method };

export default function plugin(bb: BbPluginApi) {
  const guard = createGuard(bb.storage.kv);

  bb.experimental_hooks.on("message.dispatch", (ctx) =>
    // guard.dispatch never rejects its promise: errors become a decision.
    guard.dispatch({
      threadId: ctx.thread.id,
      title: ctx.thread.title ?? "",
      projectId: ctx.project.id,
      parentThreadId: ctx.parentThreadId ?? null,
      senderThreadId: ctx.senderThreadId ?? null,
      initiator: ctx.initiator,
      permissionMode: ctx.requestedExecution?.permissionMode ?? null,
      environmentPath: ctx.environment?.path ?? null,
    }),
  );

  bb.rpc.register(contract, {
    begin: (input: unknown) => guard.rpc("begin", input),
    bind: (input: unknown) => guard.rpc("bind", input),
    status: (input: unknown) => guard.rpc("status", input),
    end: (input: unknown) => guard.rpc("end", input),
  });
}
