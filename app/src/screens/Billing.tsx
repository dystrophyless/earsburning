import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Badge, Button, EmptyState, Notice, PageHeader, Skeleton } from "@ds";
import { api, type Billing, type Invoice, type Plan } from "../api";
import { navigate } from "../router";
import { useProduct } from "../product";
import { CHANNEL_ICONS, PRO_FLAME, ROW_ICONS } from "./pricing-art";

const money = (minor: number, currency: string) => {
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency: currency || "USD" }).format(minor / 100);
  } catch {
    return `$${(minor / 100).toFixed(2)}`;
  }
};

const date = (iso: string) => {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? "" : new Date(t).toLocaleDateString("en", { dateStyle: "medium" });
};

const capital = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : "");

/** Loads GET /api/billing; `gate` renders its children once billing arrives, or the load error. */
function useBilling(skeleton: ReactNode) {
  const [billing, setBilling] = useState<Billing>();
  const [loadError, setLoadError] = useState<string>();
  const load = useCallback(async () => {
    setLoadError(undefined);
    setBilling(undefined);
    try {
      setBilling(await api.billing());
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : undefined);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  return (children: (b: Billing) => ReactNode) => loadError ? (
    <EmptyState title="We couldn't load your billing details." icon="alert"
      actions={<Button variant="primary" onClick={() => void load()}>Try again</Button>}>{loadError}</EmptyState>
  ) : !billing ? (
    <div aria-busy="true"><span className="visually-hidden" role="status">Loading billing</span>{skeleton}</div>
  ) : children(billing);
}

/** /billing: the current plan with Upgrade plan, then invoices. */
export function BillingScreen() {
  const gate = useBilling(<BillingSkeleton />);
  const [error, setError] = useState<string>();
  const [paid] = useState(() => new URLSearchParams(location.search).has("paid"));
  useEffect(() => { if (paid) history.replaceState(null, "", "/billing"); }, [paid]);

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
      {paid && <Notice tone="success" role="status">Payment received. Your invoice appears below once it is confirmed.</Notice>}
      {error && <Notice tone="error" role="alert">{error}</Notice>}
      {gate((billing) => <BillingContent billing={billing} onInvoice={onInvoice} />)}
    </div>
  );
}

/** Limits shown on the current plan; keyword usage comes from the saved product. */
const SHOWN = ["Keywords or phrases", "Tracked conversations", "Inbox access"];

function BillingContent({ billing, onInvoice }: { billing: Billing; onInvoice: (invoice: Invoice) => void }) {
  const { product } = useProduct();
  const current = billing.plans.find((p) => p.slug === billing.plan);
  const upgrade = billing.plans.some((p) => p.price > (current?.price ?? 0));
  const next = billing.next_payment;
  return (
    <>
      <section className="tray" aria-labelledby="billing-plan-title">
        <div className="tray-head billing-tray-head">
          <h2 className="t-title" id="billing-plan-title">Current plan</h2>
          {current && upgrade && <Button size="sm" onClick={() => navigate("/billing/plans")}>View plans</Button>}
        </div>
        <div className="card billing-card">
          {current ? (
            <>
              <div className="billing-plan-line">
                <span className="t-h3">{current.name}</span>
                <span className="t-h3 tnum">${current.price}<span className="t-meta"> / month</span></span>
              </div>
              <dl className="billing-details">
                {SHOWN.map((label) => {
                  const limit = current.features[billing.features.indexOf(label)];
                  const used = label === "Keywords or phrases" && product ? `${product.phrases.length} of ${limit}` : limit;
                  return <div key={label}><dt className="t-body">{label}</dt><dd className="t-body tnum">{used}</dd></div>;
                })}
              </dl>
              {next && (
                <dl className="billing-details billing-next">
                  <div><dt className="t-body">Next payment</dt><dd className="t-body tnum">{money(next.amount, next.currency)} on {date(next.date)}</dd></div>
                </dl>
              )}
            </>
          ) : (
            <div className="billing-none">
              <p className="t-body">You don't have a plan yet. Starter is $19 / month, Pro is $39 / month.</p>
              {upgrade && <Button variant="primary" onClick={() => navigate("/billing/plans")}>Choose a plan</Button>}
            </div>
          )}
        </div>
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
  const gate = useBilling(<PlansSkeleton />);
  const [buying, setBuying] = useState<Plan["slug"]>();
  const [error, setError] = useState<string>();

  const onBuy = async (plan: Plan) => {
    setBuying(plan.slug);
    setError(undefined);
    try {
      const { url } = await api.checkout(plan.slug);
      if (!url.startsWith("https://")) throw new Error();
      location.assign(url);
    } catch (e) {
      setBuying(undefined);
      setError(e instanceof Error && e.message ? e.message : "Checkout is currently unavailable.");
    }
  };

  return (
    <main className="plans-page billing">
      <div className="plans-top">
        <Button variant="ghost" icon="back" onClick={() => navigate("/billing")}>Back</Button>
      </div>
      <h1 className="t-h2 plans-title">Choose your plan</h1>
      {error && <Notice tone="error" role="alert">{error}</Notice>}
      {gate((billing) => {
        const current = billing.plans.find((p) => p.slug === billing.plan);
        const canBuy = billing.plans.some((p) => p.available);
        return (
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
                    return (
                      <td key={plan.slug}>
                        {isCurrent ? <span className="billing-current">Current plan</span>
                          : lower ? null
                          : (
                            <button type="button" className="btn primary" disabled={!plan.available || !!buying}
                              aria-label={`Choose ${plan.name} for $${plan.price} per month`} onClick={() => onBuy(plan)}>
                              {buying === plan.slug ? "Opening checkout…" : <>Choose<span> {plan.name}</span></>}
                            </button>
                          )}
                      </td>
                    );
                  })}
                </tr>
              </tfoot>
            </table>
            {!canBuy && <p className="offer-note">Checkout is currently unavailable.</p>}
          </section>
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
        <div className="card billing-card">
          <div className="billing-plan-line"><Skeleton width="90px" height={22} /><Skeleton width="110px" height={22} /></div>
          <div className="billing-skeleton-lines">{[0, 1, 2].map((i) => <div key={i}><Skeleton width="40%" /><Skeleton width="15%" /></div>)}</div>
        </div>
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
