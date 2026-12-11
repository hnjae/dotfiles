-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

local MAX_LISTED_CONFLICTS = 3

local snapshot = ya.sync(function()
  local info = { tab_count = #cx.tabs, active = cx.tabs.idx - 1 }
  if info.tab_count ~= 2 then
    return info
  end

  info.other = 1 - info.active
  info.src_cwd = tostring(cx.active.current.cwd)
  info.dst_cwd = Url(cx.tabs[info.other + 1].current.cwd)
  info.same_cwd = info.src_cwd == tostring(info.dst_cwd)

  local names = {}
  local selected = cx.active.selected
  if #selected > 0 then
    for _, file in pairs(selected) do
      names[#names + 1] = file.name or tostring(file.url)
    end
  else
    local hovered = cx.active.current.hovered
    if hovered then
      names[1] = hovered.name
    end
  end
  info.names = names

  return info
end)

local function notify(level, content, timeout)
  ya.notify({
    title = "Move to other tab",
    content = content,
    timeout = timeout,
    level = level,
  })
end

-- Names whose destination already exists, or that collide with each other.
-- fs.cha does not follow symlinks, so a dangling symlink counts as existing.
local function find_conflicts(dst_cwd, names)
  local conflicts = {}
  local seen = {}
  for _, name in ipairs(names) do
    if seen[name] or fs.cha(dst_cwd:join(name)) then
      conflicts[#conflicts + 1] = name
    end
    seen[name] = true
  end
  return conflicts
end

return {
  entry = function()
    local info = snapshot()

    if info.tab_count ~= 2 then
      notify("warn", string.format("Needs exactly 2 tabs (have %d).", info.tab_count), 5)
      return
    end
    if info.same_cwd then
      notify("warn", "Both tabs show the same directory.", 5)
      return
    end
    if #info.names == 0 then
      notify("warn", "No hovered or selected entries.", 5)
      return
    end

    local conflicts = find_conflicts(info.dst_cwd, info.names)
    if #conflicts > 0 then
      local listed = {}
      for i = 1, math.min(#conflicts, MAX_LISTED_CONFLICTS) do
        listed[i] = conflicts[i]
      end
      local more = #conflicts - #listed
      notify(
        "warn",
        string.format(
          "Not moved: already exists in the other tab: %s%s",
          table.concat(listed, ", "),
          more > 0 and string.format(" (+%d more)", more) or ""
        ),
        7
      )
      return
    end

    ya.emit("yank", { cut = true })
    ya.emit("tab_switch", { info.other })
    ya.emit("paste", {})
    ya.emit("tab_switch", { info.active })
  end,
}
