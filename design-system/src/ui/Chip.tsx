import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icon } from "./Icon";

export interface SuggestionChipProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type"> {
  children: ReactNode;
}

/** Dashed suggestion chip that adds an item on click. */
export function SuggestionChip({ children, className, ...rest }: SuggestionChipProps) {
  return (
    <button type="button" className={["chip-suggest", "hit", className].filter(Boolean).join(" ")} {...rest}>
      <Icon name="add" size={16} />
      <span>{children}</span>
    </button>
  );
}

export interface ChipProps {
  children: ReactNode;
  /** Optional external URL; renders the label as a link opening in a new tab. */
  href?: string | null;
  /** Called when the remove button is pressed. */
  onRemove?: () => void;
  /** Accessible label for the remove button. Defaults to "Remove <children>". */
  removeLabel?: string;
  className?: string;
}

/** Selected chip with an optional external link and remove button. */
export function Chip({ children, href, onRemove, removeLabel, className }: ChipProps) {
  const label = removeLabel ?? (typeof children === "string" ? `Remove ${children}` : "Remove");
  return (
    <span className={["chip", className].filter(Boolean).join(" ")}>
      {href ? (
        <a className="chip-link hit" href={href} target="_blank" rel="noopener noreferrer">
          {children}
        </a>
      ) : (
        <span>{children}</span>
      )}
      {onRemove && (
        <button type="button" className="chip-remove hit" aria-label={label} onClick={onRemove}>
          <Icon name="close" size={12} />
        </button>
      )}
    </span>
  );
}
