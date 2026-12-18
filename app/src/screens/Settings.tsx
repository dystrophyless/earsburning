import { useEffect, useState } from "react";
import { applyTheme, readTheme, SettingsPage, SettingsSection, Button, useFeedback, type ThemeChoice } from "@ds";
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
      <SettingsSection title="Invite a friend" description="Share this link to invite someone to earsburning.">
        <input aria-label="Invite link" readOnly value={invite} onFocus={event => event.target.select()}
          style={{ width: "100%", marginBottom: 12 }} />
        <Button onClick={async () => {
          try {
            await navigator.clipboard.writeText(invite);
            toast({ text: "Invite link copied." });
          } catch {
            toast({ text: "Select the link above and copy it manually." });
          }
        }}>Copy invite link</Button>
      </SettingsSection>
    </div>}
    </>
  );
}
