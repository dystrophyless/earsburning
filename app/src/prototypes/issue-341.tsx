import { useLayoutEffect, type ComponentType } from "react";
import { applyTheme } from "@ds/theme";
import {
  FooterActionsView,
  FormAndEmptyActionsView,
  LoneButtonsView,
  NoticeActionsView,
  PlanActionsView,
  PostActionsView,
  type ActionGroupsViewProps,
} from "../views/ActionGroupsView";
import { groupStates } from "./issue-341.mocks";
import type { PrototypeModule, PrototypeScreen } from "./types";

function Themed({ View, state }: { View: ComponentType<ActionGroupsViewProps>; state: keyof typeof groupStates }) {
  const { theme, grouped } = groupStates[state];
  useLayoutEffect(() => {
    applyTheme(theme);
    return () => applyTheme("light");
  }, [theme]);
  return <View grouped={grouped} />;
}

function screen(title: string, View: ComponentType<ActionGroupsViewProps>): PrototypeScreen {
  return {
    title,
    states: {
      default: () => <Themed View={View} state="default" />,
      dark: () => <Themed View={View} state="dark" />,
      before: () => <Themed View={View} state="before" />,
    },
  };
}

export const screens: PrototypeModule["screens"] = {
  S1: screen("S1 Notice actions", NoticeActionsView),
  S2: screen("S2 Post and reply actions", PostActionsView),
  S3: screen("S3 Dialog and page footers", FooterActionsView),
  S4: screen("S4 Billing plan actions", PlanActionsView),
  S5: screen("S5 Buttons that stand alone", LoneButtonsView),
  S6: screen("S6 Form, empty state and page header actions", FormAndEmptyActionsView),
};
