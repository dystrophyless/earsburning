import { Icon } from "./Icon";
import { ToggleGroup } from "./affect/toggle-group";
import type { ThemeChoice } from "../theme";

const options: { id: ThemeChoice; label: string; icon: "themeLight" | "themeDark" | "themeSystem" }[] = [
  { id: "light", label: "Light", icon: "themeLight" },
  { id: "dark", label: "Dark", icon: "themeDark" },
  { id: "system", label: "System", icon: "themeSystem" },
];

function keepThemeTabStops(anchor: HTMLSpanElement | null) {
  const group = anchor?.closest(".ui-tgl");
  if (!group) return;

  const restoreTabStops = () => {
    for (const button of group.querySelectorAll<HTMLButtonElement>(":scope > button:not(:disabled)")) {
      if (button.tabIndex !== 0) button.tabIndex = 0;
    }
  };

  // The registry resets its roving tabindex when focus or selection changes.
  // Restore the three Tab stops after those commits, including its own re-renders.
  restoreTabStops();
  const observer = new MutationObserver(restoreTabStops);
  observer.observe(group, { subtree: true, childList: true, attributeFilter: ["tabindex"] });
  return () => observer.disconnect();
}

/** Light, Dark or System. The choice applies at once. */
export function ThemeSwitch({ value, onChange, label = "Theme", icons = false }: { value: ThemeChoice; onChange: (t: ThemeChoice) => void; label?: string; icons?: boolean }) {
  return (
    <ToggleGroup
      className="theme-toggle"
      type="single"
      aria-label={label}
      items={options.map(({ id, label, icon }, index) => ({
        value: id,
        label: index === 0 ? <span ref={keepThemeTabStops}>{label}</span> : label,
        icon: icons ? <Icon name={icon} /> : undefined,
      }))}
      value={value}
      onChange={(next) => {
        if (next !== null) onChange(next);
      }}
    />
  );
}
