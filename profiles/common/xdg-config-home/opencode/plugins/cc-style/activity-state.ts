// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { SessionInfo, SessionMessageInfo } from "@opencode/client";

export type Activity =
  | {
      readonly kind: "tool";
      readonly name: string;
      readonly input?: unknown;
      readonly streaming: boolean;
    }
  | { readonly kind: "thinking" }
  | { readonly kind: "writing" }
  | { readonly kind: "working" };

export function currentActivity(
  messages: readonly SessionMessageInfo[],
): Activity | undefined {
  let assistant: Extract<SessionMessageInfo, { type: "assistant" }> | undefined;
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index];
    if (message?.type !== "assistant") continue;
    assistant = message;
    break;
  }
  if (!assistant) return undefined;

  for (let index = assistant.content.length - 1; index >= 0; index -= 1) {
    const part = assistant.content[index];
    if (part?.type !== "tool") continue;
    if (part.state.status === "running") {
      return {
        kind: "tool",
        name: part.name,
        input: part.state.input,
        streaming: false,
      };
    }
    if (part.state.status === "streaming") {
      return {
        kind: "tool",
        name: part.name,
        input: part.state.input,
        streaming: true,
      };
    }
  }

  const last = assistant.content[assistant.content.length - 1];
  if (last?.type === "reasoning" && last.time?.completed === undefined)
    return { kind: "thinking" };
  if (last?.type === "text" && assistant.time.completed === undefined)
    return { kind: "writing" };
  return { kind: "working" };
}

export function runningChild(
  sessions: readonly SessionInfo[],
  status: (sessionID: string) => "idle" | "running",
  parentID: string,
): SessionInfo | undefined {
  let found: SessionInfo | undefined;
  for (const session of sessions) {
    if (session.parentID !== parentID) continue;
    if (status(session.id) !== "running") continue;
    if (
      found === undefined ||
      (session.time.updated ?? 0) > (found.time.updated ?? 0)
    )
      found = session;
  }
  return found;
}
