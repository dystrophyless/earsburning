import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";
import { EmptyState as AffectEmptyState } from "./affect/empty-state";
import { Skeleton as AffectSkeleton } from "./affect/skeleton";

/** Static skeleton line. */
export const Skeleton = ({ width, height }: { width?: string; height?: number }) => (
  <AffectSkeleton className="skeleton" width={width} height={height} />
);

/** Empty or blocked state with an icon, a heading, a description and actions. */
export function EmptyState({ title, children, actions, icon = "search", headingLevel = 2 }: { title: string; children?: ReactNode; actions?: ReactNode; icon?: IconName; headingLevel?: 2 | 3 }) {
  // The registry wraps the title in a paragraph, which accepts an inline heading role.
  return (
    <AffectEmptyState
      title={<span role="heading" aria-level={headingLevel}>{title}</span>}
      text={children}
      action={actions}
      icon={<Icon name={icon} size={24} />}
    />
  );
}
