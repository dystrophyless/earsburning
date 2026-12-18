import { useState, type ComponentType, type ReactNode } from "react";
import { Button, Icon, OtpInput, PasswordField, TextField, ThemeSwitch } from "../ui";
import { ChangePasswordForm, SettingsSection } from "../app/SettingsPage";
import { FactsUnavailable } from "../app/ProductForm";
import { PreviewScope } from "../app/scope";
import { AppShell } from "../app/AppShell";
import { demoScreens, demoStates, type DemoScreen, type DemoState } from "../app/AppDemo";
import type { ThemeChoice } from "../theme";

type SpecimenType = ComponentType<{ title: string; use: ReactNode; children: ReactNode }>;
type FrameType = ComponentType<{ title: string; src: string; width: number; height: number }>;

export function AppAccountParts({ theme, onTheme, Specimen }: { theme: ThemeChoice; onTheme: (t: ThemeChoice) => void; Specimen: SpecimenType }) {
  const [code, setCode] = useState("");
  return (
    <PreviewScope>
      <Specimen title="Text field" use="TextField. Reading size (16/24), so phones do not zoom. The label stays visible; a hint and an error sit under it and are read with the field.">
        <div className="specimen-stack narrow">
          <TextField label="Email" type="email" autoComplete="off" defaultValue="founder@example.com" />
          <TextField label="Email" type="email" autoComplete="off" defaultValue="founder@" error="Enter an email like name@example.com." />
          <TextField label="Product name" hint="As buyers know it." defaultValue="" />
          <TextField label="Email" defaultValue="founder@example.com" readOnly hint="Read-only." />
        </div>
      </Specimen>
      <Specimen title="Password field" use="PasswordField. Show and Hide keep focus in place; the hint names the rule before the error does.">
        <div className="specimen-stack narrow">
          <PasswordField label="Password" autoComplete="off" defaultValue="correct horse" labelAction={<a className="link hit t-meta" href="#/app-parts">Forgot password?</a>} />
          <PasswordField label="New password" autoComplete="off" hint="At least 8 characters." defaultValue="short" error="Use at least 8 characters." />
        </div>
      </Specimen>
      <Specimen title="Email code field" use="OtpInput (affectUI Classic port). Six visual boxes backed by one real numeric input with autocomplete one-time-code. States: idle, verifying, error, success.">
        <div className="specimen-stack narrow">
          <OtpInput label="Email code (idle)" value={code} onChange={setCode} />
          <OtpInput label="Email code (verifying)" defaultValue="482913" status="verifying" />
          <OtpInput label="Email code (error)" defaultValue="482913" status="error" clearOnError={false} errorMessage="That code didn't work. Try again." />
          <OtpInput label="Email code (success)" defaultValue="482913" status="success" />
        </div>
      </Specimen>
      <Specimen title="Form states" use="Buttons show progress in place and keep their label. A server failure appears above the form as an alert and keeps everything typed.">
        <div className="specimen-stack narrow">
          <Button variant="primary" size="lg" block>Sign in</Button>
          <Button variant="primary" size="lg" block loading>Signing in…</Button>
          <Button variant="ghost" size="sm" unavailable>Send a new code</Button>
        </div>
      </Specimen>
      <Specimen title="Theme switch" use="ThemeSwitch. Light, Dark or System; applies at once. The catalog header uses the same control.">
        <ThemeSwitch value={theme} onChange={onTheme} icons />
      </Specimen>
      <Specimen title="Settings section" use="SettingsSection. A heading and description on the tray, the controls in a white card. Shown with ChangePasswordForm; the current password here is “correct horse”.">
        <div className="specimen-stack">
          <SettingsSection title="Password">
            <ChangePasswordForm onSubmit={async ({ current }) => {
              await new Promise((r) => setTimeout(r, 600));
              if (current !== "correct horse") throw { title: "Current password is wrong.", text: "Your new password was not saved." };
            }} />
          </SettingsSection>
        </div>
      </Specimen>
      <Specimen title="Facts not available" use="FactsUnavailable, passed to ProductForm as factsSlot while facts cannot be saved. The form then neither shows nor sends facts.">
        <div className="specimen-stack"><FactsUnavailable /></div>
      </Specimen>
      <Specimen title="Navigation" use="AppShell, as in tools that manage several projects: the logo, a product switcher card, Feed / Product / Settings with icons, and the profile with its menu at the foot. Below 900 px the logo, switcher and profile move to the top bar and the three destinations to a bottom bar. See App screens for both sizes.">
        <div className="shell-specimen">
          <AppShell current="feed" account={{ name: "Alex Founder", email: "founder@example.com", plan: "Trial · 7 days left" }}
            products={[{ id: "a", name: "Your scheduling app" }, { id: "b", name: "Your support inbox" }]} feedCount={4}
            onAddProduct={() => {}} onSignOut={() => {}} hrefs={{ feed: "#/app-parts", product: "#/app-parts", settings: "#/app-parts" }}>
            <div className="page"><p className="t-body">Page content</p></div>
          </AppShell>
        </div>
      </Specimen>
    </PreviewScope>
  );
}

export function AppScreensPage({ theme, Frame }: { theme: ThemeChoice; Frame: FrameType }) {
  const [screen, setScreen] = useState<DemoScreen>("sign-in");
  const [state, setState] = useState<DemoState>("idle");
  const [nonce, setNonce] = useState(0);
  const src = `#/app/account?${new URLSearchParams({ screen, state, theme, n: String(nonce) })}`;
  const full = `${location.pathname}#/app/account?${new URLSearchParams({ screen, state, theme })}`;
  const label = demoScreens.find((s) => s.id === screen)?.label;
  return (
    <>
      <section className="scenario" aria-labelledby="app-scenario-title">
        <h2 className="t-h3" id="app-scenario-title">Scenario</h2>
        <div className="scenario-grid">
          <label className="field">
            <span className="field-label">Screen</span>
            <span className="select-wrap">
              <select className="select" value={screen} onChange={(e) => { setScreen(e.target.value as DemoScreen); setNonce((n) => n + 1); }}>
                {demoScreens.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
              <Icon name="chevronDown" />
            </span>
          </label>
          <label className="field">
            <span className="field-label">Server</span>
            <span className="select-wrap">
              <select className="select" value={state} onChange={(e) => { setState(e.target.value as DemoState); setNonce((n) => n + 1); }}>
                {demoStates.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
              <Icon name="chevronDown" />
            </span>
          </label>
        </div>
        <div className="notice-actions">
          <a className="button button-primary hit" href={full} target="_blank" rel="noreferrer">Open full screen</a>
        </div>
      </section>
      <div className="frames">
        <Frame title={`${label} on desktop, 1280 px`} src={src} width={1280} height={800} key={`d-${src}`} />
        <Frame title={`${label} on a phone, 390 px`} src={src} width={390} height={844} key={`m-${src}`} />
      </div>
    </>
  );
}
