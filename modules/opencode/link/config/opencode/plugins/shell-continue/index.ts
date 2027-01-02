// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";

// A session shell (the `!` prompt in the TUI, POST /api/session/{id}/shell) only adds its output to the transcript and
// never starts a model turn. Resume the session when the command ends; the output is already in its context, so the
// model only needs the nudge. Shells the agent runs through its tool never reach this event.
//
// The server can load this plugin more than once for the same location, and every instance receives the whole event
// stream, so the last resumed shell of each session is recorded process-wide to keep one shell to one turn.
const key = Symbol.for("opencode.shell-continue.resumed");

function resumedShells(): Map<string, string> {
  const global = globalThis as unknown as Record<
    symbol,
    Map<string, string> | undefined
  >;
  const existing = global[key];
  if (existing !== undefined) return existing;
  const created = new Map<string, string>();
  global[key] = created;
  return created;
}

export default {
  id: "shell-continue",
  async setup(ctx) {
    const resumed = resumedShells();
    const controller = new AbortController();

    void (async () => {
      for await (const event of ctx.event.subscribe({
        types: ["session.shell.ended"],
        signal: controller.signal,
      })) {
        const { sessionID, shell } = event.data;
        if (resumed.get(sessionID) === shell.id) continue;
        resumed.set(sessionID, shell.id);

        void ctx.session
          .synthetic({
            sessionID,
            text: "The shell command finished. Continue.",
            description: "shell",
          })
          .catch((error: unknown) => {
            console.error(
              "shell-continue: could not resume the session",
              error,
            );
          });
      }
    })().catch((error: unknown) => {
      if (!controller.signal.aborted)
        console.error("shell-continue: event stream failed", error);
    });

    return () => controller.abort();
  },
} satisfies Plugin.Plugin;
