// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 MadSoftwareDev
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";
import { execFile } from "node:child_process";
import { statSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

// The first load of a Nix shell can take many minutes, and with a short limit every command there fails until the shell
// is built. The hook gets no cancellation signal, so this limit is all that ends an .envrc that hangs.
const EXPORT_TIMEOUT = 30 * 60_000;
const QUERY_TIMEOUT = 10_000;
const MAX_OUTPUT = 4 * 1024 * 1024;
// Approve a blocked .envrc when another checkout of the same repository allows a byte-identical file at the same
// relative path. Set to false to require an explicit `direnv allow` in every worktree.
const WORKTREE_ALLOW = true;

type Environment = Record<string, string | undefined>;

interface AllowState {
  /** direnv's foundRC.allowed: 0 is allowed, 1 is blocked, 2 is denied. */
  readonly allowed: number;
  readonly path: string;
}

function isDirectory(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

async function run(
  executable: string,
  args: readonly string[],
  cwd: string,
  env: Environment,
  timeout: number,
): Promise<string> {
  const { stdout } = await execFileAsync(executable, args, {
    cwd,
    env,
    encoding: "utf8",
    timeout,
    maxBuffer: MAX_OUTPUT,
  });
  return stdout;
}

/** The .envrc direnv finds from `cwd` and whether it is allowed, blocked or denied. */
async function allowState(
  cwd: string,
  env: Environment,
): Promise<AllowState | undefined> {
  let stdout: string;
  try {
    stdout = await run("direnv", ["status", "--json"], cwd, env, QUERY_TIMEOUT);
  } catch {
    return undefined;
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(stdout);
  } catch {
    return undefined;
  }
  if (
    !isRecord(parsed) ||
    !isRecord(parsed.state) ||
    !isRecord(parsed.state.foundRC)
  )
    return undefined;
  const found = parsed.state.foundRC;
  if (typeof found.allowed !== "number" || typeof found.path !== "string")
    return undefined;
  return { allowed: found.allowed, path: found.path };
}

/**
 * Approves `envrc` when another checkout of its repository has a byte-identical .envrc that is already allowed.
 * direnv keys an approval on the path and content, so a git worktree starts blocked even when its .envrc came from
 * the same approved commit.
 */
async function approveFromSibling(
  envrc: string,
  env: Environment,
): Promise<boolean> {
  const contents = await readFile(envrc).catch(() => undefined);
  if (contents === undefined) return false;
  const directory = dirname(envrc);
  const root = await run(
    "git",
    ["rev-parse", "--show-toplevel"],
    directory,
    env,
    QUERY_TIMEOUT,
  )
    .then((stdout) => stdout.trim())
    .catch(() => undefined);
  if (root === undefined) return false;
  const listing = await run(
    "git",
    ["worktree", "list", "--porcelain"],
    root,
    env,
    QUERY_TIMEOUT,
  ).catch(() => undefined);
  if (listing === undefined) return false;
  // Only the same relative path counts: an identical .envrc elsewhere in the repository is a different file.
  const sibling = relative(root, envrc);
  if (!sibling || sibling.startsWith("..") || isAbsolute(sibling)) return false;
  for (const line of listing.split("\n")) {
    if (!line.startsWith("worktree ")) continue;
    const checkout = line.slice("worktree ".length);
    if (resolve(checkout) === resolve(root)) continue;
    const candidate = join(checkout, sibling);
    const counterpart = await readFile(candidate).catch(() => undefined);
    if (counterpart === undefined || !counterpart.equals(contents)) continue;
    const state = await allowState(dirname(candidate), env);
    if (state?.allowed !== 0 || resolve(state.path) !== resolve(candidate))
      continue;
    return run("direnv", ["allow", envrc], directory, env, QUERY_TIMEOUT).then(
      () => true,
      () => false,
    );
  }
  return false;
}

function loadError(cwd: string): Error {
  return new Error(
    `Could not load direnv in ${cwd}. Check that direnv is on PATH and run ` +
      "`direnv status` there; use `direnv allow` if the environment needs approval.",
  );
}

export default {
  id: "direnv",
  async setup(ctx) {
    const approve = async (cwd: string, env: Environment): Promise<boolean> => {
      if (!WORKTREE_ALLOW) return false;
      const blocked = await allowState(cwd, env);
      if (blocked?.allowed !== 1) return false;
      return approveFromSibling(blocked.path, env);
    };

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

      const env = { ...process.env, ...event.env };
      const loadExport = () =>
        run("direnv", ["export", "json"], cwd, env, EXPORT_TIMEOUT);
      const stdout = await loadExport().catch(async () => {
        // direnv's output can contain secrets printed by .envrc; keep it out of logs.
        if (!(await approve(cwd, env))) throw loadError(cwd);
        return loadExport().catch(() => {
          throw loadError(cwd);
        });
      });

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

    await ctx.command.transform((editor) => {
      editor.add({
        name: "direnv-allow",
        description: "Approve the .envrc direnv finds in this directory.",
        async execute({ sessionID, delivery }) {
          const cwd = ctx.location.directory;
          const env: Environment = { ...process.env };
          const report = (text: string) =>
            ctx.session.synthetic({
              sessionID,
              text,
              description: "direnv",
              delivery,
              resume: false,
            });
          const state = await allowState(cwd, env);
          if (state === undefined) {
            await report(`No direnv environment found in ${cwd}.`);
            return;
          }
          if (state.allowed === 0) {
            await report(`direnv already approves ${state.path}.`);
            return;
          }
          await run("direnv", ["allow", state.path], cwd, env, QUERY_TIMEOUT);
          await report(`Approved ${state.path} for direnv.`);
        },
      });
    });
  },
} satisfies Plugin.Plugin;
