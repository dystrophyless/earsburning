import { Icon, type IconName } from "./Icon";
import { useRef, type KeyboardEvent } from "react";

export interface TabItem<T extends string> { id: T; label: string; suffix?: string; icon?: IconName; count?: number }

/**
 * Segmented tabs on the tray. Arrow keys move between tabs (WAI-ARIA tabs
 * pattern with automatic activation); the panel is labelled by the tab.
 */
export function Tabs<T extends string>({ items, value, onChange, label, idPrefix }: { items: TabItem<T>[]; value: T; onChange: (id: T) => void; label: string; idPrefix: string }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, index: number) => {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    const to = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : (index + delta + items.length) % items.length;
    if (delta || e.key === "Home" || e.key === "End") {
      e.preventDefault();
      onChange(items[to].id);
      refs.current[to]?.focus();
    }
  };
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {items.map((item, i) => (
        <button
          key={item.id}
          ref={(el) => { refs.current[i] = el; }}
          type="button"
          role="tab"
          id={`${idPrefix}-tab-${item.id}`}
          aria-controls={`${idPrefix}-panel`}
          aria-selected={item.id === value}
          tabIndex={item.id === value ? 0 : -1}
          className="tab hit"
          onClick={() => onChange(item.id)}
          onKeyDown={(e) => onKey(e, i)}
        >
          {item.icon && <Icon name={item.icon} />}
          <span>{item.label}{item.suffix && <span className="tab-suffix">{item.suffix}</span>}</span>
          {item.count !== undefined && <span className="tab-count">{item.count}</span>}
        </button>
      ))}
    </div>
  );
}
