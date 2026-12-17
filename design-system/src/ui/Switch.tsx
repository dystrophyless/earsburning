import { useId, type ReactNode } from "react";

/** 32×20 switch; on is ink. The text status sits next to it, never colour alone. */
export function Switch({ checked, onChange, label, status, busy }: { checked: boolean; onChange: (next: boolean) => void; label: ReactNode; status?: ReactNode; busy?: boolean }) {
  const id = useId();
  return (
    <div className="switch-row">
      <button
        type="button"
        role="switch"
        id={id}
        className="switch hit"
        aria-checked={checked}
        aria-busy={busy || undefined}
        aria-describedby={status ? `${id}-status` : undefined}
        onClick={() => !busy && onChange(!checked)}
      />
      <label htmlFor={id} className="t-body">{label}</label>
      {status && <span id={`${id}-status`} className="t-meta">{status}</span>}
    </div>
  );
}
