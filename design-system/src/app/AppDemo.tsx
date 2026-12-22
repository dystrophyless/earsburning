/*
 * Reference screens for the application frame, shown full size so the
 * sidebar and the phone navigation follow the real viewport:
 *   #/app/account?screen=sign-in|sign-up|code|product|product-no-facts|settings|feed&state=idle|pending|error&theme=…
 * Every server call is simulated. Nothing leaves the browser.
 */
import { useEffect, useRef, useState } from "react";
import { Button, FeedbackProvider, Notice } from "../ui";
import { applyTheme, readTheme, type ThemeChoice } from "../theme";
import { AppShell, PageHeader, type AppSection } from "./AppShell";
import { EmailCodeForm, SignInForm, SignUpEmailForm, SignUpForm, SignUpPasswordForm } from "./Auth";
import { LinkProvider } from "./link";
import { FactsUnavailable, ProductForm } from "./ProductForm";
import { SettingsPage } from "./SettingsPage";
import type { ProductDraft, ProductSave } from "./validate";
import { products as fixtureProducts } from "../discover/fixtures";
import { DEMO_ACCOUNT } from "../discover/DiscoverApp";
import type { ShellProduct } from "./AppShell";

export const demoScreens = [
  { id: "sign-in", label: "Sign in" },
  { id: "sign-up", label: "Create account" },
  { id: "code", label: "Email code" },
  { id: "sign-up-password", label: "Set password" },
  { id: "sign-up-direct", label: "Create account (direct)" },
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

const productData: Record<string, ProductDraft> = {
  "product-a": sampleProduct,
  "product-b": {
    name: "Your support inbox",
    phrases: ["shared inbox for a small team", "help desk without per-agent pricing"],
    facts: [{ id: "b1", kind: "supported", text: "Shared inbox on all plans.", source: "Pricing page", checked: "2026-12-02" }],
  },
  "product-c": { name: "Your invoicing app", phrases: [], facts: [] },
};

const errors = {
  "sign-in": { title: "Wrong email or password." },
  "sign-up": { title: "Your email verification expired.", text: "Enter your email to request a new code." },
  "sign-up-password": { title: "Use at least 8 characters." },
  "sign-up-direct": { title: "This email already has an account.", text: "Sign in instead, or use another email." },
  code: { title: "That code didn't work.", text: "Check the latest email, or send a new code.", kind: "code" },
} as const;

const read = () => {
  const q = new URLSearchParams(location.hash.split("?")[1] ?? "");
  const screen = (demoScreens.find((s) => s.id === q.get("screen"))?.id ?? "sign-in") as DemoScreen;
  const state = (demoStates.find((s) => s.id === q.get("state"))?.id ?? "idle") as DemoState;
  return { screen, state };
};

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** In the demo, in-app links switch the screen inside the hash instead of leaving it. */
const demoHref: Record<string, DemoScreen | "feed"> = { "/sign-in": "sign-in", "/sign-up": "sign-up", "/feed": "feed", "/product": "product", "/settings": "settings" };
const go = (screen: DemoScreen | "feed") => {
  const q = new URLSearchParams(location.hash.split("?")[1] ?? "");
  if (screen === "feed") {
    // The feed is the Discover reference screen inside the same shell.
    const d = new URLSearchParams({ product: q.get("product") ?? "product-a", view: "new" });
    if (q.get("theme")) d.set("theme", q.get("theme")!);
    location.hash = `#/app/discover?${d}`;
    return;
  }
  q.set("screen", screen);
  q.set("state", "idle");
  location.hash = `#/app/account?${q}`;
};

export function AppDemo() {
  const [{ screen, state }, setRoute] = useState(read);
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  const [signingOut, setSigningOut] = useState(false);
  const [list, setList] = useState<ShellProduct[]>(() => fixtureProducts.map((p) => ({ id: p.id, name: p.name })));
  const [data, setData] = useState<Record<string, ProductDraft>>(() => ({ ...productData }));
  const [productId, setProductIdState] = useState(() => new URLSearchParams(location.hash.split("?")[1] ?? "").get("product") ?? "product-a");
  const [adding, setAdding] = useState(false);
  // The form keeps one key while a new product is created, so edits made during the save survive.
  const [formKey, setFormKey] = useState<string>();
  const [dirty, setDirty] = useState(false);
  const [pendingSwitch, setPendingSwitch] = useState<string | "add">();
  const prompt = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (pendingSwitch === undefined) return;
    prompt.current?.scrollIntoView({ block: "center" });
    prompt.current?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
  }, [pendingSwitch]);
  const setProductId = (id: string) => {
    setProductIdState(id);
    const q = new URLSearchParams(location.hash.split("?")[1] ?? "");
    q.set("product", id);
    history.replaceState(history.state, "", `#/app/account?${q}`);
  };
  /** Switching away from unsaved edits asks first; nothing is lost silently. */
  const requestSwitch = (target: string | "add") => {
    if (dirty && screen.startsWith("product")) { setPendingSwitch(target); return; }
    applySwitch(target);
  };
  const applySwitch = (target: string | "add") => {
    setPendingSwitch(undefined);
    setDirty(false);
    if (target === "add") { setAdding(true); setFormKey(`new-${Date.now()}`); if (!screen.startsWith("product")) go("product"); return; }
    setAdding(false);
    setFormKey(undefined);
    setProductId(target);
  };
  useEffect(() => {
    const on = () => setRoute(read());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => { document.title = `${demoScreens.find((s) => s.id === screen)?.label} · earsburning reference screen`; }, [screen]);

  const pending = state === "pending";
  const fail = state === "error";
  const save = async (saved: ProductSave) => {
    await wait(700);
    if (fail) throw { title: "Couldn't save the product.", text: "The server did not answer. Your changes are still here; try again." };
    const id = adding ? `product-${Date.now().toString(36)}` : productId;
    setData((d) => ({ ...d, [id]: { ...saved, facts: saved.facts ?? d[id]?.facts ?? [] } }));
    setList((l) => (adding ? [...l, { id, name: saved.name }] : l.map((p) => (p.id === id ? { ...p, name: saved.name } : p))));
    if (adding) { setAdding(false); setProductId(id); }
  };
  const current = list.find((p) => p.id === productId) ?? list[0];
  const section: AppSection = screen === "settings" ? "settings" : screen.startsWith("product") ? "product" : "feed";

  const body = (() => {
    switch (screen) {
      case "sign-in": return <SignInForm onSubmit={() => go("feed")} pending={pending} error={fail ? errors["sign-in"] : undefined} defaultEmail={fail ? "founder@example.com" : ""} />;
      case "sign-up": return <SignUpEmailForm onSubmit={() => go("code")} pending={pending} notice={fail ? errors["sign-up"] : undefined} defaultEmail={fail ? "founder@example.com" : ""} />;
      case "code": return <EmailCodeForm email="founder@example.com" onSubmit={() => go("sign-up-password")} onResend={() => wait(600)} pending={pending} error={fail ? errors.code : undefined} />;
      case "sign-up-password": return <SignUpPasswordForm email="founder@example.com" onSubmit={() => go("feed")} pending={pending} fieldError={fail ? errors["sign-up-password"].title : undefined} />;
      case "sign-up-direct": return <SignUpForm onSubmit={() => go("feed")} pending={pending} error={fail ? errors["sign-up-direct"] : undefined} defaultEmail={fail ? "founder@example.com" : ""} />;
      default: return null;
    }
  })();

  return (
    <FeedbackProvider>
      <LinkProvider render={({ href, onClick, ...p }) => (
        <a href={href} {...p} onClick={(e) => { onClick?.(e); const target = demoHref[href]; if (target && !e.defaultPrevented) { e.preventDefault(); go(target); } }} />
      )}>
        {body ?? (
          <AppShell current={section} account={DEMO_ACCOUNT}
            products={list} productId={current.id} onProductChange={requestSwitch} onAddProduct={() => requestSwitch("add")}
            onSignOut={() => go("sign-in")} feedCount={4}>
            {(screen === "product" || screen === "product-no-facts") && (
              <div className="page page-narrow">
                <PageHeader title={adding ? "New product" : "Product"} lead="What earsburning searches for and what it checks posts against." />
                {pendingSwitch !== undefined && <div ref={prompt}>
                  <Notice tone="info" role="alert" title={`You have unsaved changes to ${adding ? "the new product" : current.name}.`} actions={
                    <>
                      <Button size="sm" variant="primary" onClick={() => setPendingSwitch(undefined)}>Keep editing</Button>
                      <Button size="sm" onClick={() => applySwitch(pendingSwitch)}>Discard changes</Button>
                    </>
                  }>Save them first, or discard them to {pendingSwitch === "add" ? "add a product" : `open ${list.find((p) => p.id === pendingSwitch)?.name}`}.</Notice>
                </div>}
                <ProductForm key={formKey ?? current.id} initial={adding ? undefined : data[current.id]} onSave={save} onDirtyChange={setDirty}
                  savedAt={fail || adding ? undefined : "10:42"}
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
