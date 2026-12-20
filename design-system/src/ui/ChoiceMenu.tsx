import { useEffect, useRef, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { Button } from "./Button";
import { Icon } from "./Icon";
import { DropdownMenu } from "./affect/dropdown-menu";
import { Select } from "./affect/select";
import { Tooltip } from "./affect/tooltip";
import { installFocusSource } from "./focus-source";

installFocusSource();

interface ChoiceProps<T extends string> {
  label: string;
  value: T;
  options: { id: T; label: string }[];
  onChange: (value: T) => void;
}

export function ChoiceMenu<T extends string>({
  label, prefix = "", value, options, onChange, bounded = false,
}: ChoiceProps<T> & { prefix?: string; bounded?: boolean }) {
  const selected = options.find(option => option.id === value);
  const text = prefix + (selected?.label ?? "");

  return <DropdownMenu
    className={bounded ? "choice choice-bounded" : "choice"}
    aria-label={label}
    align={bounded ? "end" : "start"}
    width={bounded ? "max(186px, var(--ui-dm-trigger-w, 0px))" : undefined}
    items={options.map(option => ({
      label: option.label,
      checked: option.id === value,
      onSelect: () => onChange(option.id),
    }))}
    trigger={({ open, toggle, triggerProps }) => (
      <Button {...triggerProps} size="sm" block={bounded} className="choice-trigger"
        aria-label={text ? `${label}, ${text}` : label}
        onKeyDown={event => {
          const { key, currentTarget: trigger } = event;
          if (open || (key !== "ArrowUp" && key !== "Home" && key !== "End")) return;
          event.preventDefault();
          event.stopPropagation();
          if (key === "ArrowUp") {
            toggle();
            return;
          }

          // Mount the menu before focusing an edge in place of the checked row.
          flushSync(() => toggle());
          const menuId = trigger.getAttribute("aria-controls");
          if (!menuId) return;
          const rows = document.getElementById(menuId)?.querySelectorAll<HTMLElement>('[role="menuitemradio"]');
          if (!rows?.length) return;
          const row = rows[key === "Home" ? 0 : rows.length - 1];
          row.focus({ preventScroll: true });
          row.scrollIntoView({ block: "nearest" });
        }}
        style={bounded ? { minWidth: 0 } : undefined}>
        <span title={bounded ? text : undefined}
          style={bounded ? { overflow: "hidden", textOverflow: "ellipsis" } : undefined}>{text}</span>
        <Icon name="chevronDown" />
      </Button>
    )}
  />;
}

export function SelectField<T extends string>({
  label, value, options, onChange, "data-key": dataKey,
}: ChoiceProps<T> & { "data-key"?: string }) {
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const trigger = triggerRef.current;
    if (!trigger) return;

    const selectWhileClosed = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
        || trigger.getAttribute("aria-expanded") !== "false") return;

      const { key } = event;
      let index: number;
      if (key === "Home") index = 0;
      else if (key === "End") index = options.length - 1;
      else if (key === "ArrowUp" || key === "ArrowDown") {
        const current = options.findIndex(option => option.id === value);
        const next = current + (key === "ArrowUp" ? -1 : 1);
        index = Math.max(0, Math.min(next, options.length - 1));
      } else return;

      // A closed native select commits these keys. Handle them before React
      // dispatches the registry handler, where the arrows would open the list.
      event.preventDefault();
      event.stopPropagation();
      const option = options[index];
      if (option && option.id !== value) onChange(option.id);
    };

    trigger.addEventListener("keydown", selectWhileClosed);
    return () => trigger.removeEventListener("keydown", selectWhileClosed);
  }, [onChange, options, value]);

  return <Select
    size="lg"
    label={label}
    options={options.map(option => ({ value: option.id, label: option.label }))}
    value={value}
    onChange={next => {
      const option = options.find(option => option.id === next);
      if (option) onChange(option.id);
    }}
    ref={trigger => {
      triggerRef.current = trigger;
      if (!trigger) return;
      if (dataKey === undefined) trigger.removeAttribute("data-key");
      else trigger.dataset.key = dataKey;
    }}
  />;
}

export function Hint({ text, children, className = "" }: { text: string; children: ReactNode; className?: string }) {
  return <Tooltip content={text}>
    <span className={"hint " + className} tabIndex={0}>{children}</span>
  </Tooltip>;
}
