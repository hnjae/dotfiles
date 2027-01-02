-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Load each bash call's direnv environment.
--
-- The bash tool spawns `bash -c` with a fixed env and offers no way to add to
-- it, so `tool.bash.input` is the only seam. This layer runs
-- `direnv export bash` for the call's directory, writes the output under the
-- session's data directory, and prefixes the command with `source <file>;`.
--
-- The prefix is its own simple command on purpose. Wrapping the whole call
-- (`direnv exec <dir> bash -c '<command>'`) or an `eval "$(direnv ...)"`
-- prefix leaves tree-sitter one command, and permissions resolve per command:
-- a denied command would stop matching its deny rule.
--
-- The export goes to a file because `direnv export` carries DIRENV_DIFF,
-- DIRENV_WATCHES, and PATH as several KiB, which inline would sit in every
-- transcript header.
--
-- The directory is the call's `workdir`, a leading `cd <dir> &&`, or the
-- session's cwd. A `cd` later in the command does not reload it. A call
-- inside the directory direnv already loaded into maki's own environment is
-- left alone: the child inherits it.

local EXPORT_TIMEOUT_MS = 60000
local SOURCE_PREFIX = "source "

if not maki.fn.executable("direnv") then
  maki.log.info("direnv: binary not found, bash env injection off")
  return
end

local seq = 0
local warned = {}

local function home_dir()
  return maki.uv.os_homedir()
end

local function expand_home(path)
  if path == "~" then
    return home_dir()
  end
  if path:sub(1, 2) == "~/" then
    return maki.fs.joinpath(home_dir(), path:sub(3))
  end
  return path
end

local function absolute(path, cwd)
  if path:sub(1, 1) == "/" then
    return path
  end
  if not cwd then
    return nil
  end
  return maki.fs.joinpath(cwd, path)
end

local function quote(text)
  return "'" .. text:gsub("'", "'\\''") .. "'"
end

-- maki inherits the env of the shell that started it, so a call inside the
-- directory direnv already loaded needs no export. A .envrc between the call
-- and that directory is a different environment, so it still gets one.
local function inherited_dir()
  local raw = maki.uv.os_getenv("DIRENV_DIR")
  if not raw or raw == "" then
    return nil
  end
  if raw:sub(1, 1) == "-" then
    raw = raw:sub(2)
  end
  if raw == "" then
    return nil
  end
  return maki.fs.normalize(raw)
end

local loaded_dir = inherited_dir()

