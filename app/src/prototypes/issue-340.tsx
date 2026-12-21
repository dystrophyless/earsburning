import { useLayoutEffect, useState, type ReactNode } from "react";
import { applyTheme, type ThemeChoice } from "@ds/theme";
import registryCss from "@ds/styles/affect-registry.css?raw";
import { LoginClassicView, SignUpClassicView, VerifyCodeClassicView } from "../views/ClassicAuthViews";
import { SettingsClassicView } from "../views/ClassicSettingsView";
import { loginMocks, settingsBaseMock, signUpMocks, verifyMocks } from "./issue-340.mocks";
import type { PrototypeModule } from "./types";

const REGISTRY_STYLE_ID = "eb-classic-registry-override";

function syncOtpClassicTokens() {
  const probe = document.createElement("div");
  probe.className = "ui-tf";
  probe.setAttribute("aria-hidden", "true");
  probe.style.position = "fixed";
  probe.style.visibility = "hidden";
  probe.style.pointerEvents = "none";
  document.body.appendChild(probe);

  const computed = getComputedStyle(probe);
  const root = document.documentElement.style;
  root.setProperty("--eb-otp-bg", computed.getPropertyValue("--ui-tf-readonly").trim());
  root.setProperty("--eb-otp-card", computed.getPropertyValue("--ui-tf-surface").trim());
  root.setProperty("--eb-otp-line", computed.getPropertyValue("--ui-tf-line").trim());
  root.setProperty("--eb-otp-line-strong", computed.getPropertyValue("--ui-tf-edge-focus").trim());

  probe.remove();
}

function ClassicHarness({ theme, children }: { theme: ThemeChoice; children: ReactNode }) {
  useLayoutEffect(() => {
    const html = document.documentElement;
    html.classList.add("eb-classic");

    let styleEl = document.getElementById(REGISTRY_STYLE_ID) as HTMLStyleElement | null;
    if (!styleEl) {
      styleEl = document.createElement("style");
      styleEl.id = REGISTRY_STYLE_ID;
      styleEl.textContent = registryCss;
      document.head.appendChild(styleEl);
    }

    applyTheme(theme);
    syncOtpClassicTokens();

    return () => {
      html.classList.remove("eb-classic");
      styleEl?.remove();
      html.style.removeProperty("--eb-otp-bg");
      html.style.removeProperty("--eb-otp-card");
      html.style.removeProperty("--eb-otp-line");
      html.style.removeProperty("--eb-otp-line-strong");
      applyTheme("light");
    };
  }, [theme]);

  return <>{children}</>;
}

function InteractiveSettings({ initialTheme, mode }: { initialTheme: ThemeChoice; mode: "default" | "field-states" | "menus-tooltip" | "empty-skeleton" }) {
  const [theme, setTheme] = useState<ThemeChoice>(initialTheme);
  return (
    <ClassicHarness theme={theme}>
      <SettingsClassicView
        {...settingsBaseMock}
        mode={mode}
        theme={theme}
        onThemeChange={(next) => {
          setTheme(next);
          applyTheme(next);
          syncOtpClassicTokens();
        }}
      />
    </ClassicHarness>
  );
}

