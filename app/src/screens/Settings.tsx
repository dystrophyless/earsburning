import { useState } from "react";
import { applyTheme, readTheme, SettingsPage, useFeedback, type ThemeChoice } from "@ds";
import { ApiError, api } from "../api";
import { useSession } from "../session";

export function SettingsScreen({ email }: { email: string }) {
  const { signOut } = useSession();
  const { toast } = useFeedback();
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string>();
  return (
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
  );
}
