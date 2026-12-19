import type { PointerEvent } from "react";
import { Icon } from "./Icon";
import { SegmentedControl } from "./affect/segmented-control";
import type { ThemeChoice } from "../theme";

const options: { id: ThemeChoice; label: string; icon: "themeLight" | "themeDark" | "themeSystem" }[] = [
  { id: "light", label: "Light", icon: "themeLight" },
  { id: "dark", label: "Dark", icon: "themeDark" },
  { id: "system", label: "System", icon: "themeSystem" },
];

const stopPointer = (event: PointerEvent<HTMLDivElement>) => event.stopPropagation();

/** Light, Dark or System. The choice applies at once. */
export function ThemeSwitch({ value, onChange, label = "Theme", icons = false }: { value: ThemeChoice; onChange: (t: ThemeChoice) => void; label?: string; icons?: boolean }) {
  return (
    <div
      className="seg-host theme-toggle"
      onPointerDownCapture={stopPointer}
      onPointerMoveCapture={stopPointer}
      onPointerUpCapture={stopPointer}
      onPointerCancelCapture={stopPointer}
    >
      <SegmentedControl
        kind="radio"
        aria-label={label}
        options={options.map(({ id, label, icon }) => ({ value: id, label, icon: icons ? <Icon name={icon} /> : undefined }))}
        value={value}
        onChange={onChange}
      />
    </div>
  );
}
