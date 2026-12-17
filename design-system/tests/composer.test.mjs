// Reply composer contract: D13 safeguards and UX12–UX18.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  canGenerate,
  canPost,
  draftKey,
  emptyDraft,
  reduce,
  reduceDrafts,
  restore,
} from "../src/discover/composer.ts";

const open = { kind: "available" };
const result = { url: "https://example.com/r/1", at: "10:42", account: "u/founder", target: "r/example" };
const run = (events, start = emptyDraft("a/c1/u")) => events.reduce(reduce, start);

test("a generated draft fills an empty composer and is never sent", () => {
  const d = run([{ type: "generate", requestId: "g1" }, { type: "generated", requestId: "g1", text: "Hi" }]);
  assert.equal(d.text, "Hi");
  assert.equal(d.status, "idle");
  assert.equal(d.posted, undefined);
});

test("a generated draft never replaces typed text without consent", () => {
  let d = run([
    { type: "edit", text: "My own words" },
    { type: "generate", requestId: "g1" },
    { type: "edit", text: "My own words, more" }, // typing continues while generating
    { type: "generated", requestId: "g1", text: "Draft" },
  ]);
  assert.equal(d.status, "consent");
  assert.equal(d.text, "My own words, more");
  assert.equal(canPost(d, open).ok, false);
  assert.equal(reduce(d, { type: "edit", text: "x" }), d, "editing waits for the choice");
  const kept = reduce(d, { type: "keep-mine" });
  assert.equal(kept.text, "My own words, more");
  d = reduce(d, { type: "accept-draft" });
  assert.equal(d.text, "Draft");
});

test("a stopped or stale generation is ignored", () => {
  const d = run([
    { type: "generate", requestId: "g1" },
    { type: "stop-generating" },
    { type: "generated", requestId: "g1", text: "Late" },
  ]);
  assert.equal(d.text, "");
  assert.equal(d.status, "idle");
});

test("a late result reaches only the conversation that asked for it", () => {
  const k1 = draftKey("product-a", "c1", "u/founder");
  const k2 = draftKey("product-a", "c2", "u/founder");
  let drafts = {};
  drafts = reduceDrafts(drafts, k1, { type: "generate", requestId: "g1" });
  drafts = reduceDrafts(drafts, k2, { type: "edit", text: "Reply to c2" });
  // The founder is now on c2; the answer for c1 arrives.
  drafts = reduceDrafts(drafts, k1, { type: "generated", requestId: "g1", text: "For c1" });
  // A misrouted answer is ignored because the request id does not match.
  drafts = reduceDrafts(drafts, k2, { type: "generated", requestId: "g1", text: "For c1" });
  assert.equal(drafts[k1].text, "For c1");
  assert.equal(drafts[k2].text, "Reply to c2");
  assert.equal(drafts[k2].status, "idle");
});

test("drafts are separate per product and posting account", () => {
  assert.notEqual(draftKey("a", "c1", "u/one"), draftKey("a", "c1", "u/two"));
  assert.notEqual(draftKey("a", "c1", "u/one"), draftKey("b", "c1", "u/one"));
});

test("a rejected post keeps the text and allows an explicit retry", () => {
  let d = run([
    { type: "edit", text: "Reply" },
    { type: "post", requestId: "p1", availability: open },
    { type: "post-rejected", requestId: "p1", reason: "Replies are now closed." },
  ]);
  assert.equal(d.status, "rejected");
  assert.equal(d.text, "Reply");
  assert.match(d.message.text, /still here/);
  assert.equal(canPost(d, open).ok, true);
});

test("an unknown result blocks a repeat send until it is checked", () => {
  let d = run([
    { type: "edit", text: "Reply" },
    { type: "post", requestId: "p1", availability: open },
    { type: "post-unknown", requestId: "p1" },
  ]);
  assert.equal(d.status, "unknown");
  assert.equal(canPost(d, open).ok, false);
  assert.equal(reduce(d, { type: "post", requestId: "p2", availability: open }), d);
  assert.equal(reduce(d, { type: "edit", text: "changed" }), d, "text is locked while unknown");
  d = reduce(d, { type: "check", requestId: "k1" });
  assert.equal(d.status, "checking");
  const found = reduce(d, { type: "check-found", requestId: "k1", result });
  assert.equal(found.status, "posted");
  assert.equal(found.posted.url, result.url);
  const absent = reduce(d, { type: "check-absent", requestId: "k1" });
  assert.equal(absent.status, "idle");
  assert.equal(canPost(absent, open).ok, true);
});

test("a send in flight during a reload is restored as unknown, never as failed", () => {
  const d = run([{ type: "edit", text: "Reply" }, { type: "post", requestId: "p1", availability: open }]);
  const restored = restore(JSON.parse(JSON.stringify(d)));
  assert.equal(restored.status, "unknown");
  assert.equal(restored.text, "Reply");
  assert.equal(restore({ ...d, status: "generating" }).status, "idle");
});

test("double activation cannot create two posts", () => {
  const d = run([
    { type: "edit", text: "Reply" },
    { type: "post", requestId: "p1", availability: open },
    { type: "post", requestId: "p2", availability: open },
  ]);
  assert.equal(d.requestId, "p1");
});

test("posting is unavailable with a reason for every non-available state", () => {
  const d = run([{ type: "edit", text: "Reply" }]);
  for (const kind of ["view-only", "posting-off", "connection-expired", "availability-unknown"]) {
    const v = canPost(d, { kind, reason: `reason ${kind}` });
    assert.deepEqual(v, { ok: false, reason: `reason ${kind}` });
    assert.equal(reduce(d, { type: "post", requestId: "p", availability: { kind, reason: "r" } }), d);
  }
  assert.equal(canGenerate(d, { kind: "view-only", reason: "Replies are closed." }).ok, false);
  assert.equal(canGenerate(d, { kind: "posting-off", reason: "off" }).ok, true, "drafting stays possible");
  assert.deepEqual(canPost(emptyDraft("k"), open), { ok: false, reason: "Write a reply first." });
});

test("a posted reply keeps its durable result and locks the text", () => {
  const d = run([
    { type: "edit", text: "Reply" },
    { type: "post", requestId: "p1", availability: open },
    { type: "post-succeeded", requestId: "p1", result },
  ]);
  assert.equal(d.status, "posted");
  assert.deepEqual(d.posted, result);
  assert.equal(reduce(d, { type: "edit", text: "x" }), d);
});
