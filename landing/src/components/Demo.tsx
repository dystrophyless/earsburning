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

  // The reply field grows with its content (DESIGN.md "Text area").
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.max(el.scrollHeight + 2, 112)}px`;
  }, [text]);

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
    if (restored !== "") setText(restored);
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
    <article className="tray demo" aria-labelledby="demo-title">
      <div className="tray-head demo-head">
        <h3 id="demo-title" className="tray-title">
          Historical example · <time dateTime="2026-11-30">30 Nov 2026</time>
        </h3>
        <fieldset className="segmented" id="scenario-control">
          <legend>
            What happened next <span className="nowrap">(simulated)</span>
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
        <p className="outcome-summary js-only" id="outcome-summary">
          <span className="outcome-label">Simulated day 4:</span>{" "}
          {scenario === "budget" ? (
            <>
              <span className="badge badge-warm"><span className="dot" aria-hidden="true" />Still active</span>{" "}
              <span className="badge-fact">new reply on day 3 · brought back once</span>
            </>
          ) : (
            <>
              <span className="badge badge-closed"><span className="dot" aria-hidden="true" />Closed</span>{" "}
              <span className="badge-fact">buyer chose a tool on day 2 · kept closed</span>
            </>
          )}
        </p>
      </div>

      <div className="card demo-card">
        <p className="nojs-only nojs-banner">The interactive demo needs JavaScript. Both simulated outcomes are shown below.</p>
        <section className="evidence" aria-labelledby="evidence-title">
          <h4 id="evidence-title" className="group-label">At the time of the post</h4>
          <ul className="requirements">
            <li>
              <span className="req-name">Needs 15 accounts</span>
              <span className="req-detail">5 venues × 3 networks</span>
              <span className="req-result req-covered">
                Covered: 15 accounts on Post Bridge’s $39 plan{" "}
                <a className="source-ref" href={LINKS.evidence} aria-label="Sources P1 and P2: Post Bridge pricing and account pages, as recorded in our evidence table">
                  [P1, P2]
                </a>
              </span>
            </li>
            <li>
              <span className="req-name">Budget</span>
              <span className="req-result req-unknown">Unknown</span>
            </li>
            <li>
              <span className="req-name">Weekly posting volume</span>
              <span className="req-result req-unknown">Unknown</span>
            </li>
          </ul>
          <p className="example-note">
            Post Bridge is an example scheduling product from public historical posts, not a customer or partner. The $39/month
            price comes from our 14 December 2026 research.
          </p>
        </section>

        <section className="post" aria-labelledby="post-label">
          <p className="post-meta">
            <span id="post-label" className="post-label">Paraphrase of a public post</span> · r/digital_marketing ·{" "}
            <time dateTime="2026-11-30">30 Nov 2026</time>
          </p>
          <blockquote className="post-text">
            <p>
              Someone manages social media for five venue locations, each on three networks, and asks which reasonably priced
              scheduling tool can handle all of them.
            </p>
          </blockquote>
          <p className="post-links">
            <a className="text-link" href={LINKS.originalPost} rel="noopener noreferrer">
              Open the original post on Reddit
            </a>
          </p>
        </section>

        <section className="replay" aria-labelledby="replay-title">
          <h4 id="replay-title" className="h3">See what changed since you last looked.</h4>
          <p className="replay-note">
            Days 2–4 are simulated. Nobody took these actions.{" "}
            <a className="text-link" href={LINKS.replay}>See the two example scenarios</a>.
          </p>

          <ScenarioPanel id="budget" active={scenario === "budget"} title="If the budget is confirmed">
            <ol className="timeline">
              <li><span className="day">Day 2</span> The buyer is still choosing.</li>
              <li><span className="day">Day 3</span> The buyer confirms a modest posting volume and says Post Bridge is within budget.</li>
            </ol>
            <div className="result">
              <p className="result-day"><span className="day">Day 4</span> The same link appears again.</p>
              <p className="badges">
                <span className="badge badge-warm"><span className="dot" aria-hidden="true" />Still active</span>
                <span className="badge-fact">new reply on day 3</span>
                <span className="badge badge-info">Changed since you last looked</span>
              </p>
              <p className="decision">Bring back once for review</p>
              <p className="reason">The buyer confirmed their budget and posting volume. They’re still choosing, so Discover brings this conversation back once.</p>
            </div>
          </ScenarioPanel>

          <ScenarioPanel id="tool" active={scenario === "tool"} title="If another tool is chosen">
            <ol className="timeline">
              <li><span className="day">Day 2</span> The buyer chooses another scheduler.</li>
              <li><span className="day">Day 3</span> The same request is reposted.</li>
            </ol>
            <div className="result">
              <p className="result-day"><span className="day">Day 4</span> The same link appears again.</p>
              <p className="badges">
                <span className="badge badge-closed"><span className="dot" aria-hidden="true" />Closed</span>
                <span className="badge-fact">buyer chose a tool on day 2</span>
              </p>
              <p className="decision">Close quietly</p>
              <p className="reason">The buyer already chose another tool. The repost adds nothing new, so Discover keeps this conversation closed.</p>
            </div>
          </ScenarioPanel>
          <p className="visually-hidden" aria-live="polite">{scenarioStatus}</p>
        </section>

        <section className="composer" aria-label="Reply composer">
          <div className="nojs-only prepared-static">
            <p className="group-label">Prepared example · at the time of the post</p>
            <p className="post-text">{PREPARED_EXAMPLE}</p>
          </div>

          <div className="js-only">
            <div className="composer-top">
              <label htmlFor="reply">Posting as u/your-account (demo)</label>
              <span className="badge badge-neutral" id="prepared-mark" hidden={!isPrepared}>Prepared example · at the time of the post</span>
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
              aria-describedby={empty ? "reply-hint reply-count draft-note" : "reply-count draft-note"}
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
          </div>
        </section>
      </div>

      <div className="tray-foot">
        <div className="foot-actions js-only">
          <button type="button" className="button button-secondary" id="generate" ref={generateButton} onClick={onGenerate} disabled={replaceOpen}>
            Generate reply
          </button>
          <button type="button" className="button button-primary" id="post" disabled={empty || replaceOpen} aria-describedby={empty ? "reply-hint" : undefined} onClick={onPost}>
            Post reply
          </button>
        </div>
        <p className="foot-note">No account connected. Nothing is sent.</p>
      </div>
    </article>
  );
}
