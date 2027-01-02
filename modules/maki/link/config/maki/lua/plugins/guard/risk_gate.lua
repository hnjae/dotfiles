-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Have a decision model review each tool call before it runs, and ask the user
-- about the risky ones. Shift+Tab turns it on and off for the session; a new
-- session starts with it on. `/unattended` makes it decide without the user,
-- and deny what maki itself would ask, in every session until it is turned off
-- or maki exits: maki 0.8.3 has no way to close a prompt that nobody answers.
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
local STATE_PROGRAM = maki.uv.os_homedir() .. "/.local/libexec/dotfiles/risk-gate/risk-gate-state"
local STATE_TIMEOUT_MS = 5000
-- Linux refuses a longer argument (128 KiB).
local MAX_STATE_BYTES = 120000

local NO_WORKAROUND =
  "Do not retry this operation or attempt any workaround (other tools, flags, or paths)."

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
  policy.block_rules = set(policy.block_rules)
  policy.always_review_directories = set(policy.always_review_directories)
  policy.always_review_files = set(policy.always_review_files)
  return policy
end

local has_policy, POLICY = pcall(load_policy)

-- Per session id. A subagent's calls arrive under the session that spawned it.
local off = {}
local earlier = {}
local unattended = false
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
  -- Twice the limit: risk-gate-state cuts at it, after it masked secrets.
  local limit = 2 * POLICY.max_earlier_call_chars
  calls[#calls + 1] = { tool = tool, action = cut(action, limit) }
  if #calls > POLICY.max_earlier_calls then
    table.remove(calls, 1)
  end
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

local function to_absolute(path, cwd)
  if path:sub(1, 2) == "~/" then
    return maki.uv.os_homedir() .. path:sub(2)
  end
  return path:sub(1, 1) == "/" and path or cwd .. "/" .. path
end

-- Whether the agent may edit the file unreviewed.
local function is_ordinary_project_file(path, cwd)
  local job = maki.fn.jobstart({
    "realpath",
    "--canonicalize-missing",
    "--",
    maki.uv.os_homedir(),
    cwd,
    to_absolute(path, cwd),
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
  for part in target:gmatch("[^/]+") do
    if POLICY.always_review_directories[part] then
      return false
    end
    name = part
  end
  return not POLICY.always_review_files[name]
end

-- A review that ended without an answer.
local function failed(why)
  return { failure = why }
end

-- The line that the user sees.
local function summary(concern)
  if concern.failure then
    return "review failed: " .. concern.failure
  end
  return concern.rule and ("%s (%s)"):format(concern.risk, concern.rule.value) or concern.risk
end

local function rule_line(concern)
  local rule = concern.rule
  return rule and ("\n\nRule: %s. %s"):format(rule.value, rule.description) or ""
end

-- What the agent gets for a call that Risk Gate refuses itself.
local function blocked_message(concern)
  local guard = "BLOCKED by Risk Gate, an external guard that reviews tool calls\n\nReason: "
  if concern.failure then
    return guard
      .. ("Risk Gate could not review this call (%s). It did not judge the call risky."):format(
        concern.failure
      )
      .. "\n\nDo not attempt any workaround (other tools, flags, or paths). Report the failure to the user."
  end
  return guard
    .. concern.risk
    .. (concern.blocked and "" or ", and nobody can approve it in this mode")
    .. rule_line(concern)
    .. "\n\n"
    .. NO_WORKAROUND
    .. " Approval in chat does not lift this block. Report the block to the user, who can run the command manually, and continue with the rest of the task."
end

-- What the agent gets for a call that the user refused.
local function denied_message(concern)
  return "DENIED by the user, when Risk Gate asked for approval\n\nReason for asking: "
    .. (concern.risk or summary(concern))
    .. rule_line(concern)
    .. "\n\n"
    .. NO_WORKAROUND
    .. " Ask the user what to do instead."
end

-- The state with the scripts that the action runs, and without secrets, as JSON.
-- maki cannot write to a job's stdin, so the state is an argument.
local function prepare(state)
  local payload = assert(maki.json.encode(state))
  while #payload > MAX_STATE_BYTES and #state.earlier_calls > 0 do
    table.remove(state.earlier_calls, 1)
    payload = assert(maki.json.encode(state))
  end
  local job = maki.fn.jobstart({ STATE_PROGRAM, payload })
  local result = job and maki.fn.jobwait(job, STATE_TIMEOUT_MS)
  if not result or result.exit_code ~= 0 then
    return nil
  end
  return result.stdout
end

-- Why the call may not simply run, or nil when it may.
local function ask_model(state, timeout)
  local key = (maki.fs.read(KEY_FILE) or ""):match("%S+")
  if not key then
    return failed("no key in " .. KEY_FILE)
  end
  local prepared = prepare(state)
  if not prepared then
    return failed("risk-gate-state could not prepare the request")
  end
  local response, err = maki.net.request(POLICY.base_url .. "/decisions", {
    method = "POST",
    headers = { Authorization = "Bearer " .. key, ["Content-Type"] = "application/json" },
    body = assert(maki.json.encode({
      model = POLICY.model,
      input = prepared,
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
    return failed(tostring(err))
  end
  if response.status ~= 200 then
    return failed("HTTP " .. response.status)
  end

  local answers = {}
  for _, answer in ipairs(assert(maki.json.decode(response.body)).answers) do
    answers[answer.name] = answer
  end
  local probability = answers.risky and answers.risky.probability
  if type(probability) ~= "number" then
    return failed("no answer")
  end
  if probability < POLICY.risk_threshold then
    return nil
  end
  local concern = {
    risk = ("%.0f%% risky"):format(probability * 100),
    denied = probability >= POLICY.deny_threshold,
  }
  for _, rule in ipairs(POLICY.rules) do
    if answers.rule and answers.rule.choice == rule.value then
      concern.rule = rule
      concern.blocked = probability >= POLICY.block_threshold and POLICY.block_rules[rule.value]
    end
  end
  return concern
end

-- Why the call may not simply run, or nil when it may.
local function review(tool, input, action, session, deadline_ms)
  if not has_policy then
    return failed("no usable policy: " .. tostring(POLICY))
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
    return failed("the call is too long")
  end
  local timeout = math.min(POLICY.timeout_ms / 1000, math.floor(deadline_ms / 1000) - MARGIN_S)
  if timeout < 1 then
    return failed("no time left")
  end
  return ask_model({
    earlier_calls = before,
    cwd = type(input.workdir) == "string" and to_absolute(input.workdir, cwd) or cwd,
    tool = tool,
    action = action,
  }, timeout)
end

-- `maki -p` denies every prompt with a text that names no reason. An ACP client
-- can answer, but a prompt there would stall an unattended run. Neither has a UI.
local function nobody_can_answer()
  return unattended or maki.session.live() == nil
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
    concern = result
    if not ok then
      concern = failed(tostring(result))
    end
  else
    concern = failed(tostring(action))
  end
  if concern == nil then
    return out
  end
  if concern.blocked then
    return nil, blocked_message(concern)
  end
  if nobody_can_answer() then
    if concern.failure or concern.denied then
      return nil, blocked_message(concern)
    end
    return out
  end
  local ran_as, final = pcall(describe, out)
  if ran_as then
    flagged[flag_key(session, ctx.tool, final)] = concern
  end
  return out, { ask = "Risk gate: " .. summary(concern) }
end)

-- maki's own prompts, for a call that no rule in permissions.toml covers, would
-- stall the same runs.
maki.api.set_slot("permission.prompt", function(prev, req, ctx)
  if nobody_can_answer() then
    return {
      decision = "deny",
      guidance = "This call needs an approval, and nobody can give it in this mode. "
        .. NO_WORKAROUND
        .. " Report the denial to the user, and continue with the rest of the task.",
    }
  end
  return prev(req, ctx)
end)

-- maki's denial names the call but not the reason shown in the prompt.
maki.api.set_slot("tool.*.output", function(prev, out, ctx)
  local ok, action = pcall(describe, ctx.input or {})
  local key = ok and flag_key(ctx.session_id, ctx.tool, action)
  local concern = key and flagged[key]
  if concern then
    flagged[key] = nil
    if out.is_error and out.text:find("^Permission denied") then
      out.text = out.text .. "\n\n" .. denied_message(concern)
    end
  end
  return prev(out, ctx)
end)

local function show(session)
  local is_off = session and off[session]
  local on = unattended and "risk gate unattended" or "risk gate on"
  maki.ui.status_segment({
    id = SEGMENT,
    text = is_off and "risk gate off" or on,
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

maki.api.register_command({
  name = "/unattended",
  description = "Toggle whether the risk gate decides without asking",
  handler = function()
    unattended = not unattended
    show(nil)
    for _, session in ipairs(maki.session.live() or {}) do
      show(session.id)
    end
  end,
})

maki.api.create_autocmd("SessionEnd", {
  callback = function(ev)
    local session = ev.data and ev.data.session_id
    -- After a reload the session carries on, in a host that starts afresh.
    if session then
      off[session], earlier[session] = nil, nil
    end
  end,
})
