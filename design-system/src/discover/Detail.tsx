import { useEffect, useId, useRef, type RefObject } from "react";
import { ActivityBadge, Button, Card, Icon, Notice, Switch, TextAreaField, Tray, TrayFoot, TrayHead } from "../ui";
import { canGenerate, canPost, isLocked, type Availability, type Draft } from "./composer";
import type { Conversation, Product, Tab } from "./fixtures";
import { PostingFact, PostingIdentity, RequirementStrip, SubmissionResult, WhyHere } from "./parts";

export interface DetailActions {
  edit: (text: string) => void;
  generate: () => void;
  stop: () => void;
  accept: () => void;
  keep: () => void;
  post: () => void;
  check: () => void;
  save: () => void;
  unsave: () => void;
  close: () => void;
  reopen: () => void;
  setPosting: (on: boolean) => void;
}

interface Props {
  c: Conversation;
  product: Product;
  tab: Tab;
  outcome?: Conversation["outcome"];
  availability: Availability;
  postingOn: boolean;
  /** Show the platform posting switch here (UX21: reachable from the card). */
  showSwitch: boolean;
  switchBusy: boolean;
  draft: Draft;
  actions: DetailActions;
  headingRef: RefObject<HTMLHeadingElement | null>;
  onBack?: () => void;
}

/**
 * Conversation detail. Order is fixed (UX7): why it is here → activity,
 * fit and posting as separate facts → original post → reply.
 */
