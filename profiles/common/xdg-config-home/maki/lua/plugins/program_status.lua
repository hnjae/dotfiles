-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Report maki's agent state through the Program Status Protocol (OSC 7501).
--
-- The terminal learns agent state from OSC 7501 on the pane's output. A job
-- child is setsid'd and has no controlling tty, so write the sequence from
-- maki's own process; /dev/stdout is the same pty when /dev/tty is unavailable.
--
-- Nothing happens unless the terminal identifies itself with HC_TERMINAL_ID.

local DEBOUNCE_MS = 120
local AGENT = "maki"

local terminal = maki.uv.os_getenv("HC_TERMINAL_ID")
if terminal == nil or terminal == "" then
  return {}
end

-- Map maki's three statuses onto the protocol's. needs_input means maki is
-- asking the user something, which the protocol calls `blocked`.
local function map_status(status)
  if status == "working" then
    return "working"
  elseif status == "needs_input" then
    return "blocked"
  elseif status == "idle" then
    return "idle"
  end
  return nil
end

local last_state = nil
local warned = false

local function write_osc(state)
  local payload = "\27]7501;state=" .. state .. ":app=" .. AGENT .. "\27\\"
  local ok, err = maki.fs.write("/dev/tty", payload)
  if not ok then
    ok, err = maki.fs.write("/dev/stdout", payload)
  end
  if not ok then
    if not warned then
      warned = true
      maki.log.warn("program_status: OSC write failed: " .. tostring(err))
    end
    return false
  end
  return true
end

local function report(state)
  if state == last_state then
    return
  end
  if write_osc(state) then
    last_state = state
  end
end

-- Which session this pane is showing. maki does not hand a plugin the pane's
-- owning session, so we track the focused one. Background tabs report their
-- own status changes and are ignored.
local focused = maki.session.current()

local function on_status(ev)
  local data = ev.data or {}
  local session_id = data.session_id
  if session_id == nil or session_id ~= focused then
    return
  end
  local state = map_status(data.status)
  if state then
    report(state)
  end
end

maki.api.create_autocmd("SessionStatusChanged", { callback = on_status })

maki.api.create_autocmd("SessionFocusChanged", {
  callback = function(ev)
    local data = ev.data or {}
    local session_id = data.session_id
    if session_id == nil or session_id == "" then
      return
    end
    focused = session_id
    local state = "idle"
    local live = maki.session.live()
    if live then
      for _, s in ipairs(live) do
        if s.id == session_id then
          state = map_status(s.status) or "idle"
          break
        end
      end
    end
    report(state)
  end,
})

-- The user has to answer something: maki raises a notification for it.
-- This handler can run inside an async task, where the session lookup and
-- the OSC write cannot yield. Report from a task and flash here.
maki.set_notify_handler(function(msg, level, opts)
  maki.async.spawn(function()
    local session_id = maki.session.current()
    if session_id == focused and level ~= "info" then
      report("blocked")
    end
  end)
  maki.ui.flash(msg)
end)

maki.api.create_autocmd("SessionEnd", {
  callback = function(ev)
    local data = ev.data or {}
    -- maki is exiting and the terminal stays up. maki.fs.write is allowed
    -- during teardown, unlike a job, so clear the report here. Other reasons
    -- leave maki running on another session, so the pane is still an agent.
    if data.reason == "shutdown" then
      if write_osc("clear") then
        last_state = "clear"
      end
    end
  end,
})

-- Announce ourselves once at load so the terminal gets the state of the
-- session already open.
do
  local session_id = focused
  local state = "idle"
  local live = maki.session.live()
  if live then
    for _, s in ipairs(live) do
      if s.id == session_id then
        state = map_status(s.status) or "idle"
        break
      end
    end
  end
  maki.async.spawn(function()
    maki.async.sleep(DEBOUNCE_MS)
    report(state)
  end)
end

return {}
