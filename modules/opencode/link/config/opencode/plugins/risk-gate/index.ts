// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * Have a decision model review each tool call before it runs, and ask the user
 * about the risky ones. `tui.tsx` binds Shift+Tab to turn it on and off.
 *
 * cc-safety-net blocks known commands by rule; this covers what no rule names.
 * The rules, limits, and threshold are in `$XDG_CONFIG_HOME/risk-gate/`, which
 * pi, maki, and dsh read too.
 *
 * An error thrown from the hook rejects the call, so nothing here fails open.
 */
import { execFile } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { homedir } from "node:os";
import { basename, dirname, join, relative, resolve, sep } from "node:path";
import type { Plugin } from "@opencode/plugin";
import { RiskGate } from "./rpc";

const CONFIG_HOME = process.env.XDG_CONFIG_HOME || join(homedir(), ".config");
const KEY_FILE = join(CONFIG_HOME, "secrets/litellm/api-keys/coding-agents");
const STATE_PROGRAM = join(
  homedir(),
  ".local/libexec/dotfiles/risk-gate/risk-gate-state",
);
const MAX_SHOWN_CHARS = 2_000;
/** An unanswered question must not stall an overnight run. Not in the policy, which can be unusable. */
const ANSWER_TIMEOUT_MS = 10 * 60_000;
/** `opencode run` rejects in the user's place, with this text as the feedback. */
const UNATTENDED_REPLY = "This non-interactive run cannot ask the user";

