// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { readFile } from "node:fs/promises";
import { homedir } from "node:os";
import { join } from "node:path";
import type { Plugin } from "@opencode/plugin";

// Keep the `i-have-adhd` skill in the system prompt of every primary-agent request, the same job maki's
// `after_instructions` prompt hint does. The skill sets `disable-model-invocation: true`, so the model never picks
// it up through the `skill` tool on its own.
//
// `context` covers the agent loop only; title, compaction, and transient generate requests have separate hooks, so the
// rules stay out of them. Subagents run `context` too, hence the agent allowlist.
const SKILL = join(homedir(), ".agents/skills/i-have-adhd/SKILL.md");
const PRIMARY_AGENTS = new Set(["build", "plan"]);

function stripFrontmatter(text: string): string {
  if (!text.startsWith("---\n")) return text;
  const close = text.indexOf("\n---", 3);
  if (close === -1) return text;
  const body = text.indexOf("\n", close + 4);
  return body === -1 ? "" : text.slice(body + 1);
}

export default {
  id: "i-have-adhd",
  async setup(ctx) {
    let body: string;
    try {
      body = stripFrontmatter(await readFile(SKILL, "utf8")).trim();
    } catch (error) {
      console.error(`i-have-adhd: cannot read ${SKILL}`, error);
      return;
    }
    if (body.length === 0) {
      console.error(`i-have-adhd: ${SKILL} has an empty body`);
      return;
    }

    await ctx.session.hook("context", (event) => {
      if (!PRIMARY_AGENTS.has(event.agent)) return;
      event.system.push({ type: "text", text: body });
    });
  },
} satisfies Plugin.Plugin;
