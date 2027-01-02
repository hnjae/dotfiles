-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- The plugin runs without maki:
--   luajit tests/direnv_spec.lua

local here = (arg[0]:match("^(.*)/[^/]*$") or ".")
local h = dofile(here .. "/harness.lua")
local case, eq, match, truthy = h.case, h.eq, h.match, h.truthy

local CALL_DIR = "/work/session"
local DATA_DIR = "/state/direnv"
local HOME = "/home/user"

local function new_maki(overrides)
  local state = {
    slots = {},
    commands = {},
    notes = {},
    jobs = {},
    writes = {},
    envrc = {},
    exported = "export FOO=$'bar'\n",
    exit_code = 0,
  }
  for key, value in pairs(overrides or {}) do
    state[key] = value
  end

  local fs = {}
  function fs.joinpath(...)
    return (table.concat({ ... }, "/"):gsub("//+", "/"))
  end
  function fs.normalize(path)
    return path
  end
  function fs.metadata(path)
    if state.missing == path then
      return nil
    end
    if path:match("%.envrc$") then
      return state.envrc[path] and { is_file = true } or nil
    end
    return { is_file = true, is_dir = true }
  end
  function fs.dirname(path)
    local parent = path:match("^(.*)/[^/]*$")
    if not parent or parent == "" then
      return nil
    end
    return parent
  end
  function fs.dir()
    return {}
  end
  function fs.rm() end
  function fs.mkdir() end
  function fs.write(path, content)
    state.writes[#state.writes + 1] = { path, content }
    return true
  end

  local fn = {}
  function fn.executable(name)
    return name == "direnv" and "/bin/direnv" or nil
  end
  function fn.jobstart(cmd, opts)
    opts = opts or {}
    state.jobs[#state.jobs + 1] = { cmd = cmd, opts = opts }
    if state.start_error then
      return nil, state.start_error
    end
    if state.exported and state.exported ~= "" and opts.on_stdout then
      for line in (state.exported:gsub("\n$", "") .. "\n"):gmatch("(.-)\n") do
        opts.on_stdout(1, line, "stdout", #line)
      end
    end
    return #state.jobs
  end
  function fn.jobwait()
    return { exit_code = state.exit_code, stdout = state.exported, stderr = "" }
  end

  local api = {}
  function api.set_slot(name, wrapper)
    state.slots[name] = wrapper
  end
  function api.register_command(spec)
    state.commands[spec.name] = spec
  end

  local session = {}
  function session.read()
    return { id = "s1", cwd = CALL_DIR }
  end
  function session.data_dir()
    return DATA_DIR
  end

  local log = {}
  function log.info() end
  function log.warn() end

  state.maki = {
    api = api,
    fn = fn,
    fs = fs,
    session = session,
    log = log,
    notify = function(msg, level)
      state.notes[#state.notes + 1] = { msg, level }
    end,
    uv = {
      os_homedir = function()
        return HOME
      end,
      os_getenv = function(name)
        if name == "DIRENV_DIR" then
          return state.direnv_dir
        end
      end,
    },
  }
  return state
end

local function load(state)
  _G.maki = state.maki
  dofile(here .. "/../link/config/maki/lua/plugins/direnv/init.lua")
  return state.slots["tool.bash.input"]
end

local function run(slot, command, extra)
  local input = { command = command }
  for key, value in pairs(extra or {}) do
    input[key] = value
  end
  local passed = slot(function(value)
    return value
  end, input, { session_id = "s1" })
  return passed
end

case("prefixes the command with a source of the exported env", function()
  local state = new_maki()
  local out = run(load(state), "git status")
  local written = state.writes[1]
  eq(written[2], state.exported, "env file content")
  eq(out.command, "source '" .. written[1] .. "'; git status", "command")
  eq(state.jobs[1].opts.cwd, CALL_DIR, "export cwd")
end)

case("leaves the command alone when direnv exports nothing", function()
  local state = new_maki({ exported = "" })
  local out = run(load(state), "git status")
  eq(out.command, "git status", "command")
  eq(#state.writes, 0, "writes")
end)

case("leaves the command alone when direnv fails", function()
  local state = new_maki({ exit_code = 1 })
  local out = run(load(state), "git status")
  eq(out.command, "git status", "command")
  eq(#state.notes, 1, "notices")
  eq(state.notes[1][2], "warn", "notice level")
end)

case("warns once per directory and session", function()
  local state = new_maki({ exit_code = 1 })
  local slot = load(state)
  run(slot, "git status")
  run(slot, "git log")
  eq(#state.notes, 1, "notices")
end)

case("resolves a relative workdir against the session cwd", function()
  local state = new_maki()
  run(load(state), "make", { workdir = "sub" })
  eq(state.jobs[1].opts.cwd, CALL_DIR .. "/sub", "export cwd")
end)

case("expands a home workdir", function()
  local state = new_maki()
  run(load(state), "make", { workdir = "~/project" })
  eq(state.jobs[1].opts.cwd, HOME .. "/project", "export cwd")
end)

case("takes the directory from a leading cd and keeps the command", function()
  local state = new_maki()
  local out = run(load(state), "cd sub && make test")
  eq(state.jobs[1].opts.cwd, CALL_DIR .. "/sub", "export cwd")
  eq(out.workdir, "sub", "workdir")
  eq(out.command, "source '" .. state.writes[1][1] .. "'; make test", "command")
end)

case("leaves a call alone inside the environment direnv already loaded", function()
  local state = new_maki({ direnv_dir = "-" .. CALL_DIR })
  local out = run(load(state), "git status")
  eq(out.command, "git status", "command")
  eq(#state.jobs, 0, "jobs")
end)

case("leaves a subdirectory of that environment alone", function()
  local state = new_maki({ direnv_dir = CALL_DIR })
  local out = run(load(state), "make", { workdir = "sub" })
  eq(out.command, "make", "command")
  eq(#state.jobs, 0, "jobs")
end)

case("exports when a nested .envrc starts a new environment", function()
  local state = new_maki({ direnv_dir = CALL_DIR })
  state.envrc[CALL_DIR .. "/sub/.envrc"] = true
  local out = run(load(state), "make", { workdir = "sub" })
  match(out.command, "^source '", "command")
  eq(state.jobs[1].opts.cwd, CALL_DIR .. "/sub", "export cwd")
end)

case("exports for a directory outside that environment", function()
  local state = new_maki({ direnv_dir = "/elsewhere" })
  local out = run(load(state), "make", { workdir = "sub" })
  match(out.command, "^source '", "command")
end)

case("leaves a command untouched when its directory is gone", function()
  local state = new_maki({ missing = CALL_DIR .. "/sub" })
  local out = run(load(state), "make", { workdir = "sub" })
  eq(out.command, "make", "command")
  eq(#state.jobs, 0, "jobs")
end)

case("quotes a path the shell would otherwise split", function()
  local state = new_maki()
  state.maki.session.data_dir = function()
    return "/state/it's here"
  end
  local out = run(load(state), "true")
  eq(out.command, "source '/state/it'\\''s here/call-1.sh'; true", "command")
end)

case("allows the session directory with /direnv-allow", function()
  local state = new_maki()
  load(state)
  local command = state.commands["/direnv-allow"]
  truthy(command, "command registered")
  command.handler({ args = "", fargs = {} })
  eq(state.jobs[1].cmd[1], "direnv", "binary")
  eq(state.jobs[1].cmd[2], "allow", "subcommand")
  eq(state.jobs[1].opts.cwd, CALL_DIR, "cwd")
  eq(state.notes[1][2], "info", "notice level")
end)

case("allows a directory named as an argument", function()
  local state = new_maki()
  load(state)
  state.commands["/direnv-allow"].handler({ args = "sub", fargs = { "sub" } })
  eq(state.jobs[1].opts.cwd, CALL_DIR .. "/sub", "cwd")
end)

case("loads nothing when direnv is missing", function()
  local state = new_maki()
  state.maki.fn.executable = function()
    return nil
  end
  load(state)
  eq(state.slots["tool.bash.input"], nil, "slot")
end)

h.report()
