import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Icon, type IconName } from "../ui";
import { AppLink } from "./link";

export interface MenuItem {
  id: string;
  label: ReactNode;
  /** Plain text for screen readers when `label` is not a string. */
  text?: string;
  icon?: IconName;
  /** For a single choice (e.g. the current product): renders a check and uses menuitemradio. */
  checked?: boolean;
  href?: string;
  onSelect?: () => void;
  /** Draw a divider above this item. */
  divider?: boolean;
}

/**
 * A button that opens a small menu. Arrow keys move, Home and End jump,
 * Escape and Tab close and return focus to the button. The menu opens
 * downward, or upward with `up` (for the profile at the foot of the sidebar).
 */
export function MenuButton({ label, children, items, className = "", menuClassName = "", up = false, header, nameFromContent = false }: {
  /** Accessible name of the button. */
  label: string;
  /** What the button shows. */
  children: ReactNode;
  items: MenuItem[];
  className?: string;
  menuClassName?: string;
  up?: boolean;
  /** Non-interactive line at the top of the menu, e.g. the signed-in email. */
  header?: ReactNode;
  /** The button's visible text is its name; `label` then names only the menu. */
  nameFromContent?: boolean;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [index, setIndex] = useState<number | null>(null);
  const open = index !== null;
  const start = Math.max(0, items.findIndex((i) => i.checked));

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setIndex(null); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (index !== null) root.current?.querySelectorAll<HTMLElement>("[data-menu-item]")[index]?.focus();
  }, [index]);
  const close = (refocus = true) => { setIndex(null); if (refocus) trigger.current?.focus(); };

  return (
    <div className={`menu ${className}`} ref={root}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setIndex(null); }}
      onKeyDown={(e) => {
        const n = items.length;
        if (e.key === "Escape" && open) { e.preventDefault(); close(); return; }
        if (e.key === "Tab" && open) { setIndex(null); return; }
        const keys: Record<string, number> = {
          ArrowDown: index === null ? start : (index + 1) % n,
          ArrowUp: index === null ? (up ? n - 1 : start) : (index + n - 1) % n,
          Home: 0, End: n - 1,
        };
        if (Object.hasOwn(keys, e.key) && (open || e.key.startsWith("Arrow"))) { e.preventDefault(); setIndex(keys[e.key]); }
      }}>
      <button type="button" ref={trigger} className="menu-trigger hit" aria-label={nameFromContent ? undefined : label}
        aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={() => setIndex(open ? null : start)}>
        {children}
      </button>
      {open && (
        <div className={`menu-list${up ? " menu-up" : ""} ${menuClassName}`} id={id} role="menu" aria-label={label}>
          {header && <div className="menu-header" role="presentation">{header}</div>}
          {items.map((item) => {
            const role = item.checked === undefined ? "menuitem" : "menuitemradio";
            const body = (
              <>
                {item.icon && <Icon name={item.icon} />}
                <span className="menu-label">{item.label}</span>
                {item.checked && <Icon name="check" />}
              </>
            );
            const common = {
              "data-menu-item": "",
              role,
              tabIndex: -1,
              "aria-checked": item.checked,
              "aria-label": item.text,
              className: `menu-item${item.divider ? " has-divider" : ""}`,
            };
            return item.href ? (
              <AppLink key={item.id} href={item.href} {...common} onClick={() => { close(false); item.onSelect?.(); }}>{body}</AppLink>
            ) : (
              <button key={item.id} type="button" {...common} onClick={() => { close(); item.onSelect?.(); }}>{body}</button>
            );
          })}
        </div>
      )}
    </div>
  );
}
