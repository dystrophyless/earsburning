import type { ReactNode } from "react";
import { Button, Card, EmptyState, IconButton, Notice, Tray, TrayFoot, TrayHead, buttonClass } from "@ds";
import "../billing-trial.css";
import "./button-groups.css";

export type ActionGroupsViewProps = {
  /** Applies the group height rules. False shows the current rendering. */
  grouped: boolean;
};

function Stage({ grouped, title, children }: ActionGroupsViewProps & { title: string; children: ReactNode }) {
  return (
    <main className={`page page-narrow group-stage${grouped ? " eb-groups" : ""}`}>
      <h1 className="page-title">{title}</h1>
      {children}
    </main>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="group-stage" aria-label={title}>
      <h2 className="t-label">{title}</h2>
      {children}
    </section>
  );
}

export function NoticeActionsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Notice actions">
      <Group title="Feed banner">
        <Notice tone="neutral" icon="clock" title="Your free check is ready" actions={
          <>
            <Button variant="primary">Run free check</Button>
            <a className={buttonClass({ variant: "ghost" })} href="#plans">See plans</a>
          </>
        }>Look at the last 30 days of posts.</Notice>
      </Group>
      <Group title="Onboarding replace prompt">
        <Notice tone="neutral" title="Replace your edited profile?" actions={
          <>
            <Button size="sm" variant="primary">Draft again</Button>
            <Button size="sm">Keep my edits</Button>
          </>
        }>A new draft replaces the changes you made on the review step.</Notice>
      </Group>
      <Group title="Draft replace prompt">
        <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
          <>
            <Button size="sm" variant="primary">Replace my text</Button>
            <Button size="sm">Keep my text</Button>
          </>
        } />
      </Group>
      <Group title="Copy failed">
        <Notice tone="error" title="Couldn't copy." actions={
          <>
            <Button size="sm">Select the text</Button>
            <a className={buttonClass({ size: "sm" })} href="#thread">Open the thread (new tab)</a>
            <Button size="sm" variant="ghost">Replied</Button>
          </>
        }>Your browser blocked copying. Your text is unchanged.</Notice>
      </Group>
      <Group title="Notice, mixed sizes">
        <Notice tone="info" title="A draft is ready. Replace your text with it?" actions={
          <>
            <Button size="sm" variant="primary">Replace my text</Button>
            <Button>Keep my text</Button>
          </>
        } />
      </Group>
      <Group title="Notice, mixed sizes that wrap">
        <Notice tone="error" title="Couldn't copy." actions={
          <>
            <Button size="sm">Select the text</Button>
            <a className={buttonClass({})} href="#thread">Open the thread (new tab)</a>
            <Button size="lg" variant="ghost">Replied</Button>
          </>
        }>Your browser blocked copying. Your text is unchanged.</Notice>
      </Group>
      <Group title="Unsaved product changes">
        <Notice tone="info" title="You have unsaved changes to your product." actions={
          <>
            <Button size="sm" variant="primary">Keep editing</Button>
            <Button size="sm">Discard changes</Button>
          </>
        }>Save them first, or discard them to leave this page.</Notice>
      </Group>
    </Stage>
  );
}

export function PostActionsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Post and reply actions">
      <Group title="Post action bar">
        <Card className="settings-card">
          <span className="post-actions">
            <Button variant="ghost" size="sm">Skip</Button>
            <Button variant="primary" size="sm">Reply</Button>
          </span>
        </Card>
      </Group>
      <Group title="Post action bar, mixed sizes">
        <Card className="settings-card">
          <span className="post-actions">
            <Button variant="ghost" size="sm">Skip</Button>
            <Button variant="primary">Reply</Button>
          </span>
        </Card>
      </Group>
      <Group title="Reply editor, no draft">
        <Card className="settings-card">
          <span className="reply-actions">
            <Button size="sm" variant="ghost">Cancel</Button>
            <Button size="sm" variant="primary">Draft with AI</Button>
          </span>
        </Card>
      </Group>
      <Group title="Reply editor, drafting">
        <Card className="settings-card">
          <span className="reply-actions">
            <Button size="sm" variant="ghost">Cancel</Button>
            <Button size="sm" loading>Drafting…</Button>
            <Button size="sm" variant="ghost">Stop</Button>
          </span>
        </Card>
      </Group>
      <Group title="Reply editor, with a draft">
        <Card className="settings-card">
          <span className="reply-actions">
            <Button size="sm" variant="ghost">Cancel</Button>
            <Button size="sm" variant="ghost" unavailable aria-describedby="draft-limit">Redraft with AI</Button>
            <Button size="sm" variant="primary" icon="external">Copy &amp; open post</Button>
          </span>
          <p className="t-meta" id="draft-limit">
            You've used your 3 free AI drafts. <a className="link" href="/billing/plans">See plans</a>
          </p>
        </Card>
      </Group>
      <Group title="Copy confirmation">
        <div className="toast-region copy-popup">
          <div className="toast">
            <p><strong>Copied.</strong> Paste it in the thread on Reddit.</p>
            <Button size="sm" variant="primary">Replied</Button>
            <IconButton icon="close" label="Dismiss copy confirmation" tooltipPlacement="bottom" />
          </div>
        </div>
      </Group>
    </Stage>
  );
}

