#!/usr/bin/env node
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae
// Adapts Command Code's PreToolUse payload to cc-safety-net's Claude Code dialect.
const { spawnSync } = require("node:child_process");
const { readFileSync } = require("node:fs");

const TOOL_NAMES = {
  shell_command: "Bash",
  monitor_command: "Monitor",
  powershell: "PowerShell",
};
const PERMISSION_MODES = {
  default: "default",
  "auto-accept": "acceptEdits",
  plan: "plan",
  bypass: "bypassPermissions",
  "dont-ask": "dontAsk",
};

function shQuote(value) {
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

let payload;
try {
  payload = JSON.parse(readFileSync(0, "utf8"));
} catch {
  process.exit(0);
}

const toolName = TOOL_NAMES[payload?.tool_name];
if (!toolName) process.exit(0);

const toolInput = payload.tool_input ?? {};
const command =
  typeof toolInput.command === "string"
    ? [
        toolInput.command,
        ...(Array.isArray(toolInput.args)
          ? toolInput.args.map((arg) => shQuote(String(arg)))
          : []),
      ].join(" ")
    : undefined;

const claudePayload = {
  hook_event_name: "PreToolUse",
  session_id: payload.session_id,
  transcript_path: payload.transcript_path,
  cwd: payload.cwd,
  permission_mode: PERMISSION_MODES[payload.permission_mode] ?? "default",
  tool_name: toolName,
  tool_input: { ...toolInput, ...(command === undefined ? {} : { command }) },
};

const result = spawnSync(
  process.env.CC_SAFETY_NET_BIN || "cc-safety-net",
  ["hook", "--coding-cli"],
  {
    input: JSON.stringify(claudePayload),
    cwd:
      typeof payload.cwd === "string" && payload.cwd !== ""
        ? payload.cwd
        : undefined,
    encoding: "utf8",
    timeout: 10_000,
    maxBuffer: 4 * 1024 * 1024,
  },
);

if (result.error) {
  process.stdout.write(
    `${JSON.stringify({ systemMessage: `CC Safety Net did not run (${result.error.message}); the command was allowed unanalysed.` })}\n`,
  );
  process.exit(0);
}
if (result.status === 2) {
  process.stderr.write(result.stderr);
  process.exit(2);
}

const stdout = (result.stdout ?? "").trim();
if (stdout === "") process.exit(0);

let parsed;
try {
  parsed = JSON.parse(stdout);
} catch {
  process.stdout.write(stdout);
  process.exit(0);
}

const specific = parsed?.hookSpecificOutput;
if (specific?.permissionDecision === "ask") {
  specific.permissionDecision = "deny";
  specific.permissionDecisionReason = `${specific.permissionDecisionReason ?? "CC Safety Net could not verify this command"}\n\nCommand Code cannot ask a person from a hook, so this call is denied. Ask the user to approve and run it manually.`;
}

process.stdout.write(`${JSON.stringify(parsed)}\n`);
