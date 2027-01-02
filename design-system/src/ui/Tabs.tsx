import { useLayoutEffect, useRef, type MouseEvent, type PointerEvent } from "react";
import { SegmentedControl } from "./affect/segmented-control";

export interface TabItem<T extends string> { id: T; label: string; count?: number | string }

const stopPointer = (event: PointerEvent<HTMLDivElement>) => event.stopPropagation();
const tapSlop = 8;

function stopNativeTouchClick(event: MouseEvent<HTMLDivElement>) {
  const click = event.nativeEvent;
  // The pointer release already activates a touch tap.
  if ("pointerType" in click && click.pointerType === "touch") {
    event.stopPropagation();
  }
}

/**
 * Tabs with optional counts. Arrow keys move between tabs (WAI-ARIA tabs
 * pattern with automatic activation); the panel is labelled by the tab.
 */
export function Tabs<T extends string>({ items, value, onChange, label, idPrefix }: { items: TabItem<T>[]; value: T; onChange: (id: T) => void; label: string; idPrefix: string }) {
  const host = useRef<HTMLDivElement>(null);
  const touch = useRef<{ pointerId: number; tab: HTMLButtonElement; x: number; y: number } | null>(null);

  useLayoutEffect(() => {
    // The registry accepts panel IDs only. Assign button IDs for the panel's aria-labelledby.
    const ids = [...new Set(items.map(({ id }) => id))];
    host.current?.querySelectorAll<HTMLButtonElement>('[role="tablist"] > [role="tab"]').forEach((tab, index) => {
      tab.id = `${idPrefix}-tab-${ids[index]}`;
    });
  }, [idPrefix, items]);

  function startTouch(event: PointerEvent<HTMLDivElement>) {
    stopPointer(event);
    if (event.pointerType !== "touch" || !event.isPrimary) return;
    const tab = (event.target as Element).closest<HTMLButtonElement>('button[role="tab"]');
    touch.current = tab ? { pointerId: event.pointerId, tab, x: event.clientX, y: event.clientY } : null;
  }

  function trackTouch(event: PointerEvent<HTMLDivElement>) {
    stopPointer(event);
    const start = touch.current;
    if (start?.pointerId === event.pointerId && (
      event.type === "pointercancel" || Math.hypot(event.clientX - start.x, event.clientY - start.y) >= tapSlop
    )) {
      touch.current = null;
    }
  }

  function finishTouch(event: PointerEvent<HTMLDivElement>) {
    trackTouch(event);
    const start = touch.current;
    if (start?.pointerId !== event.pointerId) return;
    touch.current = null;

    // Implicit touch capture keeps the event target on the starting tab during a drag.
    const releasedOver = start.tab.ownerDocument.elementFromPoint(event.clientX, event.clientY);
    if (!start.tab.contains(releasedOver)) return;

    // Chromium can omit the compatibility click on a tap immediately after a drag.
    const focusOptions = { preventScroll: true, focusVisible: false };
    start.tab.focus(focusOptions);
    start.tab.click();
  }

  return (
    <div
      ref={host}
      className="seg-host"
      onPointerDownCapture={startTouch}
      onPointerMoveCapture={trackTouch}
      onPointerUpCapture={finishTouch}
      onPointerCancelCapture={trackTouch}
      onClickCapture={stopNativeTouchClick}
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