export function ConversationDetail({ c, product, tab, outcome, availability, postingOn, showSwitch, switchBusy, draft, actions, headingRef, onBack }: Props) {
  const uid = useId();
  const account = product.accounts[c.platform];
  const postVerdict = canPost(draft, availability);
  const genVerdict = canGenerate(draft, availability);
  const reasonId = `${uid}-post-reason`;
  const identityId = `${uid}-identity`;
  const textRef = useRef<HTMLTextAreaElement>(null);
  const showComposer = !outcome || draft.status === "posted";

  // Keep the editor and its identity visible when a software keyboard shrinks the viewport (A3).
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const on = () => {
      if (document.activeElement === textRef.current) textRef.current?.scrollIntoView({ block: "nearest" });
    };
    vv.addEventListener("resize", on);
    return () => vv.removeEventListener("resize", on);
  }, []);

  return (
    <article className="detail" aria-labelledby={`${uid}-title`}>
      {onBack && (
        <Button variant="ghost" size="sm" icon="back" className="detail-back" onClick={onBack}>
          Discover
        </Button>
      )}
      <Tray as="div" className="detail-tray">
        <TrayHead className="detail-head">
          <h2 className="t-h3 detail-title" id={`${uid}-title`} ref={headingRef} tabIndex={-1}>
            {c.title}
          </h2>
          <p className="detail-meta t-meta">
            <span>{c.platform} · {c.community} · {c.author} · {c.posted}</span>
            <a className="link link-inline-icon hit" href={c.url} target="_blank" rel="noreferrer">
              Open original<span className="visually-hidden"> on {c.platform} (opens in a new tab)</span>
              <Icon name="external" size={12} />
            </a>
          </p>
        </TrayHead>

        <Card className="detail-card">
          <WhyHere c={c} />
          {outcome?.kind === "closed" && (
            <Notice tone="neutral" title={`Closed: ${outcome.reason}`} actions={<Button size="sm" onClick={actions.reopen}>Move back to To review</Button>}>
              It stays here in History. Nothing was posted.
            </Notice>
          )}
          <dl className="facts">
            <div className="fact">
              <dt className="t-label">Activity</dt>
              <dd><ActivityBadge activity={c.activity} fact={c.activityFact} /></dd>
            </div>
            <div className="fact">
              <dt className="t-label">Fit with {product.name}</dt>
              <dd><RequirementStrip requirements={c.requirements} productName={product.name} /></dd>
            </div>
            <div className="fact">
              <dt className="t-label">Posting</dt>
              <dd>
                <PostingFact availability={availability} account={account} target={c.target} />
                {showSwitch && (
                  <Switch
                    checked={postingOn}
                    busy={switchBusy}
                    onChange={actions.setPosting}
                    label={`Allow posting on ${c.platform} for ${product.name}`}
                    status={switchBusy ? "Saving…" : postingOn ? "On" : "Off"}
                  />
                )}
              </dd>
            </div>
          </dl>

          <section className="original" aria-labelledby={`${uid}-original`}>
            <h3 className="t-label original-label" id={`${uid}-original`}>Original post</h3>
            <div className="post-text t-reading" lang={c.lang}>
              {c.post.map((p, i) => <p key={i}>{p}</p>)}
            </div>
          </section>
        </Card>

        {showComposer && (
          <Card className="composer">
            {outcome?.kind === "posted" && draft.status !== "posted" ? (
              <Notice tone="success" title={`Posted as ${outcome.result.account}`} actions={
                <a className="link link-inline-icon" href={outcome.result.url} target="_blank" rel="noreferrer">View reply <Icon name="external" size={12} /></a>
              }>
                To {outcome.result.target} · {outcome.result.at}
              </Notice>
            ) : (
              <>
                <SubmissionResult draft={draft} onCheck={actions.check} discussionUrl={c.url} />
                {draft.status === "consent" && draft.pending !== undefined && (
                  <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
                    <>
                      <Button size="sm" variant="primary" onClick={actions.accept}>Replace my text</Button>
                      <Button size="sm" onClick={actions.keep}>Keep my text</Button>
                    </>
                  }>
                    <blockquote className="pending-draft">{draft.pending}</blockquote>
                  </Notice>
                )}
                {account && availability.kind !== "view-only" ? (
                  <TextAreaField
                    ref={textRef}
                    label="Your reply"
                    context={<PostingIdentity account={account} target={c.target} id={identityId} />}
                    value={draft.text}
                    readOnly={isLocked(draft) || draft.status === "consent"}
                    onChange={(e) => actions.edit(e.target.value)}
                    status={<DraftStatus draft={draft} />}
                    limit={10000}
                    rows={5}
                  />
                ) : (
                  <p className="t-body">{availability.kind === "view-only" ? availability.reason : `No ${c.platform} account is connected for ${product.name}.`}</p>
                )}
              </>
            )}
          </Card>
        )}

        <TrayFoot className="detail-foot">
          <div className="foot-secondary">
            {!outcome && tab === "review" && <Button icon="save" onClick={actions.save}>Save</Button>}
            {!outcome && tab === "saved" && <Button icon="save" aria-pressed="true" onClick={actions.unsave}>Saved</Button>}
            {!outcome && draft.status !== "posted" && <Button variant="ghost" icon="closeConversation" onClick={actions.close}>Close</Button>}
          </div>
          {showComposer && !outcome && draft.status !== "posted" && (
            availability.kind === "view-only" ? (
              <div className="foot-primary">
                <a className="button button-secondary hit link-inline-icon" href={c.url} target="_blank" rel="noreferrer">
                  Open on {c.platform} <Icon name="external" />
                </a>
              </div>
            ) : (
              <div className="foot-primary">
                {draft.status === "generating" ? (
                  <>
                    <Button loading>Generating…</Button>
                    <Button variant="ghost" onClick={actions.stop}>Stop</Button>
                  </>
                ) : (
                  <Button unavailable={!genVerdict.ok} onClick={actions.generate} aria-describedby={!genVerdict.ok ? reasonId : undefined}>
                    Generate reply
                  </Button>
                )}
                <Button
                  variant="primary"
                  loading={draft.status === "posting"}
                  unavailable={!postVerdict.ok && draft.status !== "posting"}
                  onClick={actions.post}
                  aria-describedby={[identityId, !postVerdict.ok ? reasonId : ""].filter(Boolean).join(" ")}
                >
                  {draft.status === "posting" ? "Posting…" : "Post reply"}
                </Button>
              </div>
            )
          )}
          {showComposer && !outcome && draft.status !== "posted" && (
            <p className="foot-note t-meta" id={reasonId}>
              {!postVerdict.ok && draft.status !== "posting"
                ? postVerdict.reason
                : account
                  ? `Posts as ${account} to ${c.target}. Nothing is sent until you press Post reply.`
                  : ""}
            </p>
          )}
        </TrayFoot>
      </Tray>
    </article>
  );
}

function DraftStatus({ draft }: { draft: Draft }) {
  if (!draft.text) return <span>Drafts are kept on this conversation if you leave.</span>;
  if (draft.status === "posted") return <span>Posted text</span>;
  return <span>{draft.savedAt ? `Draft saved · ${draft.savedAt}` : "Saving draft…"}</span>;
}
