import { useEffect, type ReactNode } from "react";
import { AppShell, Button, EmptyState, Skeleton, FeedbackProvider, LinkProvider, useFeedback } from "@ds";
import { followLink, navigate, usePath, type Path } from "./router";
import { ProductProvider, useProduct } from "./product";
import { SessionProvider, useSession, type Session } from "./session";
import { SignIn, SignUp, Verify } from "./screens/Auth";
import { FeedScreen } from "./screens/Feed";
import { SignalsScreen } from "./screens/Signals";
import { ProductScreen } from "./screens/Product";
import { SettingsScreen } from "./screens/Settings";
import { BillingScreen, PlansScreen } from "./screens/Billing";
import { OnboardingScreen } from "./screens/Onboarding";

const titles: Record<Path, string> = {
  "/": "earsburning",
  "/login": "Sign in",
  "/signup": "Create your account",
  "/verify": "Check your email",
  "/onboarding": "Set up your product",
  "/feed": "Feed",
  "/feed/drafts": "Saved drafts",
  "/signals": "Brand Signals",
  "/product": "Product",
  "/billing": "Billing",
  "/billing/plans": "Plans",
  "/settings": "Settings",
};

/** Whether a signed-in account has finished onboarding: "loading" until the product is known. */
export type Onboarding = "loading" | "needed" | "done";

/** Auth and onboarding pages that a finished account never stays on. */
const ENTRY: readonly Path[] = ["/", "/login", "/signup", "/verify", "/onboarding"];

/**
 * Where a visitor on `path` belongs, or null to stay. For a signed-in account,
 * `onboarding` says whether it has a product yet; without one every page leads
 * to onboarding, and with one the entry pages lead to the feed, the home page.
 */
export function redirectFor(session: Session, path: Path, onboarding: Onboarding = "loading"): Path | null {
  switch (session.status) {
    case "loading":
    case "offline":
      return null;
    case "signed-out":
      return path === "/login" || path === "/signup" ? null : "/login";
    case "unverified":
      return path === "/verify" ? null : "/verify";
    case "ready":
      if (onboarding === "loading") return null;
      if (onboarding === "needed") return path === "/onboarding" ? null : "/onboarding";
      return ENTRY.includes(path) ? "/feed" : null;
  }
}

export function App() {
  return (
    <SessionProvider>
      <FeedbackProvider>
        <LinkProvider render={({ href, children, ...rest }) => (
          <a href={href} {...rest} onClick={(e) => { rest.onClick?.(e); if (!e.defaultPrevented) followLink(e, href); }}>{children}</a>
        )}>
          <Screens />
        </LinkProvider>
      </FeedbackProvider>
    </SessionProvider>
  );
}

function Screens() {
  const path = usePath();
  const { session, refresh, signOut } = useSession();
  // "Use another email" on the code step: end the unverified session, then sign up again.
  const switching = session.status === "unverified" && path === "/signup";
  // Signed-in accounts are routed by Home once their product is known.
  const target = switching || session.status === "ready" ? null : redirectFor(session, path);
  useEffect(() => {
    if (switching) void signOut().catch(() => navigate("/verify", { replace: true }));
    else if (target) navigate(target, { replace: true });
  }, [target, switching, signOut]);
  useEffect(() => {
    document.title = path === "/" ? "earsburning" : `${titles[path]} · earsburning`;
  }, [path]);

  if (session.status === "offline") {
    return (
      <main className="app-loading">
        <EmptyState title="Can't reach earsburning." icon="alert" actions={<Button variant="primary" onClick={() => void refresh()}>Try again</Button>}>
          {session.message}
        </EmptyState>
      </main>
    );
  }
  if (session.status === "loading" || target || switching) return <Loading />;
  if (session.status === "signed-out") return path === "/signup" ? <SignUp /> : <SignIn notice={session.notice} />;
  if (session.status === "unverified") return <Verify email={session.email} />;
  return (
    <ProductProvider>
      <Home path={path} session={session} email={session.email} />
    </ProductProvider>
  );
}

/** Sidebar and page placeholders in the shape of the signed-in app, so nothing jumps when it loads. */
function Loading() {
  return (
    <div className="shell app-skeleton" aria-busy="true">
      <span className="visually-hidden" role="status">Loading</span>
      <aside className="shell-side" aria-hidden="true">
        <Skeleton width="120px" height={20} />
        <Skeleton height={44} />
        <div className="app-skeleton-nav">{[0, 1, 2, 3].map((i) => <Skeleton key={i} width="70%" height={16} />)}</div>
      </aside>
      <div className="shell-main" aria-hidden="true">
        <div className="page page-narrow">
          <div className="app-skeleton-head"><Skeleton width="160px" height={28} /><Skeleton width="240px" /></div>
          {[0, 1].map((i) => (
            <div className="tray" key={i}><div className="card app-skeleton-card"><Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton width="70%" /></div></div>
          ))}
        </div>
      </div>
    </div>
  );
}

/** Sends a signed-in account to onboarding until it has a product, then to the feed. */
function Home({ path, session, email }: { path: Path; session: Session; email: string }) {
  const { product, error, reload } = useProduct();
  // A failed load is not "no product": never send a founder back to onboarding because of it.
  const failed = product === null && error !== undefined;
  const onboarding: Onboarding = product === undefined || failed ? "loading" : product === null ? "needed" : "done";
  const target = failed ? null : redirectFor(session, path, onboarding);
  useEffect(() => {
    if (target) navigate(target, { replace: true, force: true });
  }, [target]);

  if (failed) {
    return (
      <main className="app-loading">
        <EmptyState title="Couldn't load your product." icon="alert" actions={<Button variant="primary" onClick={() => void reload()}>Try again</Button>}>
          {error}
        </EmptyState>
      </main>
    );
  }
  if (onboarding === "loading" || target) return <Loading />;
  if (path === "/onboarding") return <OnboardingScreen email={email} />;
  if (path === "/billing/plans") return <PlansScreen />;
  return <Workspace path={path} email={email} />;
}

function Workspace({ path, email }: { path: Path; email: string }) {
  const { product } = useProduct();
  const { signOut } = useSession();
  const { toast } = useFeedback();
  const current = path === "/product" ? "product" : path === "/billing" ? "billing" : path === "/settings" ? "settings" : path === "/signals" ? "signals" : "feed";
  let screen: ReactNode;
  if (current === "product") screen = <ProductScreen />;
  else if (current === "signals") screen = <SignalsScreen />;
  else if (current === "billing") screen = <BillingScreen />;
  else if (current === "settings") screen = <SettingsScreen email={email} />;
  else screen = <FeedScreen />;
  return (
    <AppShell current={current} account={{ email }} productName={product?.product}
      onSignOut={() => void signOut().catch(() => toast({ text: "Couldn't sign out. Try again." }))}
      hrefs={{ feed: "/feed", signals: "/signals", product: "/product", billing: "/billing", settings: "/settings" }}>
      {screen}
    </AppShell>
  );
}
