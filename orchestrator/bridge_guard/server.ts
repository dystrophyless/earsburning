import type { BbPluginApi } from "@get-bb/plugin-sdk";

import { createSupervisor } from "./guard.js";

export default function plugin(bb: BbPluginApi) {
  const settings = bb.settings.define({
    botToken: {
      type: "string",
      label: "Bot token",
      secret: true,
    },
    ownerId: {
      type: "string",
      label: "Owner Telegram ID",
      default: "",
    },
  });

  const supervisor = createSupervisor({
    getSettings: () => settings.get(),
    onSettingsChange: (listener) => settings.onChange(listener),
    needsConfiguration: (message) => bb.status.needsConfiguration(message),
  });

  bb.background.service("telegram-bridge", {
    start: (signal) => supervisor.start(signal),
  });
}
