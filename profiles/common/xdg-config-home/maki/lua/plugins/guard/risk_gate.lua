-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Have a decision model review each tool call before it runs, and ask the user
-- about the risky ones. Shift+Tab turns it on and off for the session; a new
-- session starts with it on.
--
-- cc-safety-net blocks known commands by rule; this covers what no rule names.
-- The rules, limits, and threshold are in `$XDG_CONFIG_HOME/risk-gate/`, which
-- pi, OpenCode, and dsh read too. maki counts the limits in bytes.
--
-- maki lets a call through when a layer throws or outlives its window, so
-- every failure here has to become a question to the user.

local XDG_CONFIG = maki.uv.os_getenv("XDG_CONFIG_HOME") or (maki.uv.os_homedir() .. "/.config")
local KEY_FILE = XDG_CONFIG .. "/secrets/litellm/api-keys/coding-agents"
-- Left of the layer's window after the request, to answer before maki drops it.
local MARGIN_S = 2
local SEGMENT = "risk-gate"

local function set(names)
  local out = {}
  for _, name in ipairs(names) do
    out[name] = true
  end
  return out
end

-- Tools that change nothing outside the session; guard/secrets.lua guards the
-- paths they read. `batch` and `code_execution` act only through nested calls,
-- and each of those is reviewed on its own.
local UNREVIEWED_TOOLS = set({
  "batch",
  "code_execution",
  "glob",
  "grep",
  "index",
  "list",
  "memory",
  "outline",
  "question",
  "read",
  "semble_find_related",
  "semble_search",
  "skill",
  "task_message",
  "task_stop",
  "todo_write",
  "tool_search",
  "view_image",
})

local WRITE_TOOLS = set({ "write", "edit", "multiedit", "edit_lines", "insert_lines" })

