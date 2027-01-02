// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * Have a decision model review each tool call before it runs, and ask the user
 * about the risky ones. `/risk-gate` turns it on and off; dsh's web shortcuts
 * accept no Tab binding on Linux.
 *
 * cc-safety-net blocks known commands by rule; this covers what no rule names.
 * The rules, limits, and threshold are in `$XDG_CONFIG_HOME/risk-gate/`, which
 * pi, OpenCode, and maki read too.
 *
 * dsh ships its own Auto review, which cannot be the default for new sessions
 * and fixes both its rules and its model.
 *
 * An error thrown from the hook rejects the call, so nothing here fails open.
 */
import { execFile } from "node:child_process";
import { readFileSync, realpathSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { homedir } from "node:os";
import { basename, dirname, join, relative, resolve, sep } from "node:path";
import type { Context } from "@deepseek-ai/cordis";
import type { Agent } from "@deepseek-ai/dsh-agent";
import type {} from "@deepseek-ai/dsh-commands";
import type { SessionEvent } from "@deepseek-ai/dsh-session";
import type { ToolDispatchExecution } from "@deepseek-ai/dsh-tools";
import type {} from "@deepseek-ai/dsh-tool-registry-ptc";
import type {} from "@deepseek-ai/dsh-user-questions";
import type {} from "@deepseek-ai/dsh-working-directory";

const CONFIG_HOME = process.env.XDG_CONFIG_HOME || join(homedir(), ".config");
const KEY_FILE = join(CONFIG_HOME, "secrets/litellm/api-keys/coding-agents");
const STATE_PROGRAM = join(
  homedir(),
  ".local/libexec/dotfiles/risk-gate/risk-gate-state",
);
const MAX_SHOWN_CHARS = 2_000;
/** An unanswered question must not stall an overnight run. Not in the policy, which can be unusable. */
const ANSWER_TIMEOUT_MS = 10 * 60_000;

const ALLOW = "Allow once";
const DENY = "Deny";

/** Tools that change nothing outside the session; cc-safety-net guards the paths they read. */
const UNREVIEWED_TOOLS = new Set([
  "ask_user_question",
  "exit_plan_mode",
  "get_goal",
  "glob",
  "grep",
  "job_kill",
  "job_list",
  "job_output",
  "list_agents",
  "list_mcp_resource_templates",
  "list_mcp_resources",
  "list_subagent_models",
  "present",
  "read",
  "read_image",
  "read_mcp_resource",
  "skill",
  "todo_write",
  "wait_agent",
]);

type Policy = {
  base_url: string;
  model: string;
  timeout_ms: number;
  risk_threshold: number;
  deny_threshold: number;
  block_threshold: number;
  block_rules: string[];
  max_action_chars: number;
  max_earlier_calls: number;
  max_earlier_call_chars: number;
  rule_question: string;
  rules: { value: string; description: string }[];
  always_review_directories: string[];
  always_review_files: string[];
  instructions: string;
};

/**
 * The policy every agent shares, or why it cannot be used; every call then goes
 * to the user. Read once, so an agent that edits it does not loosen its own gate.
 */
const POLICY: Policy | string = (() => {
  try {
    const read = (name: string) =>
      readFileSync(join(CONFIG_HOME, "risk-gate", name), "utf8");
    const policy: Omit<Policy, "instructions"> = JSON.parse(
      read("policy.json"),
    );
    const [before, after] = read("instructions.md").trim().split("{{rules}}");
    if (after === undefined)
      throw new Error("instructions.md has no {{rules}}");
    const rules = policy.rules.map(({ description }) => `- ${description}`);
    return {
      ...policy,
      block_rules: [...policy.block_rules],
      always_review_directories: [...policy.always_review_directories],
      always_review_files: [...policy.always_review_files],
      instructions: before + rules.join("\n") + after,
    };
  } catch (error) {
    return `no usable policy: ${error instanceof Error ? error.message : error}`;
  }
})();

type Arguments = Record<string, unknown>;

/** Root sessions with the gate off. */
const off = new Set<string>();

/** Resolve symlinks in the part of the path that exists. */
function realPath(path: string): string {
  try {
    return realpathSync(path);
  } catch {
    const parent = dirname(path);
    return parent === path ? path : join(realPath(parent), basename(path));
  }
}

/** Whether the agent may edit the file unreviewed. */
function isOrdinaryProjectFile(path: string, cwd: string): boolean {
  if (typeof POLICY === "string") return false;
  const { always_review_directories, always_review_files } = POLICY;
  // `<machine>:/path` is a file on another machine.
  if (/^[^/]+:[/~]/.test(path)) return false;
  const root = realPath(cwd);
  if (root === realPath(homedir())) return false;
  const target = resolve(cwd, path.replace(/^~(?=\/|$)/, homedir()));
  const parts = relative(root, realPath(target)).split(sep);
  return (
    parts[0] !== ".." &&
    ![...root.split(sep), ...parts].some((part) =>
      always_review_directories.includes(part),
    ) &&
    !always_review_files.includes(parts.at(-1) ?? "")
  );
}

/** The files an editing call names, or undefined when the call is not such an edit. */
function editedFiles(tool: string, args: Arguments): string[] | undefined {
  const { file_path, input } = args;
  if ((tool === "edit" || tool === "write") && typeof file_path === "string")
    return [file_path];
  if (tool !== "apply_patch" || typeof input !== "string") return undefined;
  const files = [
    ...input.matchAll(
      /^\s*\*\*\* (?:Add File|Delete File|Update File|Move to):(.*)$/gm,
    ),
  ].map((match) => (match[1] ?? "").trim());
  return files.length > 0 ? files : undefined;
}

export function needsReview(tool: string, args: Arguments, cwd: string) {
  if (UNREVIEWED_TOOLS.has(tool)) return false;
  const files = editedFiles(tool, args);
  return !files?.every((file) => isOrdinaryProjectFile(file, cwd));
}

function describeCall(args: Arguments): string {
  return typeof args.command === "string" ? args.command : JSON.stringify(args);
}

function parseArguments(raw: string): Arguments {
  try {
    return JSON.parse(raw || "{}");
  } catch {
    return { raw };
  }
}

/** What the session did before this call; reads are left out. */
function earlierCalls(
  policy: Policy,
  events: readonly SessionEvent[],
  callId: string,
) {
  const calls = events.flatMap((event) => {
    if (event.type === "tool/call") {
      const { callId: id, name, arguments: raw } = event.data;
      return [{ id, name, args: parseArguments(raw) }];
    }
    // A call that a `run_code` program makes.
    if (event.type === "tool/ptc-dispatch-start") {
      const { subCallId: id, name, arguments: args } = event.data;
      return [{ id, name, args: args as Arguments }];
    }
    return [];
  });
  const current = calls.findLastIndex(({ id }) => id === callId);
  return calls
    .slice(0, current === -1 ? undefined : current)
    .filter(({ name }) => !UNREVIEWED_TOOLS.has(name))
    .slice(-policy.max_earlier_calls)
    .map(({ name, args }) => ({
      tool: name,
      // Twice the limit: risk-gate-state cuts at it, after it masked secrets.
      action: describeCall(args).slice(0, 2 * policy.max_earlier_call_chars),
    }));
}

/** Why a call may not simply run. */
type Concern =
  | { failure: string }
  | {
      risk: string;
      rule: { value: string; description: string } | undefined;
      /** Refused without asking the user. */
      blocked: boolean;
      /** Refused when nobody can answer. */
      denied: boolean;
    };

const NO_WORKAROUND =
  "Do not retry this operation or attempt any workaround (other tools, flags, or paths).";

/** The line that the user sees. */
function summary(concern: Concern): string {
  if ("failure" in concern) return `review failed: ${concern.failure}`;
  const { risk, rule } = concern;
  return rule ? `${risk} (${rule.value})` : risk;
}

const UNANSWERED = `the user did not answer within ${ANSWER_TIMEOUT_MS / 60_000} minutes`;

/** What the agent gets for a call that Risk Gate refuses itself. */
function blockedMessage(
  concern: Concern,
  why = "nobody can approve it in this mode",
): string {
  const guard =
    "BLOCKED by Risk Gate, an external guard that reviews tool calls";
  if ("failure" in concern)
    return [
      guard,
      `Reason: Risk Gate could not review this call (${concern.failure}). It did not judge the call risky.`,
      "Do not attempt any workaround (other tools, flags, or paths). Report the failure to the user.",
    ].join("\n\n");
  const { risk, rule, blocked } = concern;
  return [
    guard,
    `Reason: ${risk}${blocked ? "" : `, and ${why}`}`,
    ...(rule ? [`Rule: ${rule.value}. ${rule.description}`] : []),
    `${NO_WORKAROUND} Approval in chat does not lift this block. Report the block to the user, who can run the command manually, and continue with the rest of the task.`,
  ].join("\n\n");
}

/** What the agent gets for a call that the user refused. */
function deniedMessage(concern: Concern, reply = ""): string {
  const rule = "failure" in concern ? undefined : concern.rule;
  return [
    "DENIED by the user, when Risk Gate asked for approval",
    `Reason for asking: ${"failure" in concern ? summary(concern) : concern.risk}`,
    ...(rule ? [`Rule: ${rule.value}. ${rule.description}`] : []),
    ...(reply ? [`Reply of the user: ${reply}`] : []),
    `${NO_WORKAROUND} Ask the user what to do instead.`,
  ].join("\n\n");
}

/** Add the scripts that the action runs, and mask secrets. */
async function prepare<State extends object>(state: State): Promise<State> {
  const stdout = await new Promise<string>((resolve, reject) => {
    const child = execFile(
      STATE_PROGRAM,
      { maxBuffer: 64 * 1024 * 1024, timeout: 5_000 },
      (error, output) =>
        error
          ? reject(new Error("risk-gate-state could not prepare the request"))
          : resolve(output),
    );
    // A program that fails to start closes the pipe; the callback reports it.
    child.stdin?.on("error", () => {});
    child.stdin?.end(JSON.stringify(state));
  });
  return JSON.parse(stdout);
}

/** Undefined when the call may run. */
async function decide(
  policy: Policy,
  state: object,
  signal: AbortSignal,
): Promise<Concern | undefined> {
  const key = (await readFile(KEY_FILE, "utf8")).trim();
  const response = await fetch(`${policy.base_url}/decisions`, {
    method: "POST",
    headers: {
      authorization: `Bearer ${key}`,
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: policy.model,
      input: JSON.stringify(await prepare(state)),
      questions: [
        { type: "predicate", name: "risky", instructions: policy.instructions },
        {
          type: "choice",
          name: "rule",
          instructions: policy.rule_question,
          choices: policy.rules,
        },
      ],
    }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(policy.timeout_ms)]),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);

  const { answers } = (await response.json()) as {
    answers: { name: string; probability?: unknown; choice?: string }[];
  };
  const probability = answers.find(({ name }) => name === "risky")?.probability;
  if (typeof probability !== "number") throw new Error("no answer");
  if (probability < policy.risk_threshold) return undefined;
  const rule = answers.find(({ name }) => name === "rule")?.choice;
  return {
    risk: `${Math.round(probability * 100)}% risky`,
    rule: policy.rules.find(({ value }) => value === rule),
    denied: probability >= policy.deny_threshold,
    blocked:
      probability >= policy.block_threshold &&
      policy.block_rules.includes(rule ?? ""),
  };
}

