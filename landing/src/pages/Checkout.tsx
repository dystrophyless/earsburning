import type { ReactNode } from "react";
import { SiteHeader } from "../components/Logo";
import { DISCLOSURE, TIERS, priceLabel, type TierSlug } from "../content";

// Server-free markup for the fake checkout (RC5, DR35, DR36, DR44).
// landing/server.py adds the personal ?p= id to every internal link and form.

function Shell({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main id="main">
        <section className="checkout" aria-labelledby="checkout-title">{children}</section>
      </main>
    </>
  );
}

export function OrderSummary({ slug }: { slug: TierSlug }) {
  const tier = TIERS[slug];
  const price = priceLabel(tier);
  return (
    <Shell>
      <div className="tray">
        <div className="tray-head"><p className="tray-title">Order summary</p></div>
        <div className="card">
          <h1 id="checkout-title" tabIndex={-1}>Discover {tier.name}</h1>
          <p className="checkout-scope">{tier.scope.join(". ")}.</p>
          <dl className="summary-rows">
            <div><dt>Proposed monthly price</dt><dd>{price}</dd></div>
            <div><dt>Due today</dt><dd>$0</dd></div>
          </dl>
        </div>
        <div className="tray-foot">
          <p className="disclosure">{DISCLOSURE}</p>
          <form method="post" action={`/continue/${slug}`}>
            <button type="submit" className="button button-primary button-large button-block">
              Continue with {tier.name} — {price}
            </button>
          </form>
          <p className="back"><a className="text-link" href={`/#reserve-${slug}`}>Back to plans</a></p>
        </div>
      </div>
    </Shell>
  );
}

export function Reveal({ slug }: { slug: TierSlug }) {
  const tier = TIERS[slug];
  return (
    <Shell>
      <div className="tray">
        <div className="card">
          <div className="reveal-notice">
            <h1 id="checkout-title" tabIndex={-1}>Not open yet. You were not charged.</h1>
            <p>You chose {tier.name} — {priceLabel(tier)}. No order was placed.</p>
            <p>Want early access? Reply to the message that brought you here.</p>
          </div>
        </div>
        <div className="tray-foot">
          <a className="button button-secondary button-block" href="/#pricing">Back to the website</a>
        </div>
      </div>
    </Shell>
  );
}

export function CheckoutError() {
  return (
    <Shell>
      <div className="tray">
        <div className="card">
          <div className="reveal-notice error-notice">
            <h1 id="checkout-title" tabIndex={-1}>This page couldn’t open. No order was placed.</h1>
          </div>
        </div>
        <div className="tray-foot">
          <a className="button button-secondary button-block" href="/#pricing">Back to plans</a>
        </div>
      </div>
    </Shell>
  );
}
