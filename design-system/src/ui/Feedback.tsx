import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "./Button";

/* Live region and toast. One of each per app, provided by <FeedbackProvider>. */

interface Toast { id: number; text: string; action?: { label: string; run: () => void } }
interface Feedback { announce: (text: string) => void; toast: (t: Omit<Toast, "id">) => void }

const Ctx = createContext<Feedback>({ announce: () => {}, toast: () => {} });
export const useFeedback = () => useContext(Ctx);

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState("");
  const [toast, setToast] = useState<Toast | null>(null);
  const timer = useRef<number>(undefined);
  const counter = useRef(0);

  const announce = useCallback((text: string) => {
    // Clear first so the same text is announced again.
    setMessage("");
    window.setTimeout(() => setMessage(text), 30);
  }, []);
  const showToast = useCallback((t: Omit<Toast, "id">) => {
    counter.current += 1;
    setToast({ ...t, id: counter.current });
  }, []);

  useEffect(() => {
    if (!toast) return;
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), 6000);
    return () => window.clearTimeout(timer.current);
  }, [toast]);

  return (
    <Ctx.Provider value={{ announce, toast: showToast }}>
      {children}
      <div className="visually-hidden" role="status" aria-live="polite" data-testid="live">
        {message}
      </div>
      <div className="toast-region" role="status" aria-live="polite">
        {toast && (
          <div className="toast" key={toast.id}
            onMouseEnter={() => window.clearTimeout(timer.current)}
            onFocus={() => window.clearTimeout(timer.current)}>
            <span>{toast.text}</span>
            {toast.action && (
              <Button size="sm" variant="ghost" onClick={() => { toast.action?.run(); setToast(null); }}>
                {toast.action.label}
              </Button>
            )}
          </div>
        )}
      </div>
    </Ctx.Provider>
  );
}
