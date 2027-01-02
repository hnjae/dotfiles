// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { describe, expect, test } from "bun:test";
import {
  basename,
  clip,
  compactNumber,
  describeTool,
  firstLine,
  formatDuration,
} from "./format";

describe("compactNumber", () => {
  test("keeps values below one thousand", () => {
    expect(compactNumber(0)).toBe("0");
    expect(compactNumber(999)).toBe("999");
  });

  test("uses one decimal for small thousands and millions", () => {
    expect(compactNumber(1_200)).toBe("1.2k");
    expect(compactNumber(12_345)).toBe("12.3k");
    expect(compactNumber(123_456)).toBe("123k");
    expect(compactNumber(1_200_000)).toBe("1.2m");
  });
});

describe("formatDuration", () => {
  test("uses seconds below one minute", () => {
    expect(formatDuration(0)).toBe("0s");
    expect(formatDuration(12_900)).toBe("12s");
  });

  test("uses minutes and hours", () => {
    expect(formatDuration(60_000)).toBe("1m");
    expect(formatDuration(63_000)).toBe("1m 3s");
    expect(formatDuration(3_600_000)).toBe("1h");
    expect(formatDuration(3_960_000)).toBe("1h 6m");
  });
});

describe("text helpers", () => {
  test("takes the first non-empty line of a command", () => {
    expect(firstLine("npm test\n--watch")).toBe("npm test");
    expect(firstLine("\n  ls  \n")).toBe("");
  });

  test("takes the basename of either separator", () => {
    expect(basename("/a/b/c.ts")).toBe("c.ts");
    expect(basename("C:\\a\\b\\c.ts")).toBe("c.ts");
    expect(basename("/a/b/")).toBe("b");
  });

  test("clips long text with an ellipsis", () => {
    expect(clip("  a   b  ")).toBe("a b");
    expect(clip("x".repeat(80), 10)).toBe(`${"x".repeat(9)}…`);
  });
});

describe("describeTool", () => {
  test("names file tools by basename", () => {
    expect(describeTool("read", { path: "/repo/src/app.ts" })).toBe(
      "Reading app.ts",
    );
    expect(describeTool("edit", { path: "/repo/src/app.ts" })).toBe(
      "Editing app.ts",
    );
    expect(describeTool("write", { path: "/repo/src/app.ts" })).toBe(
      "Writing app.ts",
    );
  });

  test("names search and shell tools by their argument", () => {
    expect(describeTool("grep", { pattern: "TODO" })).toBe(
      "Searching for TODO",
    );
    expect(describeTool("shell", { command: "npm test\n--watch" })).toBe(
      "Running npm test",
    );
  });

  test("falls back to the tool name", () => {
    expect(describeTool("mcp_custom", {})).toBe("Running mcp_custom");
    expect(describeTool("read", undefined)).toBe("Reading a file");
  });
});
