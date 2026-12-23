import type { ThemeChoice } from "@ds/theme";
import type { ActionGroupsViewProps } from "../views/ActionGroupsView";

export const groupStates: Record<"default" | "dark" | "before", ActionGroupsViewProps & { theme: ThemeChoice }> = {
  default: { grouped: true, theme: "light" },
  dark: { grouped: true, theme: "dark" },
  before: { grouped: false, theme: "light" },
};
