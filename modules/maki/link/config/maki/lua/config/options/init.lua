-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Notification mode: desktop notifications on a graphical Linux session,
-- otherwise maki's default "auto" (OSC 9 in a supported terminal, BEL else).
--
-- maki's "notify" mode needs a D-Bus session bus. The check is only a hint:
-- if the bus disappears later, maki's own fallback handles it.
local function desktop_session()
  if maki.uv.os_getenv("HERDR_ENV") == "1" then
    return false
  end
  if maki.uv.os_getenv("XDG_SESSION_TYPE") == nil then
    return false
  end
  local bus = maki.uv.os_getenv("DBUS_SESSION_BUS_ADDRESS")
  if bus == nil or bus == "" then
    return false
  end
  return true
end

maki.setup({
  ui = {
    notifications = desktop_session() and "notify" or "auto",
  },
  agent = {
    compaction_buffer = "50%",
  },
  -- Start every new session at high effort instead of inheriting the last
  -- `/thinking` value. The current session keeps what it already has.
  -- `MAKI_THINKING` lets a delegating agent pick the effort per `maki -p` run.
  -- An ACP client cannot show or change the level (tontinton/maki#1870), so
  -- for T3 Code and Paseo this value, or `MAKI_THINKING` in the provider's
  -- environment, is the only control.
  always_thinking = maki.uv.os_getenv("MAKI_THINKING") or "high",
  -- The bundled skill plugin reads `~/.claude/skills` and
  -- `~/.config/opencode/skills`, which leaks claude-only and opencode-only
  -- skills into maki. The vendored copy in `lua/plugins/skill/` takes the
  -- tool name and reads `~/.config/maki/skills` and `~/.agents/skills`.
  plugins = {
    skill = { enabled = false },
  },
  -- llm.hnjae.org resolves to a Tailscale address (100.64.0.0/10), which maki
  -- blocks for Lua HTTP calls such as the LiteLLM provider's model list.
  net = {
    allowed_private_hosts = { "llm.hnjae.org" },
  },
})
