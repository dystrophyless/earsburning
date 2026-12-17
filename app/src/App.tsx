import { useEffect, type ReactNode } from "react";
import { AppShell, Button, EmptyState, FeedbackProvider, LinkProvider, useFeedback } from "@ds";
import { followLink, navigate, usePath, type Path } from "./router";
import { ProductProvider, useProduct } from "./product";
import { SessionProvider, useSession, type Session } from "./session";
import { SignIn, SignUp, Verify } from "./screens/Auth";
import { FeedScreen } from "./screens/Feed";
import { ProductScreen } from "./screens/Product";
import { SettingsScreen } from "./screens/Settings";

const titles: Record<Path, string> = {
  "/": "earsburning",
  "/login": "Sign in",
  "/signup": "Create your account",
  "/verify": "Check your email",
  "/feed": "Feed",
  "/product": "Product",
  "/settings": "Settings",
};

/** Where a visitor on `path` belongs, or null to stay. */
export function redirectFor(session: Session, path: Path): Path | null {
  switch (session.status) {
    case "loading":
    case "offline":
      return null;
    case "signed-out":
      return path === "/login" || path === "/signup" ? null : "/login";
    case "unverified":
      return path === "/verify" ? null : "/verify";
    case "ready":
      return path === "/" || path === "/login" || path === "/signup" || path === "/verify" ? "/feed" : null;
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
  const target = switching ? null : redirectFor(session, path);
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
  if (session.status === "loading" || target || switching) {
    return <main className="app-loading"><p className="t-meta" role="status">Loading…</p></main>;
  }
  if (session.status === "signed-out") return path === "/signup" ? <SignUp /> : <SignIn notice={session.notice} />;
  if (session.status === "unverified") return <Verify email={session.email} />;
  return (
    <ProductProvider>
      <Workspace path={path} email={session.email} />
    </ProductProvider>
  );
}

function Workspace({ path, email }: { path: Path; email: string }) {
  const { product } = useProduct();
  const { signOut } = useSession();
  const { toast } = useFeedback();
  const current = path === "/product" ? "product" : path === "/settings" ? "settings" : "feed";
  let screen: ReactNode;
  if (current === "product") screen = <ProductScreen />;
  else if (current === "settings") screen = <SettingsScreen email={email} />;
  else screen = <FeedScreen />;
  return (
    <AppShell current={current} account={{ email }} productName={product?.product}
      onSignOut={() => void signOut().catch(() => toast({ text: "Couldn't sign out. Try again." }))}
      hrefs={{ feed: "/feed", product: "/product", settings: "/settings" }}>
      {screen}
    </AppShell>
  );
}
