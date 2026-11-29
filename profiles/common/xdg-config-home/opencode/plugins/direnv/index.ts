// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 MadSoftwareDev
// SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";
import { execFile } from "node:child_process";
import { statSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

function isDirectory(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

export default {
  id: "direnv",
  async setup(ctx) {
    await ctx.shell.hook("create.before", async (event) => {
      // TEMP (2026-11-29, OpenCode 2.4.2): shell.create.before receives a
      // relative workdir unresolved, so resolve it against the location
      // directory. Remove this fallback once OpenCode passes an absolute cwd
      // here; a shell command with a relative workdir is the check.
      let cwd = event.cwd;
      if (!isAbsolute(cwd)) {
        cwd = resolve(ctx.location.directory, cwd);
        if (!isDirectory(cwd)) {
          throw new Error(
            `Cannot load direnv for the relative working directory "${event.cwd}": ${cwd} is not a directory. ` +
              "Set the shell tool's workdir to an absolute path.",
          );
        }
      }

      let stdout: string;
      try {
        ({ stdout } = await execFileAsync("direnv", ["export", "json"], {
          cwd,
          env: { ...process.env, ...event.env },
          encoding: "utf8",
          timeout: 60_000,
          maxBuffer: 4 * 1024 * 1024,
        }));
      } catch {
        // direnv's output can contain secrets printed by .envrc; keep it out of logs.
        throw new Error(
          `Could not load direnv in ${event.cwd}. Check that direnv is on PATH and run ` +
            "`direnv status` there; use `direnv allow` if the environment needs approval.",
        );
      }

      // direnv emits no output when the inherited environment is already current.
      if (!stdout.trim()) return;

      let changes: unknown;
      try {
        changes = JSON.parse(stdout);
      } catch {
        throw new Error("direnv returned invalid JSON.");
      }
      if (
        typeof changes !== "object" ||
        changes === null ||
        Array.isArray(changes)
      ) {
        throw new Error("direnv returned an invalid environment diff.");
      }

      const entries = Object.entries(changes as Record<string, unknown>);
      for (const [, value] of entries) {
        if (value !== null && typeof value !== "string") {
          throw new Error("direnv returned an invalid environment value.");
        }
      }

      for (const [key, value] of entries) {
        // Keep an explicit undefined override so unsets also mask the server's env.
        Object.defineProperty(event.env, key, {
          value: value === null ? undefined : value,
          enumerable: true,
          configurable: true,
          writable: true,
        });
      }
    });
  },
} satisfies Plugin.Plugin;
