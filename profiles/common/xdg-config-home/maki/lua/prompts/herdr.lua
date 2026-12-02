-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Tell the agent it runs inside herdr-core, and where the manual lives.
--
-- herdr-core sets `HC_TERMINAL_ID` in every terminal it manages; the TUI also
-- exports `HERDR_ENV=1`. Either one means `hc` is the local CLI. The
-- `herdr-core` skill adds nothing beyond these rules, so the hint says to skip
-- it and read `hc --skill` directly instead. The manual stays out of the
-- prompt: it is 21 KiB, and only a few sessions ever touch `hc`.
local terminal = maki.uv.os_getenv("HC_TERMINAL_ID")

if (terminal == nil or terminal == "") and maki.uv.os_getenv("HERDR_ENV") ~= "1" then
  return
end

local content = [[
- You are running inside herdr-core: `hc` is the CLI here, not the older `herdr`. Terminals you start are your children.
- The `herdr-core` skill only restates this. Do not spend a turn loading it.
- Before your first `hc` command in a session, read `hc --skill` once with the bash tool. Read `herdr-app --skill` before changing the Herdr window.]]

if terminal ~= nil and terminal ~= "" then
  content = "- Your terminal address is `$HC_TERMINAL_ID`; it is not a pane ID.\n" .. content
end

maki.api.register_prompt_hint({
  slot = "tool_usage",
  prompt = "system",
  content = content,
})
