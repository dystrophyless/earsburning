import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Copy } from "lucide-react";
import {
  ActivityBadge,
  AppShell,
  Badge,
  Button,
  Chip,
  EmptyState,
  FeedbackProvider,
  Icon,
  Notice,
  PageHeader,
  PasswordField,
  SettingsSection,
  Skeleton,
  SuggestionChip,
  Tabs,
  TextAreaField,
  TextField,
  ThemeSwitch,
  useFeedback,
  type ThemeChoice,
} from "@ds";
import { SelectField } from "@ds/ui/ChoiceMenu";
import { DropdownMenu } from "@ds/ui/affect/dropdown-menu";
import { Select as AffectSelect } from "@ds/ui/affect/select";
import { SegmentedControl } from "@ds/ui/affect/segmented-control";
import { ToggleGroup } from "@ds/ui/affect/toggle-group";
import { Tooltip } from "@ds/ui/affect/tooltip";
import { ProfileMenuButton } from "@ds/app/Menu";
import type { FieldPreviewState } from "./ClassicAuthViews";
import "./classic-look.css";

export type SettingsClassicMode =
  | "default"
  | "field-states"
  | "menus-tooltip"
  | "empty-skeleton"
  | "invite"
  | "invite-focused"
  | "invite-copy-focus"
  | "invite-copied";

export type SettingsClassicViewProps = {
  mode: SettingsClassicMode;
  email: string;
  accountName: string;
  accountPlan: string;
  productName: string;
  theme: ThemeChoice;
  inviteLink: string;
  replyDraft: string;
  replyLimit: number;
  factKind: "supported" | "not_supported" | "limit";
  periodTab: "all" | "24h" | "7d" | "30d";
  onThemeChange?: (next: ThemeChoice) => void;
};

const periodTabs = [
  { id: "all" as const, label: "All", count: 12 },
  { id: "24h" as const, label: "24 hours", count: 3 },
  { id: "7d" as const, label: "7 days", count: 7 },
  { id: "30d" as const, label: "30 days", count: 12 },
];

const factOptions = [
  { id: "supported" as const, label: "Supported" },
  { id: "not_supported" as const, label: "Not supported" },
  { id: "limit" as const, label: "Limit" },
];

