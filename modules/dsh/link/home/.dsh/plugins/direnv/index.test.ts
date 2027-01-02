// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 MadSoftwareDev
// SPDX-FileCopyrightText: 2026-2027 KIM Hyunjae

import { afterEach, beforeEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { allow, type Environment, loadEnvironment } from "./index";

let root: string;
let env: Environment;

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "dsh-direnv-")));
  env = Object.fromEntries(
    Object.entries(process.env).filter(([name]) => !name.startsWith("DIRENV_")),
  );
  // A separate approval store.
  env.XDG_DATA_HOME = join(root, "data");
  env.XDG_CACHE_HOME = join(root, "cache");
  env.DIRENV_CONFIG = join(root, "config");
});
afterEach(() => rmSync(root, { recursive: true, force: true }));

function run(program: string, args: string[], cwd: string) {
  execFileSync(program, args, { cwd, env, stdio: "ignore" });
}

function project(name: string, envrc: string, approved = true) {
  const directory = join(root, name);
  mkdirSync(directory, { recursive: true });
  writeFileSync(join(directory, ".envrc"), envrc);
  if (approved) run("direnv", ["allow", directory], root);
  return directory;
}

function worktreeOf(directory: string) {
  const git = (...args: string[]) =>
    run(
      "git",
      [
        ...["-c", "user.name=t", "-c", "user.email=t@example.com"],
        ...["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"],
        ...args,
      ],
      directory,
    );
  git("init", "-q");
  git("add", ".envrc");
  git("commit", "-qm", "init");
  const checkout = join(root, "worktree");
  git("worktree", "add", "-q", checkout);
  return checkout;
}

test("applies the .envrc of a parent directory, removals included", async () => {
  const directory = project(
    "parent",
    'export DV_SET=loaded\nexport DV_EMPTY=""\nunset DV_GONE\nPATH_add bin\n',
  );
  const nested = join(directory, "nested");
  mkdirSync(nested);
  const changes = await loadEnvironment(nested, { ...env, DV_GONE: "x" });
  expect(changes).toMatchObject({ DV_SET: "loaded", DV_EMPTY: "" });
  expect("DV_GONE" in changes && changes.DV_GONE === undefined).toBe(true);
  expect(changes.PATH?.startsWith(`${join(directory, "bin")}:`)).toBe(true);
});

test("changes nothing without an .envrc", async () => {
  expect(await loadEnvironment(root, env)).toEqual({});
});

test("a blocked .envrc fails until it is allowed", async () => {
  const directory = project("blocked", "export DV_SET=x\n", false);
  await expect(loadEnvironment(directory, env)).rejects.toThrow();
  await allow(directory, env);
  expect(await loadEnvironment(directory, env)).toMatchObject({ DV_SET: "x" });
});

test("a failing .envrc does not leak its output", async () => {
  const directory = project("failing", "echo hunter2 >&2\nexit 1\n");
  const error = await loadEnvironment(directory, env).catch((e) => e);
  expect(error).toBeInstanceOf(Error);
  expect(Bun.inspect(error)).not.toContain("hunter2");
});

test("an aborted call rejects with the reason of its signal", async () => {
  const directory = project("slow", "sleep 30\n");
  const reason = new Error("cancelled");
  const controller = new AbortController();
  const result = loadEnvironment(directory, env, controller.signal);
  setTimeout(() => controller.abort(reason), 100);
  await expect(result).rejects.toBe(reason);
});

test("returns every variable when dsh was started in the same environment", async () => {
  const directory = project(
    "same",
    "export DV_API_KEY=mine\nexport DV_SET=x\n",
  );
  const started = { ...env, ...(await loadEnvironment(directory, env)) };
  expect(await loadEnvironment(directory, started)).toMatchObject({
    DV_API_KEY: "mine",
    DV_SET: "x",
  });
});

test("unloads the environment dsh was started in", async () => {
  const directory = project(
    "other",
    "export DV_SET=project\nexport DV_NEW=x\n",
  );
  const shell = { ...env, DV_SET: "user" };
  const started = { ...shell, ...(await loadEnvironment(directory, shell)) };
  const changes = await loadEnvironment(root, started);
  expect(changes.DV_SET).toBe("user");
  expect("DV_NEW" in changes && changes.DV_NEW === undefined).toBe(true);
});

test("an inherited secret does not reach the command through direnv", async () => {
  const directory = project("secret", "export DV_API_KEY=project\n");
  const shell: Environment = { ...env, DV_API_KEY: "user" };
  // What direnv alone exports there, as the shell that starts dsh has it.
  const exported = JSON.parse(
    execFileSync("direnv", ["export", "json"], {
      cwd: directory,
      env: shell,
      stdio: ["ignore", "pipe", "ignore"],
    }).toString(),
  );
  for (const inherited of [shell, { ...shell, ...exported }])
    for (const cwd of [directory, root]) {
      const changes = await loadEnvironment(cwd, inherited);
      const command = { ...env, ...changes };
      expect(command.DV_API_KEY).not.toBe("user");
      // Unloading restores the values that DIRENV_DIFF holds.
      const unloaded = execFileSync("direnv", ["export", "json"], {
        cwd: root,
        env: command,
        stdio: ["ignore", "pipe", "ignore"],
      }).toString();
      expect(unloaded).not.toContain('"user"');
    }
});

test("returns a secret that .envrc sets to its inherited value", async () => {
  const directory = project("equal", "export DV_API_KEY=mine\n");
  const inherited = { ...env, DV_API_KEY: "mine" };
  expect(await loadEnvironment(directory, inherited)).toMatchObject({
    DV_API_KEY: "mine",
  });
});

test("leaves the terminal variables to dsh", async () => {
  const directory = project("pager", "export PAGER=less\nunset NO_COLOR\n");
  const changes = await loadEnvironment(directory, { ...env, NO_COLOR: "1" });
  expect(changes).not.toContainAnyKeys(["PAGER", "NO_COLOR"]);
});

test("a worktree inherits the approval of an identical .envrc", async () => {
  const checkout = worktreeOf(project("main", "export DV_SET=x\n"));
  expect(await loadEnvironment(checkout, env)).toMatchObject({ DV_SET: "x" });
});

test("a worktree stays blocked when its .envrc differs or the other is not allowed", async () => {
  const main = project("main", "export DV_SET=x\n");
  const checkout = worktreeOf(main);
  const original = readFileSync(join(checkout, ".envrc"));
  writeFileSync(join(checkout, ".envrc"), "export DV_SET=y\n");
  await expect(loadEnvironment(checkout, env)).rejects.toThrow();

  writeFileSync(join(checkout, ".envrc"), original);
  run("direnv", ["deny", main], root);
  await expect(loadEnvironment(checkout, env)).rejects.toThrow();
});

test("a cancelled call does not approve a worktree", async () => {
  const checkout = worktreeOf(project("main", "export DV_SET=x\n"));
  const signal = AbortSignal.abort(new Error("cancelled"));
  await expect(loadEnvironment(checkout, env, signal)).rejects.toThrow();
  const status = execFileSync("direnv", ["status", "--json"], {
    cwd: checkout,
    env,
  });
  expect(JSON.parse(status.toString()).state.foundRC.allowed).toBe(1);
});
