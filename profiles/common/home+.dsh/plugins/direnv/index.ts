// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 MadSoftwareDev
// SPDX-FileCopyrightText: 2026-2027 KIM Hyunjae

/**
 * Run each shell command of an agent in the direnv environment of its working
 * directory. `/direnv-allow` approves a blocked `.envrc`, which the shell tool
 * cannot do because the command never starts there.
 *
 * dsh's tool hooks cannot change a command's environment, so this replaces the
 * shell executor, the extension point its docs name for that. `cordis.patch.yml`
 * disables dsh's own `bash-sandbox` row in exchange. If this plugin fails to
 * load, the agent has no shell tool.
 *
 * The persistent shell of the web PTC preset, commands on another host, and MCP
 * servers do not pass through this executor.
 *
 * direnv runs outside dsh's sandbox, because an .envrc has to reach the Nix
 * daemon and its caches. The user approves the .envrc, but not the files it
 * reads, such as flake.nix.
 */
import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { promisify } from "node:util";
import type { Context } from "@deepseek-ai/cordis";
import type { Config } from "@deepseek-ai/dsh-bash-sandbox";
import type {} from "@deepseek-ai/dsh-commands";
import type { ShellExecSpec } from "@deepseek-ai/dsh-shell";
import type {} from "@deepseek-ai/dsh-working-directory";

const execFileAsync = promisify(execFile);

const QUERY_TIMEOUT_MS = 10_000;
const MAX_OUTPUT_BYTES = 4 * 1024 * 1024;

/** The inherited names that dsh keeps from a command (`scrubbedParentEnv` in dsh-subprocess). */
const WITHHELD_NAME = /KEY|PASSWORD|SECRET|TOKEN|^DSH_/i;

/** Names that dsh sets so that output suits a model (`ENV_OVERRIDES` in dsh-bash-local). */
const TERMINAL_NAMES = ["NO_COLOR", "TERM", "PAGER", "GIT_PAGER"];

/** An undefined value removes the variable. */
export type Environment = Record<string, string | undefined>;

interface FoundEnvrc {
  /** direnv's foundRC.allowed: 0 is allowed, 1 is blocked, 2 is denied. */
  readonly allowed: number;
  readonly path: string;
}

interface RunOptions {
  /** 0 sets no limit. */
  readonly timeout?: number;
  readonly signal?: AbortSignal | undefined;
}

async function run(
  program: string,
  args: readonly string[],
  cwd: string,
  env: Environment,
  { timeout = QUERY_TIMEOUT_MS, signal }: RunOptions = {},
): Promise<string> {
  const { stdout } = await execFileAsync(program, args, {
    cwd,
    env,
    encoding: "utf8",
    timeout,
    maxBuffer: MAX_OUTPUT_BYTES,
    ...(signal && { signal }),
  });
  return stdout;
}

/** The .envrc direnv finds from `cwd`, or undefined when there is none. */
async function findEnvrc(
  cwd: string,
  env: Environment,
): Promise<FoundEnvrc | undefined> {
  const status = JSON.parse(
    await run("direnv", ["status", "--json"], cwd, env),
  );
  const found = status?.state?.foundRC;
  if (typeof found?.allowed !== "number" || typeof found.path !== "string")
    return undefined;
  return { allowed: found.allowed, path: found.path };
}

/**
 * Approve a blocked .envrc when another checkout of its repository has a
 * byte-identical one, at the same relative path, that is allowed. direnv keys
 * an approval on path and content, so every new git worktree starts blocked.
 */
async function approveFromSibling(
  cwd: string,
  env: Environment,
  signal?: AbortSignal,
): Promise<boolean> {
  const blocked = await findEnvrc(cwd, env);
  if (blocked?.allowed !== 1) return false;
  const envrc = blocked.path;
  const directory = dirname(envrc);
  const contents = await readFile(envrc);
  const root = (
    await run("git", ["rev-parse", "--show-toplevel"], directory, env)
  ).trim();
  const path = relative(root, envrc);
  if (path.startsWith("..") || isAbsolute(path)) return false;

  const listing = await run(
    "git",
    ["worktree", "list", "--porcelain"],
    root,
    env,
  );
  for (const line of listing.split("\n")) {
    if (!line.startsWith("worktree ")) continue;
    const checkout = line.slice("worktree ".length);
    if (resolve(checkout) === resolve(root)) continue;
    const candidate = join(checkout, path);
    const counterpart = await readFile(candidate).catch(() => undefined);
    if (!counterpart?.equals(contents)) continue;
    const state = await findEnvrc(dirname(candidate), env);
    if (state?.allowed !== 0 || resolve(state.path) !== resolve(candidate))
      continue;
    signal?.throwIfAborted();
    await run("direnv", ["allow", envrc], directory, env, { signal });
    return true;
  }
  return false;
}

