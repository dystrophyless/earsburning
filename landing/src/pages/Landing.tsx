import type { MouseEvent } from "react";
import { Demo } from "../components/Demo";
import { SiteHeader } from "../components/Logo";
import { DISCLOSURE, LINKS, TIERS, TIER_SLUGS, priceLabel, withParticipant } from "../content";

// In-page jumps move focus to the destination heading (DR38). The browser's
// own fragment navigation would reset focus, so the jump is done here.
function focusAfterJump(event: MouseEvent<HTMLAnchorElement>) {
  const link = event.currentTarget;
  const heading = link.dataset.focusTarget ? document.getElementById(link.dataset.focusTarget) : null;
  const section = document.getElementById(link.hash.slice(1));
  if (!heading || !section) return;
  event.preventDefault();
  window.history.pushState(null, "", link.hash);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  section.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  heading.focus({ preventScroll: true });
}

function SeePlans() {
  return (
    <a className="button button-primary button-large" href="#pricing" data-focus-target="pricing-title" onClick={focusAfterJump}>
      See plans — from $19/month
    </a>
  );
}

function Pricing({ participant }: { participant?: string }) {
  return (
    <section id="pricing" className="section pricing" aria-labelledby="pricing-title">
      <div className="section-intro">
        <h2 id="pricing-title" tabIndex={-1}>Choose a Discover plan.</h2>
        <p className="status-line">Discover is a proposal. There are no customers yet.</p>
        <p>
          Every proposed plan checks requirements against your product facts, shows what changed since your last visit, and
          offers a reply draft when you ask for one.
        </p>
        <p>
          <a className="text-link" href="#discover" data-focus-target="discover-title" onClick={focusAfterJump}>See the example</a>
        </p>
      </div>

      <ul className="tier-overview" aria-label="Plans at a glance">
        {TIER_SLUGS.map((slug) => (
          <li key={slug}>
            <span className="overview-name">{TIERS[slug].name}</span>
            <span className="overview-price">{priceLabel(TIERS[slug])}</span>
          </li>
        ))}
      </ul>

      <ul className="tiers">
        {TIER_SLUGS.map((slug) => {
          const tier = TIERS[slug];
          return (
            <li className="tray tier" id={`tier-${slug}`} key={slug}>
              <div className="tray-head"><h3 className="tray-title">{tier.name}</h3></div>
              <div className="card tier-card">
                <p className="price"><span className="amount">${tier.price}</span><span className="unit">/month</span></p>
                <p className="price-note">Proposed price</p>
                <p className="group-label">Would include</p>
                <ul className="scope">
                  {tier.scope.map((line) => <li key={line}>{line}</li>)}
                </ul>
              </div>
              <div className="tray-foot tier-foot">
                {/* Native POST: the intentional action that is measured (DR42, DR45). */}
                <form method="post" action={withParticipant(`/reserve/${slug}`, participant)}>
                  <button
                    type="submit"
                    className="button button-primary button-block"
                    id={`reserve-${slug}`}
                    aria-label={`Reserve early access, ${tier.name}, $${tier.price} per month`}
                  >
                    Reserve early access
                  </button>
                </form>
                <p className="tier-disclosure">{DISCLOSURE}</p>
              </div>
            </li>
          );
        })}
      </ul>

      <div className="pricing-notes">
        <p className="shared-disclosure">{DISCLOSURE}</p>
        <p>Pricing for Monitor and Showcase has not been decided. Neither is included in the proposed Discover prices above.</p>
      </div>
    </section>
  );
}

