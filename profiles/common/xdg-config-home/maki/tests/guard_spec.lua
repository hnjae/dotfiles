-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- The build guard and `/guard` run without maki:
--   luajit tests/guard_spec.lua

local here = (arg[0]:match("^(.*)/[^/]*$") or ".")
local h = dofile(here .. "/harness.lua")
local case, eq, truthy = h.case, h.eq, h.truthy

local WRITE_TOOLS = { "write", "edit", "multiedit", "edit_lines", "insert_lines" }

local function load()
  local state = {
    slots = {},
    commands = {},
    flashes = {},
    notes = {},
    session = "s1",
  }
  _G.maki = {
    api = {
      set_slot = function(name, fn)
        state.slots[name] = fn
      end,
      register_command = function(spec)
        state.commands[spec.name] = spec
      end,
    },
    session = {
      current = function()
        return state.session
      end,
    },
    ui = {
      flash = function(message)
        state.flashes[#state.flashes + 1] = message
      end,
    },
    notify = function(message, level)
      state.notes[#state.notes + 1] = { message, level }
    end,
  }
  state.guard = dofile(here .. "/../lua/plugins/guard/build.lua")
  package.loaded["plugins.guard.build"] = nil
  package.preload["plugins.guard.build"] = function()
    return state.guard
  end
  dofile(here .. "/../lua/config/commands/guard.lua")
  return state
end

-- One layer call. `ran` is true when the gate handed the call to the rest of
-- the chain, and `ask` is the approval it raised instead.
local function call(state, tool, path, session)
  local ran = false
  local ctx = {
    tool = tool,
    session_id = function()
      return session
    end,
  }
  local _, ask = state.slots["tool." .. tool .. ".input"](function()
    ran = true
  end, { path = path }, ctx)
  return ran, ask
end

local function asks(ask)
  return type(ask) == "table" and ask.ask ~= nil
end

local function run(state, args)
  state.commands["/guard"].handler({ args = table.concat(args, " "), fargs = args })
end

case("asks before a guarded basename", function()
  local state = load()
  local ran, ask = call(state, "write", "/work/justfile", "s1")
  eq(ran, false, "prev called")
  eq(asks(ask), true, "ask raised")
end)

case("asks before a guarded suffix", function()
  local state = load()
  local ran, ask = call(state, "write", "/work/flake.just", "s1")
  eq(ran, false, "prev called")
  eq(asks(ask), true, "ask raised")
end)

case("asks when the call names no session", function()
  local state = load()
  eq(call(state, "write", "/work/justfile", nil), false, "prev called")
end)

case("passes a file no build tool reads", function()
  local state = load()
  eq(call(state, "write", "/work/notes.txt", "s1"), true, "prev called")
end)

case("every write tool carries the layer", function()
  local state = load()
  for _, tool in ipairs(WRITE_TOOLS) do
    truthy(state.slots["tool." .. tool .. ".input"], tool)
  end
end)

case("/guard build off skips the ask for that session only", function()
  local state = load()
  run(state, { "build", "off" })
  eq(call(state, "write", "/work/justfile", "s1"), true, "session turned off")
  local ran, ask = call(state, "write", "/work/justfile", "s2")
  eq(ran, false, "other session")
  eq(asks(ask), true, "other session ask")
end)

case("/guard build on brings the ask back", function()
  local state = load()
  run(state, { "build", "off" })
  run(state, { "build", "on" })
  eq(call(state, "write", "/work/justfile", "s1"), false, "prev called")
end)

case("/guard build reports the state without changing it", function()
  local state = load()
  run(state, { "build", "off" })
  run(state, { "build" })
  eq(state.guard.is_off("s1"), true, "state kept")
  eq(#state.notes, 0, "warnings")
  eq(#state.flashes, 2, "reports")
end)

case("/guard rejects a state it cannot set", function()
  local state = load()
  run(state, { "build", "maybe" })
  eq(state.guard.is_off("s1"), false, "state changed")
  eq(state.notes[1] and state.notes[1][2], "warn", "level")
end)

case("/guard rejects a guard it does not know", function()
  local state = load()
  run(state, { "nope", "off" })
  eq(state.notes[1] and state.notes[1][2], "warn", "level")
end)

case("/guard rejects too many arguments", function()
  local state = load()
  run(state, { "build", "off", "extra" })
  eq(state.guard.is_off("s1"), false, "state changed")
  eq(state.notes[1] and state.notes[1][2], "warn", "level")
end)

h.report()