-- The policy every agent shares, or why it cannot be used; every call then goes
-- to the user. Read once, so an agent that edits it does not loosen its own gate.
local function load_policy()
  local function read(name)
    return assert(maki.fs.read(XDG_CONFIG .. "/risk-gate/" .. name))
  end
  local policy = assert(maki.json.decode(read("policy.json")))
  local lines = {}
  for _, rule in ipairs(policy.rules) do
    lines[#lines + 1] = "- " .. rule.description
  end
  local before, after = read("instructions.md"):match("^(.-){{rules}}(.-)%s*$")
  assert(before, "instructions.md has no {{rules}}")
  policy.instructions = before .. table.concat(lines, "\n") .. after
  policy.always_review_directories = set(policy.always_review_directories)
  policy.always_review_files = set(policy.always_review_files)
  return policy
end

local has_policy, POLICY = pcall(load_policy)

-- Per session id. A subagent's calls arrive under the session that spawned it.
local off = {}
local earlier = {}
-- Why a call was sent to the user, until its result comes back.
local flagged = {}

-- Cut at a character boundary: the JSON encoder refuses half a character.
local function cut(text, limit)
  if #text <= limit then
    return text
  end
  while limit > 0 and text:byte(limit + 1) >= 0x80 and text:byte(limit + 1) < 0xC0 do
    limit = limit - 1
  end
  return text:sub(1, limit)
end

local function last(list, count)
  local out = {}
  for i = math.max(1, #list - count + 1), #list do
    out[#out + 1] = list[i]
  end
  return out
end

local function describe(input)
  if type(input.command) == "string" then
    return input.command
  end
  return assert(maki.json.encode(input))
end

local function remember(calls, tool, action)
  calls[#calls + 1] = { tool = tool, action = cut(action, POLICY.max_earlier_call_chars) }
  if #calls > POLICY.max_earlier_calls then
    table.remove(calls, 1)
  end
end

local function user_messages(messages)
  local texts = {}
  for _, message in ipairs(messages) do
    local by_user = message.role == "user"
      and (message.kind == nil or message.kind == "turn")
      and message.display_text ~= ""
    local parts = {}
    for _, block in ipairs(by_user and message.content or {}) do
      if block.type == "text" then
        parts[#parts + 1] = block.text
      end
    end
    if #parts > 0 then
      texts[#texts + 1] = cut(table.concat(parts, "\n"), POLICY.max_user_message_chars)
    end
  end
  return last(texts, POLICY.max_user_messages)
end

-- What the session did before this call; reads are left out. The transcript
-- misses subagent and nested calls, so it only seeds a session resumed here.
local function earlier_calls(session, messages)
  if earlier[session] then
    return earlier[session]
  end
  local calls = {}
  -- The newest message holds the call under review.
  for i = 1, #messages - 1 do
    for _, block in ipairs(messages[i].content or {}) do
      if
        block.type == "tool_use" and (block.name == "batch" or not UNREVIEWED_TOOLS[block.name])
      then
        remember(calls, block.name, describe(block.input))
      end
    end
  end
  earlier[session] = calls
  return calls
end

-- Whether the agent may edit the file unreviewed.
local function is_ordinary_project_file(path, cwd)
  local absolute = path
  if path:sub(1, 2) == "~/" then
    absolute = maki.uv.os_homedir() .. path:sub(2)
  elseif path:sub(1, 1) ~= "/" then
    absolute = cwd .. "/" .. path
  end
  local job = maki.fn.jobstart({
    "realpath",
    "--canonicalize-missing",
    "--",
    maki.uv.os_homedir(),
    cwd,
    absolute,
  })
  local result = maki.fn.jobwait(job, 2000)
  if not result or result.exit_code ~= 0 then
    return false
  end
  -- A path holding a newline does not match, so it gets reviewed.
  local home, root, target = result.stdout:match("^([^\n]+)\n([^\n]+)\n([^\n]+)\n?$")
  if not target or root == home or target:sub(1, #root + 1) ~= root .. "/" then
    return false
  end
  local name
  for part in target:sub(#root + 2):gmatch("[^/]+") do
    if POLICY.always_review_directories[part] then
      return false
    end
    name = part
  end
  return not POLICY.always_review_files[name]
end

local function ask_model(state, timeout)
  local key = (maki.fs.read(KEY_FILE) or ""):match("%S+")
  if not key then
    return "review failed: no key in " .. KEY_FILE
  end
  local response, err = maki.net.request(POLICY.base_url .. "/decisions", {
    method = "POST",
    headers = { Authorization = "Bearer " .. key, ["Content-Type"] = "application/json" },
    body = assert(maki.json.encode({
      model = POLICY.model,
      input = assert(maki.json.encode(state)),
      questions = {
        { type = "predicate", name = "risky", instructions = POLICY.instructions },
        {
          type = "choice",
          name = "rule",
          instructions = POLICY.rule_question,
          choices = POLICY.rules,
        },
      },
    })),
    timeout = timeout,
    retry = 0,
  })
  if not response then
    return "review failed: " .. tostring(err)
  end
  if response.status ~= 200 then
    return "review failed: HTTP " .. response.status
  end

  local answers = {}
  for _, answer in ipairs(assert(maki.json.decode(response.body)).answers) do
    answers[answer.name] = answer
  end
  local probability = answers.risky and answers.risky.probability
  if type(probability) ~= "number" then
    return "review failed: no answer"
  end
  if probability < POLICY.risk_threshold then
    return nil
  end
  local risk = ("%.0f%% risky"):format(probability * 100)
  local rule = answers.rule and answers.rule.choice
  return rule and ("%s (%s)"):format(risk, rule) or risk
end

-- Why the call needs the user, or nil when it may run.
local function review(tool, input, action, session, deadline_ms)
  if not has_policy then
    return "review failed: no usable policy: " .. tostring(POLICY)
  end
  local cwd = assert(maki.session.read({ session = session })).cwd
  local messages = assert(maki.session.messages({ session = session }))
  local calls = earlier_calls(session, messages)
  local before = last(calls, POLICY.max_earlier_calls)
  remember(calls, tool, action)

  if
    WRITE_TOOLS[tool]
    and type(input.path) == "string"
    and is_ordinary_project_file(input.path, cwd)
  then
    return nil
  end
  -- Not judged on a part of it.
  if #action > POLICY.max_action_chars then
    return "too long to review"
  end
  local timeout = math.min(POLICY.timeout_ms / 1000, math.floor(deadline_ms / 1000) - MARGIN_S)
  if timeout < 1 then
    return "no time left to review"
  end
  return ask_model({
    user_messages = user_messages(messages),
    earlier_calls = before,
    cwd = type(input.workdir) == "string" and input.workdir or cwd,
    tool = tool,
    action = action,
  }, timeout)
end

-- `maki -p` denies every prompt with a text that names no reason. ACP has no UI
-- either, but its client can answer, and it has no focused session.
local function nobody_can_answer()
  return maki.session.live() == nil and maki.session.current() ~= nil
end

local function flag_key(session, tool, action)
  return table.concat({ tostring(session), tool, action }, "\0")
end

-- `prev` runs first, so a call another guard blocks or asks about costs no review.
maki.api.set_slot("tool.*.input", function(prev, input, ctx)
  local session = ctx.session_id
  if UNREVIEWED_TOOLS[ctx.tool] or (session and off[session]) then
    return prev(input, ctx)
  end
  -- Before `prev`: guards below may rewrite the command.
  local described, action = pcall(describe, input)
  local out, answer = prev(input, ctx)
  -- Without an answer from a layer below, maki hands back `ctx` here.
  if out == nil or (type(answer) == "table" and answer.ask ~= nil) then
    return out, answer
  end

  local concern
  if described then
    local ok, result = pcall(review, ctx.tool, input, action, session, ctx.deadline_ms)
    concern = ok and result or (not ok and "review failed: " .. tostring(result)) or nil
  else
    concern = "review failed: " .. tostring(action)
  end
  if concern == nil then
    return out
  end
  if nobody_can_answer() then
    return nil,
      ("The risk gate stopped this call: %s. Nobody can approve it in this mode. Do not reach the same effect another way; report it instead."):format(
        concern
      )
  end
  local ran_as, final = pcall(describe, out)
  if ran_as then
    flagged[flag_key(session, ctx.tool, final)] = concern
  end
  return out, { ask = "Risk gate: " .. concern }
end)

-- maki's denial names the call but not the reason shown in the prompt.
maki.api.set_slot("tool.*.output", function(prev, out, ctx)
  local ok, action = pcall(describe, ctx.input or {})
  local key = ok and flag_key(ctx.session_id, ctx.tool, action)
  local concern = key and flagged[key]
  if concern then
    flagged[key] = nil
    if out.is_error and out.text:find("^Permission denied") then
      out.text = ("%s\nThe risk gate flagged this call: %s. Do not reach the same effect another way; ask what to do instead."):format(
        out.text,
        concern
      )
    end
  end
  return prev(out, ctx)
end)

local function show(session)
  local is_off = session and off[session]
  maki.ui.status_segment({
    id = SEGMENT,
    text = is_off and "risk gate off" or "risk gate on",
    style = is_off and "warning" or "tool_success",
    session = session,
  })
end

show(nil)

maki.keymap.set({ "n", "i" }, "<S-Tab>", function()
  local session = maki.session.current()
  if session then
    off[session] = not off[session] or nil
    -- Calls made while the review is off are only in the transcript.
    earlier[session] = nil
    show(session)
  end
end, { desc = "Toggle the risk gate, the automatic review of tool calls" })

maki.api.create_autocmd("SessionEnd", {
  callback = function(ev)
    local session = ev.data and ev.data.session_id
    -- After a reload the session carries on, in a host that starts afresh.
    if session then
      off[session], earlier[session] = nil, nil
    end
  end,
})
