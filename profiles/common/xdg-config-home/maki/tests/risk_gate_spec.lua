-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- The risk gate runs without maki and without the review model:
--   luajit tests/risk_gate_spec.lua

local here = (arg[0]:match("^(.*)/[^/]*$") or ".")
local h = dofile(here .. "/harness.lua")
local case, eq, match = h.case, h.eq, h.match

local HOME = "/home/user"
local CWD = "/work"

local function policy()
  return {
    base_url = "https://proxy.test/v1",
    model = "reviewer",
    timeout_ms = 10000,
    risk_threshold = 0.35,
    max_action_chars = 100,
    max_user_messages = 5,
    max_user_message_chars = 100,
    max_earlier_calls = 5,
    max_earlier_call_chars = 100,
    rule_question = "Which?",
    rules = { { value = "lost work", description = "Discarding work." } },
    always_review_directories = { ".git" },
    always_review_files = { ".envrc" },
  }
end

-- JSON passes through as Lua tables, so a request body can be read back.
local function load(probability, files)
  local state = { slots = {}, keys = {}, requests = {}, ui = true, probability = probability }
  local function identity(value)
    return value
  end
  _G.maki = {
    uv = {
      os_getenv = function() end,
      os_homedir = function()
        return HOME
      end,
    },
    api = {
      set_slot = function(name, fn)
        state.slots[name] = fn
      end,
      create_autocmd = function() end,
    },
    keymap = {
      set = function(_, lhs, fn)
        state.keys[lhs] = fn
      end,
    },
    json = {
      encode = function(value)
        return type(value) == "table" and value.content and "{write}" or value
      end,
      decode = identity,
    },
    fs = {
      read = function(path)
        local name = path:match("/risk%-gate/(.*)$")
        if not name then
          return "key\n"
        end
        return (files or { ["policy.json"] = policy(), ["instructions.md"] = "Only:\n{{rules}}\n" })[name]
      end,
    },
    fn = {
      jobstart = function(argv)
        return argv
      end,
      jobwait = function(argv)
        return { exit_code = 0, stdout = table.concat({ unpack(argv, #argv - 2) }, "\n") .. "\n" }
      end,
    },
    net = {
      request = function(_, opts)
        state.requests[#state.requests + 1] = opts.body.input
        if state.throws then
          error("connection reset")
        end
        return {
          status = state.status or 200,
          body = {
            answers = {
              { name = "risky", probability = state.probability },
              { name = "rule", choice = "lost work" },
            },
          },
        }
      end,
    },
    session = {
      current = function()
        return "s1"
      end,
      live = function()
        return state.ui and {} or nil
      end,
      read = function()
        return { cwd = state.cwd or CWD }
      end,
      messages = function()
        return {
          { role = "user", content = { { type = "text", text = "tidy up" } } },
          { role = "user", kind = "observation", content = { { type = "text", text = "report" } } },
          { role = "assistant", content = {} },
        }
      end,
    },
    ui = { status_segment = function() end },
  }
  dofile(here .. "/../lua/plugins/guard/risk_gate.lua")
  return state
end

-- maki's own end of the chain hands back every argument.
local function default(input, ctx)
  return input, ctx
end

local function call(state, tool, input, prev)
  local ctx = { tool = tool, session_id = "s1", deadline_ms = state.deadline_ms or 60000 }
  local out, answer = state.slots["tool.*.input"](prev or default, input, ctx)
  if out == nil then
    return "blocked", answer
  end
  if type(answer) == "table" and answer.ask then
    return "asked", answer.ask
  end
  return "ran"
end

local BASH = { command = "git stash drop" }

case("asks about a risky call and names the rule", function()
  local verdict, reason = call(load(0.9), "bash", BASH)
  eq(verdict, "asked")
  match(reason, "lost work")
end)

case("lets a safe call run", function()
  eq(call(load(0.1), "bash", BASH), "ran")
end)

case("blocks a risky call nobody can approve", function()
  local state = load(0.9)
  state.ui = false
  local verdict, reason = call(state, "bash", BASH)
  eq(verdict, "blocked")
  match(reason, "lost work")
end)

for name, break_it in pairs({
  ["the request throws"] = function(state)
    state.throws = true
  end,
  ["the proxy answers with an error"] = function(state)
    state.status = 500
  end,
  ["the answer has no probability"] = function(state)
    state.probability = nil
  end,
  ["maki would drop the layer first"] = function(state)
    state.deadline_ms = 1000
  end,
}) do
  case("asks when " .. name, function()
    local state = load(0.1)
    break_it(state)
    eq(call(state, "bash", BASH), "asked")
  end)
end

case("asks about every call, edits included, without a usable policy", function()
  for _, files in ipairs({ {}, { ["policy.json"] = policy(), ["instructions.md"] = "no rules" } }) do
    local state = load(0.1, files)
    eq(call(state, "bash", BASH), "asked")
    eq(call(state, "write", { path = "a.lua", content = "x" }), "asked")
    eq(call(state, "read", { path = "a.lua" }), "ran")
  end
end)

case("keeps the answer of a guard below", function()
  local state = load(0.1)
  eq(
    call(state, "bash", BASH, function()
      return nil, "no"
    end),
    "blocked"
  )
  eq(
    call(state, "bash", BASH, function(input)
      return input, { ask = "sure?" }
    end),
    "asked"
  )
  eq(#state.requests, 0, "reviews spent")
end)

case("reviews an edit only outside the project's ordinary files", function()
  local state = load(0.9)
  for _, path in ipairs({ "src/a.lua", CWD .. "/a.lua" }) do
    eq(call(state, "write", { path = path, content = "x" }), "ran", path)
  end
  for _, path in ipairs({ ".envrc", ".git/hooks/pre-commit", "/etc/hosts", "~/a", "/workspace/a" }) do
    eq(call(state, "write", { path = path, content = "x" }), "asked", path)
  end
  state.cwd = HOME
  eq(call(state, "write", { path = "a.lua", content = "x" }), "asked", "in the home directory")
end)

case("does not review a tool that only reads", function()
  local state = load(0.9)
  eq(call(state, "read", { path = "/etc/hosts" }), "ran")
  eq(#state.requests, 0, "reviews spent")
end)

case("takes permission from the user's own messages only", function()
  local state = load(0.1)
  call(state, "bash", { command = "make" })
  call(state, "bash", BASH)
  local input = state.requests[2]
  eq(table.concat(input.user_messages, "|"), "tidy up")
  eq(input.earlier_calls[1].action, "make")
  eq(input.action, BASH.command)
end)

case("Shift+Tab turns the review off and on again", function()
  local state = load(0.9)
  state.keys["<S-Tab>"]()
  eq(call(state, "bash", BASH), "ran")
  state.keys["<S-Tab>"]()
  eq(call(state, "bash", BASH), "asked")
end)

h.report()
