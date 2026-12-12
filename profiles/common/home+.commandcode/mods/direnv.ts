// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae
import { execFile } from "node:child_process";
import { isAbsolute, resolve } from "node:path";
import { promisify } from "node:util";
import type { ModApi } from "@commandcode/harness";

const execFileAsync = promisify(execFile);

const SHELL_TOOLS = new Set(["shell_command", "monitor_command"]);
const PROBE_TIMEOUT_MS = 5_000;
const MAX_PROBE_OUTPUT = 1 << 20;

interface RcState {
  allowed?: number;
  path?: string;
}

interface DirenvStatus {
  state?: { foundRC?: RcState | null; loadedRC?: RcState | null };
}

function shQuote(value: string): string {
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

function commandLine(input: Record<string, unknown>): string | undefined {
  const command = typeof input.command === "string" ? input.command : undefined;
  if (command === undefined || command === "") return undefined;
  const args = Array.isArray(input.args)
    ? input.args.map((arg) => shQuote(String(arg)))
    : [];
  return [command, ...args].join(" ");
}

function workingDirectory(
  input: Record<string, unknown>,
  fallback: string,
): string {
  const raw =
    typeof input.cwd === "string"
      ? input.cwd
      : typeof input.directory === "string"
        ? input.directory
        : "";
  if (raw === "") return fallback;
  return isAbsolute(raw) ? raw : resolve(fallback, raw);
}

/**
 * True when the command must NOT be wrapped: either the inherited environment already
 * carries the direnv state this directory needs (direnv reports the same rc as loaded and
 * found), there is no rc to load, or direnv cannot answer (missing binary, bad cwd).
 */
async function environmentIsCurrent(cwd: string): Promise<boolean> {
  let status: DirenvStatus;
  try {
    const { stdout } = await execFileAsync("direnv", ["status", "--json"], {
      cwd,
      encoding: "utf8",
      timeout: PROBE_TIMEOUT_MS,
      maxBuffer: MAX_PROBE_OUTPUT,
    });
    status = JSON.parse(stdout) as DirenvStatus;
  } catch {
    return true;
  }
  const found = status.state?.foundRC;
  if (found == null) return true;
  if (typeof found.path !== "string" || found.allowed !== 0) return false;
  return status.state?.loadedRC?.path === found.path;
}

export default function (cmd: ModApi): void {
  cmd.hooks({
    beforeToolCall: async ({ toolName, input }) => {
      if (!SHELL_TOOLS.has(toolName)) return undefined;
      const line = commandLine(input as Record<string, unknown>);
      if (line === undefined) return undefined;
      if (line === "direnv" || line.startsWith("direnv ")) return undefined;

      const cwd = workingDirectory(input as Record<string, unknown>, cmd.cwd);
      if (await environmentIsCurrent(cwd)) return undefined;

      return {
        input: {
          ...(input as Record<string, unknown>),
          command: `DIRENV_LOG_FORMAT= direnv exec ${shQuote(cwd)} /bin/sh -c ${shQuote(line)}`,
          args: [],
        },
      };
    },
  });
}
