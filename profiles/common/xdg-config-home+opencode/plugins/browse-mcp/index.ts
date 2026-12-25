// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";
import { accessSync, constants } from "node:fs";
import { homedir } from "node:os";
import { delimiter, join } from "node:path";

function isExecutable(file: string): boolean {
  try {
    accessSync(file, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function findBrowse(): string | undefined {
  const local = join(homedir(), ".local", "bin", "browse");
  if (isExecutable(local)) return local;
  for (const dir of (process.env.PATH ?? "").split(delimiter)) {
    if (!dir) continue;
    const candidate = join(dir, "browse");
    if (isExecutable(candidate)) return candidate;
  }
  return undefined;
}

// OpenCode serves every host and headless session from the same config, so a
// config-declared local MCP server that is missing on one host fails there.
// Register browse only where its executable exists; remove it otherwise so a
// stale project config cannot reintroduce it.
export default {
  id: "browse-mcp",
  async setup(ctx) {
    await ctx.mcp.transform((editor) => {
      const browse = findBrowse();
      if (browse === undefined) {
        editor.remove("browse");
        return;
      }
      editor.set("browse", {
        type: "local",
        command: [browse, "mcp"],
        cwd: homedir(),
        pool: true,
        environment: { OPENCODE_BROWSER_RUNTIME: "auto-update" },
      });
    });
  },
} satisfies Plugin.Plugin;
