import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

export type NoticeTone = "neutral" | "info" | "success" | "error";

const iconFor: Record<NoticeTone, IconName> = {
  neutral: "info",
  info: "info",
  success: "posted",
  error: "alert",
};

/**
 * Persistent in-place message. Use role="alert" only for failures that need
 * attention now; everything else is announced politely by the live region.
 */
export function Notice({ tone = "neutral", title, children, actions, role, id, icon }: { tone?: NoticeTone; title?: ReactNode; children?: ReactNode; actions?: ReactNode; role?: "alert" | "status"; id?: string; icon?: IconName }) {
  return (
    <div className={`notice notice-${tone}`} role={role} id={id}>
      <Icon name={icon ?? iconFor[tone]} />
      <div className="notice-body">
        {title && <p className="notice-title">{title}</p>}
        {children && <div>{children}</div>}
        {actions && <div className="notice-actions">{actions}</div>}
      </div>
    </div>
  );
}
