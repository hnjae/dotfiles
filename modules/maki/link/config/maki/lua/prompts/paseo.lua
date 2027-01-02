-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Tell the agent it is running under the Paseo daemon, and how to act on that.
--
-- Paseo injects `PASEO_AGENT_ID`, `PASEO_AGENT_CWD`, and (when the workspace
-- has one) `PASEO_WORKSPACE_ID` into every agent it spawns, so their presence
-- is the reliable test. Registering nothing outside Paseo keeps other
-- sessions free of the extra rules. `tool_usage` is the slot for how tools and
-- the CLI behave in this environment; see `shell_visibility.lua` for the same
-- use of it.
local agent_id = maki.uv.os_getenv("PASEO_AGENT_ID")

if agent_id == nil or agent_id == "" then
  return
end

maki.api.register_prompt_hint({
  slot = "tool_usage",
  prompt = "system",
  content = [[
- You are running as an agent spawned by the Paseo daemon. `PASEO_AGENT_ID` names you, `PASEO_AGENT_CWD` is your working directory, and `PASEO_WORKSPACE_ID` identifies the workspace you can rename or archive.
- Paseo manages hosts, projects, workspaces, and other coding agents. Delegate or inspect with the `paseo` CLI — `paseo ls`, `paseo run [--no-wait] ...`, `paseo send <id> ...`, `paseo logs <id>`, `paseo inspect <id>` — or with the `paseo` MCP tools when the client mounts them.
- Read the `paseo` skill before any Paseo operation. `paseo-handoff`, `paseo-advisor`, `paseo-committee`, `paseo-help`, and `paseo-plugin` cover handing work off, second opinions, committees, product questions, and plugin work.
- Never add the `paseo` MCP server to `mcp.toml`: Paseo injects it per session with a bearer token that changes on every daemon run, so a static entry breaks at the next restart. When its tools are missing, use the CLI, which has the same semantics.
- Do not poll a subagent. Start it with `paseo run --no-wait`, end your turn, and act on the finish notification]],
})
