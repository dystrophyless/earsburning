import type { FormFailure } from "./Auth";
import { useEffect, useRef, type ReactNode } from "react";
import { Notice } from "../ui";

/**
 * After a submit with errors, move focus to the first field that has one.
 * Fields register with `ref={field("email")}`; pass the error keys in display order.
 */
export function useFocusFirstError(errors: Record<string, string | undefined>, attempt: number, order: string[]) {
  const nodes = useRef<Record<string, HTMLElement | null>>({});
  useEffect(() => {
    if (!attempt) return;
    const first = order.find((k) => errors[k]) ?? Object.keys(errors).find((k) => errors[k]);
    if (first) nodes.current[first]?.focus();
    // Only after a submit attempt, not on every keystroke.
  }, [attempt]); // eslint-disable-line react-hooks/exhaustive-deps
  return (key: string) => (node: HTMLElement | null) => { nodes.current[key] = node; };
}

/**
 * A failure from the server, kept above the form with the founder's input
 * untouched. It is an alert because it needs attention now.
 */
export function FormError({ children, title }: { children?: ReactNode; title: ReactNode }) {
  return <Notice tone="error" role="alert" title={title}>{children}</Notice>;
}

/** Turns a thrown value into a headline and a hint. Throw a FormFailure for full control. */
export function toFailure(err: unknown, fallback: string): FormFailure {
  if (err && typeof err === "object" && "title" in err && typeof (err as FormFailure).title === "string") return err as FormFailure;
  return { title: fallback, text: err instanceof Error && err.message ? err.message : "Check your connection and try again." };
}
