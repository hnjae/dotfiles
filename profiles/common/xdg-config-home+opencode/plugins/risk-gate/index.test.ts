// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { afterAll, beforeAll, expect, mock, test } from "bun:test";
import { mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

// The host provides these packages at runtime; the reviewed paths need neither.
mock.module("./rpc", () => ({ RiskGate: {} }));
process.env.XDG_CONFIG_HOME = join(import.meta.dir, "../../../xdg-config-home");
const { needsReview } = await import("./index");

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