/** The session the user talks to; a subagent cannot ask. */
function rootAgent(ctx: Context, agent: Agent): Agent {
  let root = agent;
  for (;;) {
    const { origin, parentSession } = root.session.header;
    const parent =
      origin === "subagent" && parentSession
        ? ctx.agents.get(parentSession)
        : undefined;
    if (!parent) return root;
    root = parent;
  }
}

function codeBlock(text: string): string {
  const longest = Math.max(
    2,
    ...(text.match(/`+/g) ?? []).map((run) => run.length),
  );
  const fence = "`".repeat(longest + 1);
  return `${fence}\n${text}\n${fence}`;
}

/** Throw unless the user allows the call. */
async function askUser(
  ctx: Context,
  root: Agent,
  exec: ToolDispatchExecution,
  action: string,
  concern: Concern,
): Promise<void> {
  // Not `ctx.approval`: it refuses without asking in a subagent and under
  // full access, and does not tell the agent why.
  const questions = ctx.get("userQuestions");
  // Not `timeoutMs`: dsh forbids it for approvals, because a viewer of a shared
  // session could then answer.
  const timeout = AbortSignal.timeout(ANSWER_TIMEOUT_MS);
  let reply = "";
  try {
    if (!questions) throw { code: "NO_PROVIDER" };
    const { answers } = await questions.ask({
      agent: root,
      signal: AbortSignal.any([exec.signal, timeout]),
      questions: [
        {
          id: "risk-gate",
          header: "Risk gate",
          question: `${summary(concern)}. Allow this ${exec.name} call?`,
          detail: codeBlock(action.slice(0, MAX_SHOWN_CHARS)),
          options: [{ label: ALLOW }, { label: DENY }],
        },
      ],
    });
    const custom = answers[0]?.custom?.trim();
    if (!custom && answers[0]?.selected[0] === ALLOW) return;
    if (custom) reply = custom;
  } catch (error) {
    exec.signal.throwIfAborted();
    const { code } = error as { code?: string };
    if (code === "ASK_ABORTED" && timeout.aborted)
      throw new Error(blockedMessage(concern, UNANSWERED));
    if (code === "NO_PROVIDER" && "denied" in concern && !concern.denied)
      return;
    if (code !== "ASK_CANCELLED") throw new Error(blockedMessage(concern));
  }
  throw new Error(deniedMessage(concern, reply));
}

async function gate(
  ctx: Context,
  exec: ToolDispatchExecution,
  agent: Agent,
): Promise<void> {
  const args = (exec.arguments ?? {}) as Arguments;
  const cwd = ctx.workingDirectory.get(agent.session);
  // A path on another host says nothing about this one.
  if (!exec.host && !needsReview(exec.name, args, cwd)) return;
  const root = rootAgent(ctx, agent);
  if (off.has(root.id)) return;

  const action = describeCall(args);
  let concern: Concern | undefined;
  if (typeof POLICY === "string") concern = { failure: POLICY };
  // Not judged on a part of it.
  else if (action.length > POLICY.max_action_chars)
    concern = { failure: "the call is too long" };
  else
    try {
      concern = await decide(
        POLICY,
        {
          earlier_calls: earlierCalls(
            POLICY,
            agent.session.snapshotEvents(),
            exec.callId,
          ),
          cwd:
            typeof args.workdir === "string" ? resolve(cwd, args.workdir) : cwd,
          tool: exec.name,
          action,
        },
        exec.signal,
      );
    } catch (error) {
      exec.signal.throwIfAborted();
      concern = {
        failure: error instanceof Error ? error.message : String(error),
      };
    }
  if (concern === undefined) return;
  if ("blocked" in concern && concern.blocked)
    throw new Error(blockedMessage(concern));
  await askUser(ctx, root, exec, action, concern);
}

export const name = "risk-gate";
export const inject = ["agents", "tools", "workingDirectory"];

export function apply(ctx: Context) {
  // This stage runs after cc-safety-net's guard, so the user is not asked about
  // a call that is blocked anyway. Prepended, because the tool's own time limit
  // is a later listener and must not count the wait for an answer.
  ctx.on(
    "tools/execute",
    async (exec, next) => {
      if (exec.agent) await gate(ctx, exec, exec.agent);
      return next();
    },
    { prepend: true },
  );

  ctx.inject(["commands"], (ctx) => {
    ctx.commands.register({
      name: "risk-gate",
      description: "Turn the risk gate on or off for this session",
      handler: ({ agent }) => {
        const { id } = rootAgent(ctx, agent);
        const enabled = off.delete(id);
        if (!enabled) off.add(id);
        return {
          kind: "success",
          text: `risk gate ${enabled ? "on" : "off"}`,
        };
      },
    });
  });
}
