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
            <p className="lede">By the time you find a post, they may have picked a competitor. We’re building Discover to help founders spot the right requests and reply while people are still choosing.</p>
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
          <Demo />
          <p className="coverage-note">
            One archived Reddit post, two simulated endings. No source is promised. Access to Reddit, X, Threads and Bluesky hasn’t been cleared.
          </p>
        </section>

        <Pricing participant={participant} />

        <section className="section research" aria-labelledby="research-title">
          <div>
            <h2 id="research-title">Why we started earsburning</h2>
            <p>Search for “social media scheduler” and you’ll find people with very different needs. One wants to schedule posts from a dashboard. Another wants to keep posting on TikTok and have each video appear elsewhere automatically.</p>
            <p>We compared 22 public requests with two publishing tools. Only <strong>one request</strong> made both shortlists. That’s why Discover starts with what your product actually does.</p>
            <a className="text-link" href={LINKS.study}>See how we reviewed the 22 requests <span aria-hidden="true">↗</span></a>
            <p className="research-note">Our own assessment. Neither team has rated the matches. Post Bridge is an example scheduling product from public historical posts, not a customer or partner.</p>
          </div>
          <img src="/brand/demo-check-fit.webp" width="400" height="300" alt="" loading="lazy" />
        </section>

        <section id="alternatives" className="section alternatives" aria-labelledby="alternatives-title">
          <h2 id="alternatives-title">Could I do this with ChatGPT?</h2>
          <p>Yes. Give it your product details and a few posts. It can help you pick a conversation and draft an answer.</p>
          <p>The work starts again tomorrow. Did the buyer answer your question? Did they choose another tool? Discover would keep your review history and bring back the conversations where something important changed.</p>
          <p>If a saved search, a sheet or a scheduled ChatGPT task already works for you, keep it.</p>
          <a className="text-link" href={LINKS.promptC}>Try the free tracking prompt <span aria-hidden="true">↗</span></a>
        </section>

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
            <h2 id="safeguards-title">Frequently asked questions</h2>
          </div>
          <div className="faq">
            <details>
              <summary>Is Discover available today?</summary>
              <p>You can try the example now. Live monitoring and early access aren’t open yet.</p>
            </details>
            <details>
              <summary>What happens if I reserve early access?</summary>
              <p>You’ll see your chosen plan, its proposed monthly price and $0 due today. Continuing records interest in that plan. It creates no order or subscription. We won’t ask for a card or email.</p>
            </details>
            <details>
              <summary>Where would Discover look?</summary>
              <p>We’re exploring public conversations on Reddit, X, Threads and Bluesky. We haven’t secured access to any of them. The example uses an archived Reddit request.</p>
            </details>
            <details>
              <summary>What if my product only fits part of the request?</summary>
              <p>Discover would separate what your product covers from what you still need to ask. You decide whether to offer help, ask for details or skip the conversation.</p>
            </details>
            <details>
              <summary>Who writes and posts the reply?</summary>
              <p>You write the reply, optionally starting from a draft you ask for. In the planned product you would publish it under your own account by pressing Post reply. This demo sends nothing, and live posting isn’t available.</p>
            </details>
            <details>
              <summary>Does earsburning vote, send messages or post on its own?</summary>
              <p>No. earsburning never votes, sends private messages, or posts without your approval.</p>
            </details>
          </div>
        </section>

        <section className="section closing" aria-label="Plans">
          <h2>Which conversations are worth your time?</h2>
          <SeePlans />
        </section>
      </main>
    </>
  );
}
