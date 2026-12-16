import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { StoryArt } from "./StoryArt";
import { LINKS, PREPARED_EXAMPLE } from "../content";

type Scenario = "budget" | "tool";

const OUTCOME_ANNOUNCEMENT: Record<Scenario, string> = {
  budget: "Budget confirmed. Day 4: still active. This change makes the thread worth another look.",
  tool: "Another tool chosen. Day 4: closed. Skip this repost.",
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
      <h4 className="nojs-only scenario-title">{title}</h4>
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

  const [videoError, setVideoError] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);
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
    <>
      <div className="demo">
        <div className="section-intro">
          <h2 id="discover-title" tabIndex={-1}>Would you reply to this one?</h2>
          <p id="demo-title">Imagine you run Post Bridge, a social media scheduler. Here’s how Discover would help you answer a real request.</p>
        </div>
        <ol className="story" aria-label="How Discover works">
          <li>
            <StoryArt scene="find" />
            <h3>Find</h3>
            <p>Discover flags a Reddit post from a manager who needs an affordable scheduler for five venues on three networks.</p>
            <a href={LINKS.originalPost} className="text-link" rel="noreferrer">Original Reddit post <span aria-hidden="true">↗</span></a>
            <small>Paraphrase of a public post · 30 Nov 2026</small>
          </li>
          <li className="evidence">
            <StoryArt scene="check" />
            <h3>Check</h3>
            <p>Post Bridge’s $39/month plan covered all 15 accounts. Two things are still unclear — budget and weekly posting volume.</p>
            <a href={LINKS.evidence} className="text-link">Check the plan details <span aria-hidden="true">↗</span></a>
            <small>Example product · checked 14 Dec 2026</small>
          </li>
          <li>
            <StoryArt scene="reply" />
            <h3>Reply</h3>
            <p>Write your own reply or edit a draft. Ask about the missing detail before suggesting a plan.</p>
            <p className="reply-sample">“How many posts do you schedule per venue each week?”</p>
          </li>
        </ol>
        <p className="nojs-only nojs-banner">The interactive demo needs JavaScript. Both simulated outcomes are shown below.</p>
        <div className="demo-actions">
          <button type="button" className="watch button button-secondary js-only" aria-haspopup="dialog" onClick={() => {
            dialog.current?.showModal();
            const player = video.current;
            if (!player) return;
            const portrait = window.matchMedia("(max-width: 680px) and (orientation: portrait)").matches;
            const src = portrait ? "/brand/discover-mobile.webm" : "/brand/discover.webm";
            setVideoError(false);
            if (player.getAttribute("src") !== src || player.error) player.src = src;
            player.play().catch((error) => {
              if (error.name !== "AbortError") setVideoError(true);
            });
          }}>
            <span aria-hidden="true">▶</span> Watch the demo
          </button>
          <div className="composer">
            <div className="nojs-only prepared-static">
              <p className="group-label">Prepared example · original request</p>
              <p>This sample answers the original request before either simulated update. It uses the plan checked on 14 December.</p>
              <p className="post-text">{PREPARED_EXAMPLE}</p>
            </div>

            <details className="js-only" onToggle={({ currentTarget }) => {
              setExpanded(currentTarget.open);
              // Opening moves the editor onto its own row. Keep the new controls in view.
              if (currentTarget.open && currentTarget.getBoundingClientRect().bottom > window.innerHeight) {
                currentTarget.scrollIntoView({ block: "start", behavior: "instant" });
              }
            }}>
              <summary>Try writing a reply</summary>
              <p id="reply-context">Reply to the original request before either simulated update. Try your own answer or generate a prepared example.</p>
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
          </div>
        </div>
        <p className="module-line">Discover · <span className="js-only-inline">Interactive demo</span><span className="nojs-only-inline">Static example</span> · No account connected. Nothing is sent.</p>
        <dialog ref={dialog} className="film" aria-label="Discover walkthrough" onClose={() => video.current?.pause()}>
          <div className="film-title">
            <span>Discover · Silent walkthrough</span>
            <button className="button button-secondary" type="button" onClick={() => dialog.current?.close()}>Close</button>
          </div>
          <video ref={video} controls playsInline preload="none" onError={() => setVideoError(true)}
            aria-label="Find, check, write a reply and compare two simulated updates" />
          {videoError && <p role="status">The video couldn’t play. Close it to try the interactive example.</p>}
          <p>Follow the same steps on this page to try your own reply.</p>
        </dialog>
      </div>

      <section className="follow" aria-labelledby="follow-title">
        <div>
          <img src="/brand/demo-bring-back.webp" alt="" width="252" height="189" loading="lazy" />
          <h2 id="follow-title">Know when to come back.</h2>
          <p>A new reply can make an old thread worth your time. A repost can look just as new. Try both endings to the scheduler request.</p>
        </div>
        <div className="replay">
          <h3 className="nojs-only">What changed? (simulated)</h3>
          <fieldset className="segmented" id="scenario-control">
            <legend>
              What changed? <span className="simulation">(simulated)</span>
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
              <p className="decision">Worth another look</p>
              <p className="reason">On day 3 they confirmed the plan fits their budget and they only post occasionally. Discover would show you this update once.</p>
              <details>
                <summary>View simulated timeline</summary>
                <ol className="timeline">
                  <li>Day 2 · The buyer is still choosing.</li>
                  <li>Day 3 · They confirm a modest posting volume and say Post Bridge is within budget.</li>
                  <li>Day 4 · The link appears again. Discover shows the update once.</li>
                </ol>
                <a className="text-link timeline-source" href={LINKS.replay}>Source for both simulations</a>
              </details>
            </ScenarioPanel>
            <ScenarioPanel id="tool" active={scenario === "tool"} title="If another tool is chosen">
              <p className="badges">
                Day 4
                <span className="badge badge-closed"><span className="dot" aria-hidden="true" />Closed</span>
              </p>
              <p className="decision">Skip this repost</p>
              <p className="reason">They picked another scheduler on day 2. The same link appeared again, but the decision hasn’t changed.</p>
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
        </div>
      </section>
    </>
  );
}
