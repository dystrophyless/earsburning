import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, onSessionLost } from "./api";

export type Session =
  | { status: "loading" }
  | { status: "offline"; message: string }
  | { status: "signed-out"; notice?: string }
  | { status: "unverified"; email: string }
  | { status: "ready"; email: string };

interface SessionApi {
  session: Session;
  /** Re-read the session from the server. */
  refresh: () => Promise<void>;
  /** Record the account returned by sign-in, sign-up or verification. */
  signedIn: (me: { email: string; verified?: boolean }) => void;
  signOut: () => Promise<void>;
}

const Ctx = createContext<SessionApi | null>(null);

export function useSession() {
  const value = useContext(Ctx);
  if (!value) throw new Error("useSession outside SessionProvider");
  return value;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ status: "loading" });

  const signedIn = useCallback((me: { email: string; verified?: boolean }) => {
    setSession(me.verified === false ? { status: "unverified", email: me.email } : { status: "ready", email: me.email });
  }, []);

  const refresh = useCallback(async () => {
    try {
      signedIn(await api.me());
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setSession({ status: "signed-out" });
      else setSession({ status: "offline", message: e instanceof Error ? e.message : "Something went wrong." });
    }
  }, [signedIn]);

  const signOut = useCallback(async () => {
    await api.signOut();
    setSession({ status: "signed-out" });
  }, []);

  useEffect(() => {
    onSessionLost((status) => {
      if (status === 401) setSession({ status: "signed-out", notice: "Your session ended. Sign in again." });
      else setSession((s) => ("email" in s ? { status: "unverified", email: s.email } : s));
    });
    void refresh();
  }, [refresh]);

  return <Ctx.Provider value={{ session, refresh, signedIn, signOut }}>{children}</Ctx.Provider>;
}
