// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";

// Complements the built-in `litellm` provider (`experimental.litellm` in opencode.jsonc), the same two jobs as maki's
// `plugins/litellm`: send one `x-session-id` per session, which the proxy forwards to CommandCode as its session id,
// and keep the proxy's `local/oneshot-*` helpers out of the model picker.
const PROVIDER_ID = "litellm";
const HIDDEN_PREFIX = "local/oneshot-";

export default {
  id: "litellm",
  async setup(ctx) {
    await ctx.session.hook(
      "model.request",
      (event) => {
        event.headers["x-session-id"] = event.sessionID;
      },
      { providerID: PROVIDER_ID },
    );

    await ctx.provider.transform((editor) => {
      const record = editor.get(PROVIDER_ID);
      if (!record) return;
      for (const modelID of record.models.keys()) {
        if (modelID.startsWith(HIDDEN_PREFIX))
          editor.models.remove(PROVIDER_ID, modelID);
      }
    });
  },
} satisfies Plugin.Plugin;
