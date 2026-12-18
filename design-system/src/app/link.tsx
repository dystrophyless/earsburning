import { createContext, useContext, type AnchorHTMLAttributes, type ReactNode } from "react";

export type LinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode };
export type LinkRenderer = (props: LinkProps) => ReactNode;

const defaultLink: LinkRenderer = (props) => <a {...props} />;
const Ctx = createContext<LinkRenderer>(defaultLink);

/**
 * Lets the application route in-app links through its router. Without a
 * provider every link is a plain <a href>, which also works.
 *
 *   <LinkProvider render={({ href, ...p }) => <RouterLink to={href} {...p} />}>
 */
export function LinkProvider({ render, children }: { render: LinkRenderer; children: ReactNode }) {
  return <Ctx.Provider value={render}>{children}</Ctx.Provider>;
}

/** An in-app link that uses the application's router when one is provided. */
export function AppLink(props: LinkProps) {
  return <>{useContext(Ctx)(props)}</>;
}