/** The changes direnv makes to `env` in `cwd`. */
async function exportChanges(
  cwd: string,
  env: Environment,
  signal?: AbortSignal,
): Promise<Environment> {
  // No limit of its own: the first load of a Nix shell can take many minutes,
  // and a retry after a kill starts over. The caller's signal ends it.
  const stdout = await run("direnv", ["export", "json"], cwd, env, {
    timeout: 0,
    signal,
  });
  if (!stdout.trim()) return {};
  const changes = Object.entries(
    JSON.parse(stdout) as Record<string, string | null>,
  );
  return Object.fromEntries(
    changes.map(([name, value]) => [name, value ?? undefined]),
  );
}

function withhold(env: Environment): Environment {
  return Object.fromEntries(
    Object.entries(env).map(([name, value]) => [
      name,
      WITHHELD_NAME.test(name) ? undefined : value,
    ]),
  );
}

/**
 * What to change in a command's environment, which dsh derives from
 * `inherited`, so that it has the direnv environment of `cwd`.
 */
export async function loadEnvironment(
  cwd: string,
  inherited: Environment,
  signal?: AbortSignal,
): Promise<Environment> {
  try {
    // direnv must start from what the command would get. Given a withheld
    // variable, it saves the value in DIRENV_DIFF, where the command can read
    // it, and it does not report a variable that .envrc sets to the same value.
    const env = withhold(inherited);
    // When dsh was started inside a direnv environment, unload that one first.
    // direnv would report "no change" for the same directory, although dsh
    // withholds some of the variables it had set.
    const unload = env.DIRENV_DIFF
      ? withhold(await exportChanges("/", env, signal))
      : {};
    const base = { ...env, ...unload };
    const load = () => exportChanges(cwd, base, signal);
    const changes = await load().catch(async (error) => {
      signal?.throwIfAborted();
      if (!(await approveFromSibling(cwd, base, signal))) throw error;
      return load();
    });
    const result = { ...unload, ...changes };
    for (const name of TERMINAL_NAMES) delete result[name];
    return result;
  } catch {
    signal?.throwIfAborted();
    // Without the cause: direnv's output can hold secrets that .envrc printed.
    throw new Error(
      `Could not load direnv in ${cwd}. Check that direnv is on PATH and run ` +
        "`direnv status` there. If the .envrc needs approval, ask the user to " +
        `review it and run: /direnv-allow ${cwd}`,
    );
  }
}

/** Approve the .envrc found from `cwd` and say what happened. */
export async function allow(cwd: string, env: Environment): Promise<string> {
  const found = await findEnvrc(cwd, env);
  if (!found) return `No .envrc found from ${cwd}.`;
  if (found.allowed === 0) return `${found.path} is already approved.`;
  await run("direnv", ["allow", found.path], cwd, env);
  return `Approved ${found.path}.`;
}

export const name = "direnv";

/**
 * `executor` is the path of `@deepseek-ai/dsh-bash-sandbox`: a plugin outside
 * a dsh profile cannot import dsh's packages by name.
 */
export async function apply(
  ctx: Context,
  { executor, ...config }: Config & { executor: string },
) {
  const { SandboxBashExecutor } = (await import(
    executor
  )) as typeof import("@deepseek-ai/dsh-bash-sandbox");

  class DirenvBashExecutor extends SandboxBashExecutor {
    override async execute(spec: ShellExecSpec) {
      // Set for an agent's command, and for what dsh runs on its behalf.
      if (!spec.dshEnv) return super.execute(spec);
      const signals = [
        ...(spec.signal ? [spec.signal] : []),
        ...(spec.onExpiry === "kill"
          ? [AbortSignal.timeout(spec.timeoutMs)]
          : []),
      ];
      const changes = await loadEnvironment(
        spec.workdir,
        process.env,
        AbortSignal.any(signals),
      );
      // The type has no undefined, but the spawn spec that receives this map
      // defines it as "remove the variable".
      const env = { ...changes, ...spec.env } as Record<string, string>;
      return super.execute({ ...spec, env });
    }
  }

  ctx.inject(["commands", "workingDirectory"], (ctx) => {
    ctx.commands.register({
      name: "direnv-allow",
      description: "Approve the .envrc of a directory",
      input: { hint: "[directory]" },
      handler: async ({ agent, rawInput }) => {
        const cwd = ctx.workingDirectory.get(agent.session);
        return {
          kind: "success",
          text: await allow(resolve(cwd, rawInput.trim()), process.env),
        };
      },
    });
  });

  await ctx.plugin(DirenvBashExecutor, config);
}
