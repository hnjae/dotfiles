-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- `/guard <name> [on|off|status]` turns one guard's prompt off for this
-- session, or reports where it stands. No argument means `status`.
--
-- Only that guard's prompt goes away. A guard that skips its own ask calls
-- `prev`, so the other guard layers still run, and maki's own permission rules
-- still decide what `permissions.toml` does not allow.

-- Where each guard lives. A guard module answers `is_off(session_id)`,
-- `set_off(session_id, value)`, and a `label` naming what its prompt skips.
local GUARDS = {
  build = "plugins.guard.build",
}

local STATES = {
  on = false,
  off = true,
}

local function usage()
  local names = {}
  for name in pairs(GUARDS) do
    names[#names + 1] = name
  end
  table.sort(names)
  return "/guard <" .. table.concat(names, "|") .. "> [on|off|status]"
end

local function reject(message)
  maki.notify("/guard: " .. message .. ". " .. usage(), "warn")
end

maki.api.register_command({
  name = "/guard",
  description = "Turn a guard's prompt off for this session",
  nargs = "*",
  handler = function(opts)
    local name = opts.fargs[1]
    local state = opts.fargs[2]
    if name == nil or opts.fargs[3] ~= nil then
      reject("wrong number of arguments")
      return
    end

    local module = GUARDS[name]
    if module == nil then
      reject(("no guard named %q"):format(name))
      return
    end
    if state ~= nil and state ~= "status" and STATES[state] == nil then
      reject(("expected on, off, or status, got %q"):format(state))
      return
    end

    local session_id = maki.session.current()
    if not session_id then
      maki.notify("/guard: no session", "error")
      return
    end

    -- Required inside the handler, not at the top of the file: `config` loads
    -- before `plugins`, and loading a guard early would register its layer
    -- below the other guards', handing them the first look at every call.
    local guard = require(module)
    local off
    if state == nil or state == "status" then
      off = guard.is_off(session_id)
    else
      off = STATES[state]
      guard.set_off(session_id, off)
    end

    maki.ui.flash(
      ("/guard: %s is %s for this session"):format(guard.label, off and "skipped" or "back")
    )
  end,
})