export function FooterActionsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Dialog and page footers">
      <Group title="Feed preferences">
        <Card className="settings-card">
          <div className="settings-actions">
            <Button variant="ghost">Reset</Button>
            <Button variant="ghost">Cancel</Button>
            <Button variant="primary">Save changes</Button>
          </div>
        </Card>
      </Group>
      <Group title="Dialog footer, mixed sizes">
        <Card className="settings-card">
          <div className="settings-actions">
            <Button variant="ghost" size="sm">Reset</Button>
            <Button variant="ghost" size="sm">Cancel</Button>
            <Button variant="primary">Save changes</Button>
          </div>
        </Card>
      </Group>
      <Group title="Manage competitors">
        <Card className="settings-card">
          <div className="settings-actions">
            <Button variant="ghost">Cancel</Button>
            <Button variant="primary" loading>Saving…</Button>
          </div>
        </Card>
      </Group>
      <Group title="Onboarding step">
        <Tray>
          <TrayFoot>
            <Button variant="ghost" icon="back">Back</Button>
            <Button variant="primary">Next</Button>
          </TrayFoot>
        </Tray>
      </Group>
      <Group title="Onboarding step, mixed sizes">
        <Tray>
          <TrayFoot>
            <Button variant="ghost" size="sm" icon="back">Back</Button>
            <Button variant="primary">Next</Button>
          </TrayFoot>
        </Tray>
      </Group>
      <Group title="Free check confirmation">
        <Card className="settings-card">
          <div className="notice-actions">
            <Button variant="primary">Run check</Button>
            <Button>Cancel</Button>
          </div>
        </Card>
      </Group>
      <Group title="Free check start">
        <Card className="settings-card">
          <div className="notice-actions">
            <Button variant="primary">Run free check</Button>
            <a className={buttonClass({ variant: "ghost" })} href="#product">Edit product first</a>
            <a className={buttonClass({ variant: "ghost" })} href="#plans">Skip and see plans</a>
          </div>
        </Card>
      </Group>
    </Stage>
  );
}

export function PlanActionsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Billing plan actions">
      <Group title="No plan yet">
        <Card className="settings-card">
          <div className="billing-actions">
            <Button variant="primary">Run free check</Button>
            <Button>Compare plans</Button>
          </div>
        </Card>
      </Group>
      <Group title="No plan yet, mixed sizes">
        <Card className="settings-card">
          <div className="billing-actions">
            <Button variant="primary" size="sm">Run free check</Button>
            <Button>Compare plans</Button>
          </div>
        </Card>
      </Group>
      <Group title="Plan table">
        <section className="billing-pricing">
          <table className="prices" aria-label="Monthly plans for one product">
            <thead>
              <tr><td /><th scope="col">Starter</th><th scope="col">Pro</th></tr>
            </thead>
            <tfoot>
              <tr>
                <td />
                <td><span className="billing-current">Current plan</span></td>
                <td><button type="button" className="btn primary"><span>Choose Pro</span></button></td>
              </tr>
            </tfoot>
          </table>
        </section>
      </Group>
    </Stage>
  );
}

export function FormAndEmptyActionsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Form, empty state and page header actions">
      <Group title="Form actions">
        <Card className="settings-card">
          <div className="form-actions">
            <Button>Cancel</Button>
            <Button variant="primary">Save product</Button>
          </div>
        </Card>
      </Group>
      <Group title="Form actions, mixed sizes and variants">
        <Card className="settings-card">
          <div className="form-actions">
            <Button size="sm" variant="ghost">Cancel</Button>
            <Button size="xs" variant="danger">Discard changes</Button>
            <Button size="lg" variant="primary">Save product</Button>
          </div>
        </Card>
      </Group>
      <Group title="Empty state actions, mixed sizes">
        <Card className="settings-card">
          <EmptyState headingLevel={3} title="No posts match this filter." actions={
            <>
              <Button size="sm">Show all</Button>
              <Button variant="primary">Edit preferences</Button>
            </>
          } />
        </Card>
      </Group>
      <Group title="Page header actions, mixed sizes">
        <div className="page-head-actions">
          <Button size="sm" variant="ghost">Manage competitors</Button>
          <Button variant="primary">Add competitors</Button>
        </div>
      </Group>
      <Group title="Empty state, one action">
        <Card className="settings-card">
          <EmptyState headingLevel={3} title="Sources couldn't be reached." actions={<Button size="sm">Check again</Button>} />
        </Card>
      </Group>
    </Stage>
  );
}

export function LoneButtonsView({ grouped }: ActionGroupsViewProps) {
  return (
    <Stage grouped={grouped} title="Buttons that stand alone">
      <Group title="Settings sign out">
        <Card className="settings-card">
          <div className="form-actions">
            <Button icon="signOut">Sign out</Button>
          </div>
        </Card>
      </Group>
      <Group title="Lone notice action">
        <Notice tone="error" title="Couldn't load your invoices." actions={<Button size="sm">Try again</Button>} />
      </Group>
      <Group title="Section header action">
        <Tray>
          <TrayHead>
            <span className="t-title">Current plan</span>
            <Button size="sm">View plans</Button>
          </TrayHead>
        </Tray>
      </Group>
      <Group title="Feedback toast">
        <div className="toast-region">
          <div className="toast">
            <span>Skipped.</span>
            <Button size="sm" variant="ghost">Undo</Button>
          </div>
        </div>
      </Group>
      <Group title="Standalone main button">
        <Button variant="primary" size="lg" block>Sign in</Button>
      </Group>
    </Stage>
  );
}