/** Tools that change nothing outside the session; cc-safety-net guards the paths they read. */
const UNREVIEWED_TOOLS = new Set([
  "cancel",
  "glob",
  "grep",
  "list_mcp_resources",
  "question",
  "read",
  "read_mcp_resource",
  "skill",
  "todowrite",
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

type Context = Parameters<Plugin.Plugin["setup"]>[0];
type Messages = Awaited<ReturnType<Context["session"]["context"]>>;
type Call = { id: string; tool: string; input: unknown };

/**
 * Root sessions with the review off. The server can load this plugin more than
 * once, and every copy has to see the same state.
 */
const OFF_KEY = Symbol.for("dotfiles.risk-gate.off");
const globals = globalThis as { [OFF_KEY]?: Set<string> };
globals[OFF_KEY] ??= new Set();
const off: Set<string> = globals[OFF_KEY];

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
function editedFiles(tool: string, input: unknown): string[] | undefined {
  const { path, patchText } = (input ?? {}) as Record<string, unknown>;
  if ((tool === "edit" || tool === "write") && typeof path === "string")
    return [path];
  if (tool !== "patch" || typeof patchText !== "string") return undefined;
  if (patchText.includes("*** Environment ID:")) return undefined;
  const files = [
    ...patchText.matchAll(
      /^\s*\*\*\* (?:Add File|Delete File|Update File|Move to):(.*)$/gm,
    ),
  ].map((match) => (match[1] ?? "").trim());
  return files.length > 0 ? files : undefined;
}

export function needsReview(tool: string, input: unknown, cwd: string) {
  if (UNREVIEWED_TOOLS.has(tool)) return false;
  const files = editedFiles(tool, input);
  return !files?.every((file) => isOrdinaryProjectFile(file, cwd));
}

function describeCall(input: unknown): string {
  const { command } = (input ?? {}) as { command?: unknown };
  return typeof command === "string" ? command : JSON.stringify(input ?? {});
}

/** What the session did before this call; reads are left out. */
function earlierCalls(policy: Policy, messages: Messages, callID: string) {
  const parts = messages.flatMap((message) =>
    message.type === "assistant"
      ? message.content.filter((part) => part.type === "tool")
      : [],
  );
  const current = parts.findIndex((part) => part.id === callID);
  return parts
    .slice(0, current === -1 ? undefined : current)
    .filter((part) => !UNREVIEWED_TOOLS.has(part.name))
    .slice(-policy.max_earlier_calls)
    .map((part) => ({
      tool: part.name,
      // Twice the limit: risk-gate-state cuts at it, after it masked secrets.
      action: describeCall(part.state.input).slice(
        0,
        2 * policy.max_earlier_call_chars,
      ),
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

async function decide(
  policy: Policy,
  state: object,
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
    signal: AbortSignal.timeout(policy.timeout_ms),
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

async function rootSession(ctx: Context, sessionID: string) {
  let session = await ctx.session.get({ sessionID });
  while (session.parentID)
    session = await ctx.session.get({ sessionID: session.parentID });
  return session.id;
}

/** Why the call needs the user, or undefined when it may run. */
async function review(
  ctx: Context,
  call: Call,
  action: string,
  session: { id: string; cwd: string },
): Promise<Concern | undefined> {
  const policy = POLICY;
  if (typeof policy === "string") return { failure: policy };
  // Not judged on a part of it.
  if (action.length > policy.max_action_chars)
    return { failure: "the call is too long" };
  try {
    const messages = await ctx.session.context({ sessionID: session.id });
    const { workdir } = (call.input ?? {}) as { workdir?: unknown };
    return await decide(policy, {
      earlier_calls: earlierCalls(policy, messages, call.id),
      cwd:
        typeof workdir === "string"
          ? resolve(session.cwd, workdir)
          : session.cwd,
      tool: call.tool,
      action,
    });
  } catch (error) {
    return {
      failure: error instanceof Error ? error.message : String(error),
    };
  }
}

export default {
  id: "risk-gate",
  async setup(ctx) {
    const rpc = await ctx.rpc.register(RiskGate, {
      get: async ({ sessionID }) => ({
        enabled: !off.has(await rootSession(ctx, sessionID)),
      }),
      toggle: async ({ sessionID }) => {
        const root = await rootSession(ctx, sessionID);
        const enabled = off.delete(root);
        if (!enabled) off.add(root);
        await rpc.events.emit("changed", { sessionID: root, enabled });
        return { enabled };
      },
    });

    // An allow rule must not answer for the user.
    await ctx.permission.hook("evaluate", (event) => {
      if (event.metadata?.riskGate === true && event.effect === "allow")
        event.effect = "ask";
    });

    await ctx.tool.hook("execute.before", async (event) => {
      const { sessionID, tool, input } = event;
      const { location } = await ctx.session.get({ sessionID });
      const cwd = location.directory;
      if (!needsReview(tool, input, cwd)) return;
      const root = await rootSession(ctx, sessionID);
      if (off.has(root)) return;

      const action = describeCall(input);
      const concern = await review(ctx, { id: event.id, tool, input }, action, {
        id: sessionID,
        cwd,
      });
      if (concern === undefined) return;
      if ("blocked" in concern && concern.blocked)
        throw new Error(blockedMessage(concern));

      // OpenCode ignores an `id` from a plugin, so this finds the request again.
      const question = randomUUID();
      const timeout = AbortSignal.timeout(ANSWER_TIMEOUT_MS);
      const reject = async () => {
        try {
          const open = await ctx.permission.list({ sessionID });
          const request = open.find((r) => r.metadata?.question === question);
          if (request)
            await ctx.permission.reply({
              sessionID,
              requestID: request.id,
              decision: "reject",
              message: UNANSWERED,
            });
        } catch {
          // The user answered at the same moment.
        }
      };
      timeout.addEventListener("abort", reject);
      try {
        await ctx.permission.assert({
          sessionID,
          agent: event.agent,
          // The TUI prints the resources of a `shell` request that names no
          // source call, and only the action's name for one it does not know.
          action: "shell",
          resources: [
            `Risk gate: ${summary(concern)}`,
            `${tool}: ${action.slice(0, MAX_SHOWN_CHARS)}`,
          ],
          // `required` keeps `autoaccept` and `--auto` from answering.
          metadata: { riskGate: true, required: true, question },
        });
      } catch (error) {
        const { _tag, message } = error as { _tag?: string; message?: string };
        // Rethrown as is, a plain rejection would end the turn without telling
        // the agent why.
        if (message?.startsWith(UNATTENDED_REPLY)) {
          if ("denied" in concern && !concern.denied) return;
          throw new Error(blockedMessage(concern));
        }
        // Rejecting one request also rejects the others that are open in the
        // session, with the same message.
        if (message === UNANSWERED)
          throw new Error(blockedMessage(concern, UNANSWERED));
        // Feedback that the user typed arrives as the message of a `Tool.Error`.
        const reply = _tag === "Permission.DeclinedError" ? "" : message;
        throw new Error(deniedMessage(concern, reply));
      } finally {
        timeout.removeEventListener("abort", reject);
      }
    });
  },
} satisfies Plugin.Plugin;