local function already_loaded(dir)
  if not loaded_dir then
    return false
  end
  if dir == loaded_dir then
    return true
  end
  if dir:sub(1, #loaded_dir + 1) ~= loaded_dir .. "/" then
    return false
  end
  local current = dir
  while current and #current > #loaded_dir do
    if maki.fs.metadata(maki.fs.joinpath(current, ".envrc")) then
      return false
    end
    current = maki.fs.dirname(current)
  end
  return true
end

local PLAIN_CD = "^%s*cd%s+([%w%._/~%-]+)%s*&&%s*(.+)$"

-- The bash tool treats a leading `cd <dir> &&` as its workdir. Doing the same
-- here loads the environment the command will actually run in.
local function split_cd(command)
  local dir, rest = command:match(PLAIN_CD)
  if not dir then
    return nil
  end
  return dir, rest
end

local function is_dir(path)
  local meta = maki.fs.metadata(path)
  return meta and meta.is_dir and path or nil
end

-- Return the directory to load and the command to run, or nil to leave the
-- call alone.
local function resolve(input, ctx)
  local session = maki.session.read({ session = ctx.session_id })
  local cwd = session and session.cwd
  local command = input.command
  local workdir = input.workdir
  if type(workdir) ~= "string" or workdir == "" then
    workdir = nil
  end
  if not workdir then
    local cd_dir, rest = split_cd(command)
    if cd_dir then
      workdir, command = cd_dir, rest
    end
  end
  local dir
  if workdir then
    dir = absolute(expand_home(workdir), cwd)
  else
    dir = cwd
  end
  if not dir then
    return nil
  end
  local normalized = maki.fs.normalize(dir)
  if not normalized then
    return nil
  end
  dir = is_dir(normalized)
  if not dir then
    return nil
  end
  return dir, command, workdir
end

local function export_env(dir)
  local lines = {}
  local id, err = maki.fn.jobstart({ "direnv", "export", "bash" }, {
    cwd = dir,
    stderr = false,
    on_stdout = function(_, line)
      lines[#lines + 1] = line
    end,
  })
  if not id then
    return nil, err
  end
  local result, wait_err = maki.fn.jobwait(id, EXPORT_TIMEOUT_MS)
  if not result then
    return nil, wait_err
  end
  if result.exit_code ~= 0 then
    return nil,
      "direnv export exited "
        .. tostring(result.exit_code)
        .. " (run /direnv-allow when the .envrc is new)"
  end
  if #lines == 0 then
    return ""
  end
  return table.concat(lines, "\n") .. "\n"
end

local function create_private(path)
  local id = maki.fn.jobstart({ "bash", "-c", "umask 077; : > " .. quote(path) })
  if not id then
    return false
  end
  local result = maki.fn.jobwait(id, 5000)
  return result ~= nil and result.exit_code == 0
end

local function write_env(ctx, text)
  local dir, err = maki.session.data_dir({ session = ctx.session_id })
  if not dir then
    return nil, err
  end
  maki.fs.mkdir(dir, { parents = true })
  seq = seq + 1
  local path = maki.fs.joinpath(dir, ("call-%d.sh"):format(seq))
  -- The state directories are 0755, and an .envrc can export secrets, so the
  -- file is created under umask 077 before any content goes in.
  if not create_private(path) then
    return nil, "cannot create " .. path
  end
  local ok, write_err = maki.fs.write(path, text)
  if not ok then
    return nil, write_err
  end
  return path
end

local function warn_once(ctx, dir, reason)
  maki.log.warn(("direnv: %s: %s"):format(dir, reason))
  local key = (ctx.session_id or "") .. "|" .. dir
  if warned[key] then
    return
  end
  warned[key] = true
  maki.notify(("direnv: %s: %s"):format(dir, reason), "warn", { title = "maki" })
end

maki.api.set_slot("tool.bash.input", function(prev, input, ctx)
  if type(input) ~= "table" or type(input.command) ~= "string" or input.command:match("^%s*$") then
    return prev(input, ctx)
  end
  local dir, command, workdir = resolve(input, ctx)
  if not dir or already_loaded(dir) then
    return prev(input, ctx)
  end
  local text, err = export_env(dir)
  if not text then
    warn_once(ctx, dir, tostring(err))
    return prev(input, ctx)
  end
  if text == "" then
    return prev(input, ctx)
  end
  local path, write_err = write_env(ctx, text)
  if not path then
    maki.log.warn("direnv: cannot write the env file: " .. tostring(write_err))
    return prev(input, ctx)
  end
  input.command = SOURCE_PREFIX .. quote(path) .. "; " .. command
  if workdir then
    input.workdir = workdir
  end
  return prev(input, ctx)
end)

local function allow_dir(opts)
  local arg = opts.fargs and opts.fargs[1]
  if arg and arg ~= "" then
    local session = maki.session.read()
    local cwd = session and session.cwd
    local dir = absolute(expand_home(arg), cwd)
    return dir and maki.fs.normalize(dir) or nil
  end
  local session = maki.session.read()
  return session and session.cwd
end

maki.api.register_command({
  name = "/direnv-allow",
  description = "Allow the .envrc direnv finds for the session directory",
  nargs = "?",
  handler = function(opts)
    local dir = allow_dir(opts)
    if not dir then
      maki.notify("direnv: no directory to allow", "warn", { title = "maki" })
      return
    end
    local last = nil
    local id, err = maki.fn.jobstart({ "direnv", "allow" }, {
      cwd = dir,
      on_stderr = function(_, line)
        last = line
      end,
    })
    if not id then
      maki.notify("direnv: " .. tostring(err), "warn", { title = "maki" })
      return
    end
    local result, wait_err = maki.fn.jobwait(id, EXPORT_TIMEOUT_MS)
    if not result or result.exit_code ~= 0 then
      local reason = wait_err or (last and last:gsub("^direnv: ", "")) or "failed"
      maki.notify("direnv: " .. reason, "warn", { title = "maki" })
      return
    end
    maki.notify("direnv: allowed " .. dir, "info", { title = "maki" })
  end,
})
