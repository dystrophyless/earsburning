import type { ReactElement } from "react";

export type PrototypeScreen = {
  /** Matches the ui-spec screen ID and name, e.g. "S1 Paste URL". */
  title: string;
  /** Keys equal the ui-spec ?state= keys. */
  states: Record<string, () => ReactElement>;
};

/** Keyed by screen ID, e.g. "S1". */
export type PrototypeModule = { screens: Record<string, PrototypeScreen> };
