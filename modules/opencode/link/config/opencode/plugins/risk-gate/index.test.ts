// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { afterAll, beforeAll, expect, mock, spyOn, test } from "bun:test";
import { mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

// The host provides these packages at runtime; the reviewed paths need neither.
mock.module("./rpc", () => ({ RiskGate: {} }));
process.env.XDG_CONFIG_HOME = join(
  import.meta.dir,
  "../../../../../../risk-gate/link/config",
);
const { default: plugin, needsReview } = await import("./index");

let cwd: string;
beforeAll(() => {
  cwd = mkdtempSync(join(tmpdir(), "risk-gate-"));
  symlinkSync("/etc", join(cwd, "outside"));
});
afterAll(() => rmSync(cwd, { recursive: true }));

const patch = (...lines: string[]) => ({
  patchText: ["*** Begin Patch", ...lines, "*** End Patch"].join("\n"),
});

test("ordinary project edits and reads are not reviewed", () => {
  expect(needsReview("read", { path: "/etc/hosts" }, cwd)).toBe(false);
  expect(needsReview("write", { path: "src/a.ts" }, cwd)).toBe(false);
  expect(needsReview("edit", { path: join(cwd, "a.ts") }, cwd)).toBe(false);
  expect(needsReview("patch", patch("*** Add File: a.ts", "+x"), cwd)).toBe(
    false,
  );
});

test.each([
  ".envrc",
  ".git/hooks/pre-commit",
  "../a.ts",
  "~/a.ts",
  "/etc/hosts",
  "outside/hosts",
  "box:/etc/hosts",
])("an edit of %s is reviewed", (path) => {
  expect(needsReview("write", { path }, cwd)).toBe(true);
});

test("one protected file makes the whole patch reviewed", () => {
  for (const line of ["*** Delete File: .envrc", "*** Move to: ../b.ts"])
    expect(
      needsReview("patch", patch("*** Update File: a.ts", line), cwd),
    ).toBe(true);
});

test("a patch that names no file is reviewed", () => {
  expect(needsReview("patch", patch(), cwd)).toBe(true);
});

test("the risk gate's own files are reviewed", () => {
  for (const name of [
    "codex-risk-gate",
    "risk-gate-state",
    "risk-gate.ts",
    "risk_gate.lua",
  ])
    expect(needsReview("write", { path: `src/${name}` }, cwd)).toBe(true);
});

test("every edit is reviewed when the agent runs in a protected directory", () => {
  expect(needsReview("write", { path: "a.ts" }, join(cwd, "risk-gate"))).toBe(
    true,
  );
});

test("edits in the home directory and any other tool are reviewed", () => {
  expect(needsReview("write", { path: "a.ts" }, homedir())).toBe(true);
  expect(needsReview("shell", { command: "ls" }, cwd)).toBe(true);
  expect(needsReview("some_mcp_tool", {}, cwd)).toBe(true);
});

test("a question that nobody answers denies the call", async () => {
  const timeout = spyOn(AbortSignal, "timeout").mockImplementation(() => {
    const controller = new AbortController();
    setTimeout(() => controller.abort(), 1);
    return controller.signal;
  });
  type Hook = (event: unknown) => Promise<void>;
  let before: Hook | undefined;
  type Request = { id: string; metadata: unknown };
  const pending: (Request & { reject: (error: Error) => void })[] = [];
  await plugin.setup({
    rpc: { register: async () => ({}) },
    session: { get: async () => ({ location: { directory: cwd } }) },
    tool: {
      hook: async (_: string, hook: Hook) => {
        before = hook;
      },
    },
    permission: {
      hook: async () => {},
      assert: ({ metadata }: Request) =>
        new Promise((_, reject) =>
          pending.push({ id: `per_${pending.length}`, metadata, reject }),
        ),
      list: async () => pending,
      reply: async (reply: { requestID: string; message: string }) =>
        pending
          .find(({ id }) => id === reply.requestID)
          ?.reject(new Error(reply.message)),
    },
  } as never);
  const call = before?.({
    sessionID: "ses_root",
    tool: "shell",
    // Too long for a review, so the question comes without a model.
    input: { command: "x".repeat(100_000) },
  });
  await expect(call).rejects.toThrow();
  timeout.mockRestore();
});
