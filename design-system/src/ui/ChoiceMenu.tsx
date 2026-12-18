import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

export function ChoiceMenu<T extends string>({ label, prefix, value, options, onChange, bounded = false }: {
  label: string;
  prefix?: string;
  value: T;
  options: { id: T; label: string }[];
  onChange: (value: T) => void;
  bounded?: boolean;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState<number | null>(null);
  const selected = options.findIndex(o => o.id === value);
  const open = index !== null;
  const text = `${prefix ?? ""}${options[selected].label}`;
  useLayoutEffect(() => {
    const button = trigger.current;
    const menu = list.current;
    if (!bounded || !open || !button || !menu) return;

    const place = () => {
      const { clientWidth, clientHeight } = document.documentElement;
      const margin = 16;
      const gap = 6;
      const rect = button.getBoundingClientRect();
      menu.style.setProperty("--choice-trigger-width", `${rect.width}px`);
      menu.style.setProperty("--choice-max-width", `${clientWidth - 2 * margin}px`);

      const width = menu.getBoundingClientRect().width;
      const start = getComputedStyle(menu).getPropertyValue("--choice-align").trim() === "start";
      const left = start ? rect.left : rect.right - width;
      menu.style.left = `${Math.max(margin, Math.min(left, clientWidth - margin - width))}px`;

      const above = Math.min(rect.top - gap, clientHeight - margin) - margin;
      const below = clientHeight - margin - Math.max(rect.bottom + gap, margin);
      menu.style.removeProperty("--choice-available-height");
      const opensUp = menu.offsetHeight > below && above > below;
      menu.style.setProperty("--choice-available-height", `${Math.max(0, opensUp ? above : below)}px`);
      menu.style.top = `${opensUp ? margin + above - menu.offsetHeight : Math.max(margin, rect.bottom + gap)}px`;
    };
    place();
    const reposition = (event: Event) => { if (event.target !== menu) place(); };
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, true);
    return () => {
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, true);
    };
  }, [bounded, open]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setIndex(null);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (index === null) return;
    const option = list.current?.querySelectorAll<HTMLButtonElement>('[role="menuitemradio"]')[index];
    if (bounded) {
      option?.focus({ preventScroll: true });
      option?.scrollIntoView({ block: "nearest" });
    } else {
      option?.focus();
    }
  }, [bounded, index]);
  const close = () => { setIndex(null); trigger.current?.focus(); };

  return (
    <div className={bounded ? "choice choice-bounded" : "choice"} ref={root}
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
        {bounded ? <span className="choice-label">{text}</span> : <>{prefix}{options[selected].label}</>}<Icon name="chevronDown" />
      </button>
      {open && <div className="choice-list" ref={list} id={id} role="menu" aria-label={label}>
        {options.map((o, i) => <button key={o.id} type="button" role="menuitemradio" aria-checked={i === selected}
          tabIndex={-1} onClick={() => { onChange(o.id); close(); }}>
          {bounded ? <span className="choice-label">{o.label}</span> : o.label}{i === selected && <Icon name="check" />}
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
