import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Badge, Button, EmptyState, Notice, PageHeader, Skeleton } from "@ds";
import { api, ApiError, type Access, type Billing, type Invoice, type Plan } from "../api";
import {
  billingDate as date, billingState, confirmationState, eligibilityNote, planAvailability, planLabel, trialNote,
  CONFIRMATION_WINDOW, PENDING_NOTICE, POLL_INTERVAL, PORTAL_NOTICE, PROVIDER_NOTICE, STILL_CONFIRMING,
  type BillingState,
} from "../billing-state";
import { navigate } from "../router";
import { useProduct } from "../product";
import { CHANNEL_ICONS, PRO_FLAME, ROW_ICONS } from "./pricing-art";
import "../billing-trial.css";

const money = (minor: number, currency: string) => {
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency: currency || "USD" }).format(minor / 100);
  } catch {
    return `$${(minor / 100).toFixed(2)}`;
  }
};

const capital = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : "");

function useBilling(skeleton: ReactNode, returned = false) {
  const [snapshot, setSnapshot] = useState<{ billing: Billing; access: Access }>();
  const [loadError, setLoadError] = useState<string>();
  const registeredReturn = useRef(false);
  const inFlight = useRef<Promise<boolean> | null>(null);
  const load = useCallback(() => {
    if (!inFlight.current) {
      inFlight.current = (async () => {
        try {
          if (returned && !registeredReturn.current) {
            await api.billingReturned();
            registeredReturn.current = true;
            if (location.pathname === "/billing" && new URLSearchParams(location.search).get("paid") === "1") {
              history.replaceState(history.state, "", "/billing");
            }
          }
          // Billing refreshes the server's subscription snapshot before we read the access gate.
          const billing = await api.billing();
          const access = await api.access();
          setSnapshot({ billing, access });
          setLoadError(undefined);
          return true;
        } catch {
          setLoadError("Try again in a moment.");
          return false;
        } finally {
          inFlight.current = null;
        }
      })();
    }
    return inFlight.current;
  }, [returned]);
  useEffect(() => { void load(); }, [load]);
  const gate = (children: (billing: Billing, access: Access, state: BillingState) => ReactNode) => {
    if (snapshot) {
      const { billing, access } = snapshot;
      return children(billing, access, billingState(billing, access));
    }
    return loadError ? (
      <EmptyState title="We couldn't load your billing details." icon="alert"
        actions={<Button variant="primary" onClick={() => void load()}>Try again</Button>}>{loadError}</EmptyState>
    ) : (
      <div aria-busy="true"><span className="visually-hidden" role="status">Loading billing</span>{skeleton}</div>
    );
  };
  return { snapshot, gate, load, refreshFailed: !!snapshot && !!loadError };
}

function useConfirmationPolling(pending: boolean, load: () => Promise<boolean>) {
  const [timedOut, setTimedOut] = useState(false);
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (!pending) return;
    const interval = window.setInterval(() => void load(), POLL_INTERVAL);
    const deadline = window.setTimeout(() => {
      window.clearInterval(interval);
      setTimedOut(true);
    }, CONFIRMATION_WINDOW);
    return () => {
      window.clearInterval(interval);
      window.clearTimeout(deadline);
    };
  }, [pending, load, round]);
  const checkAgain = () => {
    setTimedOut(false);
    setRound((current) => current + 1);
    return load();
  };
  return { timedOut, checkAgain };
}

function ProviderNotice({ onRetry }: { onRetry: () => void }) {
  return <Notice tone="error" role="alert" actions={<Button size="sm" onClick={onRetry}>Try again</Button>}>{PROVIDER_NOTICE}</Notice>;
}