export const screens: PrototypeModule["screens"] = {
  S1: {
    title: "S1 Login",
    states: {
      default: () => (
        <ClassicHarness theme="light">
          <LoginClassicView {...loginMocks.default} />
        </ClassicHarness>
      ),
      dark: () => (
        <ClassicHarness theme="dark">
          <LoginClassicView {...loginMocks.default} />
        </ClassicHarness>
      ),
      "hover-focus": () => (
        <ClassicHarness theme="light">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="hover"
            passwordPreviewState="mouse-focus"
          />
        </ClassicHarness>
      ),
      "hover-focus-dark": () => (
        <ClassicHarness theme="dark">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="hover"
            passwordPreviewState="mouse-focus"
          />
        </ClassicHarness>
      ),
      "keyboard-focus": () => (
        <ClassicHarness theme="light">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="keyboard-focus"
          />
        </ClassicHarness>
      ),
      "keyboard-focus-dark": () => (
        <ClassicHarness theme="dark">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="keyboard-focus"
          />
        </ClassicHarness>
      ),
      autofill: () => (
        <ClassicHarness theme="light">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="autofill"
            passwordPreviewState="autofill"
          />
        </ClassicHarness>
      ),
      "autofill-dark": () => (
        <ClassicHarness theme="dark">
          <LoginClassicView
            {...loginMocks.filled}
            emailPreviewState="autofill"
            passwordPreviewState="autofill"
          />
        </ClassicHarness>
      ),
      "error-focus": () => (
        <ClassicHarness theme="light">
          <LoginClassicView {...loginMocks.error} />
        </ClassicHarness>
      ),
      "error-focus-dark": () => (
        <ClassicHarness theme="dark">
          <LoginClassicView {...loginMocks.error} />
        </ClassicHarness>
      ),
    },
  },
  S2: {
    title: "S2 Sign up",
    states: {
      default: () => (
        <ClassicHarness theme="light">
          <SignUpClassicView {...signUpMocks.default} />
        </ClassicHarness>
      ),
      dark: () => (
        <ClassicHarness theme="dark">
          <SignUpClassicView {...signUpMocks.default} />
        </ClassicHarness>
      ),
      autofill: () => (
        <ClassicHarness theme="light">
          <SignUpClassicView {...signUpMocks.autofill} />
        </ClassicHarness>
      ),
      "autofill-dark": () => (
        <ClassicHarness theme="dark">
          <SignUpClassicView {...signUpMocks.autofill} />
        </ClassicHarness>
      ),
      error: () => (
        <ClassicHarness theme="light">
          <SignUpClassicView {...signUpMocks.error} />
        </ClassicHarness>
      ),
      "error-dark": () => (
        <ClassicHarness theme="dark">
          <SignUpClassicView {...signUpMocks.error} />
        </ClassicHarness>
      ),
    },
  },
  S3: {
    title: "S3 Email code",
    states: {
      default: () => (
        <ClassicHarness theme="light">
          <VerifyCodeClassicView {...verifyMocks.default} />
        </ClassicHarness>
      ),
      dark: () => (
        <ClassicHarness theme="dark">
          <VerifyCodeClassicView {...verifyMocks.default} />
        </ClassicHarness>
      ),
      rejected: () => (
        <ClassicHarness theme="light">
          <VerifyCodeClassicView {...verifyMocks.rejected} />
        </ClassicHarness>
      ),
      "rejected-dark": () => (
        <ClassicHarness theme="dark">
          <VerifyCodeClassicView {...verifyMocks.rejected} />
        </ClassicHarness>
      ),
      verifying: () => (
        <ClassicHarness theme="light">
          <VerifyCodeClassicView {...verifyMocks.verifying} />
        </ClassicHarness>
      ),
      success: () => (
        <ClassicHarness theme="light">
          <VerifyCodeClassicView {...verifyMocks.success} />
        </ClassicHarness>
      ),
    },
  },
  S4: {
    title: "S4 Settings",
    states: {
      default: () => <InteractiveSettings initialTheme="light" mode="default" />,
      dark: () => <InteractiveSettings initialTheme="dark" mode="default" />,
      "field-states": () => <InteractiveSettings initialTheme="light" mode="field-states" />,
      "field-states-dark": () => <InteractiveSettings initialTheme="dark" mode="field-states" />,
      "menus-tooltip": () => <InteractiveSettings initialTheme="light" mode="menus-tooltip" />,
      "menus-tooltip-dark": () => <InteractiveSettings initialTheme="dark" mode="menus-tooltip" />,
      "empty-skeleton": () => <InteractiveSettings initialTheme="light" mode="empty-skeleton" />,
      "empty-skeleton-dark": () => <InteractiveSettings initialTheme="dark" mode="empty-skeleton" />,
    },
  },
};