export function SettingsClassicView({
  mode,
  email,
  accountName,
  accountPlan,
  productName,
  theme,
  inviteLink,
  replyDraft,
  replyLimit,
  factKind: initialFactKind,
  periodTab: initialPeriodTab,
  onThemeChange,
}: SettingsClassicViewProps) {
  const [selectedTheme, setSelectedTheme] = useState<ThemeChoice>(theme);
  const [factKind, setFactKind] = useState(initialFactKind);
  const [periodTab, setPeriodTab] = useState(initialPeriodTab);
  const [reply, setReply] = useState(replyDraft);
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");
  const [sources, setSources] = useState<string[]>(["reddit", "hn"]);
  const [selectedProduct, setSelectedProduct] = useState<string>("p1");
  const [productMenuOpen, setProductMenuOpen] = useState<boolean>(mode === "menus-tooltip");
  const [tipOpen, setTipOpen] = useState<boolean>(false);

  const handleTheme = (next: ThemeChoice) => {
    setSelectedTheme(next);
    onThemeChange?.(next);
  };

  return (
    <FeedbackProvider>
      <div className="eb-classic">
        <AppShell
          current="settings"
          account={{ email, name: accountName, plan: accountPlan }}
          products={[
            { id: "p1", name: productName },
            { id: "p2", name: "NoteDesk" },
          ]}
          productId="p1"
          feedCount={3}
          onAddProduct={() => {}}
          onSignOut={() => {}}
        >
          <div className="page page-narrow">
            <PageHeader title="Settings" />

            {mode === "default" && (
              <>
                <SettingsSection title="Account">
                  <dl className="settings-facts">
                    <div>
                      <dt className="t-meta">Email</dt>
                      <dd className="settings-email">{email}</dd>
                    </div>
                  </dl>
                  <div className="classic-row">
                    <ActivityBadge activity="active" fact="New reply today" />
                    <Badge tone="quiet">Going quiet</Badge>
                    <Badge tone="closed">Closed</Badge>
                    <Badge tone="planned">Planned · stage 2</Badge>
                  </div>
                </SettingsSection>

                <SettingsSection title="Password">
                  <form className="form" noValidate onSubmit={(e) => e.preventDefault()}>
                    <PasswordField
                      label="Current password"
                      autoComplete="current-password"
                      defaultValue=""
                      placeholder="Enter current password"
                      data-testid="settings-current-password"
                    />
                    <PasswordField
                      label="New password"
                      autoComplete="new-password"
                      hint="At least 10 characters."
                      defaultValue=""
                      data-testid="settings-new-password"
                    />
                    <div className="form-actions">
                      <Button type="submit" variant="primary" data-testid="settings-change-password">
                        Change password
                      </Button>
                    </div>
                  </form>
                </SettingsSection>

                <SettingsSection title="Appearance" description="Applies on this device right away.">
                  <div className="settings-row">
                    <span className="field-label">Theme</span>
                    <ThemeSwitch value={selectedTheme} onChange={handleTheme} icons label="Theme" />
                  </div>
                  <div className="settings-row">
                    <span className="field-label">Density</span>
                    <SegmentedControl
                      aria-label="Density"
                      options={[
                        { value: "comfortable", label: "Comfortable" },
                        { value: "compact", label: "Compact" },
                      ]}
                      value={density}
                      onChange={setDensity}
                    />
                  </div>
                </SettingsSection>

                <SettingsSection title="Preferences" description="Controls use affectUI Classic sizing and edges.">
                  <Tabs
                    items={periodTabs}
                    value={periodTab}
                    onChange={setPeriodTab}
                    label="Default feed window"
                    idPrefix="settings-period"
                  />
                  <div
                    id="settings-period-panel"
                    role="tabpanel"
                    aria-labelledby={`settings-period-tab-${periodTab}`}
                    className="classic-stack"
                  >
                  <div className="classic-matrix">
                    <TextField
                      label="Product name"
                      defaultValue={productName}
                      hint="Shown in the product switcher."
                      data-testid="settings-product-name"
                    />
                    <SelectField
                      label="Fact kind"
                      value={factKind}
                      options={factOptions}
                      onChange={setFactKind}
                      data-key="settings-fact-kind"
                    />
                  </div>
                  <TextAreaField
                    label="Default reply note"
                    rows={3}
                    value={reply}
                    limit={replyLimit}
                    hint="Kept locally when you leave the page."
                    onChange={(e) => setReply(e.target.value)}
                  />
                  <div className="settings-row">
                    <span className="field-label">Default sources</span>
                    <ToggleGroup
                      type="multiple"
                      variant="buttons"
                      aria-label="Default sources"
                      items={[
                        { value: "reddit", label: "Reddit" },
                        { value: "hn", label: "Hacker News" },
                        { value: "x", label: "X" },
                      ]}
                      value={sources}
                      onChange={setSources}
                    />
                  </div>
                  <div className="classic-row">
                    <Chip onRemove={() => {}}>helpdesk</Chip>
                    <SuggestionChip onClick={() => {}}>shared inbox</SuggestionChip>
                  </div>
                  </div>
                </SettingsSection>

                <InviteSection inviteLink={inviteLink} />

                <SettingsSection title="Sign out" description="Ends the session in this browser. Your product and decisions stay saved.">
                  <div className="form-actions">
                    <Button icon="signOut">Sign out</Button>
                  </div>
                </SettingsSection>
              </>
            )}

            {mode === "field-states" && (
              <>
                <SettingsSection title="Text field states" description="Rest, hover, mouse focus, keyboard focus, error, disabled, read-only and autofill.">
                  <div className="classic-matrix">
                    <StateCard state="rest">
                      <TextField label="Rest" placeholder="name@example.com" defaultValue="" hint="Classic rest edge." />
                    </StateCard>
                    <StateCard state="hover">
                      <TextField label="Hover" defaultValue="founder@example.com" hint="Classic hover edge." />
                    </StateCard>
                    <StateCard state="mouse-focus">
                      <TextField label="Mouse focus" defaultValue="founder@example.com" hint="Focus edge only, no ring." />
                    </StateCard>
                    <StateCard state="keyboard-focus">
                      <TextField label="Keyboard focus" defaultValue="founder@example.com" hint="Focus edge plus 2 px ring." />
                    </StateCard>
                    <StateCard state="error-mouse-focus">
                      <TextField label="Error + mouse focus" defaultValue="bad-email" error="Enter a valid email address." />
                    </StateCard>
                    <StateCard state="error-keyboard-focus">
                      <TextField label="Error + keyboard focus" defaultValue="bad-email" error="Enter a valid email address." />
                    </StateCard>
                    <TextField label="Disabled" defaultValue="founder@example.com" disabled />
                    <TextField label="Read-only" defaultValue="founder@example.com" readOnly hint="Classic read-only look." />
                    <StateCard state="autofill">
                      <TextField label="Autofilled" defaultValue="founder@example.com" hint="Full-box even fill." />
                    </StateCard>
                  </div>
                </SettingsSection>

                <SettingsSection title="Text area and select states">
                  <div className="classic-matrix">
                    <StateCard state="rest">
                      <TextAreaField label="Text area rest" rows={2} value={replyDraft} limit={replyLimit} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="hover">
                      <TextAreaField label="Text area hover" rows={2} value={replyDraft} limit={replyLimit} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="mouse-focus">
                      <TextAreaField label="Text area mouse focus" rows={2} value={replyDraft} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="keyboard-focus">
                      <TextAreaField label="Text area keyboard focus" rows={2} value={replyDraft} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="error-mouse-focus">
                      <TextAreaField label="Text area error + mouse focus" rows={2} value="" error="Write a short reply first." onChange={() => {}} />
                    </StateCard>
                    <TextAreaField label="Text area disabled" rows={2} value={replyDraft} disabled onChange={() => {}} />
                    <StateCard state="rest">
                      <SelectField label="Select rest" value={factKind} options={factOptions} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="hover">
                      <SelectField label="Select hover" value={factKind} options={factOptions} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="mouse-focus">
                      <SelectField label="Select mouse focus" value={factKind} options={factOptions} onChange={() => {}} />
                    </StateCard>
                    <StateCard state="keyboard-focus">
                      <SelectField label="Select keyboard focus" value={factKind} options={factOptions} onChange={() => {}} />
                    </StateCard>
                    <AffectSelect
                      size="lg"
                      label="Select disabled"
                      value={factKind}
                      options={factOptions.map((o) => ({ value: o.id, label: o.label }))}
                      onChange={() => {}}
                      disabled
                    />
                  </div>
                </SettingsSection>
              </>
            )}

            {mode === "menus-tooltip" && (
              <>
                <SettingsSection title="Dropdown menu and profile menu" description="Classic panel surfaces, shadows, glow highlight and danger item.">
                  <div className="classic-popover-stage">
                    <div className="classic-menu-demo classic-menu-room">
                      <DropdownMenu
                        open={productMenuOpen}
                        onOpenChange={setProductMenuOpen}
                        title="Products"
                        align="start"
                        side="bottom"
                        items={[
                          {
                            label: productName,
                            checked: selectedProduct === "p1",
                            onSelect: () => setSelectedProduct("p1"),
                          },
                          {
                            label: "NoteDesk",
                            checked: selectedProduct === "p2",
                            onSelect: () => setSelectedProduct("p2"),
                          },
                          {
                            label: "Add product",
                            icon: <Icon name="add" />,
                            divider: true,
                            onSelect: () => {},
                          },
                          {
                            label: "Remove product",
                            icon: <Icon name="remove" />,
                            danger: true,
                            onSelect: () => {},
                          },
                        ]}
                        trigger={({ triggerProps }) => (
                          <Button {...triggerProps} variant="secondary" size="sm" icon="switcher">
                            {selectedProduct === "p1" ? productName : "NoteDesk"}
                          </Button>
                        )}
                      />
                    </div>

                    <div className="classic-menu-demo">
                      <ProfileMenuButton
                        label="Account menu"
                        nameFromContent
                        account={{ email, name: accountName }}
                        items={[
                          { id: "billing", label: "Billing", icon: "billing", href: "/billing" },
                          { id: "settings", label: "Settings", icon: "settings", href: "/settings" },
                          { id: "sign-out", label: "Sign out", icon: "signOut", divider: true, onSelect: () => {} },
                        ]}
                      >
                        <span className="profile-avatar" aria-hidden="true">AL</span>
                        <span className="profile-text">
                          <span className="profile-name">{accountName}</span>
                          <span className="profile-meta t-meta">{email}</span>
                        </span>
                      </ProfileMenuButton>
                    </div>
                  </div>
                </SettingsSection>

                <SettingsSection title="Tooltip" description="Classic label and keyboard shortcut chip.">
                  <div className="classic-row classic-tip-room">
                    <Tooltip
                      content="Copy invite link"
                      shortcut="C"
                      side="bottom"
                      align="start"
                      open={tipOpen}
                      onOpenChange={setTipOpen}
                    >
                      <Button variant="secondary" size="sm">
                        Copy link
                      </Button>
                    </Tooltip>
                  </div>
                </SettingsSection>
              </>
            )}

            {(mode === "invite" || mode === "invite-focused" || mode === "invite-copy-focus" || mode === "invite-copied") && (
              <InviteSection
                inviteLink={inviteLink}
                focusField={mode === "invite-focused"}
                focusCopyButton={mode === "invite-copy-focus"}
                initialCopied={mode === "invite-copied"}
              />
            )}

            {mode === "empty-skeleton" && (
              <>
                <SettingsSection title="Badges" description="Classic shape, size, padding, radius and dot with app status colors.">
                  <div className="classic-row">
                    <ActivityBadge activity="active" fact="New reply today" />
                    <Badge tone="quiet">Going quiet</Badge>
                    <Badge tone="closed">Closed</Badge>
                    <Badge tone="planned">Planned · stage 2</Badge>
                    <Badge tone="success">Posted</Badge>
                    <Badge tone="error">Posting failed</Badge>
                    <Badge tone="info">Changed</Badge>
                    <Badge tone="neutral">Neutral</Badge>
                  </div>
                </SettingsSection>

                <SettingsSection title="Skeleton" description="Loading placeholders in Classic fill with sheen.">
                  <div className="classic-stack" aria-busy="true">
                    <Skeleton width="45%" height={18} />
                    <Skeleton width="92%" height={14} />
                    <Skeleton width="76%" height={14} />
                  </div>
                </SettingsSection>

                <SettingsSection title="Empty state">
                  <EmptyState
                    title="No posts matched in the last 30 days."
                    icon="search"
                    actions={<Button variant="secondary">Edit search phrases</Button>}
                  >
                    Try adding another phrase a buyer would write.
                  </EmptyState>
                </SettingsSection>

                <SettingsSection title="Kept hand-built components" description="Unchanged matte buttons, chips, notices and feedback toast.">
                  <div className="classic-row">
                    <Button variant="primary">Primary</Button>
                    <Button variant="secondary">Secondary</Button>
                    <Button variant="ghost">Ghost</Button>
                    <Button variant="danger">Danger</Button>
                    <Button variant="secondary" disabled>
                      Disabled
                    </Button>
                  </div>
                  <div className="classic-row">
                    <Chip onRemove={() => {}}>helpdesk</Chip>
                    <SuggestionChip onClick={() => {}}>shared inbox</SuggestionChip>
                  </div>
                  <div className="classic-stack">
                    <Notice tone="info" title="Info notice">
                      Search runs once each hour.
                    </Notice>
                    <Notice tone="success" title="Saved">
                      Your settings were updated.
                    </Notice>
                    <Notice tone="error" title="Could not save">
                      Check your connection and try again.
                    </Notice>
                  </div>
                  <div className="toast-region classic-static-toast">
                    <div className="toast" role="status">
                      <span>Password changed. Other browsers are signed out.</span>
                      <Button variant="ghost" size="xs">
                        Dismiss
                      </Button>
                    </div>
                  </div>
                </SettingsSection>
              </>
            )}
          </div>
        </AppShell>
      </div>
    </FeedbackProvider>
  );
}