/** /billing: the current plan with Upgrade plan, then invoices. */
export function BillingScreen() {
  const [returned] = useState(() => new URLSearchParams(location.search).get("paid") === "1");
  const { snapshot, gate, load, refreshFailed } = useBilling(<BillingSkeleton />, returned);
  const [error, setError] = useState<string>();
  const access = snapshot?.access;
  const pending = !!snapshot && billingState(snapshot.billing, snapshot.access).pending;
  const awaiting = !!access && confirmationState(access, returned, pending, false) === "pending";
  const { timedOut, checkAgain } = useConfirmationPolling(awaiting, load);
  const [openingPortal, setOpeningPortal] = useState(false);

  const onPortal = async () => {
    setError(undefined);
    // Reserve the tab in the click handler so the browser doesn't block the redirect after the request.
    const tab = window.open("about:blank", "_blank");
    if (!tab) { setError(PORTAL_NOTICE); return; }
    tab.opener = null;
    setOpeningPortal(true);
    try {
      const { url } = await api.billingPortal();
      if (!url.startsWith("https://") || tab.closed) throw new Error();
      tab.location.replace(url);
    } catch {
      tab.close();
      setError(PORTAL_NOTICE);
    } finally {
      setOpeningPortal(false);
    }
  };

  const onInvoice = async (invoice: Invoice) => {
    setError(undefined);
    try {
      const found = await api.invoice(invoice.id);
      if (found.url?.startsWith("https://")) window.open(found.url, "_blank", "noopener");
      else setError(found.error ?? "The invoice is being generated. Try again in a moment.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "The invoice is unavailable. Try again later.");
    }
  };

  return (
    <div className="page page-narrow billing">
      <PageHeader title="Billing" />
      {error && <Notice tone="error" role="alert">{error}</Notice>}
      {gate((billing, access, state) => {
        const confirmation = confirmationState(access, returned, state.pending, timedOut);
        const hideCheckout = state.providerError || refreshFailed;
        return (
          <>
            {hideCheckout && <ProviderNotice onRetry={() => void checkAgain()} />}
            {returned && !state.payments && <Notice tone="success" role="status">Payment received. Your invoice appears below once it is confirmed.</Notice>}
            {confirmation === "pending" && <Notice tone="info" role="status">{PENDING_NOTICE}</Notice>}
            {confirmation === "trial" && <Notice tone="success" role="status">Your trial has started. We're looking for new posts now.</Notice>}
            {confirmation === "paid" && <Notice tone="success" role="status">Your plan is active. We're looking for new posts now.</Notice>}
            {confirmation === "timed-out" && (
              <Notice role="status" actions={<Button size="sm" onClick={() => void checkAgain()}>Check again</Button>}>{STILL_CONFIRMING}</Notice>
            )}
            <BillingContent billing={billing} state={state} access={access} onInvoice={onInvoice}
              onPortal={() => void onPortal()} openingPortal={openingPortal}
              confirming={confirmation === "pending" || confirmation === "timed-out"} hideCheckout={hideCheckout} />
          </>
        );
      })}
    </div>
  );
}

/** Limits shown on the current plan; keyword usage comes from the saved product. */
const SHOWN = ["Keywords or phrases", "Tracked conversations", "Inbox access"];

function BillingContent({ billing, state, access, onInvoice, onPortal, openingPortal, confirming, hideCheckout }: {
  billing: Billing; state: BillingState; access: Access; onInvoice: (invoice: Invoice) => void;
  onPortal: () => void; openingPortal: boolean; confirming: boolean; hideCheckout: boolean;
}) {
  const { product } = useProduct();
  const current = billing.plans.find((p) => p.slug === state.currentPlan);
  const upgrade = billing.plans.some((p) => p.price > (current?.price ?? 0));
  const { card, subscription } = state;
  const trial = card === "trial" || card === "trial-canceled";
  const ends = card === "trial" ? subscription?.trial_end : subscription?.current_period_end ?? (trial ? subscription?.trial_end : null);
  const end = ends ?? access.access_until;
  const nextDate = card === "trial" ? subscription?.trial_end : subscription?.current_period_end;
  const next = nextDate && subscription?.amount != null && subscription.currency
    ? { amount: subscription.amount, currency: subscription.currency, date: nextDate }
    : card === "legacy" ? billing.next_payment : null;
  const ended = end ? date(end) : "";
  const notice = card === "trial-canceled"
    ? `Your trial is cancelled. Your feed keeps working until ${ended}, and you won't be charged.`
    : card === "plan-canceled" ? `Your plan is cancelled. Your feed keeps working until ${ended}.`
    : card === "payment-failed" ? `We couldn't charge your card. Update it by ${ended} to keep your feed running.`
    : null;
  const noPlanUnused = card === "no-plan-unused";
  const choose = () => navigate("/billing/plans");
  return (
    <>
      <section className="tray" aria-labelledby="billing-plan-title">
        <div className="tray-head billing-tray-head">
          <h2 className="t-title" id="billing-plan-title">Current plan</h2>
          {current && upgrade && !confirming && !hideCheckout && <Button size="sm" onClick={choose}>View plans</Button>}
        </div>
        {notice && ended && <Notice tone={card === "payment-failed" ? "error" : "neutral"} role="status">{notice}</Notice>}
        {confirming ? <BillingPlanSkeleton /> : (
        <div className="card billing-card">
          {current ? (
            <>
              <div className="billing-plan-line">
                <div className="billing-plan-name">
                  <span className="t-h3">{current.name}</span>
                  {trial && <Badge tone="info">Trial</Badge>}
                  {card === "payment-failed" && <Badge tone="error">Payment due</Badge>}
                </div>
                <span className="t-h3 tnum">${current.price}<span className="t-meta"> / month</span></span>
              </div>
              <dl className="billing-details">
                {SHOWN.map((label) => {
                  const limit = current.features[billing.features.indexOf(label)];
                  const used = label === "Keywords or phrases" && product ? `${product.phrases.length} of ${limit}` : limit;
                  return <div key={label}><dt className="t-body">{label}</dt><dd className="t-body tnum">{used}</dd></div>;
                })}
              </dl>
              {(next || (ended && card !== "active" && card !== "legacy")) && (
                <dl className="billing-details billing-next">
                  {ended && card !== "active" && card !== "legacy" && (
                    <div><dt className="t-body">{card === "trial" ? "Trial ends" : "Ends"}</dt><dd className="t-body tnum">{ended}</dd></div>
                  )}
                  {next && (card === "trial" || card === "active" || card === "legacy") && (
                    <div><dt className="t-body">{card === "trial" ? "First payment" : "Next payment"}</dt>
                      <dd className="t-body tnum">{money(next.amount, next.currency)} on {date(next.date)}</dd></div>
                  )}
                </dl>
              )}
              {state.payments && <Button className="billing-subscription-action" onClick={onPortal} loading={openingPortal}>
                Manage subscription<span className="visually-hidden"> (opens in a new tab)</span>
              </Button>}
            </>
          ) : (
            <div className="billing-none">
              <div>
                <p className="t-body">{noPlanUnused
                  ? "You don't have a plan yet. Run a free check to see what earsburning finds."
                  : "You don't have a plan yet. Starter is $19 / month, Pro is $39 / month."}</p>
                {card === "no-plan-used" && !hideCheckout && <p className="t-meta billing-trial-note">{eligibilityNote(state.trialEligible)}</p>}
              </div>
              <div className="billing-actions">
                {noPlanUnused && <Button variant="primary" onClick={() => navigate("/feed")}>Run free check</Button>}
                {upgrade && !hideCheckout && <Button variant={noPlanUnused ? "secondary" : "primary"} onClick={choose}>
                  {card === "no-plan-used" && state.trialEligible ? "Compare plans" : "Choose a plan"}
                </Button>}
              </div>
            </div>
          )}
        </div>)}
      </section>

      <section className="tray" aria-labelledby="billing-invoices">
        <div className="tray-head billing-tray-head"><h2 className="t-title" id="billing-invoices">Invoices</h2></div>
        <div className="card billing-invoices-card">
          {billing.error ? (
            <p className="t-body billing-empty">We couldn't load your invoices. Try again later.</p>
          ) : billing.invoices.length === 0 ? (
            <p className="t-body billing-empty">Your first invoice will appear here after payment.</p>
          ) : (
            <table className="billing-table">
              <thead>
                <tr><th className="t-meta">Date</th><th className="t-meta">Plan</th><th className="t-meta num">Amount</th><th className="t-meta">Status</th><th><span className="visually-hidden">Invoice</span></th></tr>
              </thead>
              <tbody>
                {billing.invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="tnum" data-label="Date">{date(inv.created_at)}</td>
                    <td data-label="Plan">{inv.product}</td>
                    <td className="num tnum" data-label="Amount">{money(inv.amount, inv.currency)}</td>
                    <td data-label="Status"><Badge tone={inv.paid ? "success" : "neutral"}>{capital(inv.status)}</Badge></td>
                    <td className="num billing-view">
                      {inv.paid && (
                        <Button size="sm" variant="ghost" icon="external" aria-label={`View invoice for ${date(inv.created_at)}`}
                          onClick={() => onInvoice(inv)}>View</Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </>
  );
}

/** /billing/plans: a bare page with Back and the landing's pricing table; Choose opens Polar checkout. */
export function PlansScreen() {
  const { snapshot, gate, load, refreshFailed } = useBilling(<PlansSkeleton />);
  const [buying, setBuying] = useState<Plan["slug"]>();
  const [error, setError] = useState<string>();
  const [refusedPending, setRefusedPending] = useState(false);
  const pending = refusedPending || (!!snapshot && billingState(snapshot.billing, snapshot.access).pending);
  const refresh = useCallback(async () => {
    const loaded = await load();
    if (loaded) setRefusedPending(false);
    return loaded;
  }, [load]);
  const { timedOut, checkAgain } = useConfirmationPolling(pending, refresh);

  const onBuy = async (plan: Plan) => {
    if (pending || buying || !plan.available) return;
    setBuying(plan.slug);
    setError(undefined);
    try {
      const { url } = await api.checkout(plan.slug);
      if (!url.startsWith("https://")) throw new Error();
      location.assign(url);
    } catch (e) {
      setBuying(undefined);
      if (e instanceof ApiError && e.status === 409 && e.code === "pending") {
        setRefusedPending(true);
        void refresh();
      } else if (e instanceof ApiError && e.status === 409 && e.code === "active") {
        void refresh();
      } else {
        setError("Checkout is currently unavailable.");
      }
    }
  };

  return (
    <main className="plans-page billing">
      <div className="plans-top">
        <Button variant="ghost" icon="back" onClick={() => navigate("/billing")}>Back</Button>
      </div>
      <h1 className="t-h2 plans-title">Choose your plan</h1>
      {error && <Notice tone="error" role="alert">{error}</Notice>}
      {gate((billing, _access, state) => {
        const current = billing.plans.find((p) => p.slug === state.currentPlan);
        const canBuy = billing.plans.some((p) => p.available);
        const hideCheckout = state.providerError || refreshFailed;
        return (
          <>
          {hideCheckout && <ProviderNotice onRetry={() => void checkAgain()} />}
          <section className="billing-pricing" aria-label="Plans">
            <table className="prices" aria-label="Monthly plans for one product">
              <colgroup><col className="metric" /><col /><col /></colgroup>
              <thead>
                <tr>
                  <th scope="col">Monthly plans<small>For one product</small></th>
                  {billing.plans.map((plan) => (
                    <th scope="col" key={plan.slug}>
                      {plan.slug === "pro"
                        ? <span className="pro-name"><Art html={PRO_FLAME} />{plan.name}</span>
                        : <span>{plan.name}</span>}
                      <div><strong>${plan.price}</strong><small>/mo</small></div>
                      {state.trialEligible && <p className="t-meta billing-trial-line">7-day free trial</p>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {billing.features.map((label, i) => (
                  <tr key={label} className={label === "Notifications" ? "alerts" : undefined}>
                    <th scope="row">{ROW_ICONS[label] && <Art html={ROW_ICONS[label]} />} {label}</th>
                    {billing.plans.map((plan) => (
                      <td key={plan.slug}>{label === "Notifications" ? <Channels value={plan.features[i]} /> : plan.features[i]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td />
                  {billing.plans.map((plan) => {
                    const isCurrent = plan.slug === current?.slug;
                    const lower = current !== undefined && plan.price < current.price;
                    const label = planLabel(plan, state.trialEligible);
                    return (
                      <td key={plan.slug}>
                        {isCurrent ? <span className="billing-current">Current plan</span>
                          : lower || (hideCheckout && !pending) ? null
                          : (
                            <button type="button" className={`btn primary${state.trialEligible ? " billing-trial-button" : ""}`}
                              {...planAvailability(plan, pending, !!buying)}
                              aria-label={label.ariaLabel} aria-describedby={pending ? "billing-pending" : undefined}
                              onClick={() => void onBuy(plan)}>
                              {buying === plan.slug ? "Opening checkout…" : <span>{label.text}<span className="billing-plan-suffix">{label.suffix}</span></span>}
                            </button>
                          )}
                      </td>
                    );
                  })}
                </tr>
              </tfoot>
            </table>
            {pending && <p className="offer-note" id="billing-pending" role="status">{PENDING_NOTICE}</p>}
            {pending && timedOut && !hideCheckout && <div className="billing-plan-recheck">
              <Button size="sm" onClick={() => void checkAgain()}>Check again</Button>
            </div>}
            {!pending && !hideCheckout && state.payments && <p className="offer-note">{trialNote(state.trialEligible)}</p>}
            {!pending && !hideCheckout && !canBuy && <p className="offer-note">Checkout is currently unavailable.</p>}
          </section>
          </>
        );
      })}
    </main>
  );
}

/** Static artwork from pilot-art (never user data). */
function Art({ html }: { html: string }) {
  return <span className="art" dangerouslySetInnerHTML={{ __html: html }} />;
}

function Channels({ value }: { value: string }) {
  return (
    <div className="channels">
      {value.split(",").map((name) => {
        const label = name.trim().replace(/^./, (c) => c.toUpperCase());
        const art = CHANNEL_ICONS[label];
        return art ? (
          <span key={label} className="channel" role="img" aria-label={label} tabIndex={0} dangerouslySetInnerHTML={{ __html: art }} />
        ) : <span key={label}>{label}</span>;
      })}
    </div>
  );
}

/** Placeholder with the shape of the Billing page: the plan tray, then the invoices table. */
function BillingSkeleton() {
  return (
    <div className="billing-skeleton" aria-hidden="true">
      <div className="tray">
        <div className="tray-head billing-tray-head"><Skeleton width="110px" height={16} /></div>
        <BillingPlanSkeleton />
      </div>
      <div className="tray">
        <div className="tray-head billing-tray-head"><Skeleton width="80px" height={16} /></div>
        <div className="card billing-skeleton-rows">
          {[0, 1].map((i) => (
            <div key={i}><Skeleton width="20%" /><Skeleton width="15%" /><Skeleton width="12%" /><Skeleton width="10%" /></div>
          ))}
        </div>
      </div>
    </div>
  );
}

function BillingPlanSkeleton() {
  return (
    <div className="card billing-card" aria-hidden="true">
      <div className="billing-plan-line"><Skeleton width="90px" height={22} /><Skeleton width="110px" height={22} /></div>
      <div className="billing-skeleton-lines">{[0, 1, 2].map((i) => <div key={i}><Skeleton width="40%" /><Skeleton width="15%" /></div>)}</div>
    </div>
  );
}

/** Placeholder with the shape of the pricing table: a header row and seven feature rows. */
function PlansSkeleton() {
  return (
    <div className="plans-skeleton" aria-hidden="true">
      <div className="plans-skeleton-head"><Skeleton width="50%" height={18} /><Skeleton width="40%" height={32} /><Skeleton width="40%" height={32} /></div>
      {[0, 1, 2, 3, 4, 5, 6].map((i) => (
        <div key={i}><Skeleton width="60%" /><Skeleton width="30%" /><Skeleton width="30%" /></div>
      ))}
    </div>
  );
}
