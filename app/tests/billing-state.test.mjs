import assert from "node:assert/strict";
import { test } from "node:test";
import {
  billingState, confirmationState, planAvailability, planLabel, trialNote,
  PENDING_NOTICE, TRIAL_USED_NOTE,
} from "../src/billing-state.ts";

const plan = { name: "Starter", price: 19, available: true };
const access = (o = {}) => ({
  payments: true, mode: "restricted", plan: null, status: null, access_until: null,
  trial_eligible: true, pending_checkout: false, provider_error: false,
  free_check: { checks_used: 0 }, ...o,
});
const billing = (o = {}) => ({ plan: null, plans: [], subscription: null, pending: false, provider_error: false, ...o });
const sub = (o = {}) => ({ status: "active", plan: "starter", cancel_at_period_end: false, ...o });

test("card states", () => {
  const card = (a, b) => billingState(billing(b), access(a)).card;
  assert.equal(card({}, {}), "no-plan-unused");
  assert.equal(card({ free_check: { checks_used: 1 } }), "no-plan-used");
  assert.equal(card({ mode: "active", plan: "starter", status: "trialing" }, { subscription: sub({ status: "trialing" }) }), "trial");
  assert.equal(card({ mode: "active", plan: "starter", status: "trialing" }, { subscription: sub({ status: "trialing", cancel_at_period_end: true }) }), "trial-canceled");
  assert.equal(card({ mode: "active", plan: "pro", status: "active" }, { subscription: sub() }), "active");
  assert.equal(card({ mode: "active", plan: "pro", status: "active" }, { subscription: sub({ cancel_at_period_end: true }) }), "plan-canceled");
  assert.equal(card({ mode: "active", plan: "pro", status: "past_due" }, { subscription: sub({ status: "past_due" }) }), "payment-failed");
  assert.equal(card({ payments: false }, { plan: "starter" }), "legacy");
});

test("eligibility copy and labels", () => {
  assert.equal(trialNote(false), TRIAL_USED_NOTE);
  assert.match(trialNote(true, new Date(2026, 11, 1)), /won't be charged until Dec 8, 2026/);
  assert.equal(planLabel(plan, true).text, "Start free trial");
  assert.equal(planLabel(plan, true).ariaLabel, "Start a 7-day free trial of Starter, then $19 per month");
  assert.equal(planLabel(plan, false).ariaLabel, "Choose Starter for $19 per month");
});

test("both plan buttons are disabled whenever checkout is pending", () => {
  assert.equal(billingState(billing(), access({ pending_checkout: true })).pending, true);
  assert.equal(billingState(billing({ pending: true }), access()).pending, true);
  const props = planAvailability(plan, true, false);
  assert.equal(props["aria-disabled"], true);
  assert.equal(PENDING_NOTICE, "We're confirming your subscription. This may take a moment.");
});

test("pending, then confirmed, then the timeout", () => {
  assert.equal(confirmationState(access({ pending_checkout: true }), true, true, false), "pending");
  assert.equal(confirmationState(access({ pending_checkout: true }), true, true, true), "timed-out");
  assert.equal(confirmationState(access({ mode: "active", plan: "pro", status: "active" }), true, false, false), "paid");
  assert.equal(confirmationState(access({ mode: "active", plan: "pro", status: "trialing" }), true, false, false), "trial");
  assert.equal(confirmationState(access({ payments: false }), true, false, false), "idle");
});

test("buttons are enabled again once pending ends, and after a checkout error", () => {
  assert.equal(billingState(billing(), access()).pending, false);
  assert.deepEqual(planAvailability(plan, false, false), { disabled: false, "aria-disabled": undefined });
  assert.equal(planAvailability({ available: false }, false, false).disabled, true);
});

test("a known plan survives a Polar error", () => {
  const state = billingState(billing({ provider_error: true }), access({ mode: "active", plan: "pro", status: "active", provider_error: true }));
  assert.equal(state.currentPlan, "pro");
  assert.equal(state.providerError, true);
});

test("billing card eligibility note matches the ui-spec", async () => {
  const { eligibilityNote } = await import("../src/billing-state.ts");
  assert.match(eligibilityNote(true), /^Both plans start with a 7-day free trial\. A card is required, and we'll email you 2 days before the first charge\.$/);
  assert.equal(eligibilityNote(false), TRIAL_USED_NOTE);
});
