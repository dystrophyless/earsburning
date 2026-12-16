import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { LINKS, PREPARED_EXAMPLE } from "../content";

type Scenario = "budget" | "tool";

const OUTCOME_ANNOUNCEMENT: Record<Scenario, string> = {
  budget: "Budget confirmed. Day 4: still active, changed since you last looked. Bring back once for review.",
  tool: "Another tool chosen. Day 4: closed. Close quietly.",
};

// Polite live-region text (DR40). Clearing first makes a repeated message speak again.
function useAnnouncer(): [string, (message: string) => void] {
  const [text, setText] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const announce = (message: string) => {
    setText("");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setText(message), 60);
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return [text, announce];
}

function ScenarioPanel({ id, active, title, children }: { id: Scenario; active: boolean; title: string; children: ReactNode }) {
  return (
    <div className={active ? "scenario is-active" : "scenario"} id={`scenario-${id}`} data-scenario={id}>
      <h5 className="nojs-only scenario-title">{title}</h5>
      {children}
    </div>
  );
}

export function Demo() {
  const [scenario, setScenario] = useState<Scenario>("budget");
  const [text, setText] = useState("");
  const [replaceOpen, setReplaceOpen] = useState(false);
  const [posted, setPosted] = useState(false);
  const [scenarioStatus, announceScenario] = useAnnouncer();
  const [composerStatus, announceComposer] = useAnnouncer();

  const field = useRef<HTMLTextAreaElement>(null);
  const generateButton = useRef<HTMLButtonElement>(null);
  const keepButton = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<"generate" | "field" | null>(null);

  const empty = text.trim() === "";
  const isPrepared = text === PREPARED_EXAMPLE;

  const [expanded, setExpanded] = useState(false);

  // The reply field grows with its content (DESIGN.md "Text area").
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.max(el.scrollHeight + 2, 112)}px`;
  }, [text, expanded]);

  useEffect(() => {
    const regrow = () => {
      const el = field.current;
      if (!el) return;
      el.style.height = "auto";
      el.style.height = `${Math.max(el.scrollHeight + 2, 112)}px`;
    };
    window.addEventListener("resize", regrow);
    return () => window.removeEventListener("resize", regrow);
  }, []);

  // Focus moves only after the buttons are re-enabled by the next render.
  useEffect(() => {
    if (replaceOpen) {
      keepButton.current?.focus();
    } else if (returnFocus.current) {
      (returnFocus.current === "generate" ? generateButton.current : field.current)?.focus();
      returnFocus.current = null;
    }
  }, [replaceOpen]);

  // Once handlers are attached: adopt any text or choice the browser restored
  // (or the visitor typed before hydration), then mark the demo interactive.
  // Re-adding `js` recovers from the fallback timer in js-flag.js.
  useEffect(() => {
    const restored = field.current?.value ?? "";
    if (restored !== "") {
      setText(restored);
      field.current?.closest("details")?.setAttribute("open", "");
    }
    const checked = document.querySelector<HTMLInputElement>('input[name="scenario"]:checked');
    if (checked && (checked.value === "budget" || checked.value === "tool")) setScenario(checked.value);
    document.documentElement.classList.add("js");
    document.documentElement.dataset.demoReady = "true";
  }, []);

  function chooseScenario(next: Scenario) {
    setScenario(next);
    announceScenario(OUTCOME_ANNOUNCEMENT[next]);
  }

  function insertExample() {
    setText(PREPARED_EXAMPLE);
    setPosted(false);
    announceComposer("Prepared example inserted. You can edit it.");
  }

  function onGenerate() {
    // Check what is actually in the field, not only React state (DR10 consent).
    const current = field.current?.value ?? text;
    if (current !== text) setText(current);
    if (current.trim() === "") insertExample();
    else if (current === PREPARED_EXAMPLE) announceComposer("The prepared example is already in the field.");
    else {
      setPosted(false);
      setReplaceOpen(true);
    }
  }

  function keepText() {
    returnFocus.current = "generate";
    setReplaceOpen(false);
    announceComposer("Your text was kept.");
  }

  function replaceText() {
    returnFocus.current = "field";
    setReplaceOpen(false);
    insertExample();
  }

  function onReplaceKey(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      keepText();
    }
  }

  function onPost() {
    if (empty) return;
    setPosted(true);
    announceComposer("Demo: nothing was sent.");
  }

  const count = `${text.length} ${text.length === 1 ? "character" : "characters"}`;

  return (
    <article className="demo" aria-labelledby="demo-title">
      <header className="request">
        <div className="request-meta">
          <p>Historical example · <time dateTime="2026-11-30">30 Nov 2026</time> · Paraphrase of a public post</p>
          <a className="text-link" href={LINKS.originalPost} rel="noopener noreferrer">
            Original Reddit post <span aria-hidden="true">↗</span>
          </a>
        </div>
        <h3 id="demo-title">Someone needs an affordable social media scheduler for five venues across three networks.</h3>
      </header>
      <p className="nojs-only nojs-banner">The interactive demo needs JavaScript. Both simulated outcomes are shown below.</p>

      <div className="comparison">
        <section className="evidence" aria-labelledby="evidence-title">
          <h4 id="evidence-title">How the requirements compare</h4>
          <p className="example-plan">
            Post Bridge · $39/month · 14 Dec 2026{" "}
            <a className="source-ref" href={LINKS.evidence} aria-label="Sources P1 and P2 for the historical Post Bridge plan and account limit">[P1, P2]</a>
          </p>
          <ul className="requirements">
            <li><span>15 accounts (5 × 3)</span><strong>Covered</strong></li>
            <li><span>Budget</span><span>Unknown</span></li>
            <li><span>Weekly posting volume</span><span>Unknown</span></li>
          </ul>
          <details>
            <summary>About this comparison</summary>
            <p>Post Bridge is an example scheduling product from public historical posts, not a customer or partner.
              Our 14 December 2026 research found that this plan covered 15 accounts.</p>
            <img src="/brand/demo-check-fit.webp" alt="" width="180" height="135" loading="lazy" />
          </details>
        </section>

        <section className="replay" aria-label="Simulated outcomes">
          <h4 className="nojs-only">What happened next (simulated)</h4>
          <fieldset className="segmented" id="scenario-control">
            <legend>
              What happened next <span className="simulation">(simulated)</span>
            </legend>
            <div className="segments">
              <label>
                <input type="radio" name="scenario" value="budget" autoComplete="off" checked={scenario === "budget"} onChange={() => chooseScenario("budget")} />
                <span>Budget confirmed</span>
              </label>
              <label>
                <input type="radio" name="scenario" value="tool" autoComplete="off" checked={scenario === "tool"} onChange={() => chooseScenario("tool")} />
                <span>Another tool chosen</span>
              </label>
            </div>
          </fieldset>
          <div id="outcome-summary">
            <ScenarioPanel id="budget" active={scenario === "budget"} title="If the budget is confirmed">
              <p className="badges">
                Day 4
                <span className="badge badge-warm"><span className="dot" aria-hidden="true" />Still active</span>
                <span className="badge badge-info">Changed since you last looked</span>
              </p>
              <p className="decision">Bring back once for review</p>
              <p className="reason">In a day 3 reply, the buyer confirmed their budget and posting volume. They’re still choosing.</p>
              <details>
                <summary>View simulated timeline</summary>
                <ol className="timeline">
                  <li>Day 2 · The buyer is still choosing.</li>
                  <li>Day 3 · They confirm a modest posting volume and say Post Bridge is within budget.</li>
                  <li>Day 4 · The link appears again. Discover shows the update once.</li>
                </ol>
                <a className="text-link timeline-source" href={LINKS.replay}>Source for both simulations</a>
                <img src="/brand/demo-bring-back.webp" alt="" width="160" height="120" loading="lazy" />
              </details>
            </ScenarioPanel>
            <ScenarioPanel id="tool" active={scenario === "tool"} title="If another tool is chosen">
              <p className="badges">
                Day 4
                <span className="badge badge-closed"><span className="dot" aria-hidden="true" />Closed</span>
              </p>
              <p className="decision">Close quietly</p>
              <p className="reason">The buyer chose another tool on day 2. The repost adds nothing new, so the conversation stays closed.</p>
              <details>
                <summary>View simulated timeline</summary>
                <ol className="timeline">
                  <li>Day 2 · The buyer chooses another scheduler.</li>
                  <li>Day 3 · The same request is reposted.</li>
                  <li>Day 4 · The link appears again. Discover keeps it closed.</li>
                </ol>
                <a className="text-link timeline-source" href={LINKS.replay}>Source for both simulations</a>
              </details>
            </ScenarioPanel>
          </div>
          <p className="visually-hidden" aria-live="polite">{scenarioStatus}</p>
        </section>
      </div>

      <div className="composer">
        <div className="nojs-only prepared-static">
          <p className="group-label">Prepared example · original request</p>
          <p>This sample answers the original request before either simulated update. It uses the plan checked on 14 December.</p>
          <p className="post-text">{PREPARED_EXAMPLE}</p>
        </div>

        <details className="js-only" onToggle={(event) => setExpanded(event.currentTarget.open)}>
          <summary>Try a day 1 reply <span className="foot-note">No account connected. Nothing is sent.</span></summary>
          <p id="reply-context">Practice replying to the original request, before either simulated update. The example uses the plan checked on 14 December.</p>
          <div className="composer-top">
            <label htmlFor="reply">Posting as u/your-account (demo)</label>
            <span className="badge badge-neutral" id="prepared-mark" hidden={!isPrepared}>Prepared example · original request</span>
          </div>
          <textarea
            id="reply"
            ref={field}
            className="field textarea"
            rows={4}
            autoComplete="off"
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setPosted(false);
            }}
            aria-describedby={empty ? "reply-context reply-hint reply-count draft-note" : "reply-context reply-count draft-note"}
          />
          <div className="composer-meta">
            <span id="reply-hint" className={empty ? "hint" : "hint is-invisible"}>Write or generate a reply first.</span>
            <span id="reply-count" className="count">{count}</span>
          </div>
          <p id="draft-note" className="hint">Your draft stays on this page. It is lost on reload or when you open a plan.</p>
          {replaceOpen && (
            <div className="confirm-row" id="replace-row" onKeyDown={onReplaceKey} role="group" aria-labelledby="replace-question">
              <p id="replace-question">Replace your text with a draft?</p>
              <div className="confirm-actions">
                <button type="button" className="button button-secondary button-small" onClick={replaceText}>Replace</button>
                <button type="button" className="button button-secondary button-small" ref={keepButton} onClick={keepText}>Keep my text</button>
              </div>
            </div>
          )}
          {posted && <p className="notice notice-info" id="post-notice">Demo: nothing was sent.</p>}
          <p className="visually-hidden" aria-live="polite">{composerStatus}</p>
          <div className="foot-actions">
            <button type="button" className="button button-secondary" id="generate" ref={generateButton} onClick={onGenerate} disabled={replaceOpen}>
              Generate reply
            </button>
            <button type="button" className="button button-primary" id="post" disabled={empty || replaceOpen} aria-describedby={empty ? "reply-hint" : undefined} onClick={onPost}>
              Post reply
            </button>
          </div>
          <p className="foot-note">Demo only. Nothing is sent.</p>
        </details>
        <p className="nojs-only foot-note">No account connected. Nothing is sent.</p>
      </div>
    </article>
  );
}
