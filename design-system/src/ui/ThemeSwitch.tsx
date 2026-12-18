import { Icon } from "./Icon";
import type { ThemeChoice } from "../theme";

const options: { id: ThemeChoice; label: string; icon: "themeLight" | "themeDark" | "themeSystem" }[] = [
  { id: "light", label: "Light", icon: "themeLight" },
  { id: "dark", label: "Dark", icon: "themeDark" },
  { id: "system", label: "System", icon: "themeSystem" },
];

/** Light, Dark or System. A segmented control of toggle buttons; the choice applies at once. */
export function ThemeSwitch({ value, onChange, label = "Theme", icons = false }: { value: ThemeChoice; onChange: (t: ThemeChoice) => void; label?: string; icons?: boolean }) {
  return (
    <div className="segmented theme-toggle" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} type="button" className="tab hit" aria-pressed={o.id === value} onClick={() => onChange(o.id)}>
          {icons && <Icon name={o.icon} />}
          {o.label}
        </button>
      ))}
    </div>
  );
}
