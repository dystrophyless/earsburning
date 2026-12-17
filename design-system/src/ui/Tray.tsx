import type { HTMLAttributes, ReactNode } from "react";

type Props = HTMLAttributes<HTMLElement> & { children: ReactNode; as?: "section" | "div" | "article" };

/** Gray tray around white cards. Actions live on the tray head or foot, content in the card. */
export function Tray({ as: Tag = "section", className, children, ...rest }: Props) {
  return (
    <Tag className={["tray", className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </Tag>
  );
}
export const TrayHead = ({ className, children, ...rest }: HTMLAttributes<HTMLDivElement>) => (
  <div className={["tray-head", className].filter(Boolean).join(" ")} {...rest}>{children}</div>
);
export const TrayFoot = ({ className, children, ...rest }: HTMLAttributes<HTMLDivElement>) => (
  <div className={["tray-foot", className].filter(Boolean).join(" ")} {...rest}>{children}</div>
);
export const Card = ({ className, children, ...rest }: HTMLAttributes<HTMLDivElement>) => (
  <div className={["card", className].filter(Boolean).join(" ")} {...rest}>{children}</div>
);
