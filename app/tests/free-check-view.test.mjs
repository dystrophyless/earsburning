import assert from "node:assert/strict";
import { test } from "node:test";
import { checkStage, draftCounter, draftResponse, frozenCopy, outcomeCopy, unscoredLine } from "../src/free-check-view.ts";

const result = (over = {}) => ({
  check_id: 7, seq: 1, qualifying: 5, outcome: "offer", sources: ["Reddit", "X", "Threads"], terms: ["a b", "c"],
  window: { start: "2026-11-20T00:00:00Z", end: "2026-12-20T00:00:00Z" }, ...over,
});
const NOTE_YES = "Both plans start with a 7-day free trial. A card is required, and we'll email you 2 days before the first charge.";
const NOTE_NO = "You've already used your free trial. You'll be charged when you subscribe.";

test("offer copy for both eligibility forms", () => {
  const yes = outcomeCopy(result(), true, "unavailable");
  assert.equal(yes.title, "We found 5 posts with a match of 70% or higher.");
  assert.equal(yes.body, "Keep watching for new posts with Starter at $19 / month or Pro at $39 / month.");
  assert.equal(yes.note, NOTE_YES);
  assert.equal(yes.action.label, "Compare plans");
  const no = outcomeCopy(result(), false, "unavailable");
  assert.equal(no.note, NOTE_NO);
  assert.equal(no.action.label, "Choose a plan");
});

test("quiet copy shows the rerun line only while available", () => {
  const open = outcomeCopy(result({ outcome: "quiet", qualifying: 1 }), true, "available");
  assert.equal(open.title, "This category is quiet right now.");
  assert.equal(open.note, "Edit your search phrases and run one more free check.");
  assert.equal(open.action.label, "Edit search phrases");
  assert.deepEqual(open.details.map(([k]) => k), ["Sources", "Phrases", "Dates"]);
  assert.equal(open.details[0][1], "Reddit, X and Threads");
  assert.equal(open.details[1][1], "a b, c");
  for (const rerun of ["unavailable", "used"]) {
    const closed = outcomeCopy(result({ outcome: "quiet" }), false, rerun);
    assert.equal(closed.note, null);
    assert.equal(closed.action, null);
  }
});

test("counter and unscored line", () => {
  assert.equal(draftCounter(2), "AI drafts: 2 of 3 used");
  assert.equal(draftCounter(3), "AI drafts: 3 of 3 used");
  assert.equal(unscoredLine(0), null);
  assert.equal(unscoredLine(4), "4 posts couldn't be scored and aren't shown.");
});

test("stage follows attempt and result, including a failed rerun", () => {
  const view = (state, withResult) => ({ attempt: { state }, result: withResult ? result() : null });
  assert.equal(checkStage(null, "none"), "ready");
  assert.equal(checkStage(null, "running"), "running");
  assert.equal(checkStage(null, "done"), "loading");
  assert.equal(checkStage(view("failed", false), "failed"), "failed");
  assert.equal(checkStage(view("failed", true), "failed"), "failed-rerun");
  assert.equal(checkStage(view("running", true), "done"), "running");
  assert.equal(checkStage(view("done", true), "done"), "result");
});

test("a reply for another check updates only the saved-drafts count", () => {
  assert.deepEqual(draftResponse(7, { text: "x", check_id: 7, drafts_used: 2 }), { savedOnly: false, used: 2 });
  assert.deepEqual(draftResponse(7, { text: "x", check_id: 7, drafts_used: 2, current: false }), { savedOnly: true });
  assert.deepEqual(draftResponse(7, { text: "x", check_id: 6, drafts_used: 3 }), { savedOnly: true });
  assert.deepEqual(draftResponse(7, { text: "x" }), { savedOnly: true });
});

test("frozen banner rows", () => {
  const base = { trial_eligible: true, ended: null, free_check: { checks_used: 0 } };
  const never = frozenCopy(base);
  assert.equal(never.title, "earsburning now needs a plan to keep looking for posts.");
  assert.equal(never.run, "primary");
  assert.equal(never.planAction, "See plans");
  const ended = frozenCopy({ ...base, ended: { plan: "starter", kind: "trial", date: "2026-12-10T00:00:00Z" } });
  assert.equal(ended.title, "Your feed is paused.");
  assert.match(ended.body, /^Your Starter trial ended on Dec \d+, 2026\. /);
  assert.equal(ended.run, "ghost");
  assert.equal(ended.planAction, "Choose a plan");
  const usedYes = frozenCopy({ ...base, free_check: { checks_used: 1 } });
  assert.equal(usedYes.planAction, "Start free trial");
  assert.ok(usedYes.body.endsWith(NOTE_YES));
  assert.equal(usedYes.run, null);
  const usedNo = frozenCopy({ ...base, trial_eligible: false, free_check: { checks_used: 2 } });
  assert.equal(usedNo.planAction, "Choose a plan");
  assert.ok(usedNo.body.endsWith(NOTE_NO));
});
