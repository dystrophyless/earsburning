// Match badge: share of confirmed requirements, capped at Weak by any misfit.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fitHint, fitOf, passesMinimum, relevance } from "../src/discover/fit.ts";

const yes = (need) => ({ need, fit: "supported", evidence: { fact: "It does", source: "Founder", checked: "2026-12-01" } });
const no = (need, reason) => ({ need, fit: "unsupported", reason });
const unknown = (need) => ({ need, fit: "unknown" });

test("unchecked and empty lists are not scored", () => {
  assert.equal(fitOf(undefined).kind, "unchecked");
  assert.equal(fitOf([]).kind, "none");
  assert.match(fitHint(fitOf(undefined)), /Not checked/);
});

test("the score is the share of confirmed requirements; unknown never counts as confirmed", () => {
  const f = fitOf([yes("a"), yes("b"), yes("c"), unknown("d")]);
  assert.equal(f.score, 75);
  assert.equal(f.band, "good");
  assert.equal(f.capped, false);
  assert.match(f.reason, /Not confirmed: d/);
});

test("one misfit caps the badge at Weak and becomes the main reason", () => {
  const reason = "Asks for LinkedIn on the free plan; you have it on paid plans only.";
  const f = fitOf([yes("a"), yes("b"), yes("c"), no("LinkedIn on the free plan", reason)]);
  assert.equal(f.score, 75);
  assert.equal(f.band, "weak");
  assert.equal(f.effective, 49);
  assert.equal(f.reason, reason);
  assert.ok(fitHint(f).startsWith(`Weak match. ${reason}`));
  assert.equal(passesMinimum(f, 50), false);
});

test("all confirmed is a strong match with a plain reason", () => {
  const f = fitOf([yes("a"), yes("b")]);
  assert.equal(f.score, 100);
  assert.equal(f.band, "strong");
  assert.match(f.reason, /All 2 requirements/);
  assert.equal(fitHint(f), "Strong match. Your product facts confirm all 2 requirements.");
});

test("band boundaries: 50 moderate, 70 good, 81 strong", () => {
  const make = (n, of) => fitOf([...Array(n)].map((_, i) => yes(`y${i}`)).concat([...Array(of - n)].map((_, i) => unknown(`u${i}`))));
  assert.equal(make(1, 2).band, "moderate");
  assert.equal(make(7, 10).band, "good");
  assert.equal(make(4, 5).band, "good");
  assert.equal(make(9, 11).band, "strong");
  assert.equal(make(2, 5).band, "weak");
});

test("filters keep unchecked posts and sorting puts them after scored ones", () => {
  assert.equal(passesMinimum(fitOf(undefined), 90), true);
  assert.ok(relevance(fitOf(undefined)) < relevance(fitOf([no("x")])));
});
