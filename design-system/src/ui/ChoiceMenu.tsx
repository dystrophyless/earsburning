import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

export function ChoiceMenu<T extends string>({ label, prefix, value, options, onChange }: {
  label: string;
  prefix?: string;
  value: T;
  options: { id: T; label: string }[];
  onChange: (value: T) => void;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [index, setIndex] = useState<number | null>(null);
  const selected = options.findIndex(o => o.id === value);
  const open = index !== null;
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setIndex(null);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (index !== null) root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitemradio"]')[index]?.focus();
  }, [index]);
  const close = () => { setIndex(null); trigger.current?.focus(); };

  return (
    <div className="choice" ref={root}
      onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setIndex(null); }}
      onKeyDown={e => {
        if (e.key === "Escape" && open) { e.preventDefault(); close(); return; }
        const n = options.length;
        const keys: Record<string, number> = {
          ArrowDown: index === null ? selected : (index + 1) % n,
          ArrowUp: index === null ? selected : (index + n - 1) % n,
          Home: 0, End: n - 1,
        };
        if (Object.hasOwn(keys, e.key)) { e.preventDefault(); setIndex(keys[e.key]); }
      }}>
      <button className="choice-trigger hit" type="button" ref={trigger} aria-label={label + ", " + options[selected].label}
        aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={() => setIndex(open ? null : selected)}>
        {prefix}{options[selected].label}<Icon name="chevronDown" />
      </button>
      {open && <div className="choice-list" id={id} role="menu" aria-label={label}>
        {options.map((o, i) => <button key={o.id} type="button" role="menuitemradio" aria-checked={i === selected}
          tabIndex={-1} onClick={() => { onChange(o.id); close(); }}>
          {o.label}{i === selected && <Icon name="check" />}
        </button>)}
      </div>}
    </div>
  );
}

export function Hint({ text, children, className = "" }: { text: string; children: ReactNode; className?: string }) {
  const id = useId();
  const [point, setPoint] = useState<{left: number; top: number; transform: string}>();
  const show = (node: HTMLElement) => {
    const r = node.getBoundingClientRect();
    setPoint({ left: Math.max(128, Math.min(innerWidth - 128, r.left + r.width / 2)), top: r.top > 152 ? r.top - 8 : r.bottom + 8, transform: r.top > 152 ? 'translate(-50%, -100%)' : 'translateX(-50%)' });
  };
  useEffect(() => {
    if (!point) return;
    const hide = () => setPoint(undefined);
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") hide(); };
    window.addEventListener("scroll", hide, true);
    window.addEventListener("keydown", escape);
    return () => { window.removeEventListener("scroll", hide, true); window.removeEventListener("keydown", escape); };
  }, [point]);
  return <span className={"hint " + className} tabIndex={0} aria-describedby={id}
    onMouseEnter={e => show(e.currentTarget)} onFocus={e => show(e.currentTarget)}
    onMouseLeave={() => setPoint(undefined)} onBlur={() => setPoint(undefined)}>
    {children}
    <span id={id} hidden={!point} role="tooltip" style={point}>{text}</span>
  </span>;
}
