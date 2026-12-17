import { useId, type ReactNode } from "react";
import { Icon, type IconName } from "../ui";
import { AppLink } from "./link";
import { useLandmarks } from "./scope";

export type AppSection = "feed" | "product" | "settings";

const sections: { id: AppSection; label: string; icon: IconName }[] = [
  { id: "feed", label: "Feed", icon: "feed" },
  { id: "product", label: "Product", icon: "product" },
  { id: "settings", label: "Settings", icon: "settings" },
];

export const defaultHrefs: Record<AppSection, string> = { feed: "/feed", product: "/product", settings: "/settings" };

export interface AppShellProps {
  current: AppSection;
  /** Signed-in account, shown at the foot of the sidebar. */
  account?: { email: string };
  /** The one product of the account, shown under the logo. */
  productName?: string;
  /** New posts waiting in the feed; shown as a count next to Feed. */
  feedCount?: number;
  hrefs?: Partial<Record<AppSection, string>>;
  children: ReactNode;
}

/**
 * Signed-in frame. From 900 px: a 232 px sidebar (logo, product, Feed /
 * Product / Settings, account) beside the page on `subtle`. Below 900 px:
 * a 56 px top bar with the logo and a bottom navigation bar with the same
 * three destinations, so each is one press away with a thumb.
 * The page inside renders its own single h1.
 */
export function AppShell({ current, account, productName, feedCount, hrefs, children }: AppShellProps) {
  const landmarks = useLandmarks();
  const mainId = useId();
  const href = { ...defaultHrefs, ...hrefs };
  const Main = landmarks ? "main" : "div";
  const Nav = landmarks ? "nav" : "div";
  const Header = landmarks ? "header" : "div";
  const links = (where: "side" | "bottom") => (
    <ul className={where === "side" ? "shell-nav" : "shell-tabs"}>
      {sections.map((s) => {
        const count = s.id === "feed" && feedCount ? feedCount : 0;
        return (
          <li key={s.id}>
            <AppLink className={`${where === "side" ? "shell-link" : "shell-tab"} hit`} href={href[s.id]} aria-current={s.id === current ? "page" : undefined}>
              <Icon name={s.icon} size={20} />
              <span className="shell-link-label">{s.label}</span>
              {count > 0 && (
                <span className="shell-count tnum">
                  {count > 99 ? "99+" : count}<span className="visually-hidden"> new</span>
                </span>
              )}
            </AppLink>
          </li>
        );
      })}
    </ul>
  );
  return (
    <div className="shell">
      {landmarks && (
        <a className="skip" href={`#${CSS.escape(mainId)}`} onClick={(e) => { e.preventDefault(); document.getElementById(mainId)?.focus(); }}>
          Skip to content
        </a>
      )}
      <Header className="shell-top">
        <AppLink className="shell-brand" href={href.feed} aria-label="earsburning, go to Feed">
          <span className="logo" aria-hidden="true" />
        </AppLink>
        {productName && <span className="shell-product t-meta">{productName}</span>}
      </Header>
      <aside className="shell-side">
        <AppLink className="shell-brand" href={href.feed} aria-label="earsburning, go to Feed">
          <span className="logo" aria-hidden="true" />
        </AppLink>
        {productName && (
          <p className="shell-product-block">
            <span className="t-meta">Product</span>
            <span className="shell-product-name">{productName}</span>
          </p>
        )}
        <Nav className="shell-nav-wrap" aria-label={landmarks ? "Main" : undefined}>{links("side")}</Nav>
        {account && (
          <p className="shell-account t-meta">
            <Icon name="account" />
            <span className="shell-account-email">{account.email}</span>
          </p>
        )}
      </aside>
      <Main className="shell-main" id={mainId} tabIndex={-1}>{children}</Main>
      <Nav className="shell-bottom" aria-label={landmarks ? "Main" : undefined}>{links("bottom")}</Nav>
    </div>
  );
}

/** Page heading row inside the shell: one h1, an optional line under it and actions on the right. */
export function PageHeader({ title, lead, actions }: { title: string; lead?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div className="page-head-text">
        <h1 className="t-h2 page-title">{title}</h1>
        {lead && <div className="t-body">{lead}</div>}
      </div>
      {actions && <div className="page-head-actions">{actions}</div>}
    </div>
  );
}
