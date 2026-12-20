import type { Access, Billing, Plan } from "./api";

export const POLL_INTERVAL = 3_000;
export const CONFIRMATION_WINDOW = 60_000;
export const PENDING_NOTICE = "We're confirming your subscription. This may take a moment.";
export const STILL_CONFIRMING = "Your payment is still being confirmed. You don't need to pay again. We'll update this page when it's done.";
export const PROVIDER_NOTICE = "We couldn't reach our payment provider. Your current access isn't affected. Try again in a moment.";
export const PORTAL_NOTICE = "We couldn't open your subscription settings. Try again in a moment.";
export const TRIAL_USED_NOTE = "You've already used your free trial. You'll be charged when you subscribe.";

export function billingDate(iso: string) {
  const stamp = Date.parse(iso);
  return Number.isNaN(stamp) ? "" : new Date(stamp).toLocaleDateString("en", { dateStyle: "medium" });
}

export const TRIAL_ELIGIBLE_NOTE = "Both plans start with a 7-day free trial. A card is required, and we'll email you 2 days before the first charge.";

export const eligibilityNote = (eligible: boolean) => (eligible ? TRIAL_ELIGIBLE_NOTE : TRIAL_USED_NOTE);

export function trialNote(eligible: boolean, now = new Date()) {
  if (!eligible) return TRIAL_USED_NOTE;
  const charge = new Date(now);
  charge.setDate(charge.getDate() + 7);
  return `A card is required to start the trial. You won't be charged until ${billingDate(charge.toISOString())}. Cancel before then and you pay nothing. We'll email you 2 days before the first charge.`;
}

export function planLabel(plan: Pick<Plan, "name" | "price">, trial: boolean) {
  return trial ? {
    text: "Start free trial",
    suffix: ` of ${plan.name}`,
    ariaLabel: `Start a 7-day free trial of ${plan.name}, then $${plan.price} per month`,
  } : {
    text: "Choose",
    suffix: ` ${plan.name}`,
    ariaLabel: `Choose ${plan.name} for $${plan.price} per month`,
  };
}

export function billingState(billing: Billing, access: Access) {
  const payments = access.payments;
  const currentPlan = payments ? (access.mode === "active" ? access.plan : null) : billing.plan;
  const subscription = payments && currentPlan ? billing.subscription : null;
  const status = subscription?.status ?? access.status;
  const trial = status === "trialing";
  const canceled = subscription?.cancel_at_period_end || status === "canceled";
  const card = !payments ? "legacy"
    : !currentPlan ? (access.free_check.checks_used ? "no-plan-used" : "no-plan-unused")
    : status === "past_due" ? "payment-failed"
    : trial ? (canceled ? "trial-canceled" : "trial")
    : canceled ? "plan-canceled" : "active";
  return {
    payments, card, subscription, currentPlan,
    trialEligible: payments && access.trial_eligible,
    pending: payments && (access.pending_checkout || !!billing.pending),
    providerError: payments && (access.provider_error || !!billing.provider_error),
  };
}

export type BillingState = ReturnType<typeof billingState>;

export function confirmationState(access: Access, returned: boolean, pending: boolean, timedOut: boolean) {
  if (!access.payments || (!returned && !pending)) return "idle";
  if (access.mode === "active") return returned ? (access.status === "trialing" ? "trial" : "paid") : "idle";
  return timedOut ? "timed-out" : "pending";
}

export function planAvailability(plan: Pick<Plan, "available">, pending: boolean, buying: boolean) {
  return {
    disabled: !pending && (!plan.available || buying),
    "aria-disabled": pending || undefined,
  };
}
