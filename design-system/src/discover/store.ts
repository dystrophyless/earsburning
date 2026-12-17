import { useCallback, useEffect, useRef, useState } from "react";
import { emptyDraft, reduceDrafts, restore, type ComposerEvent, type Draft, type Drafts } from "./composer";
import type { Outcome, View } from "./fixtures";

/*
 * Prototype persistence in localStorage. The real application keeps drafts
 * on the server under the approved retention rules (UX12); the contract is
 * the same: per product, conversation and posting account, and unknown
 * results survive a reload.
 */

function load<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function useDrafts(ns: string) {
  const key = `eb-ds:${ns}:drafts`;
  const [drafts, setDrafts] = useState<Drafts>(() => {
    const stored = load<Drafts>(key, {});
    return Object.fromEntries(Object.entries(stored).map(([k, d]) => [k, restore(d)]));
  });
  const ref = useRef(drafts);
  ref.current = drafts;

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(drafts));
  }, [key, drafts]);

  const dispatch = useCallback((draftKey: string, event: ComposerEvent) => {
    setDrafts((d) => reduceDrafts(d, draftKey, event));
  }, []);
  const replace = useCallback((draftKey: string, draft: Draft) => {
    setDrafts((d) => ({ ...d, [draftKey]: draft }));
  }, []);
  const get = useCallback((draftKey: string) => ref.current[draftKey] ?? emptyDraft(draftKey), []);

  return { drafts, dispatch, replace, get };
}

export interface Placement {
  view: View;
  outcome?: Outcome;
}

export function usePlacements(ns: string) {
  const key = `eb-ds:${ns}:placement`;
  const [placements, setPlacements] = useState<Record<string, Placement>>(() => {
    const stored = load<Record<string, Placement | { view: "saved" }>>(key, {});
    const current: Record<string, Placement> = {};
    for (const [id, placement] of Object.entries(stored)) {
      current[id] = placement.view === "saved" ? { view: "new" } : placement;
    }
    return current;
  });
  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(placements));
  }, [key, placements]);
  const place = useCallback((id: string, p: Placement | undefined) => {
    setPlacements((all) => {
      const next = { ...all };
      if (p) next[id] = p;
      else delete next[id];
      return next;
    });
  }, []);
  return { placements, place };
}

export function resetDemo() {
  for (const k of Object.keys(localStorage)) if (k.startsWith("eb-ds:") && k !== "eb-ds:theme") localStorage.removeItem(k);
}
