// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * Have a decision model review each tool call before it runs, and ask the user
 * about the risky ones. Shift+Tab turns it on and off.
 *
 * cc-safety-net blocks known commands by rule; this covers what no rule names.
 * When the review itself fails, the call counts as risky: a guard that fails
 * open would look the same as one that approved.
 *
 * The rules, limits, and threshold are in `$XDG_CONFIG_HOME/risk-gate/`, which
 * OpenCode, maki, and dsh read too.
 *
 * pi reserves Shift+Tab for `app.thinking.cycle`, so `keybindings.json` moves
 * that action; without it pi drops this shortcut.
 */
import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join, relative, resolve, sep } from "node:path";
import type {
  ExtensionAPI,
  ExtensionContext,
  ToolCallEvent,
} from "@earendil-works/pi-coding-agent";

const PROVIDER_ID = "litellm";
const CONFIG_HOME = process.env.XDG_CONFIG_HOME || join(homedir(), ".config");
const MAX_SHOWN_CHARS = 2_000;

const ENTRY_TYPE = "risk-gate";
const STATUS_KEY = "risk-gate";
const ALLOW = "Allow once";
const DENY = "Deny";

/** Tools that change nothing outside the session; cc-safety-net guards the paths they read. */
const UNREVIEWED_TOOLS = new Set([
  "read",
  "grep",
  "find",
  "ls",
  "TaskCreate",
  "TaskGet",
  "TaskList",
  "TaskOutput",
  "TaskStop",
  "TaskUpdate",
]);

type Policy = {
  base_url: string;
  model: string;
  timeout_ms: number;
  risk_threshold: number;
  max_action_chars: number;
  max_user_messages: number;
  max_user_message_chars: number;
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
      always_review_directories: [...policy.always_review_directories],
      always_review_files: [...policy.always_review_files],
      instructions: before + rules.join("\n") + after,
    };
  } catch (error) {
    return `no usable policy: ${error instanceof Error ? error.message : error}`;
  }
})();

type Shared = {
  enabled: boolean;
  /** The session the user talks to. Subagent sessions have no UI of their own. */
  root: ExtensionContext | undefined;
  /** Tail of the dialog queue: parallel subagents must not open two at once. */
  dialogs: Promise<unknown>;
};

// Each subagent session loads its own copy of this module.
const SHARED_KEY = Symbol.for("dotfiles.risk-gate");
const globals = globalThis as { [SHARED_KEY]?: Shared };
globals[SHARED_KEY] ??= {
  enabled: true,
  root: undefined,
  dialogs: Promise.resolve(),
};
const shared: Shared = globals[SHARED_KEY];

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
  // The edit tools also accept a `file://` URL.
  if (path.startsWith("file://")) return false;
  const root = realPath(cwd);
  if (root === realPath(homedir())) return false;
  const target = resolve(cwd, path.replace(/^~(?=\/|$)/, homedir()));
  const parts = relative(root, realPath(target)).split(sep);
  return (
    parts[0] !== ".." &&
    !parts.some((part) => always_review_directories.includes(part)) &&
    !always_review_files.includes(parts.at(-1) ?? "")
  );
}

function needsReview(event: ToolCallEvent, cwd: string): boolean {
  if (UNREVIEWED_TOOLS.has(event.toolName)) return false;
  if (event.toolName !== "edit" && event.toolName !== "write") return true;
  const { path } = event.input as { path?: unknown };
  return typeof path !== "string" || !isOrdinaryProjectFile(path, cwd);
}

function userMessages(policy: Policy, ctx: ExtensionContext): string[] {
  const texts: string[] = [];
  for (const entry of ctx.sessionManager.getBranch()) {
    if (entry.type !== "message" || entry.message.role !== "user") continue;
    const { content } = entry.message;
    const text =
      typeof content === "string"
        ? content
        : content
            .flatMap((block) => (block.type === "text" ? [block.text] : []))
            .join("\n");
    texts.push(text.slice(0, policy.max_user_message_chars));
  }
  return texts.slice(-policy.max_user_messages);
}

function describeCall(input: Record<string, unknown>): string {
  return typeof input.command === "string"
    ? input.command
    : JSON.stringify(input);
}

/** What the session did before this call; reads are left out. */
function earlierCalls(
  policy: Policy,
  ctx: ExtensionContext,
  toolCallId: string,
) {
  const calls: { tool: string; action: string }[] = [];
  for (const entry of ctx.sessionManager.getBranch()) {
    if (entry.type !== "message" || entry.message.role !== "assistant")
      continue;
    for (const block of entry.message.content) {
      if (block.type !== "toolCall" || UNREVIEWED_TOOLS.has(block.name))
        continue;
      if (block.id === toolCallId)
        return calls.slice(-policy.max_earlier_calls);
      calls.push({
        tool: block.name,
        action: describeCall(block.arguments).slice(
          0,
          policy.max_earlier_call_chars,
        ),
      });
    }
  }
  return calls.slice(-policy.max_earlier_calls);
}

