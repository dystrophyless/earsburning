import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";
import { applyTheme, readTheme, SettingsPage, SettingsSection, TextField, useFeedback, type ThemeChoice } from "@ds";
import { Tooltip } from "@ds/ui/affect/tooltip";
import { ApiError, api } from "../api";
import { useSession } from "../session";

export function SettingsScreen({ email }: { email: string }) {
  const { signOut } = useSession();
  const { toast } = useFeedback();
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string>();
  const [invite, setInvite] = useState("");
  useEffect(() => {
    let active = true;
    api.referral().then(({ ref }) => {
      const link = new URL("/signup", location.origin);
      link.search = new URLSearchParams({ ref, utm_source: "share", utm_medium: "referral", utm_campaign: "invite" }).toString();
      if (active) setInvite(link.href);
    }).catch(() => { if (active) toast({ text: "Could not load your invite link." }); });
    return () => { active = false; };
  }, []);
  return (
    <>
    <SettingsPage
      email={email}
      theme={theme}
      onThemeChange={(next) => { applyTheme(next, true); setTheme(next); }}
      onChangePassword={async ({ current, next }) => {
        try {
          await api.changePassword(current, next);
        } catch (e) {
          if (e instanceof ApiError && e.status === 401) throw { title: "Your current password is wrong." };
          if (e instanceof ApiError && e.status === 429) throw { title: "Too many attempts.", text: "Wait 15 minutes, then try again." };
          throw e;
        }
        toast({ text: "Password changed. Other browsers are signed out." });
      }}
      signingOut={signingOut}
      signOutError={signOutError}
      onSignOut={async () => {
        setSigningOut(true);
        setSignOutError(undefined);
        try {
          await signOut();
        } catch (e) {
          setSigningOut(false);
          setSignOutError(e instanceof Error ? e.message : "Try again.");
        }
      }}
    />
    {invite && <div className="page page-narrow">
      <InviteSection link={invite} />
    </div>}
    </>
  );
}

function InviteSection({ link }: { link: string }) {
  const { toast } = useFeedback();
  const field = useRef<HTMLInputElement>(null);
  const copiedTimer = useRef<number | undefined>(undefined);
  const [copied, setCopied] = useState(false);
  const [tipOpen, setTipOpen] = useState(false);
  useEffect(() => () => window.clearTimeout(copiedTimer.current), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTipOpen(true);
      window.clearTimeout(copiedTimer.current);
      copiedTimer.current = window.setTimeout(() => setCopied(false), 2000);
    } catch {
      field.current?.select();
      toast({ text: "Select the link above and copy it manually." });
    }
  };

  return (
    <SettingsSection title="Invite a friend" description="Share this link to invite someone to earsburning.">
      <div className="invite-field">
        <TextField
          ref={field}
          label="Invite link"
          readOnly
          value={link}
          onFocus={(event) => event.currentTarget.select()}
          data-testid="settings-invite-link"
          trailing={
            <Tooltip
              content={copied ? "Copied" : "Copy invite link"}
              side="top"
              align="end"
              offset={8}
              open={tipOpen}
              onOpenChange={setTipOpen}
            >
              <button
                type="button"
                className="ui-tf__action"
                data-copied={copied || undefined}
                aria-label="Copy invite link"
                onClick={copy}
                data-testid="settings-copy-invite"
              >
                <span className="ui-tf__swap" key={copied ? "done" : "copy"}>
                  {copied
                    ? <Check size={16} strokeWidth={2} aria-hidden="true" />
                    : <Copy size={16} strokeWidth={1.75} aria-hidden="true" />}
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
