import { useLayoutEffect, useRef, type PointerEvent } from "react";
import { SegmentedControl } from "./affect/segmented-control";

export interface TabItem<T extends string> { id: T; label: string; count?: number }

const stopPointer = (event: PointerEvent<HTMLDivElement>) => event.stopPropagation();

/**
 * Tabs with optional counts. Arrow keys move between tabs (WAI-ARIA tabs
 * pattern with automatic activation); the panel is labelled by the tab.
 */
export function Tabs<T extends string>({ items, value, onChange, label, idPrefix }: { items: TabItem<T>[]; value: T; onChange: (id: T) => void; label: string; idPrefix: string }) {
  const host = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    // The registry accepts panel IDs only. Assign button IDs for the panel's aria-labelledby.
    const ids = [...new Set(items.map(({ id }) => id))];
    host.current?.querySelectorAll<HTMLButtonElement>('[role="tablist"] > [role="tab"]').forEach((tab, index) => {
      tab.id = `${idPrefix}-tab-${ids[index]}`;
    });
  }, [idPrefix, items]);

  return (
    <div
      ref={host}
      className="seg-host"
      onPointerDownCapture={stopPointer}
      onPointerMoveCapture={stopPointer}
      onPointerUpCapture={stopPointer}
      onPointerCancelCapture={stopPointer}
    >
      <SegmentedControl
        kind="tabs"
        variant="underline"
        aria-label={label}
        options={items.map(({ id, label, count }) => ({ value: id, label, count, controls: `${idPrefix}-panel` }))}
        value={value}
        onChange={onChange}
      />
    </div>
  );
}
