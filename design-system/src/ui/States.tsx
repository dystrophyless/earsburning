import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

/** Skeleton line. The sheen stops under reduced motion; the status text stays. */
export const Skeleton = ({ width = "100%", height = 12 }: { width?: string; height?: number }) => (
  <span className="skeleton" style={{ width, height }} aria-hidden="true" />
);

/**
 * Empty or blocked state. The mascot is allowed only here, on 404 and in
 * onboarding — never next to a decision (DESIGN.md).
 */
export function EmptyState({ title, children, actions, mascot, icon = "search", headingLevel = 2 }: { title: string; children?: ReactNode; actions?: ReactNode; mascot?: boolean; icon?: IconName; headingLevel?: 2 | 3 }) {
  const H = `h${headingLevel}` as "h2" | "h3";
  return (
    <div className="empty">
      {mascot ? (
        <img className="empty-mascot" src="/brand/earsburning-mascot.svg" alt="" width={120} height={120} />
      ) : (
        <span className="empty-icon"><Icon name={icon} size={24} /></span>
      )}
      <H className="t-h3">{title}</H>
      {children && <div className="t-body">{children}</div>}
      {actions && <div className="notice-actions">{actions}</div>}
    </div>
  );
}
