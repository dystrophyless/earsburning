/*
 * Reference screens for the application frame, shown full size so the
 * sidebar and the phone navigation follow the real viewport:
 *   #/app/account?screen=sign-in|sign-up|code|product|product-no-facts|settings|feed&state=idle|pending|error&theme=…
 * Every server call is simulated. Nothing leaves the browser.
 */
import { useEffect, useState } from "react";
import { EmptyState, FeedbackProvider } from "../ui";
import { applyTheme, readTheme, type ThemeChoice } from "../theme";
import { AppShell, PageHeader, type AppSection } from "./AppShell";
import { EmailCodeForm, SignInForm, SignUpForm } from "./Auth";
import { LinkProvider } from "./link";
import { FactsUnavailable, ProductForm } from "./ProductForm";
import { SettingsPage } from "./SettingsPage";
import type { ProductDraft } from "./validate";

export const demoScreens = [
  { id: "sign-in", label: "Sign in" },
  { id: "sign-up", label: "Create account" },
  { id: "code", label: "Email code" },
  { id: "feed", label: "Shell: Feed (empty)" },
  { id: "product", label: "Product" },
  { id: "product-no-facts", label: "Product, facts not available yet" },
  { id: "settings", label: "Settings" },
] as const;
export type DemoScreen = (typeof demoScreens)[number]["id"];

export const demoStates = [
  { id: "idle", label: "Ready" },
  { id: "pending", label: "Sending" },
  { id: "error", label: "Server error" },
] as const;
export type DemoState = (typeof demoStates)[number]["id"];

const sampleProduct: ProductDraft = {
  name: "Your scheduling app",
  phrases: ["schedule LinkedIn posts", "social media scheduler for founders", "buffer alternative"],
  facts: [
    { id: "f1", kind: "audience", text: "Solo founders and small teams who post on LinkedIn and X.", source: "Founder", checked: "2026-12-01" },
    { id: "f2", kind: "supported", text: "LinkedIn company pages on paid plans.", source: "Pricing page", checked: "2026-12-02" },
    { id: "f3", kind: "limit", text: "Free plan: one connected account, no LinkedIn.", source: "Pricing page", checked: "2026-12-02" },
  ],
};

const errors = {
  "sign-in": { title: "Email or password is wrong.", text: "Check both and try again." },
  "sign-up": { title: "This email already has an account.", text: "Sign in instead, or use another email." },
  code: { title: "That code is wrong or expired.", text: "Check the latest email, or send a new code." },
} as const;

const read = () => {
  const q = new URLSearchParams(location.hash.split("?")[1] ?? "");
  const screen = (demoScreens.find((s) => s.id === q.get("screen"))?.id ?? "sign-in") as DemoScreen;
  const state = (demoStates.find((s) => s.id === q.get("state"))?.id ?? "idle") as DemoState;
  return { screen, state };
};

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** In the demo, in-app links switch the screen inside the hash instead of leaving it. */
const demoHref: Record<string, DemoScreen> = { "/sign-in": "sign-in", "/sign-up": "sign-up", "/feed": "feed", "/product": "product", "/settings": "settings" };
const go = (screen: DemoScreen) => {
  const q = new URLSearchParams(location.hash.split("?")[1] ?? "");
  q.set("screen", screen);
  q.set("state", "idle");
  location.hash = `#/app/account?${q}`;
};

export function AppDemo() {
  const [{ screen, state }, setRoute] = useState(read);
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const [signingOut, setSigningOut] = useState(false);
  const [productId, setProductId] = useState("scheduler");
  const products = [{ id: "scheduler", name: sampleProduct.name }, { id: "inbox", name: "Your support inbox" }];
  useEffect(() => {
    const on = () => setRoute(read());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => { document.title = `${demoScreens.find((s) => s.id === screen)?.label} · earsburning reference screen`; }, [screen]);

  const pending = state === "pending";
  const fail = state === "error";
  const save = async () => { await wait(700); if (fail) throw { title: "Couldn't save the product.", text: "The server did not answer. Your changes are still here; try again." }; };
  const section: AppSection = screen === "settings" ? "settings" : screen.startsWith("product") ? "product" : "feed";

  const body = (() => {
    switch (screen) {
      case "sign-in": return <SignInForm onSubmit={() => go("feed")} pending={pending} error={fail ? errors["sign-in"] : undefined} defaultEmail={fail ? "founder@example.com" : ""} />;
      case "sign-up": return <SignUpForm onSubmit={() => go("code")} pending={pending} error={fail ? errors["sign-up"] : undefined} defaultEmail={fail ? "founder@example.com" : ""} />;
      case "code": return <EmailCodeForm email="founder@example.com" onSubmit={() => go("feed")} onResend={() => wait(600)} pending={pending} error={fail ? errors.code : undefined} />;
      default: return null;
    }
  })();

  return (
    <FeedbackProvider>
      <LinkProvider render={({ href, onClick, ...p }) => (
        <a href={href} {...p} onClick={(e) => { onClick?.(e); const target = demoHref[href]; if (target && !e.defaultPrevented) { e.preventDefault(); go(target); } }} />
      )}>
        {body ?? (
          <AppShell current={section} account={{ name: "Alex Founder", email: "founder@example.com", plan: "Trial · 7 days left" }}
            products={products} productId={productId} onProductChange={setProductId} onAddProduct={() => go("product")}
            onSignOut={() => go("sign-in")} feedCount={screen === "feed" ? 0 : 4}>
            {screen === "feed" && (
              <div className="page">
                <PageHeader title="Feed" lead="Posts that ask for a tool like yours, newest first." />
                <div className="tray"><div className="card">
                  <EmptyState title="No posts yet" icon="feed">The first check runs within 15 minutes after you save search phrases.</EmptyState>
                </div></div>
              </div>
            )}
            {(screen === "product" || screen === "product-no-facts") && (
              <div className="page page-narrow">
                <PageHeader title="Product" lead="What earsburning searches for and what it checks posts against." />
                <ProductForm initial={sampleProduct} onSave={save} savedAt={fail ? undefined : "10:42"}
                  factsSlot={screen === "product-no-facts" ? <FactsUnavailable /> : undefined} />
              </div>
            )}
            {screen === "settings" && (
              <SettingsPage email="founder@example.com" theme={theme}
                onThemeChange={(t) => { setTheme(t); applyTheme(t, true); }}
                onChangePassword={async ({ current }) => {
                  await wait(700);
                  if (fail || current !== "correct horse") throw { title: "Current password is wrong.", text: "Your new password was not saved. In this demo the current password is “correct horse”." };
                }}
                signingOut={signingOut || pending}
                signOutError={fail ? "The server did not answer. You are still signed in; try again." : undefined}
                onSignOut={async () => { setSigningOut(true); await wait(700); setSigningOut(false); go("sign-in"); }} />
            )}
          </AppShell>
        )}
      </LinkProvider>
    </FeedbackProvider>
  );
}
