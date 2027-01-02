-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- The self-hosted LiteLLM proxy.
--
-- providers.toml cannot send a session id, and its model rows are static.
-- This registration sends `x-session-id` (one value per maki session, which
-- the proxy forwards to CommandCode as its session id) and reads each model's
-- limits from the proxy's `/model_group/info`, the way maki's bundled regolo
-- plugin does.

local parse = require("maki.provider_parse")

local XDG_CONFIG = maki.uv.os_getenv("XDG_CONFIG_HOME") or (maki.uv.os_homedir() .. "/.config")
-- The key file pi and OpenCode read too.
local KEY_FILE = XDG_CONFIG .. "/secrets/litellm/api-keys/coding-agents"
local BASE_URL = "https://llm.hnjae.org/v1"
local MODELS_PATH = "/models"
-- Lives at the origin root, outside the versioned API.
local MODEL_GROUP_INFO_PATH = "/model_group/info"
local VERSION_SEGMENT = "/v1"
local CHAT_MODE = "chat"
-- Proxy-side single-shot helpers, not models to pick for a coding session.
local HIDDEN_PREFIX = "local/oneshot-"

local function root_url(base)
  local trimmed = (string.gsub(base, "/+$", ""))
  if string.sub(trimmed, -#VERSION_SEGMENT) == VERSION_SEGMENT then
    return string.sub(trimmed, 1, -#VERSION_SEGMENT - 1)
  end
  return trimmed
end

local function listed_id(model)
  if
    type(model) == "table"
    and type(model.id) == "string"
    and string.sub(model.id, 1, #HIDDEN_PREFIX) ~= HIDDEN_PREFIX
  then
    return { id = model.id }
  end
  return nil
end

local KNOWN_EFFORTS = {
  minimal = true,
  low = true,
  medium = true,
  high = true,
  xhigh = true,
  max = true,
}

-- LiteLLM lists `"none"` alongside the effort names; maki keeps off separate.
local function effort_of(group)
  local listed = group.supported_reasoning_efforts
  if type(listed) ~= "table" then
    return nil
  end
  local supported, send_off = {}, false
  for _, name in ipairs(listed) do
    if name == "none" then
      send_off = true
    elseif type(name) == "string" and KNOWN_EFFORTS[name] then
      table.insert(supported, name)
    end
  end
  if #supported == 0 and not send_off then
    return nil
  end
  return { supported = supported, send_off = send_off }
end

-- `max_tokens` counts input plus output in LiteLLM, so it only stands in when
-- `max_input_tokens` is absent.
local function context_of(group)
  return parse.as_u32(group.max_input_tokens) or parse.as_u32(group.max_tokens)
end

-- Ids without a chat group (embeddings, rerank, image, audio) are not agent
-- models and are dropped.
local function join(listed, groups)
  local by_group = {}
  for _, group in ipairs(groups) do
    if
      type(group) == "table"
      and group.mode == CHAT_MODE
      and type(group.model_group) == "string"
    then
      by_group[group.model_group] = group
    end
  end
  local models = {}
  for _, row in ipairs(listed) do
    local group = by_group[row.id]
    if group then
      table.insert(models, {
        id = row.id,
        context_window = context_of(group),
        max_output_tokens = parse.as_u32(group.max_output_tokens),
        pricing = parse.pricing(
          parse.as_f64(group.input_cost_per_token),
          parse.as_f64(group.output_cost_per_token)
        ),
        supports_thinking = parse.as_bool(group.supports_reasoning),
        supports_vision = parse.as_bool(group.supports_vision),
        effort = effort_of(group),
      })
    end
  end
  return models
end

maki.provider.register({
  slug = "litellm",
  display_name = "LiteLLM",
  codec = "openai",
  base_url = BASE_URL,
  family = "generic",
  accepts_arbitrary_models = true,
  -- ACP clients validate the model against the first session/new reply, which
  -- lists only static rows; list_models arrives later (tontinton/maki#1460).
  -- Remove when that reply includes list_models results.
  models = {
    { prefixes = { "deepseek/deepseek-v4.1-flash-1214" }, tier = "medium" },
    { prefixes = { "z-ai/glm-5.3-flash" }, tier = "weak" },
  },
  session_id = { headers = { "x-session-id" } },
  openai = {
    max_tokens_field = "max_completion_tokens",
    thinking = { dialect = "standard" },
  },

  auth = function()
    local text, err = maki.fs.read(KEY_FILE)
    local key = text and string.match(text, "%S+")
    if not key then
      error("no LiteLLM key in " .. KEY_FILE .. (err and (": " .. err) or ""))
    end
    return { headers = { Authorization = "Bearer " .. key } }
  end,

  -- The group metadata is optional: without it the bare `/models` ids stay
  -- usable, with maki's default limits.
  list_models = function(ctx)
    local body, err = ctx.get_json(MODELS_PATH)
    if err then
      return nil, err
    end
    local listed = parse.models(body, listed_id)

    local info = ctx.get_json(root_url(ctx.base_url) .. MODEL_GROUP_INFO_PATH)
    if type(info) == "table" and type(info.data) == "table" then
      return join(listed, info.data)
    end
    return listed
  end,
})
