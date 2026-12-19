import { Icon } from "./Icon";
import { ToggleGroup } from "./affect/toggle-group";
import type { ThemeChoice } from "../theme";

const options: { id: ThemeChoice; label: string; icon: "themeLight" | "themeDark" | "themeSystem" }[] = [
  { id: "light", label: "Light", icon: "themeLight" },
  { id: "dark", label: "Dark", icon: "themeDark" },
  { id: "system", label: "System", icon: "themeSystem" },
];

/** Light, Dark or System. The choice applies at once. */
export function ThemeSwitch({ value, onChange, label = "Theme", icons = false }: { value: ThemeChoice; onChange: (t: ThemeChoice) => void; label?: string; icons?: boolean }) {
  return (
    <ToggleGroup
      className="theme-toggle"
      type="single"
      aria-label={label}
      items={options.map(({ id, label, icon }) => ({ value: id, label, icon: icons ? <Icon name={icon} /> : undefined }))}
      value={value}
      onChange={(next) => {
        if (next !== null) onChange(next);
      }}
    />
  );
}
