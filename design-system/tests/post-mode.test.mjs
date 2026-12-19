import assert from "node:assert/strict";
import { test } from "node:test";
import { actionsFor, copyConfirmation } from "../src/discover/post-mode.ts";

test("full cards can edit, draft, and change decisions", () => {
  assert.deepEqual(actionsFor("full"), {
    edit: true, draft: true, skip: true, markReplied: true, restore: true, undo: true,
  });
  assert.equal(copyConfirmation("full", "Reddit"), "Copied. Paste it in the post on Reddit, then press Replied.");
});

test("restricted cards can edit and draft", () => {
  assert.deepEqual(actionsFor("restricted"), {
    edit: true, draft: true, skip: false, markReplied: false, restore: false, undo: false,
  });
  assert.equal(copyConfirmation("restricted", "Hacker News"), "Copied. Paste your reply on Hacker News.");
});

test("read-only cards can copy saved text without editing, drafting, or changing decisions", () => {
  assert.deepEqual(actionsFor("readonly"), {
    edit: false, draft: false, skip: false, markReplied: false, restore: false, undo: false,
  });
  assert.equal(copyConfirmation("readonly", "Stack Exchange"), "Copied. Paste your reply on Stack Exchange.");
});
