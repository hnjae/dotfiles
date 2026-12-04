// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin/tui";

export type Settings = {
  activity: boolean;
  animate: boolean;
  tokens: boolean;
};

const KEY = "cc-style";

export function createSettings(context: Plugin.Context) {
  const [settings, update] = context.storage.store<Settings>(KEY, {
    initial: {
      activity: context.options.activity !== false,
      animate: context.options.animate !== false,
      tokens: context.options.tokens !== false,
    },
  });

  async function command(input?: string) {
    const [action = "", value] = (input ?? "").trim().split(/\s+/);

    if (action === "on" || action === "off") {
      const enabled = action === "on";
      await update((draft) => {
        draft.activity = enabled;
      });
      context.ui.toast.show({
        message: `cc-style: activity ${enabled ? "on" : "off"}`,
        variant: "success",
      });
      return;
    }

    if (
      (action === "animate" || action === "tokens") &&
      (value === "on" || value === "off")
    ) {
      const enabled = value === "on";
      await update((draft) => {
        draft[action] = enabled;
      });
      context.ui.toast.show({
        message: `cc-style: ${action} ${enabled ? "on" : "off"}`,
        variant: "success",
      });
      return;
    }

    if (action === "" || action === "status") {
      await context.ui.dialog.alert({
        title: "cc-style",
        message: [
          `activity: ${settings.activity ? "on" : "off"}`,
          `animate: ${settings.animate ? "on" : "off"}`,
          `tokens: ${settings.tokens ? "on" : "off"}`,
        ].join("\n"),
      });
      return;
    }

    if (action === "help") {
      await context.ui.dialog.alert({
        title: "cc-style",
        message: [
          "/cc-style on|off — toggle the activity line",
          "/cc-style animate on|off — animate the spinner glyph",
          "/cc-style tokens on|off — show output tokens",
          "/cc-style status — show the current settings",
        ].join("\n"),
      });
      return;
    }

    context.ui.toast.show({
      message: `cc-style: unknown option "${action}"`,
      variant: "warning",
    });
  }

  return { settings, command };
}