function StateCard({ state, children }: { state: FieldPreviewState; children: ReactNode }) {
  return <div data-preview-state={state}>{children}</div>;
}

function InviteSection({
  inviteLink,
  focusField = false,
  focusCopyButton = false,
  initialCopied = false,
}: {
  inviteLink: string;
  focusField?: boolean;
  focusCopyButton?: boolean;
  initialCopied?: boolean;
}) {
  const { toast } = useFeedback();
  const inviteRef = useRef<HTMLInputElement>(null);
  const copyBtnRef = useRef<HTMLButtonElement>(null);
  const copyTimer = useRef<number | undefined>(undefined);
  const [copied, setCopied] = useState(initialCopied);
  const [copyTipOpen, setCopyTipOpen] = useState(focusCopyButton || initialCopied);

  useEffect(() => {
    if (focusField && inviteRef.current) {
      inviteRef.current.select();
    } else if (focusCopyButton && copyBtnRef.current) {
      copyBtnRef.current.focus({ preventScroll: true });
    }
  }, [focusField, focusCopyButton]);

  useEffect(() => {
    return () => {
      if (copyTimer.current !== undefined) window.clearTimeout(copyTimer.current);
    };
  }, []);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(inviteLink);
      setCopied(true);
      setCopyTipOpen(true);
      if (copyTimer.current !== undefined) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 2000);
    } catch {
      inviteRef.current?.select();
      toast({ text: "Select the link above and copy it manually." });
    }
  };

  return (
    <SettingsSection title="Invite a friend" description="Share this link to invite someone to earsburning.">
      <div className={["classic-invite-field", focusField ? "classic-invite-selected" : ""].filter(Boolean).join(" ")}>
        <TextField
          ref={inviteRef}
          label="Invite link"
          readOnly
          value={inviteLink}
          onFocus={(e) => e.currentTarget.select()}
          data-testid="settings-invite-link"
          trailing={
            <Tooltip
              content={copied ? "Copied" : "Copy invite link"}
              side="top"
              align="end"
              offset={8}
              open={copyTipOpen}
              onOpenChange={setCopyTipOpen}
            >
              <button
                ref={copyBtnRef}
                type="button"
                className="ui-tf__action"
                data-copied={copied || undefined}
                aria-label="Copy invite link"
                onClick={handleCopy}
                data-testid="settings-copy-invite"
              >
                <span className="ui-tf__swap" key={copied ? "done" : "copy"}>
                  {copied ? <Check size={16} strokeWidth={2} aria-hidden="true" /> : <Copy size={16} strokeWidth={1.75} aria-hidden="true" />}
                </span>
              </button>
            </Tooltip>
          }
        />
      </div>
      <span className="ui-tf__sr" role="status" aria-live="polite">
        {copied ? "Invite link copied." : ""}
      </span>
    </SettingsSection>
  );
}
