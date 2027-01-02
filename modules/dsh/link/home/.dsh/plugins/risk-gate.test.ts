// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { afterAll, beforeAll, expect, spyOn, test } from "bun:test";
import { mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

process.env.XDG_CONFIG_HOME = join(
  import.meta.dir,
  "../../../../../risk-gate/link/config",
);
const { apply, needsReview } = await import("./risk-gate");

let cwd: string;
beforeAll(() => {
  cwd = mkdtempSync(join(tmpdir(), "risk-gate-"));
  symlinkSync("/etc", join(cwd, "outside"));
});
afterAll(() => rmSync(cwd, { recursive: true }));

const patch = (...lines: string[]) => ({
  input: ["*** Begin Patch", ...lines, "*** End Patch"].join("\n"),
});

test("ordinary project edits and reads are not reviewed", () => {
  expect(needsReview("read", { file_path: "/etc/hosts" }, cwd)).toBe(false);
  expect(needsReview("write", { file_path: "src/a.ts" }, cwd)).toBe(false);
  expect(needsReview("edit", { file_path: join(cwd, "a.ts") }, cwd)).toBe(
    false,
  );
  expect(
    needsReview("apply_patch", patch("*** Add File: a.ts", "+x"), cwd),
  ).toBe(false);
});

test.each([
  ".envrc",
  ".git/hooks/pre-commit",
  "../a.ts",
  "~/a.ts",
  "/etc/hosts",
  "outside/hosts",
])("an edit of %s is reviewed", (file_path) => {
  expect(needsReview("write", { file_path }, cwd)).toBe(true);
});

test("one protected file makes the whole patch reviewed", () => {
  for (const line of ["*** Delete File: .envrc", "*** Move to: ../b.ts"])
    expect(
      needsReview("apply_patch", patch("*** Update File: a.ts", line), cwd),
    ).toBe(true);
});

test("a patch that names no file is reviewed", () => {
  expect(needsReview("apply_patch", patch(), cwd)).toBe(true);
});

test("the risk gate's own files are reviewed", () => {
  for (const name of [
    "codex-risk-gate",
    "risk-gate-state",
    "risk-gate.ts",
    "risk_gate.lua",
  ])
    expect(needsReview("write", { file_path: `src/${name}` }, cwd)).toBe(true);
});

test("every edit is reviewed when the agent runs in a protected directory", () => {
  expect(
    needsReview("write", { file_path: "a.ts" }, join(cwd, "risk-gate")),
  ).toBe(true);
});

test("edits in the home directory and any other tool are reviewed", () => {
  expect(needsReview("write", { file_path: "a.ts" }, homedir())).toBe(true);
  expect(needsReview("bash", { command: "ls" }, cwd)).toBe(true);
  expect(needsReview("some_mcp_tool", {}, cwd)).toBe(true);
});

test("a question that nobody answers denies the call", async () => {
  const timeout = spyOn(AbortSignal, "timeout").mockImplementation(() => {
    const controller = new AbortController();
    setTimeout(() => controller.abort(), 1);
    return controller.signal;
  });
  type Listener = (exec: unknown, next: () => unknown) => Promise<unknown>;
  let execute: Listener | undefined;
  const ask = ({ signal }: { signal: AbortSignal }) =>
    new Promise((_, reject) =>
      signal.addEventListener("abort", () => reject({ code: "ASK_ABORTED" })),
    );
  apply({
    on: (_: string, listener: Listener) => {
      execute = listener;
    },
    inject: () => {},
    get: () => ({ ask }),
    workingDirectory: { get: () => cwd },
  } as never);
  let ran = false;
  const call = execute?.(
    {
      name: "bash",
      // Too long for a review, so the question comes without a model.
      arguments: { command: "x".repeat(100_000) },
      signal: new AbortController().signal,
      agent: { id: "root", session: { header: {} } },
    },
    () => {
      ran = true;
    },
  );
  await expect(call).rejects.toThrow();
  expect(ran).toBe(false);
  timeout.mockRestore();
});
