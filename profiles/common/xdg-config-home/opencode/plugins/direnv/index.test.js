// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 MadSoftwareDev
// SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

import { afterEach, beforeEach, expect, test } from "bun:test";
import { execFile } from "node:child_process";
import { mkdir, mkdtemp, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";
import plugin from "./index";

const execFileAsync = promisify(execFile);
let root;
let baseEnv;
let hook;
let command;
let reports;

beforeEach(async () => {
  const temporary = join(tmpdir(), "opencode");
  await mkdir(temporary, { recursive: true });
  root = await realpath(await mkdtemp(join(temporary, "direnv-v2-")));
  baseEnv = { ...process.env };
  for (const key of Object.keys(baseEnv)) {
    if (key.startsWith("DIRENV_")) baseEnv[key] = undefined;
  }
  baseEnv.XDG_CONFIG_HOME = join(root, "config");
  baseEnv.XDG_DATA_HOME = join(root, "data");
  baseEnv.XDG_CACHE_HOME = join(root, "cache");
  baseEnv.DIRENV_CONFIG = join(root, "config", "direnv");
  await mkdir(baseEnv.DIRENV_CONFIG, { recursive: true });

  command = undefined;
  reports = [];
  await plugin.setup({
    location: { directory: root },
    shell: {
      async hook(name, callback) {
        expect(name).toBe("create.before");
        hook = callback;
        return { async dispose() {} };
      },
    },
    command: {
      async transform(callback) {
        callback({ add: (definition) => (command = definition) });
        return { async dispose() {} };
      },
    },
    session: {
      async synthetic(input) {
        reports.push(input);
        return {};
      },
    },
  });
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

async function project(name, contents, approved = true) {
  const directory = join(root, name);
  await mkdir(directory, { recursive: true });
  await writeFile(join(directory, ".envrc"), contents);
  if (approved) {
    await execFileAsync("direnv", ["allow", directory], { env: baseEnv });
  }
  return directory;
}

async function git(directory, args) {
  await execFileAsync(
    "git",
    [
      "-c",
      "user.name=test",
      "-c",
      "user.email=test@example.com",
      "-c",
      "commit.gpgsign=false",
      ...args,
    ],
    { cwd: directory, env: baseEnv },
  );
}

async function repository(name, contents, approved = true) {
  const directory = await project(name, contents, approved);
  await git(directory, ["init", "-q", "-b", "main"]);
  await git(directory, ["add", ".envrc"]);
  await git(directory, ["commit", "-qm", "init"]);
  return directory;
}

async function worktree(directory, name) {
  const checkout = join(root, name);
  await git(directory, ["worktree", "add", "-q", checkout]);
  return checkout;
}

async function withProcessEnv(overrides, body) {
  const saved = Object.keys(overrides).map((key) => [key, process.env[key]]);
  for (const [key, value] of Object.entries(overrides)) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
  try {
    return await body();
  } finally {
    for (const [key, value] of saved) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
}

async function environment(cwd, env = baseEnv) {
  const event = {
    cwd,
    env: { ...env },
    command: "true",
    shell: "/bin/sh",
    timeout: 120_000,
  };
  await hook(event);
  return event.env;
}

test("loads parent envrc, PATH, empty values and unsets without changing the server environment", async () => {
  const before = { ...process.env };
  const directory = await project(
    "project with spaces",
    'export OPENCODE_DIRENV_TEST="loaded value"\nexport OPENCODE_DIRENV_EMPTY=""\nunset OPENCODE_DIRENV_REMOVE\nPATH_add bin\n',
  );
  const nested = join(directory, "nested");
  await mkdir(nested);
  const env = await environment(nested, {
    ...baseEnv,
    OPENCODE_DIRENV_REMOVE: "inherited",
  });

  const { stdout } = await execFileAsync(
    process.execPath,
    ["-e", "console.log(JSON.stringify(process.env))"],
    { env },
  );
  const child = JSON.parse(stdout);
  expect(child.OPENCODE_DIRENV_TEST).toBe("loaded value");
  expect(child.OPENCODE_DIRENV_EMPTY).toBe("");
  expect(child.OPENCODE_DIRENV_REMOVE).toBeUndefined();
  expect(child.PATH.split(":")[0]).toBe(join(directory, "bin"));
  expect(process.env).toEqual(before);
});

test("isolates concurrent projects and unloads an inherited project environment", async () => {
  const first = await project(
    "first",
    "export OPENCODE_DIRENV_FIRST=first\nPATH_add bin\n",
  );
  const second = await project(
    "second",
    "export OPENCODE_DIRENV_SECOND=second\n",
  );
  const [firstEnv, secondEnv] = await Promise.all([
    environment(first),
    environment(second),
  ]);
  expect(firstEnv.OPENCODE_DIRENV_SECOND).toBeUndefined();
  expect(secondEnv.OPENCODE_DIRENV_FIRST).toBeUndefined();

  const switched = await environment(second, firstEnv);
  expect(switched.OPENCODE_DIRENV_FIRST).toBeUndefined();
  expect(switched.OPENCODE_DIRENV_SECOND).toBe("second");
  expect(switched.PATH).toBe(baseEnv.PATH);

  const unloaded = await environment(root, firstEnv);
  expect(unloaded.OPENCODE_DIRENV_FIRST).toBeUndefined();
  expect(unloaded.PATH).toBe(baseEnv.PATH);
});

test("respects approval changes and loads updated values after approval", async () => {
  const directory = await project(
    "approved",
    "export OPENCODE_DIRENV_TEST=before\n",
  );
  expect((await environment(directory)).OPENCODE_DIRENV_TEST).toBe("before");
  await writeFile(
    join(directory, ".envrc"),
    "export OPENCODE_DIRENV_TEST=after\n",
  );
  await expect(environment(directory)).rejects.toThrow("Could not load direnv");
  await execFileAsync("direnv", ["allow", directory], { env: baseEnv });
  expect((await environment(directory)).OPENCODE_DIRENV_TEST).toBe("after");
});

test("rejects unapproved and failing envrc files without exposing their output", async () => {
  const blocked = await project(
    "blocked",
    "export OPENCODE_DIRENV_TEST=blocked\n",
    false,
  );
  await expect(environment(blocked)).rejects.toThrow("direnv allow");

  const failing = await project(
    "failing",
    "echo SECRET_TEST_VALUE >&2\nexit 1\n",
  );
  try {
    await environment(failing);
    throw new Error("Expected loading to fail");
  } catch (error) {
    expect(error.message).toContain("Could not load direnv");
    expect(error.message).not.toContain("SECRET_TEST_VALUE");
  }
});

test("leaves a worktree blocked when no checkout approves its envrc", async () => {
  const directory = await repository(
    "repo",
    "export OPENCODE_DIRENV_WORKTREE=blocked\n",
    false,
  );
  const checkout = await worktree(directory, "checkout");
  await expect(environment(checkout)).rejects.toThrow("direnv allow");
});

test("approves a worktree whose envrc matches an approved checkout", async () => {
  const directory = await repository(
    "repo",
    'export OPENCODE_DIRENV_WORKTREE="loaded"\n',
  );
  const checkout = await worktree(directory, "checkout");
  expect((await environment(checkout)).OPENCODE_DIRENV_WORKTREE).toBe("loaded");
});

test("approves a nested worktree envrc at the same relative path", async () => {
  const directory = await project("repo", "export OPENCODE_DIRENV_ROOT=1\n");
  await mkdir(join(directory, "app"), { recursive: true });
  await writeFile(
    join(directory, "app", ".envrc"),
    'export OPENCODE_DIRENV_NESTED="loaded"\n',
  );
  await execFileAsync("direnv", ["allow", join(directory, "app")], {
    env: baseEnv,
  });
  await git(directory, ["init", "-q", "-b", "main"]);
  await git(directory, ["add", "."]);
  await git(directory, ["commit", "-qm", "init"]);
  const checkout = await worktree(directory, "checkout");
  expect(
    (await environment(join(checkout, "app"))).OPENCODE_DIRENV_NESTED,
  ).toBe("loaded");
});

test("keeps a worktree blocked when its envrc differs from the approved checkout", async () => {
  const directory = await repository(
    "repo",
    "export OPENCODE_DIRENV_WORKTREE=approved\n",
  );
  const checkout = await worktree(directory, "checkout");
  await writeFile(
    join(checkout, ".envrc"),
    "export OPENCODE_DIRENV_WORKTREE=changed\n",
  );
  await expect(environment(checkout)).rejects.toThrow("direnv allow");
});

test("keeps a worktree blocked when the matching checkout is denied", async () => {
  const directory = await repository(
    "repo",
    "export OPENCODE_DIRENV_WORKTREE=denied\n",
  );
  await execFileAsync("direnv", ["deny", directory], { env: baseEnv });
  const checkout = await worktree(directory, "checkout");
  await expect(environment(checkout)).rejects.toThrow("direnv allow");
});

test("approves the location's envrc from the direnv-allow command", async () => {
  await writeFile(
    join(root, ".envrc"),
    'export OPENCODE_DIRENV_COMMAND="loaded"\n',
  );
  await expect(environment(root)).rejects.toThrow("direnv allow");

  const execute = () =>
    command.execute({
      sessionID: "ses_test",
      prompt: { text: "" },
      delivery: "queue",
    });
  await withProcessEnv(baseEnv, execute);
  expect(reports.at(-1)).toMatchObject({
    description: "direnv",
    resume: false,
    text: expect.stringContaining(join(root, ".envrc")),
  });
  expect((await environment(root)).OPENCODE_DIRENV_COMMAND).toBe("loaded");

  await withProcessEnv(baseEnv, execute);
  expect(reports.at(-1).text).toContain("already approves");
});

test("leaves a clean directory's environment unchanged", async () => {
  expect(await environment(root)).toEqual(baseEnv);
});

test("resolves a relative cwd against the location directory", async () => {
  const directory = await project(
    "project",
    'export OPENCODE_DIRENV_RELATIVE="loaded"\nPATH_add bin\n',
  );
  await mkdir(join(directory, "bin"));

  const env = await environment("project");
  expect(env.OPENCODE_DIRENV_RELATIVE).toBe("loaded");
  expect(env.PATH.split(":")[0]).toBe(join(directory, "bin"));
});

test("rejects a relative cwd that is not a directory under the location directory", async () => {
  const env = { ...baseEnv };
  const event = {
    cwd: "missing",
    env,
    command: "true",
    shell: "/bin/sh",
    timeout: 120_000,
  };

  await expect(hook(event)).rejects.toThrow("is not a directory");
  expect(env).toEqual(baseEnv);
});