// `participant` comes from the server (data-p on #root), so a client re-render
// builds the same form actions as the server and never drops the id.
export function Landing({ participant }: { participant?: string }) {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <SiteHeader />
      <main id="main">
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <h1 id="hero-title" className="display">Find conversations where people ask for a tool like yours.</h1>
            <p className="lede">See what they need, what your product covers and what’s still unknown, then reply in your own words.</p>
            <div className="hero-actions">
              <SeePlans />
              <a className="text-link" href="#discover" data-focus-target="discover-title" onClick={focusAfterJump}>
                <span className="js-only-inline">Try the demo</span>
                <span className="nojs-only-inline">See the example</span>
              </a>
            </div>
          </div>
          <img className="hero-art" src="/brand/hero-find-conversation.webp" alt="" width="520" height="390" fetchPriority="high" />
        </section>

        <section id="discover" className="section discover" aria-labelledby="discover-title">
          <div className="section-intro">
            <h2 id="discover-title" tabIndex={-1}>Check the fit before you reply.</h2>
            <p className="module-line">
              Discover · <span className="js-only-inline">Interactive demo</span>
              <span className="nojs-only-inline">Static example</span>
            </p>
          </div>
          <Demo />
          <p className="coverage-note">
            This demo uses one archived Reddit discussion. No source is promised: access to Reddit, X, Threads and Bluesky hasn’t
            been cleared.
          </p>
        </section>

        <Pricing participant={participant} />

        <div className="planned-pair">
          <section id="monitor" className="section planned" aria-labelledby="monitor-title">
            <div className="section-intro">
              <h2 id="monitor-title">See where people mention your product.</h2>
              <p className="module-line">Monitor · <span className="badge badge-planned">Planned · stage 2</span></p>
              <p>Monitor would collect public posts that name your product, so you can answer questions about it where they are asked. It isn’t built yet.</p>
            </div>
            <figure className="tray mockup" aria-labelledby="monitor-mock-label">
              <div className="tray-head">
                <p className="tray-title">Mention</p>
                <p className="mock-label" id="monitor-mock-label">Mockup of a planned function</p>
              </div>
              <div className="card">
                <p className="post-meta">Illustrative example · thread about reporting tools</p>
                <p className="post-text">“Has anyone here used YourProduct for weekly client reports?”</p>
                <p className="mock-context">Context: a question about your product, not yet answered.</p>
              </div>
              <div className="tray-foot">
                <button type="button" className="button button-secondary" disabled>Review mention</button>
                <p className="foot-note">Not available. Monitor is planned.</p>
              </div>
            </figure>
          </section>

          <section id="showcase" className="section planned" aria-labelledby="showcase-title">
            <div className="section-intro">
              <h2 id="showcase-title">Share praise only with the author’s yes.</h2>
              <p className="module-line">Showcase · <span className="badge badge-planned">Planned · stage 3</span></p>
              <p>Showcase would put a public compliment on your website only after its author agrees, and take it down if they change their mind. It isn’t built yet.</p>
            </div>
            <figure className="tray mockup" aria-labelledby="showcase-mock-label">
              <div className="tray-head">
                <p className="tray-title">Permission record</p>
                <p className="mock-label" id="showcase-mock-label">Mockup of a planned function</p>
              </div>
              <div className="card">
                <dl className="record">
                  <div><dt>Quote</dt><dd>Hidden until the author agrees</dd></div>
                  <div><dt>Author permission</dt><dd><span className="badge badge-closed">Not received</span></dd></div>
                  <div><dt>Website placement</dt><dd><span className="badge badge-closed">Blocked</span></dd></div>
                </dl>
              </div>
              <div className="tray-foot">
                <button type="button" className="button button-secondary" disabled>Publish</button>
                <p className="foot-note">Not available. Showcase is planned.</p>
              </div>
            </figure>
          </section>
        </div>

        <section id="safeguards" className="section safeguards" aria-labelledby="safeguards-title">
          <div className="section-intro">
            <h2 id="safeguards-title">You decide when to post.</h2>
          </div>
          <div className="faq">
            <details>
              <summary>Who writes and posts the reply?</summary>
              <p>You write the reply, optionally starting from a draft you ask for. In the planned product you would publish it under your own account by pressing Post reply. This demo sends nothing, and live posting isn’t available.</p>
            </details>
            <details>
              <summary>Does EarsBurning vote, send messages or post on its own?</summary>
              <p>No. EarsBurning never votes, sends private messages, or posts without your approval.</p>
            </details>
          </div>
        </section>

        <section id="alternatives" className="section alternatives" aria-labelledby="alternatives-title">
          <div className="section-intro">
            <h2 id="alternatives-title">Already have a routine that works? Keep it.</h2>
            <p>
              If a saved search, a sheet or a scheduled ChatGPT task already works for you, keep it.{" "}
              <a className="text-link" href={LINKS.promptC}>See the reply-tracking prompt (Prompt C)</a>.
            </p>
          </div>
        </section>

        <section className="section closing" aria-label="Plans">
          <SeePlans />
        </section>
      </main>
    </>
  );
}