/** Why the call needs the user, or undefined when it may run. */
async function review(
  event: ToolCallEvent,
  action: string,
  ctx: ExtensionContext,
): Promise<string | undefined> {
  const policy = POLICY;
  if (typeof policy === "string") return `review failed: ${policy}`;
  // Not judged on a part of it.
  if (action.length > policy.max_action_chars) return "too long to review";

  const model = ctx.modelRegistry.findOfType(
    "classifier",
    PROVIDER_ID,
    policy.model,
  );
  if (!model) return `review model ${PROVIDER_ID}/${policy.model} not found`;

  const timeout = AbortSignal.timeout(policy.timeout_ms);
  const result = await ctx.modelRegistry.classify(
    { ...model, baseUrl: policy.base_url },
    {
      state: {
        user_messages: userMessages(policy, shared.root ?? ctx),
        earlier_calls: earlierCalls(policy, ctx, event.toolCallId),
        cwd: ctx.cwd,
        tool: event.toolName,
        action,
      },
      questions: {
        risky: {
          type: "bool",
          instructions: policy.instructions,
          // `instructions.md` already says what true and false mean; pi sends no
          // text for an empty meaning.
          criteria: { true: "", false: "" },
        },
        rule: {
          type: "choice",
          instructions: policy.rule_question,
          criteria: Object.fromEntries(
            policy.rules.map(({ value, description }) => [value, description]),
          ),
        },
      },
    },
    { signal: ctx.signal ? AbortSignal.any([ctx.signal, timeout]) : timeout },
  );
  if (result.stopReason !== "stop")
    return `review failed: ${result.errorMessage ?? result.stopReason}`;

  const answer = result.answers.risky;
  if (answer?.type !== "bool") return "review failed: no answer";
  if (answer.probability < policy.risk_threshold) return undefined;
  const { rule } = result.answers;
  const risk = `${Math.round(answer.probability * 100)}% risky`;
  return rule?.type === "choice" ? `${risk} (${rule.choice})` : risk;
}

function askUser(
  ui: ExtensionContext["ui"],
  title: string,
  signal: AbortSignal | undefined,
): Promise<boolean> {
  const answer = shared.dialogs.then(async () => {
    if (signal?.aborted) return false;
    const choice = await ui.select(title, [ALLOW, DENY], {
      blockedKind: "permission",
      ...(signal ? { signal } : {}),
    });
    return choice === ALLOW;
  });
  shared.dialogs = answer.catch(() => undefined);
  return answer;
}

function showStatus(ctx: ExtensionContext): void {
  const { theme } = ctx.ui;
  ctx.ui.setStatus(
    STATUS_KEY,
    shared.enabled
      ? theme.fg("success", "risk gate on")
      : theme.fg("warning", "risk gate off"),
  );
}

export default function (pi: ExtensionAPI) {
  function restore(ctx: ExtensionContext): void {
    shared.enabled = true;
    for (const entry of ctx.sessionManager.getBranch()) {
      if (entry.type === "custom" && entry.customType === ENTRY_TYPE)
        shared.enabled = (entry.data as { enabled: boolean }).enabled;
    }
    if (ctx.hasUI) showStatus(ctx);
  }

  let isRoot = false;

  pi.on("session_start", (_event, ctx) => {
    isRoot = ctx.hasUI || shared.root === undefined;
    if (!isRoot) return;
    shared.root = ctx;
    restore(ctx);
  });
  pi.on("session_tree", (_event, ctx) => {
    if (isRoot) restore(ctx);
  });
  pi.on("session_shutdown", () => {
    if (isRoot) shared.root = undefined;
  });

  pi.registerShortcut("shift+tab", {
    description: "Toggle the risk gate, the automatic review of tool calls",
    handler: (ctx) => {
      shared.enabled = !shared.enabled;
      pi.appendEntry(ENTRY_TYPE, { enabled: shared.enabled });
      showStatus(ctx);
    },
  });

  pi.on("tool_call", async (event, ctx) => {
    if (!shared.enabled || !needsReview(event, ctx.cwd)) return undefined;

    const action = describeCall(event.input);
    const concern = await review(event, action, ctx);
    if (concern === undefined) return undefined;

    const { ui, hasUI } = shared.root ?? ctx;
    if (!hasUI) {
      return {
        block: true,
        reason: `The risk gate stopped this call: ${concern}. Nobody can approve it in this mode. Do not reach the same effect another way; report it instead.`,
      };
    }
    const title = `Risk gate: ${concern}\n\n${event.toolName}: ${action.slice(0, MAX_SHOWN_CHARS)}`;
    if (await askUser(ui, title, ctx.signal)) return undefined;
    return {
      block: true,
      reason: `The user denied this call, which the risk gate flagged: ${concern}. Do not reach the same effect another way; ask what to do instead.`,
    };
  });
}
