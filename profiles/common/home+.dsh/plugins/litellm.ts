// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * The self-hosted LiteLLM proxy, the counterpart of the `litellm` plugins of
 * pi, maki and OpenCode.
 *
 * A plugin rather than a `@deepseek-ai/dsh-llm-pi-ai/provider` row because a
 * row can neither read the key from a file nor send `x-session-id`, and needs
 * its model list written out.
 */
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

import type { Context } from "@deepseek-ai/cordis";
import type {
  PiAiModelProfile,
  PiAiReasoningEfforts,
} from "@deepseek-ai/dsh-llm-pi-ai";

const PROVIDER_ID = "litellm";
const BASE_URL = "https://llm.hnjae.org/v1";
// Lives at the origin root, outside the versioned API.
const MODEL_GROUP_INFO_URL = new URL("/model_group/info", BASE_URL).href;
const KEY_FILE = join(
  process.env.XDG_CONFIG_HOME || join(homedir(), ".config"),
  "secrets/litellm/api-keys/coding-agents",
);
// Proxy-side single-shot helpers, not models to pick for a coding session.
const HIDDEN_PREFIX = "local/oneshot-";
const FETCH_TIMEOUT_MS = 10_000;

const DEFAULT_CONTEXT_WINDOW = 128_000;
const EFFORTS = ["minimal", "low", "medium", "high", "xhigh", "max"] as const;

type ModelGroup = {
  model_group: string;
  mode?: string | null;
  max_input_tokens?: number | null;
  max_output_tokens?: number | null;
  max_tokens?: number | null;
  supports_vision?: boolean | null;
  supported_reasoning_efforts?: string[] | null;
};

function authorization(): string {
  const key = readFileSync(KEY_FILE, "utf8").trim();
  if (!key) throw new Error(`LiteLLM: ${KEY_FILE} is empty`);
  return `Bearer ${key}`;
}

function reasoningEfforts(group: ModelGroup): false | PiAiReasoningEfforts {
  const listed = group.supported_reasoning_efforts ?? [];
  const efforts: PiAiReasoningEfforts = {};
  if (listed.includes("none")) efforts.off = "none";
  for (const effort of EFFORTS)
    if (listed.includes(effort)) efforts[effort] = effort;
  return Object.keys(efforts).length > 0 && efforts;
}

function toModel(group: ModelGroup): PiAiModelProfile {
  return {
    id: group.model_group,
    // LiteLLM's `max_tokens` counts input plus output, so it only stands in
    // when `max_input_tokens` is absent.
    contextWindow:
      group.max_input_tokens ?? group.max_tokens ?? DEFAULT_CONTEXT_WINDOW,
    ...(group.max_output_tokens ? { maxTokens: group.max_output_tokens } : {}),
    input: group.supports_vision ? ["text", "image"] : ["text"],
    reasoningEfforts: reasoningEfforts(group),
  };
}

async function fetchModels(): Promise<PiAiModelProfile[]> {
  const response = await fetch(MODEL_GROUP_INFO_URL, {
    headers: { Authorization: authorization() },
    signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
  });
  if (!response.ok)
    throw new Error(
      `LiteLLM: ${MODEL_GROUP_INFO_URL} returned HTTP ${response.status}`,
    );
  const { data } = (await response.json()) as { data: ModelGroup[] };
  return data
    .filter(
      ({ mode, model_group }) =>
        mode === "chat" && !model_group.startsWith(HIDDEN_PREFIX),
    )
    .map(toModel);
}

export const name = "litellm";
export const inject = ["piAiProviders"];

export async function apply(ctx: Context) {
  ctx.on("llm-pi-ai/request-headers", (request, headers, next) => {
    if (request.provider === PROVIDER_ID) {
      headers.set("authorization", authorization());
      // The proxy forwards it to CommandCode as its session id.
      if (request.sessionId) headers.set("x-session-id", request.sessionId);
    }
    return next();
  });

  ctx.piAiProviders.register(PROVIDER_ID, {
    displayName: "LiteLLM",
    api: "openai-completions",
    baseURL: BASE_URL,
    models: await fetchModels(),
    compat: {
      supportsDeveloperRole: false,
      supportsReasoningEffort: true,
      maxTokensField: "max_completion_tokens",
      thinkingFormat: "openai",
    },
  });
}
