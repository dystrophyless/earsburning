import { useId, type ReactNode } from "react";
import { Icon, type IconName } from "../ui";
import { AppLink } from "./link";
import { MenuButton, type MenuItem } from "./Menu";
import { useLandmarks } from "./scope";

export type AppSection = "feed" | "signals" | "product" | "billing" | "settings";

const sections: { id: AppSection; label: string; icon: IconName }[] = [
  { id: "feed", label: "Feed", icon: "feed" },
  { id: "signals", label: "Brand Signals", icon: "popular" },
  { id: "product", label: "Product", icon: "product" },
  { id: "billing", label: "Billing", icon: "billing" },
  { id: "settings", label: "Settings", icon: "settings" },
];

export const defaultHrefs: Record<AppSection, string> = { feed: "/feed", signals: "/signals", product: "/product", billing: "/billing", settings: "/settings" };

export interface ShellProduct { id: string; name: string }

export interface ShellAccount {
  email: string;
  /** Shown above the email; the email is used when absent. */
  name?: string;
  /** A short plan line, e.g. "Trial · 7 days left". */
  plan?: string;
}

export interface AppShellProps {
  current: AppSection;
  /** Signed-in account, shown as the profile at the foot of the sidebar and as an avatar on a phone. */
  account?: ShellAccount;
  /** The account's products. With more than one, or with `onAddProduct`, the switcher opens a menu. */
  products?: ShellProduct[];
  /** The selected product; defaults to the first. */
  productId?: string;
  onProductChange?: (id: string) => void;
  /** Shows "Add product" at the end of the switcher menu. */
  onAddProduct?: () => void;
  /** Shorthand for one product when `products` is not given. */
  productName?: string;
  /** New posts waiting in the feed; shown as a count next to Feed. */
  feedCount?: number;
  /** Adds Sign out to the profile menu. */
  onSignOut?: () => void;
  hrefs?: Partial<Record<AppSection, string>>;
  children: ReactNode;
}

const initial = (s: string) => (s.trim()[0] ?? "?").toUpperCase();

/**
 * Signed-in frame. From 900 px: a 232 px sidebar with the logo, the product
 * switcher, Feed / Brand Signals / Product / Settings with icons, and the profile at the
 * foot. Below 900 px: a 56 px top bar (logo, product switcher, profile) and a
 * bottom navigation bar with the same four destinations.
 * The page inside renders its own single h1.
 */
export function AppShell({ current, account, products, productId, onProductChange, onAddProduct, productName, feedCount, onSignOut, hrefs, children }: AppShellProps) {
  const landmarks = useLandmarks();
  const mainId = useId();
  const href = { ...defaultHrefs, ...hrefs };
  const Main = landmarks ? "main" : "div";
  const Nav = landmarks ? "nav" : "div";
  const Header = landmarks ? "header" : "div";
  const list = products ?? (productName ? [{ id: "product", name: productName }] : []);
  const product = list.find((p) => p.id === productId) ?? list[0];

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

  const switcher = (compact: boolean) => {
    if (!product) return null;
    const face = (
      <>
        <span className="product-avatar" aria-hidden="true">{initial(product.name)}</span>
        <span className="product-switch-name">{product.name}</span>
        <span className="visually-hidden">, switch product</span>
      </>
    );
    const items: MenuItem[] = [
      ...list.map((p) => ({ id: p.id, label: p.name, checked: p.id === product.id, onSelect: () => { if (p.id !== product.id) onProductChange?.(p.id); } })),
      ...(onAddProduct ? [{ id: "add", label: "Add product", icon: "add" as const, divider: true, onSelect: onAddProduct }] : []),
      { id: "edit", label: "Product settings", icon: "product" as const, href: href.product, divider: !onAddProduct },
    ];
    return (
      <MenuButton label="Products" nameFromContent className={`product-switch${compact ? " is-compact" : ""}`} items={items}>
        {face}
        <Icon name="switcher" />
      </MenuButton>
    );
  };

  const profileItems: MenuItem[] = [
    { id: "billing", label: "Billing", icon: "billing", href: href.billing },
    { id: "settings", label: "Settings", icon: "settings", href: href.settings },
    ...(onSignOut ? [{ id: "sign-out", label: "Sign out", icon: "signOut" as const, divider: true, onSelect: onSignOut }] : []),
  ];
  const display = account ? account.name ?? account.email : "";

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
        {switcher(true)}
        {account && (
          <MenuButton label={`Account: ${display}`} className="profile-compact" items={profileItems} header={<ProfileHeader account={account} />}>
            <span className="profile-avatar" aria-hidden="true">{initial(display)}</span>
          </MenuButton>
        )}
      </Header>
      <aside className="shell-side">
        <AppLink className="shell-brand" href={href.feed} aria-label="earsburning, go to Feed">
          <span className="logo" aria-hidden="true" />
        </AppLink>
        {switcher(false)}
        <Nav className="shell-nav-wrap" aria-label={landmarks ? "Main" : undefined}>{links("side")}</Nav>
        {account && (
          <MenuButton label="Account menu" nameFromContent className="shell-profile" items={profileItems} up header={<ProfileHeader account={account} />}>
            <span className="profile-avatar" aria-hidden="true">{initial(display)}</span>
            <span className="profile-text">
              <span className="profile-name">{display}<span className="visually-hidden">, account menu</span></span>
              <span className="profile-meta t-meta">{account.plan ?? (account.name ? account.email : "")}</span>
            </span>
          </MenuButton>
        )}
      </aside>
      <Main className="shell-main" id={mainId} tabIndex={-1}>{children}</Main>
      <Nav className="shell-bottom" aria-label={landmarks ? "Main" : undefined}>{links("bottom")}</Nav>
    </div>
  );
}

function ProfileHeader({ account }: { account: ShellAccount }) {
  return (
    <span className="menu-header-text">
      <span className="t-meta">Signed in as</span>
      <span className="profile-email">{account.email}</span>
    </span>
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
