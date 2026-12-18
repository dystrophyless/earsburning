import { test } from "node:test";
import assert from "node:assert/strict";
import { fitHint, fitOf, matchLabel, passesMinimum, relevance } from "../src/discover/fit.ts";
import { conversations } from "../src/discover/fixtures.ts";

const linkedinReason = "Asks for LinkedIn on the free plan, but your product offers it only on paid plans.";
const capped = {
  state: "checked", percentage: 49, band: "weak", confirmed: 4, total: 5, reason: linkedinReason,
};
const allConfirmed = {
  state: "checked", percentage: 100, band: "strong", confirmed: 2, total: 2,
  reason: "All requirements are confirmed by your product facts.",
};
const noRequirements = {
  state: "no_requirements", percentage: null, band: null, confirmed: 0, total: 0,
  reason: "The post names no requirement to check against your product facts.",
};
const notChecked = {
  state: "not_checked", percentage: null, band: null, confirmed: null, total: null,
  reason: "Not checked against your product facts yet.",
};
const off = {
  state: "off", percentage: null, band: null, confirmed: null, total: null,
  reason: "The fit check is off.",
};

const cases = [
  [capped, "49% match", "Weak match. " + linkedinReason + " 4 of 5 requirements confirmed.", false, false, 49],
  [allConfirmed, "100% match", "Strong match. All requirements are confirmed by your product facts. 2 of 2 requirements confirmed.", true, true, 100],
  [noRequirements, "No requirements", "The post names no requirement to check against your product facts.", true, true, -1],
  [notChecked, "Not checked yet", "Not checked against your product facts yet.", true, true, -1],
  [off, "Not checked yet", "The fit check is off.", true, true, -1],
];

for (const [match, badge, tooltip, atDefault, atMaximum, rank] of cases) {
  test(`${match.state}: ${badge} uses the same summary for copy, filter and sort`, () => {
    const summary = fitOf({ match });
    assert.equal(summary, match);
    assert.equal(matchLabel(summary), badge);
    assert.equal(fitHint(summary), tooltip);
    assert.equal(passesMinimum(summary, 70), atDefault);
    assert.equal(passesMinimum(summary, 100), atMaximum);
    assert.equal(relevance(summary), rank);
    if (summary.percentage === null) {
      for (let minimum = 0; minimum <= 100; minimum++) {
        assert.equal(passesMinimum(summary, minimum), true);
      }
    }
  });
}

test("the 49% badge passes a minimum of 49, and relevance preserves equal ranks", () => {
  const summary = fitOf({ match: capped });
  assert.equal(passesMinimum(summary, 49), true);
  assert.equal(passesMinimum(summary, 50), false);
  const incoming = [
    { id: "off", match: off },
    { id: "capped-a", match: capped },
    { id: "empty", match: noRequirements },
    { id: "all", match: allConfirmed },
    { id: "capped-b", match: { ...capped } },
    { id: "pending", match: notChecked },
  ];
  const sorted = incoming.toSorted((a, b) => relevance(fitOf(b)) - relevance(fitOf(a)));
  assert.deepEqual(sorted.map(post => post.id), ["all", "capped-a", "capped-b", "off", "empty", "pending"]);
});

test("illustrative requirements use the cap only for mandatory contradictions", () => {
  const optional = fitOf(conversations.find(post => post.id === "c2"));
  const mandatory = fitOf(conversations.find(post => post.id === "c3"));
  assert.equal(optional.percentage, 75);
  assert.equal(optional.band, "good");
  assert.equal(mandatory.percentage, 49);
  assert.equal(mandatory.band, "weak");

  const supported = ["a", "b", "c", "d"].map(need => ({ need, fit: "supported" }));
  const summary = fitOf({
    requirements: [...supported, { need: "LinkedIn on the free plan", fit: "unsupported", must: true, reason: linkedinReason }],
  });
  assert.deepEqual(summary, capped);
  assert.deepEqual(fitOf({ requirements: supported.slice(0, 2) }), allConfirmed);
  assert.deepEqual(fitOf({ requirements: [] }), noRequirements);
  assert.deepEqual(fitOf({}), notChecked);
  assert.equal(fitOf({ match: off, requirements: supported }), off);
});
