import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

/** Skeleton line. The sheen stops under reduced motion; the status text stays. */
export const Skeleton = ({ width = "100%", height = 12 }: { width?: string; height?: number }) => (
  <span className="skeleton" style={{ width, height }} aria-hidden="true" />
);

/** Empty or blocked state: a muted line icon, a heading, a sentence and actions. No illustration. */
export function EmptyState({ title, children, actions, icon = "search", headingLevel = 2 }: { title: string; children?: ReactNode; actions?: ReactNode; icon?: IconName; headingLevel?: 2 | 3 }) {
  const H = `h${headingLevel}` as "h2" | "h3";
  return (
    <div className="empty">
      <span className="empty-icon"><Icon name={icon} size={24} /></span>
      <H className="t-h3">{title}</H>
      {children && <div className="t-body">{children}</div>}
      {actions && <div className="notice-actions">{actions}</div>}
    </div>
  );
}
