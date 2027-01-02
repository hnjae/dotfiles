// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * Notify the user when a run ends, fails, or waits for an answer.
 *
 * Not a terminal escape sequence: the web profile's user looks at a browser, and
 * the headless profile's stdout is its result. A browser on another machine gets
 * nothing, and neither does a host without a notification service.
 */
import { execFile } from "node:child_process";
import { basename } from "node:path";
import type { Context } from "@deepseek-ai/cordis";
import type { Agent } from "@deepseek-ai/dsh-agent";
import type { TurnEndReason } from "@deepseek-ai/dsh-session";
import type {} from "@deepseek-ai/dsh-user-approval";
import type {} from "@deepseek-ai/dsh-user-questions";

export const name = "notify";

const BODY_LIMIT = 200;

function send(title: string, body: string, urgency: "normal" | "critical") {
  const text = body.replace(/\s+/g, " ").slice(0, BODY_LIMIT);
  execFile(
    "notify-send",
    ["--app-name=dsh", `--urgency=${urgency}`, "--", title, text],
    () => {},
  );
}

function titleOf(agent: Agent | undefined): string {
  const cwd = agent?.session.header.cwd;
  return cwd ? `dsh: ${basename(cwd)}` : "dsh";
}

export function apply(ctx: Context) {
  const endings = new Map<string, TurnEndReason>();

  ctx.on("session/event", (session, event) => {
    if (event.type === "turn/end") endings.set(session.id, event.data.reason);
  });

  ctx.on("agent/status", ({ agent, status }) => {
    if (status !== "idle") return;
    const reason = endings.get(agent.id);
    endings.delete(agent.id);
    // A subagent reports to its parent, and an aborted run was stopped by hand.
    if (agent.session.header.origin === "subagent") return;
    if (!reason || reason.kind === "aborted") return;
    if (reason.kind === "error")
      send(titleOf(agent), `Error: ${reason.error.message}`, "critical");
    else send(titleOf(agent), "Finished", "normal");
  });

  // Prepended, because an answerer that claims the request ends the chain.
  ctx.on(
    "approval/request",
    (request, next) => {
      send(
        titleOf(request.agent),
        `Waiting for approval: ${request.toolName}`,
        "normal",
      );
      return next();
    },
    { prepend: true },
  );
  ctx.on(
    "user-questions/request",
    (request, next) => {
      send(titleOf(request.agent), "Waiting for an answer", "normal");
      return next();
    },
    { prepend: true },
  );
}
