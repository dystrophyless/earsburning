import type { ButtonHTMLAttributes, ReactNode, Ref } from "react";
import { Icon, type IconName } from "./Icon";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "xs" | "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: IconName;
  /** Shows a spinner; the label stays readable and does not pulse. */
  loading?: boolean;
  /** Keeps the button focusable and explains why it is unavailable (ST7). */
  unavailable?: boolean;
  block?: boolean;
  ref?: Ref<HTMLButtonElement>;
}

export function buttonClass({ variant = "secondary", size = "md", block }: Pick<ButtonProps, "variant" | "size" | "block">) {
  return ["button", "hit", `button-${variant}`, size !== "md" && `button-${size}`, block && "button-block"]
    .filter(Boolean)
    .join(" ");
}

/**
 * Matte key. Use `unavailable` instead of `disabled` when the founder needs
 * to reach the button and hear why it does nothing; pair it with
 * aria-describedby pointing at the visible reason.
 */
export function Button({ variant, size, icon, loading, unavailable, block, className, children, onClick, type = "button", ...rest }: ButtonProps) {
  const inert = loading || unavailable;
  return (
    <button
      type={type}
      className={[buttonClass({ variant, size, block }), loading && "is-loading", className].filter(Boolean).join(" ")}
      aria-disabled={inert || undefined}
      aria-busy={loading || undefined}
      onClick={inert ? (e) => e.preventDefault() : onClick}
      {...rest}
    >
      {loading ? <span className="spinner" aria-hidden="true" /> : icon && <Icon name={icon} />}
      {children}
    </button>
  );
}

export interface IconButtonProps extends Omit<ButtonProps, "children" | "icon"> {
  icon: IconName;
  /** Accessible name and tooltip text. */
  label: string;
  tooltipPlacement?: "top" | "bottom" | "start" | "end";
}

/** Square icon-only button. It always carries a tooltip with its name. */
export function IconButton({ icon, label, variant = "ghost", size = "md", tooltipPlacement = "top", className, ...rest }: IconButtonProps) {
  return (
    <Tooltip text={label} placement={tooltipPlacement}>
      <Button variant={variant} size={size} icon={icon} aria-label={label} className={["icon-button", className].filter(Boolean).join(" ")} {...rest} />
    </Tooltip>
  );
}

export function Tooltip({ text, placement = "top", children }: { text: string; placement?: "top" | "bottom" | "start" | "end"; children: ReactNode }) {
  const cls = ["tooltip", placement === "bottom" && "tooltip-bottom", placement === "start" && "tooltip-start", placement === "end" && "tooltip-end"]
    .filter(Boolean)
    .join(" ");
  return (
    <span className="tooltip-anchor">
      {children}
      <span className={cls} aria-hidden="true">
        {text}
      </span>
    </span>
  );
}
