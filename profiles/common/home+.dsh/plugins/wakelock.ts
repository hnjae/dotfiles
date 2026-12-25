// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * Keep the system awake while an agent runs or a background job is alive.
 *
 * The lock is logind's D-Bus `Inhibit`, taken through `systemd-inhibit` because
 * Node has no built-in D-Bus client that can hold the returned file descriptor.
 * Without `systemd-inhibit` or a reachable logind, this does nothing.
 */
import { spawn, type ChildProcess } from "node:child_process";
import type { Context } from "@deepseek-ai/cordis";
import type {} from "@deepseek-ai/dsh-agent";
import type {} from "@deepseek-ai/dsh-jobs";
import type {} from "@deepseek-ai/dsh-session";

export const name = "wakelock";

export function apply(ctx: Context) {
  const work = new Set<string>();
  let holder: ChildProcess | undefined;

  function acquire() {
    if (holder) return;
    // `cat` ends with this process's end of the pipe, so a crash drops the lock.
    const child = spawn(
      "systemd-inhibit",
      [
        "--no-ask-password",
        "--what=sleep",
        "--mode=block",
        "--who=dsh",
        "--why=dsh is working",
        "cat",
      ],
      { stdio: ["pipe", "ignore", "ignore"] },
    );
    child.on("error", () => {});
    child.stdin.on("error", () => {});
    holder = child;
  }

  function release() {
    holder?.stdin?.end();
    holder = undefined;
  }

  function track(key: string, active: boolean) {
    if (active) work.add(key);
    else work.delete(key);
    if (work.size > 0) acquire();
    else release();
  }

  ctx.on("agent/status", ({ agent, status }) =>
    track(`agent:${agent.id}`, status === "running"),
  );
  ctx.on("agent/disposed", ({ agent }) => track(`agent:${agent.id}`, false));
  ctx.on("session/event", (_session, event) => {
    if (event.type === "job/registered") track(`job:${event.data.jobId}`, true);
    if (event.type === "job/settled") track(`job:${event.data.jobId}`, false);
  });
  ctx.effect(() => release);
}
