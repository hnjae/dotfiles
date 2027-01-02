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
    risk_threshold = 0.5,
    deny_threshold = 0.8,
    block_threshold = 0.95,
    block_rules = { "destroyed data" },
    max_action_chars = 100,
    max_earlier_calls = 5,
    max_earlier_call_chars = 100,
    rule_question = "Which?",
    rules = {
      { value = "lost work", description = "Discarding work." },
      { value = "destroyed data", description = "Destroying data." },
    },
    always_review_directories = { ".git" },
    always_review_files = { ".envrc" },
  }
end

-- JSON passes through as Lua tables, so a request body can be read back.
local function load(probability, files)
  local state = {
    slots = {},
    keys = {},
    commands = {},
    requests = {},
    ui = true,
    probability = probability,
  }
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
      register_command = function(command)
        state.commands[command.name] = command.handler
      end,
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
        if argv[1]:match("risk%-gate%-state$") then
          return { exit_code = state.unprepared and 1 or 0, stdout = argv[2] }
        end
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
              { name = "rule", choice = state.rule or "lost work" },
            },
          },
        }
      end,
    },
    session = {
      current = function()
        return not state.acp and "s1" or nil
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

case("refuses a call of a block rule without asking, from the block threshold on", function()
  local state = load(0.96)
  eq(call(state, "bash", BASH), "asked", "another rule")
  state.rule = "destroyed data"
  local verdict, reason = call(state, "bash", BASH)
  eq(verdict, "blocked")
  match(reason, "destroyed data")
  state.probability = 0.9
  eq(call(state, "bash", BASH), "asked", "below the threshold")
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

case("applies the higher deny threshold when nobody can answer", function()
  local state = load(0.7)
  eq(call(state, "bash", BASH), "asked")
  state.ui = false
  eq(call(state, "bash", BASH), "ran")
  state.status = 500
  eq(call(state, "bash", BASH), "blocked", "a failed review")
end)

case("never asks an ACP client", function()
  local state = load(0.9)
  state.ui, state.acp = false, true
  eq(call(state, "bash", BASH), "blocked")
  state.probability = 0.7
  eq(call(state, "bash", BASH), "ran")
end)

case("/unattended decides without asking until it is turned off", function()
  local state = load(0.9)
  state.commands["/unattended"]()
  eq(call(state, "bash", BASH), "blocked")
  state.probability = 0.7
  eq(call(state, "bash", BASH), "ran")
  state.status = 500
  eq(call(state, "bash", BASH), "blocked", "a failed review")
  state.status = nil
  state.commands["/unattended"]()
  eq(call(state, "bash", BASH), "asked")
end)

case("denies what maki itself would ask when nobody can answer", function()
  local state = load(0.1)
  local function prompt()
    return state.slots["permission.prompt"](function()
      return "prompt"
    end, { tool = "webfetch", input = {} }, {})
  end
  eq(prompt(), "prompt")
  state.commands["/unattended"]()
  eq(prompt().decision, "deny")
  state.commands["/unattended"]()
  state.ui, state.acp = false, true
  eq(prompt().decision, "deny", "under ACP")
end)

for name, break_it in pairs({
  ["the request throws"] = function(state)
    state.throws = true
  end,
  ["the proxy answers with an error"] = function(state)
    state.status = 500
  end,
  ["the request cannot be prepared"] = function(state)
    state.unprepared = true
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
  for _, path in ipairs(
    { ".envrc", ".git/hooks/pre-commit", "/etc/hosts", "~/a", "/workspace/a" }
  ) do
    eq(call(state, "write", { path = path, content = "x" }), "asked", path)
  end
  state.cwd = HOME
  eq(call(state, "write", { path = "a.lua", content = "x" }), "asked", "in the home directory")
  state.cwd = CWD .. "/.git"
  eq(call(state, "write", { path = "a.lua", content = "x" }), "asked", "in a protected directory")
end)

case("does not review a tool that only reads", function()
  local state = load(0.9)
  eq(call(state, "read", { path = "/etc/hosts" }), "ran")
  eq(#state.requests, 0, "reviews spent")
end)

case("sends the calls before this one and nothing the user wrote", function()
  local state = load(0.1)
  call(state, "bash", { command = "make" })
  call(state, "bash", BASH)
  local input = state.requests[2]
  eq(input.user_messages, nil)
  eq(input.earlier_calls[1].action, "make")
  eq(input.action, BASH.command)
end)

case("resolves a relative workdir against the session's directory", function()
  local state = load(0.1)
  for workdir, cwd in pairs({ sub = CWD .. "/sub", ["/tmp"] = "/tmp" }) do
    call(state, "bash", { command = "bash x.sh", workdir = workdir })
    eq(state.requests[#state.requests].cwd, cwd)
  end
end)

case("Shift+Tab turns the review off and on again", function()
  local state = load(0.9)
  state.keys["<S-Tab>"]()
  eq(call(state, "bash", BASH), "ran")
  state.keys["<S-Tab>"]()
  eq(call(state, "bash", BASH), "asked")
end)

h.report()
