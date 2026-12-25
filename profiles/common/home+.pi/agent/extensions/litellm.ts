// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * The self-hosted LiteLLM proxy, the counterpart of maki's and OpenCode's
 * `plugins/litellm`.
 *
 * An extension rather than `models.json` because the model list and limits come
 * from the proxy. The key is the file maki and OpenCode read too; a key stored
 * with `/login litellm` would take precedence over it.
 */
import type {
  ExtensionAPI,
  ProviderConfig,
  ProviderModelConfig,
} from "@earendil-works/pi-coding-agent";

type ChatModel = Exclude<ProviderModelConfig, { type: "image" | "classifier" }>;
type RefreshContext = Parameters<
  NonNullable<ProviderConfig["refreshModels"]>
>[0];
type StoredModels = NonNullable<RefreshContext["stored"]>["models"];

const PROVIDER_ID = "litellm";
// A `!` value is a shell command whose output is the key.
const API_KEY =
  '!cat "${XDG_CONFIG_HOME:-$HOME/.config}/secrets/litellm/api-keys/coding-agents"';
const API = "openai-completions";
const BASE_URL = "https://llm.hnjae.org/v1";
// Lives at the origin root, outside the versioned API.
const MODEL_GROUP_INFO_URL = new URL("/model_group/info", BASE_URL).href;
// Proxy-side single-shot helpers, not models to pick for a coding session.
const HIDDEN_PREFIX = "local/oneshot-";

// `auto-review.ts` calls it. Fixed instead of read from the proxy, so that a
// failed model refresh does not leave the review without its model.
const DECISION_MODEL: ProviderModelConfig = {
  type: "classifier",
  id: "local/decision-cheap",
  name: "local/decision-cheap",
  api: "openai-decisions",
  input: ["text"],
  // The billed rate; the proxy's metadata overstates it (0.042 on 2026-12-25).
  cost: { input: 0.02, output: 0, cacheRead: 0.02, cacheWrite: 0.02 },
  contextWindow: 262_144,
};

const DEFAULT_CONTEXT_WINDOW = 128_000;
const DEFAULT_MAX_TOKENS = 16_384;
const EFFORTS = ["minimal", "low", "medium", "high", "xhigh", "max"] as const;

type ModelGroup = {
  model_group: string;
  mode?: string | null;
  max_input_tokens?: number | null;
  max_output_tokens?: number | null;
  max_tokens?: number | null;
  input_cost_per_token?: number | null;
  output_cost_per_token?: number | null;
  cache_read_input_token_cost?: number | null;
  cache_creation_input_token_cost?: number | null;
  supports_reasoning?: boolean | null;
  supports_vision?: boolean | null;
  supported_reasoning_efforts?: string[] | null;
};

const perMillion = (cost: number | null | undefined) => (cost ?? 0) * 1e6;

function thinkingLevels(
  group: ModelGroup,
): Partial<Pick<ChatModel, "thinkingLevelMap">> {
  const listed = group.supported_reasoning_efforts;
  if (!listed?.length) return {};
  const map: NonNullable<ChatModel["thinkingLevelMap"]> = {};
  for (const effort of EFFORTS)
    map[effort] = listed.includes(effort) ? effort : null;
  if (listed.includes("none")) map.off = "none";
  return { thinkingLevelMap: map };
}

function toModel(id: string, group?: ModelGroup): ChatModel {
  const input = perMillion(group?.input_cost_per_token);
  return {
    type: "chat",
    id,
    name: id,
    reasoning: group?.supports_reasoning ?? false,
    ...(group ? thinkingLevels(group) : {}),
    input: group?.supports_vision ? ["text", "image"] : ["text"],
    cost: {
      input,
      output: perMillion(group?.output_cost_per_token),
      // A proxy that omits the cache rates must not make cached tokens look free.
      cacheRead: perMillion(
        group?.cache_read_input_token_cost ?? group?.input_cost_per_token,
      ),
      cacheWrite: perMillion(
        group?.cache_creation_input_token_cost ?? group?.input_cost_per_token,
      ),
    },
    // LiteLLM's `max_tokens` counts input plus output, so it only stands in
    // when `max_input_tokens` is absent.
    contextWindow:
      group?.max_input_tokens ?? group?.max_tokens ?? DEFAULT_CONTEXT_WINDOW,
    maxTokens: group?.max_output_tokens ?? DEFAULT_MAX_TOKENS,
    compat: {
      supportsDeveloperRole: false,
      supportsReasoningEffort: true,
      maxTokensField: "max_completion_tokens",
      thinkingFormat: "openai",
      // Sends `x-session-id`, which the proxy forwards to CommandCode as its
      // session id.
      sendSessionAffinityHeaders: true,
      sessionAffinityFormat: "openrouter",
    },
  };
}

async function getData<T>(
  url: string,
  key: string,
  signal: AbortSignal,
): Promise<T[]> {
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${key}` },
    signal,
  });
  if (!response.ok)
    throw new Error(`LiteLLM: ${url} returned HTTP ${response.status}`);
  return ((await response.json()) as { data: T[] }).data;
}

async function fetchModels(key: string, signal: AbortSignal) {
  const [listed, groups] = await Promise.all([
    getData<{ id: string }>(`${BASE_URL}/models`, key, signal),
    // Optional: without the metadata the listed ids stay usable.
    getData<ModelGroup>(MODEL_GROUP_INFO_URL, key, signal).catch(() => {
      signal.throwIfAborted();
      return undefined;
    }),
  ]);
  const visible = listed.filter(
    ({ id }) => !id.startsWith(HIDDEN_PREFIX) && id !== DECISION_MODEL.id,
  );
  if (!groups) return visible.map(({ id }) => toModel(id));

  // Ids without a chat group (embeddings, rerank, image, audio) are dropped.
  const chat = new Map(
    groups
      .filter(({ mode }) => mode === "chat")
      .map((group) => [group.model_group, group]),
  );
  return visible.flatMap(({ id }) => {
    const group = chat.get(id);
    return group ? [toModel(id, group)] : [];
  });
}

async function refreshChatModels(
  context: RefreshContext,
): Promise<ChatModel[]> {
  const { credential } = context;
  const key = credential?.type === "api_key" ? credential.key : undefined;
  if (!context.allowNetwork || !key)
    return [...(context.stored?.models ?? [])] as ChatModel[];

  const models = await fetchModels(key, context.signal);
  // `pi -p` and RPC mode start from this snapshot instead of fetching.
  await context.publish({
    persist: {
      models: models.map((model) => ({
        ...model,
        type: "chat" as const,
        api: API,
        provider: PROVIDER_ID,
        baseUrl: BASE_URL,
      })) as StoredModels,
      checkedAt: Date.now(),
    },
  });
  return models;
}

export default function (pi: ExtensionAPI) {
  pi.registerProvider(PROVIDER_ID, {
    name: "LiteLLM",
    baseUrl: BASE_URL,
    apiKey: API_KEY,
    api: API,
    // A subagent session registers the provider but never refreshes it.
    models: [DECISION_MODEL],
    refreshModels: async (context) => [
      ...(await refreshChatModels(context)),
      DECISION_MODEL,
    ],
  });
}
